"""Las órdenes de Documentos que consultan a fondo y gestionan (2026-11-10): listas por paso y por filtro, la ficha
completa de un documento con su PDF, su historial, sus anexos y sus relaciones, las respuestas y los pedidos de
información, y cuatro cambios con confirmación (una actuación de seguimiento, una observación, el paso a revisión y el
cambio de encargado). Fuentes: los contratos «documentos.v1» y «relaciones.v1» de Qillqasqa e «identidad.v1» de Qillqa
(para reconocer a una persona del equipo); nada se lee ni se escribe por otro camino.

Reglas de este grupo:

- **Un documento se nombra** por su número oficial («245»), con su serie («OF-0245», «OF-245-2026») o por su id en
  Qillqa con almohadilla («#88»: lo usan los botones, que nunca son ambiguos). Si un número es de varias series, se
  ofrecen todas como botones.
- **Lo privado no sale por el chat.** Un borrador privado no se muestra nunca desde el chat: el bot de Telegram no
  atiende chats privados, y `canal_id` en None no quiere decir «privado» (es también el General del grupo o un tema sin
  tema de Qillqa ligado), así que todo lugar del chat se trata como compartido. Las listas piden solo lo público y la
  ficha de un borrador privado manda a Qillqa. Lo oculto no sale nunca (lo decide el contrato).
- **Nunca desde el chat**: aprobar una revisión (numera), firmar, dar por enviado, eliminar. Esas órdenes existen solo
  para decir dónde se hace y dar el enlace.
- Las órdenes de lectura que ya existían (`documentos`, `enrevision`, `porfirmar`, `porenviar`, `esperanrespuesta`,
  `documento`, `expediente`) se vuelven a registrar aquí con el mismo nombre («la última gana»): heredan sus temas y sus
  frases y ganan filtros y botones.
"""

from __future__ import annotations

import csv
import io
import logging
import os
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

from rimay import ordenes_formato as f
from rimay import ordenes_modulos as _om
from rimay.intenciones import plano
from rimay.ordenes import Adjunto, Boton, Confirmar, Contexto, ModuloAusente, Respuesta, buscador, contrato, orden
from rimay.ordenes_extra import _documento as _doc

log = logging.getLogger("qillqa.telegram")

_DOCS = _doc.DOCS
_CUENTAS = "Las cuentas de Qillqa"
ZONA = "America/Lima"

# Los temas del grupo (claves de `chat.ORDEN_TEMAS`).
_TODOS = ("borradores", "documentos-listos", "documentos-enviados", "seguimiento", "respuestas-congreso",
          "respuestas-externas", "respuestas-pedidos", "documentos")
_RESPUESTAS = ("respuestas-congreso", "respuestas-externas", "respuestas-pedidos")

_POR_PAGINA = 12
_TOPE_LISTAR = _doc.TOPE_LISTAR
_ESTADOS_ENVIADOS = ("ENVIADO", "OBSERVADO_ENVIADO")
_ESTADOS_REVISION = ("EN_REVISION", "OBSERVADO", "OBSERVADO_ENVIADO")
_LARGO_MAXIMO = 4000           # el de una observación, una indicación o una actuación en la web
_LARGO_MINIMO_OBSERVACION = 5

# Cómo se escribe un estado en un filtro («estado=por_firmar») → los estados del flujo.
_ESTADOS_PEDIDOS = {
    "borrador": ("BORRADOR",), "borradores": ("BORRADOR",),
    "revision": ("EN_REVISION",), "en_revision": ("EN_REVISION",), "enrevision": ("EN_REVISION",),
    "observado": ("OBSERVADO", "OBSERVADO_ENVIADO"), "observados": ("OBSERVADO", "OBSERVADO_ENVIADO"),
    "aprobado": ("APROBADO",), "numerado": ("APROBADO",), "por_firmar": ("APROBADO",), "porfirmar": ("APROBADO",),
    "firmado": ("FIRMADO",), "por_enviar": ("FIRMADO",), "porenviar": ("FIRMADO",),
    "enviado": _ESTADOS_ENVIADOS, "enviados": _ESTADOS_ENVIADOS,
    "archivado": ("ARCHIVADO",), "archivados": ("ARCHIVADO",),
}
_ESTADOS_LEGIBLES = "borrador, revision, observado, por_firmar, por_enviar, enviado, archivado"
_FILTROS_LEGIBLES = "estado, tipo, desde, hasta, entidad, responsable, texto"

# Las clases de actuación que se anotan desde el chat («llamada: …»). Las que mueven el documento por su ruta (envío,
# recepción, registro, derivación, atención, respuesta) y la reiteración (reinicia el plazo) se registran en Qillqa.
_CLASES_CHAT = {"nota": "Nota", "llamada": "Llamada", "reunion": "Reunión", "consulta": "Consulta del estado",
                "compromiso": "Compromiso"}

# Cómo se dice una relación del grafo, mirada desde el documento.
_RELACION = {"responde": "responde", "respuesta": "responde", "cita": "cita", "presenta": "presenta",
             "referencia": "hace referencia", "deriva": "deriva", "adjunta": "adjunta", "amplia": "amplía"}


def hoy() -> date:
    return datetime.now(ZoneInfo(ZONA)).date()


# --- lo común: visibilidad, enlaces, fechas, personas ----------------------------------------------------------------

def _vista(_ctx: Contexto) -> int | None:
    """La cuenta con cuya visibilidad se lista: ninguna, siempre (solo lo público). El motor no marca hoy ningún lugar
    del chat como privado: un chat privado con el bot no llega (`telegram.py` los descarta) y un `canal_id` en None es
    también el General del grupo, que lee todo el equipo. Si algún día el motor marca un lugar privado de forma
    explícita, este es el único punto que cambia."""
    return None


_SOLO_PRIVADO = "Es un borrador privado: su ficha se ve solo en Qillqa, no en el chat que leen los demás."


def _enlace(ctx: Contexto, ruta: str) -> str:
    return _om._enlace(ctx, ruta)


def _iso(valor: str) -> str:
    """«2026-11-01», «01/11/2026» o «1/11» → AAAA-MM-DD; ValueError en español si no es una fecha."""
    v = str(valor or "").strip()
    try:
        if re.fullmatch(r"\d{4}-\d{1,2}-\d{1,2}", v):
            a, m, d = (int(x) for x in v.split("-"))
            return date(a, m, d).isoformat()
        m_ = re.fullmatch(r"(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?", v)
        if m_:
            a = int(m_.group(3)) if m_.group(3) else hoy().year
            a = a + 2000 if a < 100 else a
            return date(a, int(m_.group(2)), int(m_.group(1))).isoformat()
    except ValueError:
        pass
    raise ValueError(f"No entiendo la fecha «{v}»: escríbala como AAAA-MM-DD o DD/MM/AAAA.")


def _es_fecha(valor: str) -> bool:
    try:
        _iso(valor)
        return True
    except ValueError:
        return False


def _dias(valor) -> int | None:
    try:
        return (date.fromisoformat(str(valor)[:10]) - hoy()).days
    except (TypeError, ValueError):
        return None


def _nombre_de(c: dict) -> str:
    return c.get("nombre") or c.get("nombre_completo") or c.get("usuario") or f"Cuenta {c.get('id')}"


async def _persona(texto: str, ctx: Contexto) -> tuple[int, str]:
    """La cuenta del equipo que la persona nombró: «@usuario», «yo» o palabras de su nombre. ValueError si no hay nadie
    o si son varias (entonces pide el @usuario)."""
    t = " ".join(str(texto or "").split()).strip()
    if not t:
        raise ValueError("Diga a quién: su @usuario de Qillqa o su nombre.")
    cuentas = await contrato("identidad.v1", _CUENTAS).cuentas()
    activas = [c for c in cuentas or [] if c.get("activo", True) and c.get("rol") != "invitado"]
    if plano(t) in ("yo", "a mi", "mi", "mi persona"):
        propia = next((c for c in activas if c.get("id") == ctx.usuario_id), None)
        if propia is None:
            raise ValueError("No reconozco su cuenta de Qillqa: escriba el @usuario de la persona.")
        return propia["id"], _nombre_de(propia)
    if t.startswith("@"):
        buscado = t[1:].strip().lower()
        hallada = next((c for c in activas if str(c.get("usuario") or "").lower() == buscado), None)
        if hallada is None:
            raise ValueError(f"No hay una cuenta activa del equipo con el usuario «{t}».")
        return hallada["id"], _nombre_de(hallada)
    palabras = plano(t).split()
    halladas = [c for c in activas
                if all(p in plano(f"{c.get('nombre_completo') or ''} {c.get('nombre') or ''} {c.get('usuario') or ''}").split()
                       for p in palabras)]
    if not halladas:
        raise ValueError(f"No encuentro a «{t}» entre las cuentas activas del equipo.")
    if len(halladas) > 1:
        opciones = ", ".join(f"{_nombre_de(c)} (@{c.get('usuario')})" for c in halladas[:5])
        raise ValueError(f"Hay varias personas con «{t}»: {opciones}. Escriba su @usuario.")
    return halladas[0]["id"], _nombre_de(halladas[0])


