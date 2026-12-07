"""El asistente en el chat de la web (2026-11-10): lo que el motor de `rimay/ordenes.py` responde, publicado en el canal
donde se pidió. Es la otra salida del mismo motor (la de Telegram es `telegram._pintar`).

- Lo que la persona escribe se publica como cualquier mensaje suyo; si era para el asistente (`es_para_el_asistente`),
  no se reconoce como bloque pegado, no corre una herramienta y NO sale al grupo de Telegram.
- La respuesta es un mensaje del sistema firmado «Asistente» (`autor=None`), con el texto pasado por
  `ordenes_formato.a_web`, sus archivos y sus botones en `Mensaje.acciones`:

      {"accion": "operacion", "operacion": 12, "decision": "s", "etiqueta": "Confirmar"}   → POST /api/chat/operaciones/12
      {"accion": "operacion", "operacion": 12, "decision": "n", "etiqueta": "Cancelar"}
      {"accion": "orden", "texto": "/recibido 128", "etiqueta": "Ver el 128"}              → el cliente lo envía al canal

- Tampoco la respuesta sale a Telegram: quien pregunta en la web lee en la web.
- Al resolverse una operación, su mensaje pierde «Confirmar» y «Cancelar» (`quitar_acciones`, con `mensaje_editado`
  para todas las pantallas).
"""

from __future__ import annotations

import asyncio
import logging
import shutil
import tempfile
from pathlib import Path

log = logging.getLogger("qillqa.chat")

FIRMA = "Asistente"
TARJETA = {"estilo": "mensaje", "firma": FIRMA}
MAX_ETIQUETA = 24            # el tope que pinta el cliente (`Burbuja.tsx::Acciones`)
SIN_TEXTO = "Elija una opción."


# --- lo puro ----------------------------------------------------------------------------------------------------------

def acciones_de(respuesta) -> list[dict]:
    """Los botones de una respuesta, como acciones del mensaje: primero la confirmación, después los atajos."""
    acciones: list[dict] = []
    if respuesta.operacion:
        op = int(respuesta.operacion)
        acciones.append({"accion": "operacion", "operacion": op, "decision": "s", "etiqueta": "Confirmar"})
        acciones.append({"accion": "operacion", "operacion": op, "decision": "n", "etiqueta": "Cancelar"})
    for b in respuesta.botones or []:
        orden, etiqueta = (b.orden or "").strip(), (b.etiqueta or "").strip()
        if orden and etiqueta:
            acciones.append({"accion": "orden", "texto": orden, "etiqueta": etiqueta[:MAX_ETIQUETA]})
    return acciones


def sin_operacion(acciones: list[dict] | None, op_id: int) -> list[dict]:
    """Las acciones de un mensaje sin los botones de una operación (las demás quedan en su orden)."""
    return [a for a in acciones or []
            if not (isinstance(a, dict) and a.get("accion") == "operacion" and str(a.get("operacion")) == str(op_id))]


def texto_de(respuesta) -> str:
    """El texto que se publica: el HTML de Telegram, como lo pinta la web."""
    from rimay import ordenes_formato as fmt

    texto = fmt.a_web(respuesta.texto or "").strip()
    return texto or (SIN_TEXTO if respuesta.operacion or respuesta.botones else "")


def contexto_de(usuario, canal, base: str | None = None):
    """El contexto de una orden pedida en la web: quién (la sesión de Qillqa) y dónde (el canal abierto)."""
    from rimay import chat as svc
    from rimay import ordenes
    from rimay.config import config

    uid = getattr(usuario, "id", None)
    # Solo «Mis notas» (el directo de uno consigo mismo) lo lee nadie más que quien pregunta (2026-11-10).
    privado = (uid is not None and getattr(canal, "clase", "") == "directo"
               and getattr(canal, "clave", "") == svc.clave_directo(uid, uid))
    return ordenes.Contexto(
        privado=privado,
        cuenta=getattr(usuario, "nombre_usuario", None) or None, usuario_id=uid,
        rol=getattr(usuario, "rol", "") or "", origen="web", canal_id=getattr(canal, "id", None),
        tema=(getattr(canal, "clave", "") or "") if getattr(canal, "clase", "") == "tema" else "",
        seccion=svc.seccion_de(canal) or "",
        base=((config.qillqa_url_publica or "") if base is None else base).rstrip("/"))



