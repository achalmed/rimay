"""rimay/contrato.py — «conversaciones.v1»: lo que el chat (proyecto Rimay) ofrece a los demás (fase 10.2b, Rimay R1, 2026-10-20).

El chat guarda, difunde y muestra; QUÉ dice el sistema lo compone Qillqa (servicios/avisos_chat.py) y se lo entrega:

- `canal(destino)`: el canal de una regla («33» o una clave: «documentos», «recibidos»…) → {id, nombre, archivado};
- `del_sistema(entidad)`: los mensajes que el sistema escribió sobre `entidad` (todos, con None), como fichas
  {id, canal_id, evento_sistema_id, entidad, texto, tarjeta, creado_en};
- `publicar_sistema(datos)`: publica un mensaje del sistema; idempotente (un mismo evento con el mismo texto en el
  mismo canal no se repite: la bandeja entrega al menos una vez);
- `actualizar(cambios)`: pone {texto, tarjeta} a mensajes del sistema y lo difunde en vivo;
- `acuse(usuario_id, canal_id, mensaje_id)`: el aviso push llegó al dispositivo (✓✓), validado por la plataforma;
- `telegram_activo()` y `telegram(texto)`: el puente con el grupo de Telegram es del chat (R2);
- `ingreso_telegram(init_data)`: quién abrió la Mini App de Qillqa dentro de Telegram, según la firma
  de su `initData` (2026-12-09); el token del bot es del puente, así que la firma se comprueba aquí;
- `quitar_copia(mensaje_id)` y `copias_telegram(entidades)`: lo que Qillqa manda al grupo se gobierna desde Qillqa
  (2026-12-07): quitar allá la copia de un aviso sin tocarlo aquí, y saber qué registros tienen copia en el grupo;
- `bot_*`: el centro de control del bot que Qillqa muestra solo al administrador (estado, comprobación, pausa, permisos
  de las órdenes, cuentas vinculadas y temas; `control_bot.py`, 2026-11-14) y la sincronización (`bot_sincronizacion`:
  en qué sentido viaja el chat con el grupo y si viajan los archivos, 2026-11-21).

Lo de Qillqa llega por el bus después de su commit («conversaciones.publicar», «conversaciones.actualizar»), y lo
que Tareas y Agenda fusiona («referencias.reapuntar») se reapunta aquí. Hasta R3 usa la sesión de la base
documental o la suya (servicios/rimay_db.py, R3).
"""
from __future__ import annotations

import logging

from sqlalchemy import select, update

from rimay.modelos import Canal, Mensaje
from rimay.db import SesionRimay
from rimay import chat as svc
from tiqsi import en_vivo as difusor

log = logging.getLogger("qillqa.chat")


async def canal(destino: str) -> dict | None:
    async with SesionRimay() as sesion:
        if destino.isdigit():
            c = (await sesion.execute(select(Canal).where(Canal.id == int(destino)))).scalar_one_or_none()
        else:
            c = await svc.canal_por_clave(sesion, destino)
        c = await svc.destino_vigente(sesion, c)   # un tema fusionado: lo suyo va al que lo absorbió (2026-11-09)
        return {"id": c.id, "nombre": c.nombre or "", "archivado": bool(c.archivado)} if c else None


def _ficha(m: Mensaje) -> dict:
    return {"id": m.id, "canal_id": m.canal_id, "evento_sistema_id": m.evento_sistema_id, "entidad": m.entidad or "",
            "texto": m.texto or "", "tarjeta": dict(m.tarjeta or {}), "creado_en": m.creado_en.isoformat() if m.creado_en else None}


async def del_sistema(entidad: str | None) -> list[dict]:
    q = select(Mensaje).where(Mensaje.autor_id.is_(None), Mensaje.eliminado_en.is_(None))
    if entidad is not None:
        q = q.where(Mensaje.entidad == entidad)
    async with SesionRimay() as sesion:
        return [_ficha(m) for m in (await sesion.execute(q.order_by(Mensaje.id))).scalars()]