# --- cómo se nombra un documento -----------------------------------------------------------------------------------
# La referencia y los candidatos viven en `_documento.py`, que comparte `/abrir`; aquí, solo con la visibilidad del grupo.

_referencia = _doc.referencia
_corta = _doc.corta


async def _candidatos(ref: tuple[str, int, str, str], ctx: Contexto) -> list[dict]:
    """Los documentos visibles aquí que llevan ese número (`_documento.candidatos` con la vista del grupo)."""
    return await _doc.candidatos(ref, _vista(ctx))


_TOPE_BOTON = 60   # bytes de la orden de un botón (`Boton.orden`)


def _botones_de_eleccion(hallados: list[dict], orden_: str, resto: str) -> tuple[list[Boton], str]:
    """Los botones para elegir entre varios documentos y el pie que los acompaña. Sin `resto` (una consulta), cada botón
    corre la misma orden con el #id. En una orden que escribe, el botón lleva el resto del texto solo si todos caben en
    el tope de un botón; si no, cada botón abre la ficha y el pie pide repetir la orden con el #id."""
    resto = " ".join((resto or "").split())
    ordenes = [f"/{orden_} #{d['id']}" + (f" {resto}" if resto else "") for d in hallados]
    if all(len(o.encode("utf-8")) <= _TOPE_BOTON for o in ordenes):
        pie = "Toque el que busca." if not resto else "Toque el que busca: la orden sigue con su confirmación."
        return [Boton(_corta(d)[:24], o) for d, o in zip(hallados, ordenes)], pie
    ejemplo = f"/{orden_} #{hallados[0]['id']} {f.corto(resto, 30)}"
    return ([Boton(_corta(d)[:24], f"/documento #{d['id']}") for d in hallados],
            f"Repita la orden con el #id del que busca, p. ej. {ejemplo}")


async def _resolver(args: str, ctx: Contexto, orden_: str, ejemplo: str = "245", resto: str = ""):
    """El documento que se nombró: (dict con «id», None) si es uno; (None, respuesta) si falta el dato, no hay ninguno o
    son varios (la respuesta ofrece cada uno como botón). `resto` es lo que sigue al documento en una orden que escribe:
    el botón de elección no lo pierde."""
    ref = _referencia(args)
    if ref is None:
        return None, f.uso(f"/{orden_}", ejemplo, "Diga el número del documento (245, OF-0245) o su id en Qillqa (#88).")
    if ref[0] == "id":
        return {"id": ref[1]}, None
    hallados = await _candidatos(ref, ctx)
    if not hallados:
        return None, f.nada(f"No encontré un documento con el número {ref[1]}.")
    if len(hallados) == 1:
        return hallados[0], None
    filas = [f.fila(None, _corta(d), " · ".join(p for p in (f.corto(d.get("asunto"), 50), _om._estado_doc(d.get("estado", ""))) if p),
                    negrita=True) for d in hallados[:6]]
    botones, pie = _botones_de_eleccion(hallados[:6], orden_, resto)
    return None, Respuesta(f.armar(f.encabezado("🤔", "Varios documentos", f"con el número {ref[1]}"), "\n".join(filas),
                                   f.pie(pie)), botones=botones)


async def _ficha(doc_id: int, ctx: Contexto) -> dict:
    """La ficha completa por el contrato; ValueError si es un borrador privado (no sale nunca por el chat)."""
    ficha = await contrato("documentos.v1", _DOCS).ficha_completa(int(doc_id), usuario_id=ctx.usuario_id)
    if ficha.get("privado"):
        # El motor escapa el texto de un ValueError: la dirección va en llano (Telegram y la web la enlazan solas).
        ruta = ficha.get("enlace") or f"/documentos/{int(doc_id)}"
        raise ValueError(_SOLO_PRIVADO + (f" Ábralo en {ctx.base}{ruta}" if ctx.base else ""))
    return ficha


async def _para_cambiar(args: str, ctx: Contexto, orden_: str, ejemplo: str):
    """Para las órdenes que escriben: (ficha, resto del texto, None) o (None, "", respuesta) si falta algo. El documento
    va en la primera palabra; lo demás es el dato de la orden."""
    partes = (args or "").strip().split(None, 1)
    if not partes:
        return None, "", f.uso(f"/{orden_}", ejemplo, "Diga el documento (245, OF-0245 o #88) y lo que corresponde.")
    d, aviso = await _resolver(partes[0], ctx, orden_, ejemplo, resto=partes[1] if len(partes) > 1 else "")
    if aviso is not None:
        return None, "", aviso
    ficha = await _ficha(d["id"], ctx)
    if not (ficha.get("puede") or {}).get("escribir", True):
        raise PermissionError("Su cuenta solo puede consultar documentos.")
    return ficha, (partes[1] if len(partes) > 1 else "").strip(), None


def _titulo(ficha: dict) -> str:
    return str(ficha.get("vigente") or ficha.get("mostrado") or ficha.get("corta") or f"Documento {ficha.get('id')}")


def _texto(texto: str, que: str, minimo: int = 1) -> str:
    texto = (texto or "").strip()
    if len(texto) < minimo:
        raise ValueError(f"Escriba {que}" + (f" (al menos {minimo} letras)." if minimo > 1 else "."))
    if len(texto) > _LARGO_MAXIMO:
        raise ValueError(f"El texto es muy largo ({len(texto)} letras): el máximo es {_LARGO_MAXIMO}.")
    return texto


def _hecho(r: dict, titulo: str, ctx: Contexto):
    """Lo que se contesta tras una escritura confirmada: la escritura quedó hecha siempre que llegue `hecho`."""
    if r.get("aviso"):
        return f.armar(f"✅ {f.e(titulo)}", f.nada(r["aviso"]), _enlace(ctx, r.get("enlace", "")))
    if r.get("visible") is False:
        return f.armar(f"✅ {f.e(titulo)}", f.pie("Desde ahora ya no ve este documento por el chat."))
    lineas = [f.campo("Estado", r.get("estado_etiqueta"), "📌"), f.campo("Encargado", r.get("responsable"), "🙋")]
    return Respuesta(f.armar(f"✅ {f.e(titulo)}", "\n".join(x for x in lineas if x), _enlace(ctx, r.get("enlace", ""))),
                     botones=[Boton("Ver la ficha", f"/documento #{r['id']}")] if r.get("id") else [])


# --- listas ----------------------------------------------------------------------------------------------------------

async def _listar(filtros: dict, ctx: Contexto, limite: int = _POR_PAGINA) -> dict:
    return await contrato("documentos.v1", _DOCS).listar(filtros, usuario_id=_vista(ctx), limite=limite)


async def _listar_pedidos(filtros: dict, ctx: Contexto, limite: int = _POR_PAGINA) -> list[dict]:
    """Los documentos que piden información o respuesta. Desde el 2026-11-12 los filtra el módulo (`es_pedido`); un
    Qillqasqa anterior no conoce el filtro (ValueError que lo nombra) y se separan aquí, como antes."""
    try:
        r = await _listar({**filtros, "es_pedido": True}, ctx, limite=limite)
        return list(r.get("documentos") or [])
    except ValueError as e:
        if "es_pedido" not in str(e):
            raise
    r = await _listar(filtros, ctx, limite=limite)
    return [d for d in r.get("documentos") or [] if d.get("es_pedido")]


def _detalle(d: dict, con_estado: bool = False, con_plazo: bool = False) -> str:
    partes = [f.corto(d.get("asunto"), 55), f.corto(d.get("institucion") or d.get("destinatario"), 35)]
    if con_estado:
        partes.append(_om._estado_doc(d.get("estado", "")))
    if con_plazo and d.get("vence") and _dias(d.get("vence")) is not None:
        partes.append(f.relativo(_dias(d["vence"])))
    if d.get("responsable"):
        partes.append(f"🙋 {d['responsable']}")
    return " · ".join(p for p in partes if p)


def _filas(docs: list[dict], **detalle) -> list[str]:
    return [f.fila(None, _corta(d), _detalle(d, **detalle), negrita=True) for d in docs]


def _botones(docs: list[dict], n: int = 4) -> list[Boton]:
    return [Boton(_corta(d)[:24], f"/documento #{d['id']}") for d in docs[:n] if d.get("id")]


def _lista(r: dict, emoji: str, titulo: str, vacio: str, subtitulo: str = "", **detalle) -> Respuesta | str:
    total, docs = r.get("total", 0), list(r.get("documentos") or [])
    if not total:
        return f.armar(f.encabezado(emoji, titulo, subtitulo), f.nada(vacio))
    cuenta = f"{total} documento{'s' if total != 1 else ''}"
    mas = f.pie(f"Se muestran {len(docs[:_POR_PAGINA])} de {total}; el resto, en Qillqa o con /documentos_csv.") \
        if total > len(docs[:_POR_PAGINA]) else ""
    return Respuesta(f.armar(f.encabezado(emoji, titulo, " · ".join(x for x in (subtitulo, cuenta) if x)),
                             "\n".join(_filas(docs[:_POR_PAGINA], **detalle)), mas,
                             f.pie("Ficha de uno: /documento OF-0245 (o toque un botón).")),
                     botones=_botones(docs))