async def contexto_de_operacion(usuario, op_id: int, base: str | None = None):
    """El contexto con que se confirma o cancela una operación desde un botón de la web: el de la conversación donde se
    pidió (2026-11-12). Antes el botón llegaba sin lugar y una orden confirmada en «Mis notas» respondía como en un tema
    compartido (sin el celular de la ficha que acababa de guardarse). `contexto_de` decide lo privado: solo si esa
    conversación es «Mis notas» de quien confirma; un administrador que confirma la de otra persona no la ve como privada.
    Sin la operación o sin su conversación, el de antes (sin lugar: `operaciones.resolver` pone el de la petición)."""
    from rimay import operaciones
    from rimay.db import SesionRimay
    from rimay.modelos import Canal

    try:
        op = await operaciones._leer(op_id) or {}
        if op.get("canal_id"):
            async with SesionRimay() as sesion:
                canal = await sesion.get(Canal, int(op["canal_id"]))
                if canal is not None:
                    return contexto_de(usuario, canal, base)
    except Exception:  # noqa: BLE001 — sin el lugar, la operación se resuelve igual
        log.exception("Asistente: no se pudo saber dónde se pidió la operación %s", op_id)
    return contexto_de(usuario, None, base)

def es_para_el_asistente(texto: str, ctx, *, de_herramientas: bool = False, con_archivos: bool = False,
                         usuario_bot: str = "", responde_a: int | None = None) -> bool:
    """¿Lo escrito en la web es para el asistente? Las mismas reglas que en Telegram: una orden «/» conocida, siempre
    (también en un tema de Herramientas); una frase, solo en Consultas o dirigida a él, y nunca en un tema de
    Herramientas (ahí es para la herramienta). Con archivos, nunca: es un mensaje del chat y sus archivos deben llegar
    al grupo como siempre. Nunca lanza."""
    try:
        from rimay import ordenes, ordenes_extra

        ordenes_extra.cargar()
        t = (texto or "").strip()
        if not t or con_archivos:
            return False
        if t.startswith("/"):
            # Una orden que no existe también (2026-11-12): se contesta «No conozco esa orden» en vez de quedar sin
            # respuesta. En un tema de Herramientas, no: ahí lo escrito es para la herramienta.
            if ordenes.orden_desconocida(t) is not None:
                return not de_herramientas
            return ordenes.buscar_orden(t.partition(" ")[0]) is not None and ordenes.es_para_el_motor(t, ctx)
        if de_herramientas:
            return False
        return ordenes.es_para_el_motor(t, ctx, usuario_bot=usuario_bot, responde_a=responde_a)
    except Exception:  # noqa: BLE001 — ante la duda es conversación: el envío del mensaje nunca falla por el asistente
        log.exception("Asistente: no se pudo decidir si un mensaje de la web era para él")
        return False


# --- publicar ---------------------------------------------------------------------------------------------------------

def _guardar_adjunto(adjunto) -> dict | None:
    """Deja el archivo de una respuesta entre los del chat. Un adjunto por ruta se copia: el original no se toca."""
    from rimay import chat as svc

    nombre = Path(adjunto.nombre or "archivo").name
    carpeta = Path(tempfile.mkdtemp(prefix="qillqa-orden-"))
    try:
        temporal = carpeta / "adjunto"
        if adjunto.contenido is not None:
            temporal.write_bytes(adjunto.contenido)
        elif adjunto.ruta and Path(adjunto.ruta).is_file():
            shutil.copyfile(adjunto.ruta, temporal)
        else:
            return None
        if temporal.stat().st_size > svc.MAX_ADJUNTO:
            return None
        rel, sha, tam = svc.guardar_archivo(temporal, nombre)
        return {"nombre": nombre, "archivo": rel, "bytes": tam, "sha256": sha}
    finally:
        shutil.rmtree(carpeta, ignore_errors=True)


async def _adjuntos(respuesta) -> tuple[list[dict], list[str]]:
    """→ (los archivos guardados, los nombres de los que no se pudieron guardar)."""
    guardados, fallidos = [], []
    for a in respuesta.adjuntos or []:
        try:
            hecho = await asyncio.to_thread(_guardar_adjunto, a)
        except Exception:  # noqa: BLE001 — un archivo que no se guarda no se lleva la respuesta
            log.exception("Asistente: no se pudo guardar un archivo de la respuesta")
            hecho = None
        if hecho:
            guardados.append(hecho)
        else:
            fallidos.append(a.nombre or "archivo")
    return guardados, fallidos