async def publicar_sistema(datos: dict) -> int | None:
    """→ el id del mensaje (el que ya estaba, si es una entrega repetida), o None si el canal ya no existe."""
    cid, eid, texto = int(datos["canal_id"]), datos.get("evento_sistema_id"), str(datos.get("texto") or "").strip()
    async with SesionRimay() as sesion:
        ya = (await sesion.execute(select(Mensaje.id).where(
            Mensaje.canal_id == cid, Mensaje.autor_id.is_(None), Mensaje.evento_sistema_id == eid, Mensaje.texto == texto,
        ).limit(1))).scalar_one_or_none() if eid else None
        if ya:
            return ya
        c = await svc.destino_vigente(sesion, await sesion.get(Canal, cid))
        if c is None or c.archivado:
            return None
        # Los adjuntos (los gráficos del Observatorio) también en la web (2026-11-12, el pendiente del 2026-11-09): copiados
        # al chat como archivos del mensaje; antes solo subían a Telegram.
        import asyncio

        archivos = await asyncio.to_thread(svc.archivos_de_adjuntos, list(datos.get("adjuntos") or []))
        # Citar un aviso anterior (2026-11-15, «Volver a enviar a Telegram» de la Mesa de Partes): en el chat, como respuesta a
        # ese mensaje; en Telegram, respondiendo a su copia. Solo un mensaje del sistema que sigue vigente.
        citado = await _citable(sesion, datos.get("responde_a_id"))
        m = await svc.publicar(sesion, c, autor=None, texto=texto, entidad=str(datos.get("entidad") or ""),
                               evento_sistema_id=eid, acciones=list(datos.get("acciones") or []), tarjeta=dict(datos.get("tarjeta") or {}),
                               archivos=archivos, responde_a_id=citado.id if citado is not None else None)
        await sesion.commit()
        # El mismo aviso, a su tema del grupo de Telegram (2026-11-09), sin hacer esperar al bus.
        from rimay import telegram as svc_telegram

        if svc_telegram.lee_el_grupo() and svc_telegram.es_tema_publico(c):
            # Anotada hasta que sale (2026-11-12, hueco I): un reinicio con el envío en curso ya no la pierde.
            await svc_telegram.encolar("sistema", c, m.id, {"texto": texto, "entidad": m.entidad or "", "acciones": list(m.acciones or []),
                                                            "tarjeta": dict(m.tarjeta or {}), "adjuntos": list(datos.get("adjuntos") or []),
                                                            "citar": svc_telegram.copia_citable(citado)})
        # Un aviso vivo por cosa (2026-11-09): el anterior de la misma entidad en su flujo se retira (pasó de tema).
        viejos = [v for v in await svc.avisos_que_reemplaza(sesion, c, m.entidad or "", m.id) if citado is None or v.id != citado.id]
        # A la línea que queda en Telegram si no deja borrarlo: a qué tema pasó, o que hay uno más nuevo en el mismo (2026-11-24).
        for grupo, destino in (([v for v in viejos if v.canal_id != c.id], c.nombre or ""), ([v for v in viejos if v.canal_id == c.id], "")):
            if grupo:
                await svc.retirar(sesion, grupo, destino=destino)
        return m.id


async def _citable(sesion, mensaje_id) -> Mensaje | None:
    """El mensaje del sistema que se cita, si existe y no se borró; None si no se pidió o no vale."""
    if not str(mensaje_id or "").isdigit():
        return None
    m = await sesion.get(Mensaje, int(mensaje_id))
    return m if m is not None and m.autor_id is None and m.eliminado_en is None else None


async def retirar_de_flujo(entidad: str, flujo: str) -> int:
    """Retira los avisos vigentes de una entidad en un flujo (el documento volvió a borrador o se archivó). → cuántos."""
    async with SesionRimay() as sesion:
        return await svc.retirar(sesion, await svc.avisos_de_flujo(sesion, entidad, flujo))