async def _con_responsable(args: str, ctx: Contexto) -> tuple[dict, str]:
    """El filtro de una lista que admite «[responsable]»: ({responsable_id}, «de Ana Pérez») o ({}, "")."""
    if not (args or "").strip():
        return {}, ""
    pid, nombre = await _persona(args, ctx)
    return {"responsable_id": pid}, f"a cargo de {nombre}"


async def _filtros(args: str, ctx: Contexto) -> tuple[dict, list[str]]:
    """«estado=por_firmar desde=01/11 entidad="Gobierno Regional" agua» → los filtros de `listar` y su descripción."""
    filtros: dict = {}
    legible: list[str] = []
    resto = args or ""
    for m in list(re.finditer(r'(\w+)\s*=\s*(?:"([^"]*)"|«([^»]*)»|(\S+))', resto)):
        clave = plano(m.group(1))
        valor = (m.group(2) or m.group(3) or m.group(4) or "").strip()
        resto = resto.replace(m.group(0), " ", 1)
        if clave == "estado":
            estados: list[str] = []
            for x in valor.split(","):
                x = plano(x.strip())
                if x in _ESTADOS_PEDIDOS:
                    estados.extend(_ESTADOS_PEDIDOS[x])
                elif x.upper() in {e for v in _ESTADOS_PEDIDOS.values() for e in v}:
                    estados.append(x.upper())
                else:
                    raise ValueError(f"No conozco el estado «{x}». Puede usar: {_ESTADOS_LEGIBLES}.")
            filtros["estados"] = sorted(set(estados))
            legible.append(f"estado {valor}")
        elif clave in ("desde", "hasta"):
            filtros[clave] = _iso(valor)
            legible.append(f"{clave} {f.fecha(filtros[clave])}")
        elif clave == "responsable":
            filtros["responsable_id"], nombre = await _persona(valor, ctx)
            legible.append(f"a cargo de {nombre}")
        elif clave in ("tipo", "entidad", "texto"):
            filtros[clave] = valor.lower() if clave == "tipo" else valor
            legible.append(f"{clave} «{valor}»")
        else:
            raise ValueError(f"No conozco el filtro «{m.group(1)}». Puede usar: {_FILTROS_LEGIBLES}.")
    libre = " ".join(resto.split())
    if libre:
        filtros["texto"] = f"{filtros.get('texto', '')} {libre}".strip()
        legible.append(f"«{libre}»")
    return filtros, legible


# --- el tablero y las listas por paso --------------------------------------------------------------------------------

@orden("documentos", "documentos", "Tablero de documentos",
       ejemplo="estado=por_firmar desde=01/11", temas=_TODOS)
async def _documentos(args: str, ctx: Contexto):
    if (args or "").strip():
        filtros, legible = await _filtros(args, ctx)
        return _lista(await _listar(filtros, ctx), "📑", "Documentos", "Ningún documento con esos filtros.",
                      ", ".join(legible), con_estado=True)
    n = await contrato("documentos.v1", _DOCS).cuantos_por_estado()
    return f.armar(
        f.encabezado("📑", "Documentos · Tablero"),
        f.tabla([("📝", "Borradores", n.get("BORRADOR", 0)),
                 ("👀", "En revisión", n.get("EN_REVISION", 0) + n.get("OBSERVADO", 0) + n.get("OBSERVADO_ENVIADO", 0)),
                 ("🔢", "Por firmar", n.get("APROBADO", 0)), ("✍️", "Por enviar", n.get("FIRMADO", 0)),
                 ("📤", "Enviados", n.get("ENVIADO", 0)), ("🗄️", "Archivados", n.get("ARCHIVADO", 0))]),
        "<b>Ver cada paso</b>\n/enrevision\n/porfirmar\n/porenviar\n/enviados\n/enseguimiento\n/respuestas",
        f.pie("Un documento: /documento 245 · Con filtros: /documentos estado=enviado entidad=minsa"),
    )


@orden("enrevision", "documentos", "Documentos en revisión",
       alias=("doc_revision",), temas=("borradores", "documentos"))
async def _enrevision(args: str, ctx: Contexto):
    filtro, quien = await _con_responsable(args, ctx)
    return _lista(await _listar({"estados": list(_ESTADOS_REVISION), **filtro}, ctx), "👀", "Documentos en revisión",
                  "No hay documentos en revisión ni observados.", quien, con_estado=True)


@orden("porfirmar", "documentos", "Documentos por firmar", alias=("doc_firma",),
       temas=("documentos-listos", "documentos"))
async def _porfirmar(args: str, ctx: Contexto):
    filtro, quien = await _con_responsable(args, ctx)
    return _lista(await _listar({"estados": ["APROBADO"], **filtro}, ctx), "🔢", "Documentos por firmar",
                  "No hay documentos numerados esperando la firma.", quien)


@orden("porenviar", "documentos", "Documentos por enviar", menu=False, temas=("documentos-listos", "documentos"))
async def _porenviar(args: str, ctx: Contexto):
    filtro, quien = await _con_responsable(args, ctx)
    return _lista(await _listar({"estados": ["FIRMADO"], **filtro}, ctx), "✍️", "Documentos por enviar",
                  "No hay documentos firmados por enviar.", quien)


@orden("enviados", "documentos", "Documentos enviados",
       ejemplo="01/11 10/11", alias=("doc_enviados",), temas=("documentos-enviados", "documentos"),
       frases=(r"\b(?:que|cuales|lista de|ver)(?: los)? (?:documentos|oficios) (?:se )?(?:enviados|enviamos|enviaron)\b",
               r"\b(?:documentos|oficios) que (?:enviamos|se enviaron|hemos enviado)\b"))
async def _enviados(args: str, ctx: Contexto):
    filtros: dict = {"enviados": True}
    fechas = [t for t in (args or "").split() if _es_fecha(t)]
    entidad = " ".join(t for t in (args or "").split() if not _es_fecha(t))
    if len(fechas) > 2:
        return f.uso("/enviados", "01/11 10/11", "Diga hasta dos fechas: desde y hasta.")
    if fechas:
        filtros["desde"] = _iso(fechas[0])
    if len(fechas) == 2:
        filtros["hasta"] = _iso(fechas[1])
    if entidad:
        filtros["entidad"] = entidad
    sub = " · ".join(x for x in (
        f"desde {f.fecha(filtros['desde'])}" if "desde" in filtros else "",
        f"hasta {f.fecha(filtros['hasta'])}" if "hasta" in filtros else "",
        f"a «{entidad}»" if entidad else "") if x)
    return _lista(await _listar(filtros, ctx), "📤", "Documentos enviados", "No hay documentos enviados con ese criterio.", sub)


async def _seguimiento(args: str, ctx: Contexto, titulo: str = "En seguimiento"):
    """Lo enviado que espera respuesta, agrupado por su plazo (vencido, por vencer, en plazo)."""
    filtros: dict = {"en_seguimiento": True}
    if (args or "").strip():
        filtros["entidad"] = args.strip()
    r = await _listar(filtros, ctx, limite=_TOPE_LISTAR)
    docs = sorted(r.get("documentos") or [], key=lambda d: (str(d.get("vence") or "9999"), d.get("id") or 0))
    sub = f"a «{args.strip()}»" if (args or "").strip() else ""
    if not docs:
        return f.armar(f.encabezado("📨", titulo, sub), "✅ No hay documentos enviados esperando respuesta.")
    bloques = []
    for clave, emoji, nombre in (("vencido", "🔴", "Plazo vencido"), ("por_vencer", "🟠", "Por vencer"), ("en_plazo", "🟢", "En plazo")):
        xs = [d for d in docs if d.get("situacion") == clave]
        bloques.append(f.grupo(emoji, nombre, len(xs), _filas(xs[:6], con_plazo=True), len(xs) - 6))
    cuenta = f"{len(docs)} documento{'s' if len(docs) != 1 else ''}"
    return Respuesta(f.armar(f.encabezado("📨", titulo, " · ".join(x for x in (sub, cuenta) if x)), *bloques,
                             f.pie("Anote una llamada o gestión: /actuacion 245 llamada: texto")),
                     botones=_botones(docs))


@orden("enseguimiento", "documentos", "Enviados en seguimiento",
       ejemplo="Gobierno Regional", alias=("doc_seguimiento",), temas=("seguimiento", "documentos-enviados", "documentos"),
       frases=("documentos en seguimiento",))
async def _enseguimiento(args: str, ctx: Contexto):
    return await _seguimiento(args, ctx)


@orden("esperanrespuesta", "documentos", "Enviados que esperan respuesta",
       menu=False)
async def _esperan(args: str, ctx: Contexto):
    return await _seguimiento(args, ctx, "Esperan respuesta")


@orden("seguimiento_vencido", "documentos", "Seguimiento con plazo vencido",
       alias=("doc_seguimiento_vencidos",), menu=False, temas=("seguimiento", "documentos"),
       frases=("seguimiento vencido", "documentos vencidos sin respuesta"))
async def _seguimiento_vencido(args: str, ctx: Contexto):
    filtro, quien = await _con_responsable(args, ctx)
    return _lista(await _listar({"vencido": True, **filtro}, ctx), "🔴", "Seguimiento vencido",
                  "Ningún documento tiene el plazo de respuesta vencido.", quien, con_plazo=True)