async def publicar(canal_id: int, respuesta, padre_id: int | None = None):
    """Publica una respuesta del asistente en un canal (en el hilo `padre_id`, si se pidió ahí). → el mensaje, o None
    si el canal ya no existe. Anota dónde quedó la operación por confirmar y quita los botones de las que cerró."""
    from tiqsi import en_vivo as difusor

    from rimay import chat as svc
    from rimay import operaciones
    from rimay.db import SesionRimay
    from rimay.modelos import Canal

    archivos, fallidos = await _adjuntos(respuesta)
    texto = texto_de(respuesta)
    if fallidos:
        texto = "\n\n".join(x for x in (texto, "No se pudo adjuntar: " + ", ".join(fallidos) + ".") if x)
    m = None
    async with SesionRimay() as sesion:
        canal = await sesion.get(Canal, canal_id)
        if canal is not None and (texto or archivos):
            # Sin alertar a nadie (revisión del 2026-11-10): la respuesta es de quien preguntó, que la está mirando; en un
            # directo o un tema, la otra gente la ve al abrirlo, sin sonido ni push con lo que se consultó.
            m = await svc.publicar(sesion, canal, autor=None, texto=texto, padre_id=padre_id, archivos=archivos,
                                   acciones=acciones_de(respuesta), tarjeta=dict(TARJETA), alertar=False)
            await sesion.commit()
            await sesion.refresh(m)
            if archivos:
                # Lo difundido al publicar no lleva el id de cada archivo (sin él, la web no lo abre): otra vez, con ids.
                carga = svc.mensaje_dict(m, {}, (await svc.archivos_de(sesion, [m.id])).get(m.id))
                difusor.publicar(await svc.lectores_de(sesion, canal), {"tipo": "mensaje_editado", "canal_id": canal.id, "mensaje": carga})
    if m is not None and respuesta.formulario:
        from rimay import ordenes

        ordenes.ubicar_formulario(respuesta.formulario, "web", m.id)
    if m is not None and respuesta.operacion:
        await operaciones.anotar_mensaje(int(respuesta.operacion), {
            "origen": "web", "canal_id": canal_id, "mensaje_id": m.id, "padre_id": padre_id})
    for op_id in respuesta.cerradas or []:
        await operaciones.quitar_botones(int(op_id))
    return m


async def quitar_acciones(mensaje_id: int, op_id: int) -> bool:
    """El mensaje de una confirmación pierde «Confirmar» y «Cancelar», aquí y en cada pantalla abierta. → si cambió."""
    from tiqsi import en_vivo as difusor

    from rimay import chat as svc
    from rimay.db import SesionRimay
    from rimay.modelos import Canal, Mensaje

    async with SesionRimay() as sesion:
        m = await sesion.get(Mensaje, mensaje_id)
        if m is None:
            return False
        quedan = sin_operacion(list(m.acciones or []), op_id)
        if len(quedan) == len(m.acciones or []):
            return False
        m.acciones = quedan
        await sesion.commit()
        canal = await sesion.get(Canal, m.canal_id)
        if canal is not None:
            carga = svc.mensaje_dict(m, {}, (await svc.archivos_de(sesion, [m.id])).get(m.id))
            difusor.publicar(await svc.lectores_de(sesion, canal), {"tipo": "mensaje_editado", "canal_id": canal.id, "mensaje": carga})
    return True


async def atender_en_canal(canal_id: int, texto: str, ctx, padre_id: int | None = None, responde_a: int | None = None) -> None:
    """Corre lo que se le pidió al asistente y publica su respuesta en el canal. Va en segundo plano: nunca lanza.
    `responde_a`: el mensaje citado o el del hilo, por si era un formulario guiado del asistente."""
    try:
        from rimay import ordenes, ordenes_extra, telegram
        from rimay import ordenes_formato as fmt

        ordenes_extra.cargar()
        respuesta = await ordenes.atender(texto, ctx, usuario_bot=telegram.nombre_del_bot(), responde_a=responde_a)
        if respuesta is None:
            if not (texto or "").strip().startswith("/"):
                return
            desconocida = ordenes.orden_desconocida(texto)
            respuesta = ordenes.Respuesta(fmt.error(ordenes.respuesta_a_desconocida(desconocida) if desconocida
                                                    else "No entendí la orden."))
        await publicar(canal_id, respuesta, padre_id)
    except Exception:  # noqa: BLE001 — una orden rota no deja al chat sin respuesta ni tumba al servidor
        log.exception("Asistente: falló una orden pedida en la web")
        try:
            from rimay import ordenes
            from rimay import ordenes_formato as fmt

            await publicar(canal_id, ordenes.Respuesta(fmt.error("No se pudo completar. Inténtelo de nuevo en un momento.")), padre_id)
        except Exception:  # noqa: BLE001
            log.exception("Asistente: tampoco se pudo avisar del fallo")


async def resolver(op_id: int, decision: str, ctx) -> str:
    """Confirma o cancela una operación pedida a un botón de la web y publica el resultado donde se pidió. → el texto
    del resultado. Deja pasar `operaciones.NoProcede` y `ValueError` (decisión inválida): la API los traduce."""
    from rimay import operaciones

    respuesta = await operaciones.resolver(op_id, decision, ctx)
    try:   # la operación ya se resolvió: un fallo al publicar el resultado no la deshace ni la repite
        op = await operaciones._leer(op_id) or {}
        donde = op.get("mensaje") or {}
        canal_id = donde.get("canal_id") if donde.get("origen") == "web" else None
        canal_id = canal_id or op.get("canal_id") or ctx.canal_id
        if canal_id:
            await publicar(int(canal_id), respuesta, donde.get("padre_id") if donde.get("origen") == "web" else None)
        else:
            for cerrada in respuesta.cerradas or []:
                await operaciones.quitar_botones(int(cerrada))
    except Exception:  # noqa: BLE001
        log.exception("Asistente: no se pudo publicar el resultado de la operación %s", op_id)
    return texto_de(respuesta)