async def actualizar(cambios: list[dict], difundir: bool = True) -> int:
    """Pone {texto, tarjeta} a los mensajes del SISTEMA de `cambios` ([{id, texto, tarjeta}]); lo que cambió se
    difunde como `mensaje_editado`, que la web funde en vivo. → cuántos cambiaron."""
    if not cambios:
        return 0
    por_canal: dict[int, list[Mensaje]] = {}
    adjuntos: dict[int, list[dict]] = {}
    async with SesionRimay() as sesion:
        filas = {m.id: m for m in (await sesion.execute(select(Mensaje).where(
            Mensaje.id.in_([int(c["id"]) for c in cambios]), Mensaje.autor_id.is_(None)))).scalars()}
        for c in cambios:
            m = filas.get(int(c["id"]))
            # Lo retirado no se edita (2026-11-24): su copia se está borrando y subiría archivos huérfanos al grupo.
            if m is None or m.eliminado_en is not None or (m.texto == c["texto"] and (m.tarjeta or {}) == (c["tarjeta"] or {})):
                continue
            m.texto, m.tarjeta = c["texto"], dict(c["tarjeta"] or {})
            por_canal.setdefault(m.canal_id, []).append(m)
            if c.get("adjuntos") is not None:
                adjuntos[m.id] = list(c["adjuntos"])
        await sesion.commit()
        # La copia de Telegram, igual (2026-11-09): se edita allá con el texto y los botones nuevos.
        from rimay import telegram as svc_telegram

        if svc_telegram.activo():
            for cid, ms in por_canal.items():
                ca = await sesion.get(Canal, cid)
                for m in ms:
                    if ca is not None and (m.telegram or {}).get("id"):
                        svc_telegram.en_segundo_plano(svc_telegram.editar_copia(ca, m.texto, m.entidad or "", list(m.acciones or []),
                                                                                 dict(m.tarjeta or {}), m.id, dict(m.telegram),
                                                                                 adjuntos.get(m.id)))
        if difundir:
            for cid, ms in por_canal.items():
                ca = await sesion.get(Canal, cid)
                if ca is None:
                    continue
                lectores = await svc.lectores_de(sesion, ca)
                archivos = await svc.archivos_de(sesion, [m.id for m in ms])
                # Con su etiqueta vigente (2026-11-12): es la puesta al día de lo vinculado; sin ella la web conservaba la vieja.
                vigentes = await svc.vigentes_seguro({m.entidad or "" for m in ms})
                for m in ms:
                    difusor.publicar(lectores, {"tipo": "mensaje_editado", "canal_id": cid, "mensaje": {
                        **svc.mensaje_dict(m, {}, archivos.get(m.id)), "entidad_etiqueta": vigentes.get(m.entidad or "", "")}})
    return sum(len(ms) for ms in por_canal.values())


async def temas() -> list[dict]:
    """[{clave, nombre, seccion}] de los temas abiertos del equipo, en el orden del chat (2026-11-09: las muestras de Qillqa)."""
    async with SesionRimay() as sesion:
        filas = (await sesion.execute(select(Canal).where(Canal.clase == "tema", Canal.visibilidad == "equipo",
                                                          Canal.archivado.is_(False)))).scalars().all()
    orden = {c: i for i, c in enumerate(svc.ORDEN_TEMAS)}
    filas = sorted(filas, key=lambda c: (orden.get(c.clave, len(orden)), c.nombre or ""))
    return [{"clave": c.clave or "", "nombre": c.nombre or "", "seccion": svc.seccion_de(c), "descripcion": c.descripcion or ""} for c in filas
            if not (c.entidad or "").startswith("telegram:")]


def _muestras(marca: str, claves: list[str] | None = None):
    """La consulta de los avisos de MUESTRA vigentes (de esos temas, si se dan). La comparten contar y retirar."""
    q = select(Mensaje).where(Mensaje.autor_id.is_(None), Mensaje.eliminado_en.is_(None), Mensaje.tarjeta["muestra"].astext == str(marca))
    if claves:
        q = q.where(Mensaje.canal_id.in_(select(Canal.id).where(Canal.clase == "tema", Canal.clave.in_(list(claves)))))
    return q


async def retirar_muestras(marca: str, claves: list[str] | None = None) -> int:
    """Retira los avisos de MUESTRA (`tarjeta.muestra == marca`, 2026-11-09: «manda mensajes de prueba a cada tema con
    datos reales»), aquí y en Telegram; con `claves`, solo los de esos temas. → cuántos."""
    async with SesionRimay() as sesion:
        return await svc.retirar(sesion, list((await sesion.execute(_muestras(marca, claves))).scalars()))


async def contar_muestras(marca: str, claves: list[str] | None = None) -> int:
    """Cuántos avisos de MUESTRA retiraría `retirar_muestras`, sin retirar nada (2026-11-12: la simulación de Qillqa
    decía «no se sabe»)."""
    from sqlalchemy import func

    async with SesionRimay() as sesion:
        return int((await sesion.execute(select(func.count()).select_from(_muestras(marca, claves).subquery()))).scalar_one() or 0)