@orden("misdocumentos", "documentos", "Mis documentos",
       temas=_TODOS, frases=("mis documentos", "mis oficios"))
async def _misdocumentos(_args: str, ctx: Contexto):
    if ctx.usuario_id is None:
        return f.nada("Para ver sus documentos hace falta su cuenta de Qillqa vinculada (la vincula el administrador).")
    r = await _listar({"de": ctx.usuario_id}, ctx, limite=_TOPE_LISTAR)
    docs = [d for d in r.get("documentos") or [] if d.get("estado") != "ARCHIVADO"]
    if not docs:
        return f.armar(f.encabezado("🙋", "Mis documentos"), f.nada("No tiene documentos abiertos a su nombre."))
    bloques = []
    for estados, emoji, nombre in ((("BORRADOR",), "📝", "Borradores"), (_ESTADOS_REVISION, "👀", "En revisión u observados"),
                                   (("APROBADO",), "🔢", "Por firmar"), (("FIRMADO",), "✍️", "Por enviar"),
                                   (("ENVIADO",), "📤", "Enviados")):
        xs = [d for d in docs if d.get("estado") in estados]
        bloques.append(f.grupo(emoji, nombre, len(xs), _filas(xs[:5], con_plazo=True), len(xs) - 5))
    nota = f.pie("Sus borradores privados no salen en el chat: están en Qillqa.")
    return Respuesta(f.armar(f.encabezado("🙋", "Mis documentos", f"{len(docs)} abiertos"), *bloques, nota),
                     botones=_botones(docs))


@orden("documentos_de", "documentos", "Documentos dirigidos a una entidad", ejemplo="Municipalidad de Huanta",
       menu=False, temas=("documentos-enviados", "seguimiento", "documentos") + _RESPUESTAS,
       frases=(r"\b(?:documentos|oficios) (?:enviados |dirigidos )?(?:a|al|para) (?:la |el )?"
               r"(?P<arg>(?:municipalidad|ministerio|gobierno|direccion|gerencia|contraloria|defensoria|superintendencia"
               r"|instituto|universidad|congreso|comision)\b.*)",))
async def _documentos_de(args: str, ctx: Contexto):
    entidad = (args or "").strip()
    if len(entidad) < 3:
        return f.uso("/documentos_de", "Municipalidad de Huanta", "Diga la entidad: unas palabras de su nombre.")
    return _lista(await _listar({"entidad": entidad}, ctx), "🏛️", "Documentos a una entidad",
                  f"No hay documentos dirigidos a «{entidad}».", f"«{entidad}»", con_estado=True)


# --- respuestas y pedidos de información ------------------------------------------------------------------------------

_AMBITOS = {"congreso": "Del Congreso", "externas": "De entidades externas", "pedidos": "Pedidos de información"}
_AMBITO_DEL_TEMA = {"respuestas-congreso": "congreso", "respuestas-externas": "externas", "respuestas-pedidos": "pedidos"}


async def _externos() -> set[int]:
    return {d["id"] for d in await contrato("documentos.v1", _DOCS).externos()}


def _palabras_y_entidad(args: str, claves: tuple[str, ...]) -> tuple[list[str], str]:
    """Separa las palabras de control de una orden de lista (las que empiezan como alguna de `claves`, en plano) de lo
    demás, que es la entidad a filtrar (con sus tildes, tal como se escribió)."""
    control, resto = [], []
    for palabra in (args or "").split():
        llano = plano(palabra)
        if any(llano.startswith(c) for c in claves):
            control.append(llano)
        else:
            resto.append(palabra)
    return control, " ".join(resto).strip()


async def _respuestas(args: str, ctx: Contexto):
    palabras, entidad = _palabras_y_entidad(args, tuple(a[:5] for a in _AMBITOS) + ("pendiente",))
    ambito = next((a for a in _AMBITOS if any(p.startswith(a[:5]) for p in palabras)), "") \
        or _AMBITO_DEL_TEMA.get(ctx.tema, "")
    pendientes = any(p.startswith("pendiente") for p in palabras)
    filtros: dict = {"en_seguimiento": True} if pendientes else {"con_respuesta": True}
    if entidad:
        filtros["entidad"] = entidad
    a_entidad = f"a «{entidad}»" if entidad else ""
    r = await _listar(filtros, ctx, limite=_TOPE_LISTAR)
    docs = list(r.get("documentos") or [])
    grupos: dict[str, list[dict]] = {"congreso": [], "externas": [], "pedidos": []}
    if ambito in ("congreso", "externas") or not ambito:
        # Desde el 2026-11-12 cada fila trae su ámbito; sin él (un Qillqasqa anterior), la lista de los externos.
        fuera = {d["id"] for d in docs if d.get("ambito") == "externo"} \
            if docs and all(d.get("ambito") in ("interno", "externo") for d in docs) else await _externos()
        grupos["congreso"] = [d for d in docs if d.get("id") not in fuera]
        grupos["externas"] = [d for d in docs if d.get("id") in fuera]
    grupos["pedidos"] = [d for d in docs if d.get("es_pedido")]
    titulo = "Esperan respuesta" if pendientes else "Respuestas recibidas"

    def linea(d: dict) -> str:
        n = d.get("n_respuestas") or 0
        extra = f"{n} respuesta{'s' if n != 1 else ''}" if n else ""
        if d.get("ultima_actuacion"):
            extra = " · ".join(x for x in (extra, f"última gestión {f.fecha(d['ultima_actuacion'])}") if x)
        plazo = f.relativo(_dias(d["vence"])) if pendientes and d.get("vence") and _dias(d.get("vence")) is not None else ""
        return f.fila(None, _corta(d), " · ".join(x for x in (f.corto(d.get("asunto"), 50),
                                                             f.corto(d.get("institucion"), 30), extra, plazo) if x), negrita=True)

    vacio = "No hay documentos esperando respuesta." if pendientes else "Todavía no hay respuestas registradas."
    if ambito:
        xs = grupos[ambito]
        if not xs:
            return f.armar(f.encabezado("📬", f"{titulo} · {_AMBITOS[ambito]}", a_entidad), f.nada(vacio))
        mas = f.pie(f"Se muestran {_POR_PAGINA} de {len(xs)}.") if len(xs) > _POR_PAGINA else ""
        cuenta = f"{len(xs)} documento{'s' if len(xs) != 1 else ''}"
        return Respuesta(f.armar(f.encabezado("📬", f"{titulo} · {_AMBITOS[ambito]}",
                                              " · ".join(x for x in (a_entidad, cuenta) if x)),
                                 "\n".join(linea(d) for d in xs[:_POR_PAGINA]), mas,
                                 f.pie("Qué respondió cada uno: /documento_relacionados OF-0245")),
                         botones=_botones(xs))
    if not docs:
        return f.armar(f.encabezado("📬", titulo, a_entidad), f.nada(vacio))
    bloques = [f.grupo("🏛️", _AMBITOS["congreso"], len(grupos["congreso"]), [linea(d) for d in grupos["congreso"][:5]],
                       len(grupos["congreso"]) - 5),
               f.grupo("🌐", _AMBITOS["externas"], len(grupos["externas"]), [linea(d) for d in grupos["externas"][:5]],
                       len(grupos["externas"]) - 5),
               f.grupo("❓", _AMBITOS["pedidos"], len(grupos["pedidos"]), [linea(d) for d in grupos["pedidos"][:5]],
                       len(grupos["pedidos"]) - 5)]
    cuenta = f"{len(docs)} documento{'s' if len(docs) != 1 else ''}"
    return Respuesta(f.armar(f.encabezado("📬", titulo, " · ".join(x for x in (a_entidad, cuenta) if x)), *bloques,
                             f.pie("Solo una clase: /respuestas congreso · externas · pedidos (y «pendientes»).")),
                     botones=_botones(docs))


@orden("respuestas", "documentos", "Documentos ya respondidos",
       ejemplo="externas", temas=_RESPUESTAS + ("seguimiento",),
       frases=("que respuestas llegaron", "respuestas a nuestros documentos", "respuestas a nuestros oficios"))
async def _respuestas_orden(args: str, ctx: Contexto):
    return await _respuestas(args, ctx)


@orden("respuesta_congreso", "documentos", "Respuestas del Congreso",
       menu=False, temas=("respuestas-congreso",),
       frases=(r"\brespuestas del congreso\b",))
async def _respuesta_congreso(args: str, ctx: Contexto):
    return await _respuestas(f"congreso {args}", ctx)


@orden("respuesta_externa", "documentos", "Respuestas de entidades externas",
       menu=False, temas=("respuestas-externas",), frases=(r"\brespuestas (?:de (?:las )?entidades externas|externas)\b",))
async def _respuesta_externa(args: str, ctx: Contexto):
    return await _respuestas(f"externas {args}", ctx)


@orden("pedidos_info", "documentos", "Pedidos de información",
       ejemplo="pendientes", menu=False, temas=("respuestas-pedidos", "seguimiento"),
       frases=(r"\bpedidos de informacion\b",))