async def mover(cambios: list[dict]) -> int:
    """Pasa avisos del sistema a otro tema ([{id, canal_id}]; 2026-11-09, Edison: «si edito una agenda que ya se envió…
    el mensaje anterior debería retirarse y reemplazarse por la versión vigente»): una actividad que cambió de tipo (de la
    Agenda al Pleno) lleva su aviso y sus recordatorios a su tema, como un pósit que cambia de columna. El mensaje es el
    mismo (sus reacciones y su hilo lo siguen); en Telegram, su copia sale del tema viejo y aparece en el nuevo con sus
    archivos. Con `publicar` falso (2026-12-16, la actividad de otro día), la copia solo sale del tema viejo: en Qillqa el
    aviso pasa a su tema y en el grupo llega en su día. → cuántos se movieron."""
    movidos = 0
    async with SesionRimay() as sesion:
        for cambio in cambios or []:
            m = await sesion.get(Mensaje, int(cambio["id"]))
            nuevo = await svc.destino_vigente(sesion, await sesion.get(Canal, int(cambio["canal_id"])))
            if m is None or m.autor_id is not None or m.eliminado_en or nuevo is None or nuevo.archivado or m.canal_id == nuevo.id:
                continue
            viejo = await sesion.get(Canal, m.canal_id)
            copia = dict(m.telegram or {})
            m.canal_id, m.telegram = nuevo.id, {}
            await sesion.commit()
            movidos += 1
            if viejo is not None:
                difusor.publicar(await svc.lectores_de(sesion, viejo), {"tipo": "mensaje_eliminado", "canal_id": viejo.id,
                                                                        "mensaje_id": m.id, "sistema": True})
            archivos = await svc.archivos_de(sesion, [m.id])
            vigentes = await svc.vigentes_seguro({m.entidad or ""})
            difusor.publicar(await svc.lectores_de(sesion, nuevo), {"tipo": "mensaje", "canal_id": nuevo.id, "mensaje": {
                **svc.mensaje_dict(m, {}, archivos.get(m.id)), "entidad_etiqueta": vigentes.get(m.entidad or "", "")}})
            from rimay import telegram as svc_telegram

            if svc_telegram.activo():
                svc_telegram.en_segundo_plano(svc_telegram.mover_copia(copia, nuevo, m.texto or "", m.entidad or "",
                                                                        list(m.acciones or []), dict(m.tarjeta or {}), m.id,
                                                                        cambio.get("adjuntos"), cambio.get("publicar", True)))
    return movidos


async def acuse(usuario_id: int, canal_id: int, mensaje_id: int) -> bool:
    """El aviso push de un mensaje llegó al dispositivo de `usuario_id` (la firma la validó la plataforma, que lo
    envió): segundo ✓ para quien lo escribió."""
    async with SesionRimay() as sesion:
        cambios = await svc.marcar_recibidos(sesion, usuario_id, {canal_id: mensaje_id})
        if cambios:
            await sesion.commit()
            await svc.difundir_lecturas(sesion, canal_id, list(cambios.values()))
    return bool(cambios)


# --- lo que llega por el bus ------------------------------------------------------------------------------------


async def al_publicar(evento) -> None:
    await publicar_sistema(evento.datos or {})


async def al_actualizar(evento) -> None:
    await actualizar(list((evento.datos or {}).get("cambios") or []))


async def al_retirar(evento) -> None:
    """«conversaciones.retirar» {entidad, flujo} (2026-11-09): lo que salió del tablero (un documento que volvió a
    borrador o se archivó) deja de verse en sus temas, aquí y en Telegram."""
    d = evento.datos or {}
    await retirar_de_flujo(str(d.get("entidad") or ""), str(d.get("flujo") or ""))


async def al_mover(evento) -> None:
    await mover(list((evento.datos or {}).get("cambios") or []))


async def al_reapuntar(evento) -> None:
    """«referencias.reapuntar» (Tareas y Agenda fusionó eventos repetidos): los mensajes que nombraban a los
    absorbidos nombran al que queda."""
    d = (evento.datos or {}).get("datos") or {}   # el sobre de minka_eventos.emitir: {entidad, datos, clave, usuario_id}
    viejos, nuevo = list(d.get("viejos") or []), str(d.get("nuevo") or "")
    if not viejos or not nuevo:
        return
    async with SesionRimay() as sesion:
        await sesion.execute(update(Mensaje).where(Mensaje.entidad.in_(viejos)).values(entidad=nuevo))
        await sesion.commit()


# --- el puente de Telegram (Rimay R2): Qillqa le pide enviar al grupo (la acción `telegram` de una regla) ----------


def telegram_activo() -> bool:
    from rimay import telegram as svc_telegram

    return svc_telegram.activo()


async def telegram(texto: str) -> bool:
    from rimay import telegram as svc_telegram

    return await svc_telegram.enviar(texto)


def ingreso_telegram(init_data: str, validez: int = 0) -> dict | None:
    """Quién abrió la MINI APP de Qillqa dentro de Telegram, según la firma de su `initData` (2026-12-09,
    `qillqa/docs/plataforma/propuesta-mini-app-telegram.md`) → {telegram_id, usuario, nombre, usuario_telegram,
    start_param} o `None` si no es de fiar.

    Vive aquí porque el token del bot es del puente, no de Qillqa: Qillqa pide, valida contra el token quien lo
    tiene, y se queda con lo suyo (emitir la sesión). `usuario` es el `nombre_usuario` de Qillqa al que está
    vinculada esa cuenta de Telegram, según `TELEGRAM_CUENTAS`, el mismo mapa con que el puente registra a nombre de
    cada quien.

    Devuelve `None`, y no una sesión de nadie, cuando la cuenta de Telegram no está vinculada: a diferencia de
    `quien()`, que sin lista de autorizados deja pasar al grupo entero a nombre de la cuenta del puente, aquí hace
    falta una persona concreta. Sin `TELEGRAM_CUENTAS` no entra nadie, que es lo que corresponde mientras la
    vinculación viva en el `.env` (fase 4 de la propuesta: pasa a la base).
    """
    from time import time

    from rimay import ingreso
    from rimay import telegram as svc_telegram
    from rimay.config import config

    datos = ingreso.leer(init_data, config.telegram_token, int(time()), validez or ingreso.SEGUNDOS_VALIDEZ)
    if datos is None:
        return None
    _, usuario = svc_telegram.quien(datos["telegram_id"], svc_telegram.cuentas_autorizadas(config.telegram_cuentas))
    if not usuario:
        return None
    return {"telegram_id": datos["telegram_id"], "usuario": usuario, "nombre": datos["nombre"],
            "usuario_telegram": datos["usuario_telegram"], "start_param": datos["start_param"]}


# --- las copias del grupo, gobernadas desde Qillqa (2026-12-07, Edison, tras el «Delete all from Qillqa» de Telegram
# Desktop que se llevó todas las copias del bot): quitar una y saber quién tiene copia se hace desde la ficha del
# registro, no desde el cliente de Telegram. El aviso nace y vive en Qillqa; la copia del grupo es solo su reflejo.


async def quitar_copia(mensaje_id: int) -> dict:
    """Quita del grupo de Telegram la copia del aviso del SISTEMA `mensaje_id`, sin borrarlo ni retirarlo en Qillqa (el
    aviso sigue en el chat; solo desaparece del grupo) → {quitado, motivo}. `quitado` es verdadero cuando la copia dejó
    de ser un aviso allá: borrada, o reducida a una línea sobria cuando Telegram ya no deja borrarla (pasadas 48 horas
    sin ser administrador). `motivo` dice en una frase qué pasó: con `quitado` falso, por qué no se pudo (no tenía
    copia, el bot está en pausa, Telegram la rechazó). Es una orden puntual de una persona sobre un mensaje concreto:
    NO depende de «Borrar también en Telegram», que gobierna la sincronización automática."""
    from rimay import telegram as svc_telegram

    return await svc_telegram.quitar_copia(int(mensaje_id))


async def reenviar_copia(mensaje_id: int, adjuntos: list[dict] | None = None) -> bool:
    """Vuelve a poner en el grupo de Telegram la copia del aviso del SISTEMA `mensaje_id`, con su texto de hoy y
    `adjuntos` (2026-12-16, Edison: la programación del día corregida, cuando la de la mañana ya no estaba en el grupo
    y Telegram respondía «message to edit not found» al ponerla al día). Primero quita la copia anterior si aún existe,
    para no dejar dos; el aviso de Qillqa no cambia. Pasa por la cola durable, como al publicar. → si se encoló."""
    from rimay import telegram as svc_telegram

    async with SesionRimay() as sesion:
        m = await sesion.get(Mensaje, int(mensaje_id))
        if m is None or m.autor_id is not None or m.eliminado_en is not None:
            return False
        c = await sesion.get(Canal, m.canal_id)
        if c is None or c.archivado or not (svc_telegram.lee_el_grupo() and svc_telegram.es_tema_publico(c)):
            return False
        datos = {"texto": m.texto or "", "entidad": m.entidad or "", "acciones": list(m.acciones or []),
                 "tarjeta": dict(m.tarjeta or {}), "adjuntos": list(adjuntos or [])}
    if (m.telegram or {}).get("id"):
        await svc_telegram.quitar_copia(int(mensaje_id))   # si Telegram ya la había perdido, no hay nada que quitar
    await svc_telegram.encolar("sistema", c, int(mensaje_id), datos)
    return True