async def _pedidos_info(args: str, ctx: Contexto):
    palabras, entidad = _palabras_y_entidad(args, ("pendient", "vencid", "respond"))
    filtros: dict = {"enviados": True}
    if entidad:
        filtros["entidad"] = entidad
    a_entidad = f"a «{entidad}»" if entidad else ""
    pedidos = await _listar_pedidos(filtros, ctx, limite=_TOPE_LISTAR)
    respondidos = [d for d in pedidos if d.get("con_respuesta") or d.get("situacion") == "respondido"]
    ya = {d.get("id") for d in respondidos}
    abiertos = sorted((d for d in pedidos if d.get("id") not in ya), key=lambda d: str(d.get("vence") or "9999"))
    pide = " ".join(palabras)
    if not pedidos:
        return f.armar(f.encabezado("❓", "Pedidos de información", a_entidad),
                       f.nada("No hay pedidos de información enviados" + (f" a «{entidad}»." if entidad else ".")))
    bloques = []
    if not pide.startswith("respond"):
        for clave, emoji, nombre in (("vencido", "🔴", "Plazo vencido"), ("por_vencer", "🟠", "Por vencer"),
                                     ("en_plazo", "🟢", "En plazo")):
            if pide.startswith("vencid") and clave != "vencido":
                continue
            xs = [d for d in abiertos if d.get("situacion") == clave]
            bloques.append(f.grupo(emoji, nombre, len(xs), _filas(xs[:5], con_plazo=True), len(xs) - 5))
        sin_plazo = [d for d in abiertos if d.get("situacion") not in ("vencido", "por_vencer", "en_plazo")]
        if sin_plazo and not pide.startswith("vencid"):
            bloques.append(f.grupo("⚪", "Sin plazo calculado", len(sin_plazo), _filas(sin_plazo[:3]), len(sin_plazo) - 3))
    if not pide.startswith(("pendient", "vencid")):
        bloques.append(f.grupo("✅", "Respondidos", len(respondidos), _filas(respondidos[:5]), len(respondidos) - 5))
    if not any(bloques):
        return f.armar(f.encabezado("❓", "Pedidos de información", a_entidad), f.nada("Ningún pedido en esa situación."))
    sub = " · ".join(x for x in (a_entidad, f"{len(abiertos)} esperan · {len(respondidos)} respondidos") if x)
    return Respuesta(f.armar(f.encabezado("❓", "Pedidos de información", sub), *bloques,
                             f.pie("Solo una parte: /pedidos_info pendientes · vencidos · respondidos")),
                     botones=_botones(abiertos or respondidos))


# --- la ficha de un documento y lo que cuelga de ella ---------------------------------------------------------------

async def _ficha_breve(base: dict, ctx: Contexto) -> str:
    """La ficha de siempre (asunto y destinatarios), solo de lo público: para quien no tiene su cuenta vinculada o si la
    ficha completa no se pudo leer."""
    c = contrato("documentos.v1", _DOCS)
    if base["id"] not in await c.publicos([base["id"]]):
        return f.nada("No encontré ese documento entre los que se pueden mostrar aquí.")
    dest = await c.destinatarios_de(base["id"]) or {}
    d = {**dest, **{k: v for k, v in base.items() if v}}
    return f.armar(
        f.encabezado("📑", d.get("numero") or f"Documento {d['id']}", _om._estado_doc(d.get("estado", ""))),
        f.seccion("Documento", [f.campo("Asunto", d.get("asunto"), "📝")]),
        f.seccion("Para", [f"👤 {f.e(x)}" for x in dest.get("destinatarios") or []] + [f.campo("Institución", dest.get("institucion"), "🏛️")]),
        f.seccion("Con copia", [f"• {f.e(x)}" for x in dest.get("copias") or []]),
        _enlace(ctx, f"/documentos/{d['id']}"),
        f.pie("La ficha completa (historial, observaciones, seguimiento) es para las cuentas vinculadas.")
        if ctx.usuario_id is None else "",
    )


async def _relaciones(doc_id: int) -> list[dict] | None:
    """Las relaciones del grafo donde está el documento; None si «relaciones.v1» no está montado."""
    try:
        return list(await contrato("relaciones.v1", _DOCS).de(f"doc:{int(doc_id)}") or [])
    except ModuloAusente:
        return None


def _es_respuesta(rel: dict, doc_id: int) -> bool:
    return rel.get("destino") == f"doc:{doc_id}" and rel.get("tipo") in ("responde", "respuesta")


def _plazo_linea(plazo: dict | None) -> str:
    if not plazo or not plazo.get("vence"):
        return ""
    sit = _om._SITUACION.get(plazo.get("situacion"), plazo.get("situacion") or "")
    dias = _dias(plazo["vence"])
    cuando = f"{f.fecha(plazo['vence'])}" + (f" · {f.relativo(dias)}" if dias is not None and plazo.get("situacion") != "respondido" else "")
    return f"⏳ <b>Plazo de respuesta:</b> {f.e(cuando)}" + (f" · {f.e(sit)}" if sit else "")


def _linea_cargos(cargos: list[dict]) -> str:
    """«📬 Cargo de recepción del 10/11/2026 (y 2 de las copias)»; "" sin cargos."""
    if not cargos:
        return ""
    propio = next((c for c in cargos if not c.get("de_copia")), None)
    copias = sum(1 for c in cargos if c.get("de_copia"))
    if propio is None:
        return f"📬 {copias} cargo{'s' if copias != 1 else ''} de las copias"
    cuando = f" del {f.fecha(propio['fecha_recepcion'])}" if propio.get("fecha_recepcion") else ""
    return f"📬 Cargo de recepción{cuando}" + (f" (y {copias} de las copias)" if copias else "")


def _render_ficha(ficha: dict, rels: list[dict] | None, ctx: Contexto) -> Respuesta:
    did = ficha["id"]
    puede = ficha.get("puede") or {}
    abiertas = [c for c in ficha.get("observaciones") or [] if not c.get("resuelto")]
    actuaciones = list(ficha.get("actuaciones") or [])
    historial = list(ficha.get("historial") or [])
    anexos = list(ficha.get("anexos") or [])
    cargos = list(ficha.get("cargos") or [])   # desde el 2026-11-12; un Qillqasqa anterior no los trae
    pdf = ficha.get("pdf") or {}
    n_resp = sum(1 for r in rels or [] if _es_respuesta(r, did))
    texto = f.armar(
        f.encabezado("📑", _titulo(ficha), _om._estado_doc(ficha.get("estado", ""))),
        f.seccion("Documento", [f.campo("Tipo", ficha.get("nombre_tipo"), "🏷️"), f.campo("Asunto", ficha.get("asunto"), "📝"),
                                f.campo("Fecha", f.fecha(ficha.get("fecha")), "📅"),
                                f.campo("Expediente en la entidad", ficha.get("expediente_entidad"), "🔢")]),
        f.seccion("Para", [f.campo("Destinatario", ficha.get("destinatario"), "👤"),
                           f.campo("Institución", ficha.get("institucion"), "🏛️")]),
        f.seccion("Equipo", [f.campo("Redactó", ficha.get("autor"), "✍️"), f.campo("Encargado", ficha.get("responsable"), "🙋")]),
        f.seccion("Plazo", [_plazo_linea(ficha.get("plazo"))]),
        f.seccion(f"Observaciones abiertas ({len(abiertas)})",
                  [f"⚠️ {f.e(f.corto(c.get('texto'), 140))}" + (f" <i>({f.e(c.get('autor'))})</i>" if c.get("autor") else "")
                   for c in abiertas[:3]]),
        f.seccion(f"Seguimiento ({len(actuaciones)})",
                  [f.fila(f.fecha(a.get("fecha")), f"{a.get('clase_texto') or a.get('clase') or ''}",
                          f.corto(a.get("texto"), 110)) for a in actuaciones[:4]]),
        f.seccion("Últimos movimientos",
                  [f.fila(f.fecha(h.get("fecha")), f.corto(h.get("detalle") or h.get("accion"), 100)) for h in historial[:3]]),
        "\n".join(x for x in (
            "📄 PDF firmado" if pdf.get("firmado") and pdf.get("ruta") else "📄 PDF generado" if pdf.get("ruta") else "",
            f"📎 {len(anexos)} anexo{'s' if len(anexos) != 1 else ''}" if anexos else "",
            _linea_cargos(cargos),
            f"🔗 {len(rels)} relacionado{'s' if len(rels) != 1 else ''}" + (f" ({n_resp} respuesta{'s' if n_resp != 1 else ''})" if n_resp else "")
            if rels else "",
            f"📨 {len(ficha.get('envios') or [])} envío(s) registrados" if ficha.get("envios") else "") if x),
        _enlace(ctx, ficha.get("enlace") or f"/documentos/{did}"),
        f.pie(" · ".join(x for x in (
            f"Anote una gestión: /actuacion #{did} llamada: texto" if puede.get("escribir") else "",
            f"Observe: /observar #{did} texto" if puede.get("observar") else "") if x)),
    )
    botones = []
    if pdf.get("ruta"):
        botones.append(Boton("📄 Ver el PDF", f"/pdf_documento #{did}"))
    botones.append(Boton("🕘 Historial", f"/documento_historial #{did}"))
    if rels:
        botones.append(Boton("🔗 Relacionados", f"/documento_relacionados #{did}"))
    if anexos:
        botones.append(Boton("📎 Anexos", f"/documento_anexos #{did}"))
    if cargos:
        botones.append(Boton("📬 Cargo", f"/documento_cargo #{did}"))
    if puede.get("mandar_a_revision") and ficha.get("estado") == "OBSERVADO":
        botones.append(Boton("👀 Volver a revisión", f"/a_revision #{did}"))
    return Respuesta(texto, botones=botones)