def ficha_copia(entidad: str, mensaje_id: int, canal_id: int, tema: str, copia: dict, creado_en) -> dict:
    """La fila del indicador para un aviso con copia en el grupo (puro). `enviado_en`: cuándo salió la copia (lo sella
    `telegram.con_salida` desde el 2026-12-07; en las copias de antes, cuando nació el aviso, que es el mismo instante
    salvo un reintento). `quitado_en`: None mientras la copia siga en el grupo."""
    def iso(v):
        if not v:
            return None
        return v.isoformat() if hasattr(v, "isoformat") else str(v)

    c = dict(copia or {})
    return {"entidad": entidad or "", "mensaje_id": mensaje_id, "canal_id": canal_id, "tema": tema or "",
            "copia_id": c.get("id"), "enviado_en": iso(c.get("enviado_en")) or iso(creado_en),
            "quitado_en": iso(c.get("quitado_en"))}


async def copias_telegram(entidades: list[str]) -> list[dict]:
    """De qué avisos del SISTEMA de esas entidades («entrada:12», «doc:3», «evento:233») hay copia en el grupo de
    Telegram → [{entidad, mensaje_id, canal_id, tema, copia_id, enviado_en, quitado_en}], en el orden del chat; `tema`
    es el nombre del tema en que vive el aviso (el mismo tema del grupo). Una copia que se quitó desde la ficha sigue
    en la lista con su `quitado_en`: así el indicador distingue «nunca salió» (no sale en la lista) de «salió y se
    quitó». Lo retirado en Qillqa no sale: su copia se va con él.
    TODA la lista se resuelve en UNA consulta, porque Qillqa pinta con esto fichas y listas de decenas de filas."""
    claves = list(dict.fromkeys(str(e).strip() for e in (entidades or []) if str(e).strip()))
    if not claves:
        return []
    consulta = (select(Mensaje.entidad, Mensaje.id, Mensaje.canal_id, Mensaje.telegram, Mensaje.creado_en, Canal.nombre)
                .join(Canal, Canal.id == Mensaje.canal_id, isouter=True)
                .where(Mensaje.entidad.in_(claves), Mensaje.autor_id.is_(None), Mensaje.eliminado_en.is_(None),
                       Mensaje.telegram["id"].astext.isnot(None))
                .order_by(Mensaje.id))
    async with SesionRimay() as sesion:
        filas = (await sesion.execute(consulta)).all()
    return [ficha_copia(entidad, mid, cid, nombre, copia, creado) for entidad, mid, cid, copia, creado, nombre in filas]


# --- el centro de control del bot (2026-11-14, Edison: «controlar todo lo posible del bot desde Qillqa») ---------------
# Solo para el administrador: Qillqa lo exige en su API (`app/api/bot.py`). Leer no llama a Telegram salvo `bot_comprobar`.


def _enmascarar(telegram_id: str) -> str:
    """«…1234»: el id de Telegram de una cuenta, sin mostrarlo entero (puro)."""
    t = str(telegram_id or "")
    return f"…{t[-4:]}" if len(t) > 4 else t


async def bot_estado() -> dict:
    """Cómo está el bot ahora, sin llamar a Telegram: encendido, grupo, temas vinculados, pausa, el último envío aceptado,
    los errores recientes y la cola de copias pendientes."""
    from sqlalchemy import func

    from rimay import control_bot, telegram as tg
    from rimay.config import config
    from rimay.modelos import AjusteRimay, CopiaPendiente

    control = await control_bot.leer(forzar=True)
    async with SesionRimay() as sesion:
        n, primera = (await sesion.execute(select(func.count(CopiaPendiente.id), func.min(CopiaPendiente.creado_en)))).one()
        fila = await sesion.get(AjusteRimay, "telegram_temas")
    grupo = dict(fila.valor or {}) if fila else {}
    mismo = grupo.get("chat") == str(config.telegram_chat or "")
    return {"activo": tg.activo(), "lee_el_grupo": tg.lee_el_grupo(), "grupo": _enmascarar(config.telegram_chat),
            "temas_vinculados": len(grupo.get("temas") or {}) if mismo else 0, "crea_temas": bool(grupo.get("crear", True)) if mismo else False,
            "cuentas": len(tg.cuentas_autorizadas(config.telegram_cuentas)), "con_boton": bool(config.qillqa_url_publica),
            "pausado": control["pausado"], "pausado_por": control["pausado_por"], "pausado_en": control["pausado_en"],
            "sincronizacion": control["sincronizacion"], "sentidos": list(control_bot.SENTIDOS),
            "ultimo_envio": control_bot.ultimo(), "errores": control_bot.errores(),
            "cola": int(n or 0), "cola_desde": primera.isoformat() if primera else None}