@orden("documento", "documentos", "Ficha de un documento",
       ejemplo="245",
       alias=("documento_estado", "doc_revision_ver", "doc_firma_ver", "doc_firmado", "doc_enviado_ver",
              "doc_seguimiento_ver", "respuesta_congreso_ver", "respuesta_externa_ver", "pedido_info_ver"),
       temas=_TODOS)
async def _documento(args: str, ctx: Contexto):
    d, aviso = await _resolver(args, ctx, "documento")
    if aviso is not None:
        return aviso
    if ctx.usuario_id is None:
        return await _ficha_breve(d, ctx)
    try:
        ficha = await _ficha(d["id"], ctx)
    except (ValueError, PermissionError, ModuloAusente):
        raise
    except Exception:  # noqa: BLE001 — un contrato anterior o un fallo de la ficha completa: la breve de siempre
        log.warning("Documentos: no pude leer la ficha completa; doy la breve", exc_info=True)
        return await _ficha_breve(d, ctx)
    return _render_ficha(ficha, await _relaciones(ficha["id"]), ctx)


@orden("pdf_documento", "documentos", "PDF de un documento", ejemplo="245",
       alias=("documento_pdf",), menu=False, temas=_TODOS,
       frases=(r"\bpdf\s+del?\s+(?:documento|oficio)\s+(?:n(?:ro|umero)?[.°º]*\s*)?(?P<arg>\d+)",))
async def _pdf_documento(args: str, ctx: Contexto):
    if ctx.usuario_id is None:
        return f.nada("Para recibir el PDF hace falta su cuenta de Qillqa vinculada (la vincula el administrador).")
    d, aviso = await _resolver(args, ctx, "pdf_documento")
    if aviso is not None:
        return aviso
    ficha = await _ficha(d["id"], ctx)
    pdf = ficha.get("pdf") or {}
    ruta = pdf.get("ruta")
    if not ruta or not os.path.isfile(ruta):
        return f.armar(f.nada(f"{_titulo(ficha)} todavía no tiene un PDF disponible."), _enlace(ctx, ficha.get("enlace", "")))
    cual = "firmado" if pdf.get("firmado") else "generado"
    return Respuesta(f.armar(f"📄 <b>{f.e(_titulo(ficha))}</b>", f.pie(f"El PDF {cual}.")),
                     botones=[Boton("Ver la ficha", f"/documento #{ficha['id']}")],
                     adjuntos=[Adjunto(os.path.basename(ruta), ruta=ruta, tipo="application/pdf")])


@orden("documento_historial", "documentos", "Historial de un documento", ejemplo="245",
       alias=("doc_envio_historial",), menu=False, temas=_TODOS)
async def _documento_historial(args: str, ctx: Contexto):
    if ctx.usuario_id is None:
        return f.nada("El historial es para las cuentas vinculadas a Qillqa (la vincula el administrador).")
    d, aviso = await _resolver(args, ctx, "documento_historial")
    if aviso is not None:
        return aviso
    ficha = await _ficha(d["id"], ctx)
    historial = list(ficha.get("historial") or [])
    envios = list(ficha.get("envios") or [])
    filas = [f.fila(f.fecha(h.get("fecha"), con_hora=True), f.corto(h.get("detalle") or h.get("accion"), 110),
                    h.get("usuario") or "") for h in historial[:15]]
    lineas_envio = [f.fila(None, f"{e.get('via_texto') or e.get('via') or ''} · {e.get('estado') or ''}",
                           " · ".join(x for x in (f.corto(e.get("destinatario"), 50),
                                                   f.fecha(e.get("enviado_en") or e.get("creado_en"), con_hora=True)) if x))
                    for e in envios[:8]]
    mas = f.pie(f"Se muestran 15 de {len(historial)} movimientos; el resto, en Qillqa.") if len(historial) > 15 else ""
    return Respuesta(f.armar(f.encabezado("🕘", f"Historial · {_titulo(ficha)}", f"{len(historial)} movimientos"),
                             "\n".join(filas) or f.nada("Sin movimientos registrados."), mas,
                             f.seccion("Envíos", lineas_envio), _enlace(ctx, ficha.get("enlace", ""))),
                     botones=[Boton("Ver la ficha", f"/documento #{ficha['id']}")])


def _nombre_de_lado(entidad: str, breves: dict[int, dict], visibles: set[int]) -> tuple[str, str]:
    """(cómo se lee, orden para abrirlo) de un extremo de una relación («doc:12», «entrada:7», «cui:2345678»…)."""
    clase, _, valor = str(entidad).partition(":")
    if clase == "doc" and valor.isdigit():
        n = int(valor)
        if n not in visibles:
            return "Un documento reservado", ""
        b = breves.get(n) or {}
        return f"{b.get('numero') or f'Documento {n}'}" + (f" · {f.corto(b.get('asunto'), 50)}" if b.get("asunto") else ""), f"/documento #{n}"
    if clase == "entrada" and valor.isdigit():
        return f"Recibido N.º {valor}", f"/recibido {valor}"
    if clase == "cui" and valor:
        return f"Inversión CUI {valor}", f"/cui {valor}"
    return f"{clase.capitalize()} {valor}".strip(), ""


@orden("documento_relacionados", "documentos", "Documentos relacionados", ejemplo="245",
       menu=False, temas=_TODOS)
async def _documento_relacionados(args: str, ctx: Contexto):
    d, aviso = await _resolver(args, ctx, "documento_relacionados")
    if aviso is not None:
        return aviso
    did = int(d["id"])
    c = contrato("documentos.v1", _DOCS)
    if ctx.usuario_id is not None:
        titulo = _titulo(await _ficha(did, ctx))
    elif did in await c.publicos([did]):
        titulo = d.get("numero") or d.get("corta") or f"Documento {did}"
    else:
        return f.nada("No encontré ese documento entre los que se pueden mostrar aquí.")
    rels = await _relaciones(did)
    if rels is None:
        raise ModuloAusente("El mapa de relaciones")
    if not rels:
        return f.armar(f.encabezado("🔗", f"Relacionados · {titulo}"), f.nada("Este documento no tiene relaciones registradas."))
    yo = f"doc:{did}"
    otros_docs = {int(x.partition(":")[2]) for r in rels for x in (r.get("origen"), r.get("destino"))
                  if x != yo and str(x).startswith("doc:") and str(x).partition(":")[2].isdigit()}
    visibles = await c.publicos(otros_docs) if otros_docs else set()
    breves = await c.breves(visibles) if visibles else {}
    lineas, botones = [], []
    for r in rels[:15]:
        sale = r.get("origen") == yo
        otro = r.get("destino") if sale else r.get("origen")
        nombre, abrir = _nombre_de_lado(otro, breves, visibles)
        verbo = _RELACION.get(r.get("tipo"), str(r.get("tipo") or "se relaciona").replace("_", " "))
        lineas.append(f"→ Este documento {f.e(verbo)}: <b>{f.e(nombre)}</b>" if sale
                      else f"← <b>{f.e(nombre)}</b> {f.e(verbo)} a este documento")
        if abrir and len(botones) < 6:
            botones.append(Boton(nombre[:24], abrir))
    mas = f.pie(f"Se muestran 15 de {len(rels)}; el resto, en el Mapa de Qillqa.") if len(rels) > 15 else ""
    return Respuesta(f.armar(f.encabezado("🔗", f"Relacionados · {titulo}", f"{len(rels)} relaciones"), "\n".join(lineas), mas),
                     botones=botones)


@orden("documento_anexos", "documentos", "Anexos de un documento", ejemplo="245",
       menu=False, temas=_TODOS)
async def _documento_anexos(args: str, ctx: Contexto):
    if ctx.usuario_id is None:
        return f.nada("Para recibir los anexos hace falta su cuenta de Qillqa vinculada (la vincula el administrador).")
    d, aviso = await _resolver(args, ctx, "documento_anexos")
    if aviso is not None:
        return aviso
    ficha = await _ficha(d["id"], ctx)
    anexos = list(ficha.get("anexos") or [])
    if not anexos:
        return f.armar(f.encabezado("📎", f"Anexos · {_titulo(ficha)}"), f.nada("Este documento no tiene anexos."))
    en_disco = [a for a in anexos if a.get("ruta") and os.path.isfile(a["ruta"])]
    lineas = [f.fila(i, a.get("etiqueta") or a.get("nombre") or "Anexo", a.get("nombre") if a.get("etiqueta") else "",
                     ancho=len(str(len(anexos)))) for i, a in enumerate(anexos, 1)]
    nota = f.pie(f"Se envían los primeros 5 de {len(en_disco)}; los demás, en Qillqa.") if len(en_disco) > 5 else \
        f.pie("Algunos no están en el servidor: ábralos en Qillqa.") if len(en_disco) < len(anexos) else ""
    return Respuesta(f.armar(f.encabezado("📎", f"Anexos · {_titulo(ficha)}", f"{len(anexos)}"), "\n".join(lineas), nota,
                             _enlace(ctx, ficha.get("enlace", ""))),
                     botones=[Boton("Ver la ficha", f"/documento #{ficha['id']}")],
                     adjuntos=[Adjunto(a.get("nombre") or os.path.basename(a["ruta"]), ruta=a["ruta"],
                                       tipo=a.get("tipo_mime") or "application/octet-stream") for a in en_disco[:5]])