async def bot_comprobar() -> dict:
    """La comprobación de siempre (`python -m rimay.telegram comprobar`): pregunta a Telegram por el bot, el webhook y el
    grupo → {codigo, lineas} (0 conectado · 1 con avisos · 2 fallo · 3 apagado). Nunca muestra el token."""
    from rimay import telegram as tg

    codigo, lineas = tg.informe(await tg.datos_comprobacion())
    return {"codigo": codigo, "lineas": lineas}


async def bot_pausar(pausar: bool, por: str) -> dict:
    """Pone o quita el modo silencio → el ajuste vigente."""
    from rimay import control_bot

    return await control_bot.guardar(control_bot.con_pausa(await control_bot.leer(forzar=True), bool(pausar), str(por or "")))


async def bot_sincronizacion(sentido: str, archivos: bool, por: str, pegados: bool | None = None,
                             borrar: bool | None = None) -> dict:
    """Fija en qué sentido viaja el chat con el grupo, si viajan los archivos (2026-11-21) y si sale tal cual lo que se pega
    con el resultado de un prompt (`pegados`, 2026-11-23) y si borrar en Qillqa borra en el grupo (`borrar`, 2026-11-23); sin
    darlos, se conservan → la sincronización vigente.
    `ValueError` con el motivo para la persona si el sentido no existe."""
    from rimay import control_bot

    valor = control_bot.con_sincronizacion(await control_bot.leer(forzar=True), str(sentido or ""), bool(archivos), str(por or ""),
                                           pegados=None if pegados is None else bool(pegados),
                                           borrar=None if borrar is None else bool(borrar))
    return (await control_bot.guardar(valor))["sincronizacion"]


async def archivos_huerfanos() -> dict:
    """{raiz, total, huerfanos: [{ruta, bytes}]}: los archivos de `chat/AAAA-MM/` que ningún mensaje nombra (2026-11-23,
    `vaciar.archivos_huerfanos`). Solo lee: apartarlos lo decide Qillqa, con vista previa y papelera."""
    from rimay import vaciar

    return await vaciar.archivos_huerfanos()


async def adjuntos_viejos(dias: int = 90, min_bytes: int = 0) -> dict:
    """Los adjuntos de mensajes de hace más de `dias` días y de al menos `min_bytes` (2026-11-23; solo lee)."""
    from rimay import vaciar

    return await vaciar.adjuntos_viejos(dias, min_bytes)


async def quitar_adjuntos(ids: list[int], lote: str) -> int:
    """Su archivo se apartó a la papelera de Qillqa: el mensaje queda con «archivo eliminado» (Telegram no se toca)."""
    from rimay import vaciar

    return await vaciar.quitar_adjuntos(ids, lote)


async def devolver_adjuntos(ids: list[int]) -> int:
    from rimay import vaciar

    return await vaciar.devolver_adjuntos(ids)


async def bot_ordenes() -> list[dict]:
    """Las órdenes del asistente con su nivel de fábrica, el vigente y las cuentas con permiso o sin él."""
    from rimay import control_bot, ordenes, ordenes_extra

    ordenes_extra.cargar()
    control = await control_bot.leer(forzar=True)
    salida = []
    for o in ordenes.REGISTRO:
        regla = control["ordenes"].get(o.nombre) or {}
        emoji, modulo, _ = ordenes.MODULOS.get(o.modulo, ("", o.modulo, ""))
        salida.append({"nombre": o.nombre, "modulo": modulo, "descripcion": o.descripcion, "escribe": o.escribe,
                       "de_fabrica": o.permiso, "nivel": control_bot.nivel_de(o.nombre, o.permiso, control),
                       "permitidos": regla.get("permitidos", []), "negados": regla.get("negados", []),
                       "intocable": o.nombre in control_bot.INTOCABLES})
    return salida


async def bot_fijar_orden(nombre: str, nivel: str = "", permitidos: list[str] | None = None, negados: list[str] | None = None) -> dict:
    """Ajusta una orden (`ValueError` con el motivo si no procede; `KeyError` si no existe) → su fila de `bot_ordenes`."""
    from rimay import control_bot, ordenes, ordenes_extra

    ordenes_extra.cargar()
    o = ordenes.buscar_orden(nombre)
    if o is None or o.nombre != nombre:
        raise KeyError(nombre)
    valor = control_bot.con_orden(await control_bot.leer(forzar=True), o.nombre, nivel or o.permiso,
                                  list(permitidos or []), list(negados or []), o.permiso)
    await control_bot.guardar(valor)
    return next(x for x in await bot_ordenes() if x["nombre"] == o.nombre)


async def bot_cuentas() -> list[dict]:
    """Las cuentas de Telegram vinculadas (TELEGRAM_CUENTAS) → [{telegram (enmascarado), usuario}]."""
    from rimay import telegram as tg
    from rimay.config import config

    return [{"telegram": _enmascarar(i), "usuario": u} for i, u in tg.cuentas_autorizadas(config.telegram_cuentas).items()]


async def bot_temas() -> list[dict]:
    """Los temas del equipo (abiertos y archivados) con su sección, su propósito, si salen a Telegram, su tema del grupo
    (si ya tiene) y su último mensaje, en el orden del chat."""
    from rimay.config import config
    from rimay.modelos import AjusteRimay

    async with SesionRimay() as sesion:
        filas = (await sesion.execute(select(Canal).where(Canal.clase == "tema", Canal.visibilidad == "equipo"))).scalars().all()
        fila = await sesion.get(AjusteRimay, "telegram_temas")
    grupo = dict(fila.valor or {}) if fila else {}
    hilos = {str(k): v for k, v in (grupo.get("temas") or {}).items()} if grupo.get("chat") == str(config.telegram_chat or "") else {}
    orden = {c: i for i, c in enumerate(svc.ORDEN_TEMAS)}
    filas = sorted((c for c in filas if not (c.entidad or "").startswith("telegram:")),
                   key=lambda c: (c.archivado, orden.get(c.clave, len(orden)), c.nombre or ""))
    return [{"clave": c.clave or "", "nombre": c.nombre or "", "seccion": svc.seccion_de(c), "descripcion": c.descripcion or "",
             "archivado": bool(c.archivado), "en_telegram": bool(c.en_telegram), "vinculado": str(c.id) in hilos,
             "ultimo_mensaje_en": c.ultimo_mensaje_en.isoformat() if c.ultimo_mensaje_en else None} for c in filas]


class _Superficie:
    """Resuelve cada nombre al usarlo y rechaza lo que no está en la lista (el contrato se cumple)."""

    def __init__(self, nombre: str, funciones: tuple[str, ...]) -> None:
        self._nombre, self._funciones = nombre, funciones

    def __getattr__(self, nombre: str):
        if nombre in self._funciones:
            return globals()[nombre]
        raise AttributeError(f"«{nombre}» no es parte de «{self._nombre}» (servicios/rimay_contrato.py)")

    def __dir__(self):
        return sorted(self._funciones)


CONVERSACIONES_V1 = _Superficie("conversaciones.v1", ("canal", "del_sistema", "publicar_sistema", "actualizar", "acuse",
                                                       "telegram_activo", "telegram", "retirar_de_flujo", "mover",
                                                       # Quién abrió la Mini App de Qillqa (2026-12-09).
                                                       "ingreso_telegram",
                                                       # Las copias del grupo, desde la ficha del registro (2026-12-07).
                                                       "quitar_copia", "copias_telegram",
                                                       # Volver a poner un aviso en el grupo (2026-12-16).
                                                       "reenviar_copia",
                                                       "retirar_muestras", "contar_muestras", "temas",
                                                       # El centro de control del bot (2026-11-14).
                                                       "bot_estado", "bot_comprobar", "bot_pausar", "bot_ordenes",
                                                       "bot_fijar_orden", "bot_cuentas", "bot_temas",
                                                       # En qué sentido viaja el chat y si viajan los archivos (2026-11-21).
                                                       "bot_sincronizacion",
                                                       # Los archivos del chat que ya nadie nombra («Datos y
                                                       # almacenamiento» de Qillqa, 2026-11-23; solo lee).
                                                       "archivos_huerfanos",
                                                       # Los adjuntos viejos o pesados: el mensaje queda (2026-11-23).
                                                       "adjuntos_viejos", "quitar_adjuntos", "devolver_adjuntos"))