@orden("documento_cargo", "documentos", "Cargo de recepción de un documento", ejemplo="245",
       alias=("cargo_documento", "doc_cargo"), menu=False, temas=_TODOS)
async def _documento_cargo(args: str, ctx: Contexto):
    if ctx.usuario_id is None:
        return f.nada("Para recibir el cargo hace falta su cuenta de Qillqa vinculada (la vincula el administrador).")
    d, aviso = await _resolver(args, ctx, "documento_cargo")
    if aviso is not None:
        return aviso
    ficha = await _ficha(d["id"], ctx)
    if "cargos" not in ficha:
        return f.nada("Esta versión de Gestión documental todavía no entrega el cargo por el chat: ábralo en Qillqa.")
    cargos = list(ficha.get("cargos") or [])
    if not cargos:
        return f.armar(f.encabezado("📬", f"Cargo · {_titulo(ficha)}"), f.nada("Este documento aún no tiene cargo de recepción."),
                       _enlace(ctx, ficha.get("enlace", "")))
    en_disco = [c for c in cargos if c.get("ruta") and os.path.isfile(c["ruta"])]
    lineas = [f.fila(None, "De una copia" if c.get("de_copia") else "Del destinatario",
                     " · ".join(x for x in (f.fecha(c.get("fecha_recepcion")) if c.get("fecha_recepcion") else "",
                                            c.get("medio") or "", c.get("nombre") or "") if x)) for c in cargos]
    nota = f.pie(f"Se envían los primeros 5 de {len(en_disco)}; los demás, en Qillqa.") if len(en_disco) > 5 else \
        f.pie("Algunos no están en el servidor: ábralos en Qillqa.") if len(en_disco) < len(cargos) else ""
    return Respuesta(f.armar(f.encabezado("📬", f"Cargo · {_titulo(ficha)}", f"{len(cargos)}"), "\n".join(lineas), nota,
                             _enlace(ctx, ficha.get("enlace", ""))),
                     botones=[Boton("Ver la ficha", f"/documento #{ficha['id']}")],
                     adjuntos=[Adjunto(c.get("nombre") or os.path.basename(c["ruta"]), ruta=c["ruta"],
                                       tipo=c.get("tipo_mime") or "application/pdf") for c in en_disco[:5]])


# El expediente de siempre, sin cambios, fuera del menú «/» (el menú del grupo se queda con lo esencial).
orden("expediente", "documentos", "Un documento por su expediente o n.º STD", ejemplo="2026-0012345", menu=False)(_om._expediente)


# --- el listado como CSV --------------------------------------------------------------------------------------------

_COLUMNAS_CSV = (("id", "Id"), ("corta", "Código"), ("numero", "Número"), ("tipo_nombre", "Tipo"),
                 ("estado_etiqueta", "Estado"), ("fecha", "Fecha"), ("asunto", "Asunto"), ("destinatario", "Destinatario"),
                 ("institucion", "Institución"), ("responsable", "Encargado"), ("situacion_etiqueta", "Plazo"),
                 ("vence", "Vence"), ("n_respuestas", "Respuestas"), ("ultima_actuacion", "Última gestión"))


def csv_de(docs: list[dict]) -> bytes:
    """El listado como CSV (UTF-8 con BOM, para que la hoja de cálculo respete las tildes)."""
    salida = io.StringIO()
    w = csv.writer(salida)
    w.writerow([t for _c, t in _COLUMNAS_CSV])
    for d in docs:
        w.writerow(["" if d.get(c) is None else str(d.get(c)) for c, _t in _COLUMNAS_CSV])
    return ("﻿" + salida.getvalue()).encode("utf-8")


@orden("documentos_csv", "documentos", "Documentos en CSV",
       ejemplo="estado=enviado desde=01/11", alias=("documento_consolidar",), menu=False, temas=_TODOS,
       frases=("documentos csv",))
async def _documentos_csv(args: str, ctx: Contexto):
    filtros, legible = await _filtros(args, ctx)
    r = await _listar(filtros, ctx, limite=_TOPE_LISTAR)
    docs = list(r.get("documentos") or [])
    if not docs:
        return f.nada("Ningún documento con esos filtros: no hay nada que exportar.")
    nombre = f"documentos-{hoy().isoformat()}.csv"
    mas = f.pie(f"Van los primeros {len(docs)} de {r.get('total')}: afine los filtros para el resto.") \
        if (r.get("total") or 0) > len(docs) else ""
    return Respuesta(f.armar(f.encabezado("📊", "Documentos en CSV", ", ".join(legible) or "todos los visibles aquí"),
                             f"📄 {len(docs)} documento{'s' if len(docs) != 1 else ''} en <code>{f.e(nombre)}</code>.", mas),
                     adjuntos=[Adjunto(nombre, contenido=csv_de(docs), tipo="text/csv")])


# --- los cambios, con confirmación ------------------------------------------------------------------------------------

def _clase_y_texto(resto: str) -> tuple[str, str]:
    """«llamada: se habló con…» → («llamada», «se habló con…»); sin clase conocida, («nota», todo el texto)."""
    m = re.match(r"\s*([A-Za-zÁÉÍÓÚáéíóú]+)\s*:\s*(.*)$", resto or "", re.S)
    if m and plano(m.group(1)) in _CLASES_CHAT:
        return plano(m.group(1)), m.group(2).strip()
    return "nota", (resto or "").strip()


async def _aplicar_actuacion(datos: dict, ctx: Contexto):
    r = await contrato("documentos.v1", _DOCS).registrar_actuacion(
        datos["doc_id"], datos["texto"], usuario_id=ctx.usuario_id, clase=datos["clase"])
    return _hecho(r, f"{_CLASES_CHAT.get(datos['clase'], 'Actuación')} anotada en el seguimiento de {datos['titulo']}.", ctx)


@orden("actuacion", "documentos", "Anotar una gestión de seguimiento",
       ejemplo="245 llamada: confirmaron la recepción", alias=("doc_seguimiento_registrar",), menu=False,
       temas=("seguimiento", "documentos-enviados") + _RESPUESTAS, escribe=True, aplicar=_aplicar_actuacion)
async def _actuacion(args: str, ctx: Contexto):
    ficha, resto, aviso = await _para_cambiar(args, ctx, "actuacion", "245 llamada: confirmaron la recepción")
    if aviso is not None:
        return aviso
    clase, texto = _clase_y_texto(resto)
    if not texto:
        return f.uso("/actuacion", f"#{ficha['id']} llamada: confirmaron la recepción",
                     "Escriba qué pasó. Puede empezar con la clase: " + ", ".join(f"{k}:" for k in _CLASES_CHAT) + ".")
    texto = _texto(texto, "qué pasó")
    return Confirmar(
        f.armar(f"Anotar en el seguimiento de <b>{f.e(_titulo(ficha))}</b>",
                "\n".join(x for x in (f.campo("Asunto", f.corto(ficha.get("asunto"), 80), "📝"),
                                      f.campo("Clase", _CLASES_CHAT[clase], "🏷️"),
                                      f.campo("Fecha", f.fecha(hoy()), "📅"),
                                      f"💬 «{f.e(f.corto(texto, 400))}»") if x)),
        {"doc_id": int(ficha["id"]), "titulo": _titulo(ficha), "clase": clase, "texto": texto})


_DESTINO_OBSERVAR = {"EN_REVISION": "OBSERVADO", "ENVIADO": "OBSERVADO_ENVIADO"}


async def _aplicar_observar(datos: dict, ctx: Contexto):
    r = await contrato("documentos.v1", _DOCS).observar(datos["doc_id"], datos["texto"], usuario_id=ctx.usuario_id)
    return _hecho(r, f"{datos['titulo']} quedó observado.", ctx)


@orden("observar", "documentos", "Observar un documento",
       ejemplo="245 falta el anexo del presupuesto", alias=("doc_observar",), menu=False,
       temas=("borradores", "documentos-enviados", "seguimiento"), escribe=True, aplicar=_aplicar_observar)
async def _observar(args: str, ctx: Contexto):
    ficha, texto, aviso = await _para_cambiar(args, ctx, "observar", "245 falta el anexo del presupuesto")
    if aviso is not None:
        return aviso
    estado = ficha.get("estado", "")
    if estado not in _DESTINO_OBSERVAR:
        raise ValueError(f"Un documento «{ficha.get('estado_etiqueta') or estado}» no se puede observar: solo el que "
                         "está en revisión o el que ya se envió.")
    if not (ficha.get("puede") or {}).get("observar"):
        raise PermissionError("Su rol no puede observar este documento.")
    if not texto:
        return f.uso("/observar", f"#{ficha['id']} falta el anexo del presupuesto", "Escriba qué hay que corregir.")
    texto = _texto(texto, "qué hay que corregir, para que quien lo redactó sepa qué cambiar", _LARGO_MINIMO_OBSERVACION)
    return Confirmar(
        f.armar(f"Observar <b>{f.e(_titulo(ficha))}</b>",
                "\n".join(x for x in (f.campo("Asunto", f.corto(ficha.get("asunto"), 80), "📝"),
                                      f"🔁 {f.e(_om._estado_doc(estado))} → {f.e(_om._estado_doc(_DESTINO_OBSERVAR[estado]))}",
                                      f"💬 «{f.e(f.corto(texto, 400))}»",
                                      f.campo("Se avisa a", ficha.get("responsable") or ficha.get("autor"), "🔔")) if x)),
        {"doc_id": int(ficha["id"]), "titulo": _titulo(ficha), "texto": texto})


async def _aplicar_a_revision(datos: dict, ctx: Contexto):
    r = await contrato("documentos.v1", _DOCS).mandar_a_revision(datos["doc_id"], usuario_id=ctx.usuario_id,
                                                                revisor_id=datos.get("revisor_id"))
    levantadas = (r.get("hecho") or {}).get("observaciones_levantadas") or 0
    titulo = f"{datos['titulo']} pasó a revisión." + (f" Se levantaron {levantadas} observaciones." if levantadas else "")
    return _hecho(r, titulo, ctx)


@orden("a_revision", "documentos", "Mandar un documento a revisión",
       ejemplo="245 @usuario", alias=("doc_revision_asignar",), menu=False, temas=("borradores",),
       escribe=True, aplicar=_aplicar_a_revision)
async def _a_revision(args: str, ctx: Contexto):
    ficha, quien, aviso = await _para_cambiar(args, ctx, "a_revision", "245 @usuario")
    if aviso is not None:
        return aviso
    estado = ficha.get("estado", "")
    if estado == "EN_REVISION":
        return Respuesta(f.error("El documento ya está en revisión. Para cambiar quién lo revisa, use /reasignar."),
                         botones=[Boton("Ver la ficha", f"/documento #{ficha['id']}")])
    if estado not in ("BORRADOR", "OBSERVADO"):
        raise ValueError(f"Un documento «{ficha.get('estado_etiqueta') or estado}» no pasa a revisión: solo un borrador o "
                         "uno observado.")
    if not (ficha.get("puede") or {}).get("mandar_a_revision"):
        raise PermissionError("Su rol no puede mandar este documento a revisión.")
    revisor_id, revisor = None, ""
    if quien:
        revisor_id, revisor = await _persona(quien, ctx)
    elif estado == "BORRADOR":
        return f.uso("/a_revision", f"#{ficha['id']} @usuario",
                     "Diga quién revisa el documento: su @usuario o su nombre (puede ser usted: «yo»).")
    abiertas = sum(1 for c in ficha.get("observaciones") or [] if not c.get("resuelto"))
    return Confirmar(
        f.armar(f"Mandar a revisión <b>{f.e(_titulo(ficha))}</b>",
                "\n".join(x for x in (f.campo("Asunto", f.corto(ficha.get("asunto"), 80), "📝"),
                                      f"🔁 {f.e(_om._estado_doc(estado))} → {f.e(_om._estado_doc('EN_REVISION'))}",
                                      f.campo("Revisa", revisor, "👀"),
                                      f.campo("Observaciones que se levantan", abiertas, "✔️") if estado == "OBSERVADO" and abiertas else "")
                          if x)),
        {"doc_id": int(ficha["id"]), "titulo": _titulo(ficha), "revisor_id": revisor_id})


async def _aplicar_reasignar(datos: dict, ctx: Contexto):
    r = await contrato("documentos.v1", _DOCS).reasignar(datos["doc_id"], datos["responsable_id"],
                                                         usuario_id=ctx.usuario_id, nota=datos.get("nota", ""))
    return _hecho(r, f"{datos['titulo']} quedó a cargo de {datos['nombre']}.", ctx)


@orden("reasignar", "documentos", "Encargar un documento a otra persona",
       ejemplo="245 @usuario: revise el anexo", menu=False,
       temas=("borradores", "documentos-listos", "seguimiento", "documentos"), escribe=True, aplicar=_aplicar_reasignar)
async def _reasignar(args: str, ctx: Contexto):
    ficha, resto, aviso = await _para_cambiar(args, ctx, "reasignar", "245 @usuario: revise el anexo")
    if aviso is not None:
        return aviso
    if ":" not in resto and resto.startswith("@"):
        quien, _, nota = resto.partition(" ")   # «@ana revise el anexo»: el @usuario es una sola palabra
    else:
        quien, _, nota = resto.partition(":")
    if not quien.strip():
        return f.uso("/reasignar", f"#{ficha['id']} @usuario: revise el anexo",
                     "Diga a quién se encarga (su @usuario o su nombre) y, tras «:», la indicación si la hay.")
    pid, nombre = await _persona(quien, ctx)
    if pid == ficha.get("responsable_id"):
        raise ValueError(f"{nombre} ya tiene a su cargo este documento.")
    nota = nota.strip()
    if len(nota) > _LARGO_MAXIMO:
        raise ValueError(f"La indicación es muy larga ({len(nota)} letras): el máximo es {_LARGO_MAXIMO}.")
    return Confirmar(
        f.armar(f"Encargar <b>{f.e(_titulo(ficha))}</b>",
                "\n".join(x for x in (f.campo("Asunto", f.corto(ficha.get("asunto"), 80), "📝"),
                                      f.campo("Ahora", ficha.get("responsable") or "sin encargado", "🙋"),
                                      f.campo("Pasa a", nombre, "➡️"),
                                      f"💬 «{f.e(f.corto(nota, 400))}»" if nota else "") if x)),
        {"doc_id": int(ficha["id"]), "titulo": _titulo(ficha), "responsable_id": int(pid), "nombre": nombre, "nota": nota})


# --- lo que no se hace desde el chat ------------------------------------------------------------------------------------

async def _en_qillqa(args: str, ctx: Contexto, que: str, porque: str, ver: str) -> str:
    """La respuesta de lo que nunca se hace desde el chat: qué, por qué, dónde (el enlace al documento si se nombró)."""
    enlace = ""
    if (args or "").strip():
        try:
            d, _aviso = await _resolver(args, ctx, "documento")
            if d is not None:
                enlace = _enlace(ctx, f"/documentos/{d['id']}")
        except Exception:  # noqa: BLE001 — sin el enlace al documento, la respuesta sigue diciendo dónde se hace
            enlace = ""
    return f.armar(f"🔒 <b>{f.e(que)} se hace en Qillqa</b>", f.e(porque), enlace or _enlace(ctx, "/documentos"), f.pie(ver))


@orden("doc_aprobar_revision", "documentos", "Aprobar revisión (se hace en Qillqa)",
       ejemplo="245", menu=False, temas=("borradores",))
async def _no_aprobar(args: str, ctx: Contexto) -> str:
    return await _en_qillqa(args, ctx, "Aprobar una revisión",
                            "Aprobar numera el documento con el contador oficial: desde el chat no se numera.",
                            "Lo que espera revisión: /enrevision")


@orden("doc_solicitar_firma", "documentos", "Firmar (se hace en Qillqa)", ejemplo="245",
       alias=("doc_firmar", "firmar"), menu=False, temas=("documentos-listos",))
async def _no_firmar(args: str, ctx: Contexto) -> str:
    return await _en_qillqa(args, ctx, "La firma",
                            "La firma sigue el procedimiento de Qillqa con su evidencia: el chat no firma ni la simula.",
                            "Lo que espera la firma: /porfirmar")


@orden("doc_enviar", "documentos", "Envío oficial (se hace en Qillqa)", ejemplo="245", menu=False,
       temas=("documentos-listos", "documentos-enviados"))
async def _no_enviar(args: str, ctx: Contexto) -> str:
    return await _en_qillqa(args, ctx, "El envío oficial",
                            "Enviar exige el documento firmado, el destinatario y los anexos revisados en Qillqa.",
                            "Lo firmado por enviar: /porenviar")


@orden("doc_eliminar", "documentos", "Eliminar (se hace en Qillqa)", ejemplo="245", menu=False,
       temas=("borradores", "documentos"))
async def _no_eliminar(args: str, ctx: Contexto) -> str:
    return await _en_qillqa(args, ctx, "Eliminar un documento",
                            "Un número oficial nunca se borra (se archiva) y eliminar solo procede con el último de su "
                            "serie: lo decide Qillqa, no el chat.", "La ficha: /documento 245")


# --- /buscar ----------------------------------------------------------------------------------------------------------

@buscador("Documentos", "documentos")
async def _buscar_documentos(q: str, ctx: Contexto) -> list[tuple[str, str]]:
    r = await contrato("documentos.v1", _DOCS).listar({"texto": q}, usuario_id=_vista(ctx), limite=5)
    return [(f"<b>{f.e(_corta(d))}</b> · {f.e(f.corto(d.get('asunto'), 60))}", f"/documento #{d['id']}")
            for d in r.get("documentos") or []]
