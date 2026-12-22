"""Las órdenes de Prensa y medios que consultan y gestionan por tema (2026-11-10, Edison: «aumente sus capacidades a
detalle»). Fuentes, solo por contrato:

- «piezas.v1» de Awana (`listar`, `ficha`, `cambiar_estado`): las piezas de prensa. Las noticias locales, nacionales e
  internacionales, las notas de prensa, los comunicados, las entrevistas y la agenda de medios son piezas de una clase
  (`awana/piezas.py::CLASES`); las reglas de Qillqa las publican en el tema de su clase. Los diseños son piezas del
  editor y lo que se exportó para ellas a la Mediateca (`exportados` de la ficha).
- «medios.v2» de Rikchay (`buscar`, `ultimos`, `ficha_medio`, `albumes`): las fotos y los videos de la Mediateca. Una
  foto oficial es la que está en estado `publica`; lo exportado del estudio vive en el ámbito `prensa`.
- «agenda.v1» de Minka (`agenda_entre`, tipo `medio`): las entrevistas y citas con medios ya agendadas.

Lo que hacen:

- **El tema es el filtro.** En «Noticias · Nacionales», `/piezas` y `/noticias` listan las nacionales; en «Prensa · Notas
  y comunicados», las notas y los comunicados; en «Fotos y videos · Oficiales», `/fotos` trae solo lo oficial; en
  «Prensa · Videos», `/videos` trae los videos editados (ámbito `prensa`).
- **Consultar es directo; el cambio de estado de una pieza pide confirmación** (`/pieza_estado`). Awana no restringe el
  paso entre estados y «publicada» solo anota el estado: no publica nada en redes ni en la web (`awana/contrato.py::
  cambiar_estado`), por eso se ofrece, y la confirmación lo dice. Aprobar, revisar o publicar desde el chat no existen:
  Awana no tiene esos pasos.
- **Lo reservado no sale del sistema.** Una foto o un video en estado `reservada` se nombra en las listas (como en la
  pantalla) pero nunca se adjunta.
- **Adjuntos de tamaño razonable.** `/medio` adjunta la versión liviana de una foto (JPEG de 1600 px) o su original si se
  pide y pesa hasta 20 MB; un video, si pesa hasta 20 MB; si no, su portada y el aviso.

Los nombres del catálogo de Edison (`/disenos`, `/media_oficial`, `/media_oficial_ver`, `/noticia_local`…) son alias de
estas órdenes. Sin fuente en el sistema (pendientes): transmisiones, radio, revisión y aprobación de piezas, registro de
publicaciones, crear notas o comunicados desde una orden (hoy se registran pegando el bloque del prompt de prensa).
"""

from __future__ import annotations

import html
import logging
import mimetypes
import os
import re
from datetime import date, timedelta
from pathlib import Path

from tiqsi import apa

from rimay import ordenes_formato as f
from rimay.intenciones import plano
from rimay.ordenes import (Adjunto, Boton, Confirmar, Contexto, ModuloAusente, Respuesta, buscador, buscar_orden,
                           capacidad, contrato, modulo, orden)
from rimay.ordenes_modulos import hoy

log = logging.getLogger("qillqa.telegram")

modulo("prensa", "📰", "Prensa y medios",
       "Las piezas de prensa: noticias, notas, comunicados, entrevistas y diseños, con su estado.")
modulo("mediateca", "🖼️", "Mediateca",
       "Las fotos y los videos de la entidad: los oficiales, los del equipo, los editados y los álbumes.")

_PIEZAS = "El registro de piezas de Prensa"
_MEDIATECA = "La Mediateca"
_AGENDA = "La Agenda"
POR_LISTA = 10               # filas de una lista en el chat
POR_BOTONES = 4              # atajos a la ficha bajo una lista
MAX_ADJUNTO = 20 * 1024 * 1024   # lo que se adjunta tal cual (un original, un video); más pesado, su versión liviana

# Los temas del área (claves de `chat.ORDEN_TEMAS`).
TEMAS_NOTICIAS = ("noticias", "noticias-nacionales", "noticias-internacionales")
TEMAS_PIEZAS = (*TEMAS_NOTICIAS, "prensa", "prensa-disenos", "prensa-medios", "prensa-videos")
TEMAS_FOTOS = ("fotos-oficiales", "fotos")

# --- vocabulario de Awana (awana/piezas.py: CLASES y ESTADOS) ---------------------------------------------------------

ESTADOS = ("registrada", "en_trabajo", "publicada", "archivada")
ESTADO_LEGIBLE = {"registrada": "Registrada", "en_trabajo": "En trabajo", "publicada": "Publicada",
                  "archivada": "Archivada"}
NOTICIAS = ("noticia_local", "noticia_nacional", "noticia_internacional")
CLASE_LEGIBLE = {"noticia_local": "Noticias locales", "noticia_nacional": "Noticias nacionales",
                 "noticia_internacional": "Noticias internacionales", "nota_de_prensa": "Notas de prensa",
                 "comunicado": "Comunicados", "entrevista": "Entrevistas", "agenda_de_medios": "Agenda de medios"}
# Lo que cada tema filtra en una lista de piezas, como lo reparten las reglas de Qillqa (por clase).
CLASES_DEL_TEMA = {
    "noticias": ("noticia_local",),
    "noticias-nacionales": ("noticia_nacional",),
    "noticias-internacionales": ("noticia_internacional",),
    "prensa": ("nota_de_prensa", "comunicado"),
    "prensa-medios": ("entrevista", "agenda_de_medios"),
}
# El estado como lo dice una persona (sin tildes) → los estados de Awana (lista vacía = todos).
ESTADO_DICHO = {
    **{k: ["registrada"] for k in ("registrada", "registradas", "registrado", "registrados")},
    **{k: ["en_trabajo"] for k in ("en_trabajo", "en trabajo", "en curso", "en proceso")},
    **{k: ["publicada"] for k in ("publicada", "publicadas", "publicado", "publicados")},
    **{k: ["archivada"] for k in ("archivada", "archivadas", "archivado", "archivados")},
    **{k: ["registrada", "en_trabajo"] for k in ("pendientes", "pendiente", "por publicar", "abiertas", "abiertos")},
    "todas": [], "todos": [],
}
# Un solo estado, para `/pieza_estado` («archivar» vale; «publicar» no: no se publica nada desde el chat).
ESTADO_UNO = {k: v[0] for k, v in ESTADO_DICHO.items() if len(v) == 1}
ESTADO_UNO.update({"archivar": "archivada", "trabajo": "en_trabajo", "registrar": "registrada"})
# La clase como la dice una persona → las clases de Awana.
CLASE_DICHA = {
    **{k: ["noticia_local"] for k in ("noticia_local", "noticias locales", "noticia local", "locales",
                                      "noticias regionales", "regionales")},
    **{k: ["noticia_nacional"] for k in ("noticia_nacional", "noticias nacionales", "noticia nacional", "nacionales")},
    **{k: ["noticia_internacional"] for k in ("noticia_internacional", "noticias internacionales",
                                              "noticia internacional", "internacionales")},
    "noticias": list(NOTICIAS),
    **{k: ["nota_de_prensa"] for k in ("nota_de_prensa", "notas de prensa", "nota de prensa", "notas")},
    **{k: ["comunicado"] for k in ("comunicado", "comunicados")},
    "notas y comunicados": ["nota_de_prensa", "comunicado"],
    **{k: ["entrevista"] for k in ("entrevista", "entrevistas")},
    **{k: ["agenda_de_medios"] for k in ("agenda_de_medios", "agenda de medios")},
}

# --- vocabulario de la Mediateca (rikchay/consultas.py) ------------------------------------------------------------

ESTADO_MEDIO = {"publica": "oficial", "por_revisar": "por revisar", "reservada": "reservada"}
TIPO_DICHO = {"foto": "foto", "fotos": "foto", "imagen": "foto", "imagenes": "foto", "video": "video", "videos": "video"}
AMBITO_DICHO = {"prensa": "prensa", "editados": "prensa", "editadas": "prensa", "disenos": "prensa", "diseno": "prensa",
                "exportados": "prensa", "marca": "marca", "todo": "todo", "todos": "todo", "todas": "todo",
                "actividad": "actividad", "actividades": "actividad", "equipo": "actividad"}
OFICIAL_DICHO = {"oficiales": True, "publicas": True}

# Las palabras que unen un pedido y no son el texto que se busca.
_ENLACE = frozenset("de del la las el los en sobre con y que".split())
# Lo que, tras un filtro dicho al comienzo («en trabajo», «locales»), anuncia el texto que se busca: sin ellas, el
# comienzo era parte de lo buscado («publicado el decreto», «abiertas convocatorias») y no un filtro.
_UNION = frozenset("de del sobre con acerca en".split())
_PAR = re.compile(r"(?<!\S)([A-Za-zÁÉÍÓÚÜÑáéíóúüñ_]+)\s*=")


# --- lo de leer un pedido -------------------------------------------------------------------------------------------

def _pares(args: str, claves: set[str]) -> tuple[dict[str, str], str]:
    """«estado=en trabajo desde=01/11 agua» → ({"estado": "en trabajo", "desde": "01/11"}, "agua") (el texto libre va
    antes del primer «clave=»). Una clave que no se conoce se deja en el texto libre."""
    texto = args or ""
    marcas = [m for m in _PAR.finditer(texto) if plano(m.group(1)) in claves]
    if not marcas:
        return {}, texto.strip()
    pares = {}
    for i, m in enumerate(marcas):
        fin = marcas[i + 1].start() if i + 1 < len(marcas) else len(texto)
        pares[plano(m.group(1))] = texto[m.end():fin].strip()
    return pares, texto[:marcas[0].start()].strip()


def _consumir(texto: str, tabla: dict) -> tuple[object, str, bool]:
    """Si el texto empieza con una frase de la tabla (sin tildes ni mayúsculas): (su valor, lo que sigue, si lo separa
    una coma o dos puntos). Si no, (None, el texto, False). `plano` mide lo mismo que el original: el resto conserva las
    tildes de la persona."""
    t = (texto or "").strip()
    p = plano(t)
    for frase in sorted(tabla, key=len, reverse=True):
        if p == frase or p.startswith(frase + " ") or p.startswith(frase + ",") or p.startswith(frase + ":"):
            sigue = t[len(frase):].lstrip(" ")
            return tabla[frase], sigue.lstrip(" ,:").strip(), sigue.startswith((",", ":"))
    return None, t, False


def _sin_enlace(texto: str) -> str:
    """Quita las palabras de enlace del comienzo («de la inauguración» → «inauguración»)."""
    palabras = (texto or "").split()
    while palabras and plano(palabras[0]).strip(",") in _ENLACE:
        palabras.pop(0)
    return " ".join(palabras)


def _leer(texto: str, tablas: dict[str, dict]) -> tuple[dict, str]:
    """Lee del comienzo del texto, en cualquier orden, una frase de cada tabla; lo que queda es el texto que se busca.

    Los filtros valen solo si son todo el pedido («pendientes», «en trabajo semana») o si lo que sigue lo anuncia una
    palabra de unión o una coma («en trabajo sobre el agua», «locales, Huanta»). Si no, el comienzo era parte de lo
    buscado («publicado el decreto», «abiertas convocatorias»): no hay filtro y se busca el texto entero."""
    hallado: dict = {}
    entero = (texto or "").strip()
    resto, coma = entero, False
    while resto:
        avance = False
        for nombre, tabla in tablas.items():
            if nombre in hallado:
                continue
            for candidato in (resto, _sin_enlace(resto)):
                valor, nuevo, separado = _consumir(candidato, tabla)
                if valor is not None:
                    hallado[nombre], resto, coma, avance = valor, nuevo, separado, True
                    break
        if not avance:
            break
    if hallado and resto and not coma and plano(resto.split()[0]).strip(",") not in _UNION:
        return {}, _sin_enlace(entero)
    return hallado, _sin_enlace(resto)


def _fecha_iso(texto: str, que: str) -> str:
    """«15/11/2026», «15/11», «2026-11-15», «hoy», «ayer» o «mañana» → «2026-11-15»; si no, un `ValueError` para la
    persona (no se adivina una fecha)."""
    t = plano(texto).strip()
    if t == "hoy":
        return hoy().isoformat()
    if t == "ayer":
        return (hoy() - timedelta(days=1)).isoformat()
    if t in ("manana", "mañana"):
        return (hoy() + timedelta(days=1)).isoformat()
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", t):
            return date.fromisoformat(t).isoformat()
        m = re.fullmatch(r"(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2}|\d{4}))?", t)
        if m:
            anio = int(m.group(3)) if m.group(3) else hoy().year
            return date(anio + 2000 if anio < 100 else anio, int(m.group(2)), int(m.group(1))).isoformat()
    except ValueError:
        pass
    raise ValueError(f"{que}: «{texto.strip()}» no es una fecha. Escríbala como 15/11/2026 o 2026-11-15.")


def _periodo(clave: str) -> tuple[str, str, str]:
    """Un periodo dicho en palabras → (desde, hasta, cómo se lee)."""
    d = hoy()
    if clave == "hoy":
        return d.isoformat(), d.isoformat(), "hoy"
    if clave == "ayer":
        a = d - timedelta(days=1)
        return a.isoformat(), a.isoformat(), "ayer"
    if clave == "semana":
        return (d - timedelta(days=6)).isoformat(), d.isoformat(), "últimos 7 días"
    return d.replace(day=1).isoformat(), d.isoformat(), "este mes"


PERIODO_DICHO = {
    **{k: "hoy" for k in ("hoy", "de hoy", "del dia", "de este dia")},
    **{k: "ayer" for k in ("ayer", "de ayer")},
    **{k: "semana" for k in ("semana", "esta semana", "la semana", "de la semana", "de esta semana", "ultima semana",
                             "de la ultima semana", "ultimos 7 dias")},
    **{k: "mes" for k in ("mes", "este mes", "del mes", "de este mes")},
}


def _numero_y_resto(args: str) -> tuple[int | None, str]:
    """«7 en trabajo» → (7, "en trabajo"); acepta «N.º 7» y «#7». Sin número al comienzo, (None, args)."""
    m = re.match(r"\s*(?:n(?:ro|um(?:ero)?)?\s*[.°º]*\s*)?#?(\d+)\b[\s,:]*(.*)$", args or "", re.I | re.S)
    if not m or not m.group(1).isascii():
        return None, (args or "").strip()
    return int(m.group(1)), m.group(2).strip()


def _consulta(c, nombre: str, legible: str):
    """La función `nombre` del contrato, o `CapacidadAusente` si el módulo montado todavía no la ofrece: el motor contesta
    que llega con la próxima actualización (`ordenes.capacidad`)."""
    return capacidad(c, nombre, legible)


def _piezas():
    return contrato("piezas.v1", _PIEZAS)


def _mediateca():
    return contrato("medios.v2", _MEDIATECA)


def _enlace(ctx: Contexto, ruta: str, texto: str = "Abrir en Qillqa") -> str:
    if not ctx.base:
        return ""
    return f'↗️ <a href="{html.escape(ctx.base + ruta, quote=True)}">{f.e(texto)}</a>'


def _url(valor) -> str:
    """Un enlace guardado en una pieza, solo si es http(s); el texto se escapa."""
    u = str(valor or "").strip()
    if not re.match(r"https?://\S+$", u, re.I):
        return ""
    return f'<a href="{html.escape(u, quote=True)}">{f.e(f.corto(u, 60))}</a>'


# --- piezas de prensa («piezas.v1») ----------------------------------------------------------------------------------

def _filtro_piezas(args: str, ctx: Contexto, clases_fijas: tuple[str, ...] | None) -> dict:
    """Lo que pidió la persona → {estados, clases, texto, desde, hasta, periodo}. La clase dicha manda sobre la del
    tema y la del tema sobre la de la orden (`clases_fijas`, p. ej. las noticias)."""
    pares, libre = _pares(args, {"estado", "tipo", "clase", "texto", "desde", "hasta", "periodo"})
    hallado, texto = _leer(libre, {"estado": ESTADO_DICHO, "clase": CLASE_DICHA, "periodo": PERIODO_DICHO})
    estados = hallado.get("estado", [])
    if "estado" in pares:
        estados = ESTADO_DICHO.get(plano(pares["estado"]), [pares["estado"]])
    clases = hallado.get("clase")
    if "tipo" in pares or "clase" in pares:
        dicha = pares.get("tipo") or pares.get("clase") or ""
        clases = CLASE_DICHA.get(plano(dicha), [dicha])
    if clases is None:
        del_tema = CLASES_DEL_TEMA.get(ctx.tema)
        if clases_fijas is not None:
            # En un tema de noticias, /noticias lista las de ese tema; en otro, las de la orden.
            del_tema = tuple(c for c in (del_tema or ()) if c in clases_fijas) or None
        clases = list(del_tema or clases_fijas or [])
    desde = hasta = periodo = ""
    clave_periodo = hallado.get("periodo") or PERIODO_DICHO.get(plano(pares.get("periodo", "")))
    if clave_periodo:
        desde, hasta, periodo = _periodo(clave_periodo)
    if pares.get("desde"):
        desde = _fecha_iso(pares["desde"], "Desde")
    if pares.get("hasta"):
        hasta = _fecha_iso(pares["hasta"], "Hasta")
    return {"estados": list(estados), "clases": list(clases), "texto": pares.get("texto") or texto,
            "desde": desde, "hasta": hasta, "periodo": periodo}


async def _listar_piezas(filtro: dict, limite: int = POR_LISTA) -> tuple[int, list[dict]]:
    """Las piezas de varias clases y estados (Awana filtra uno de cada a la vez): se piden por separado y se unen,
    la más nueva primero. → (total, piezas)."""
    listar = _consulta(_piezas(), "listar", _PIEZAS)
    total, vistas = 0, {}
    for estado in filtro["estados"] or [""]:
        for clase in filtro["clases"] or [""]:
            r = await listar(estado=estado, tipo=clase, texto=filtro["texto"], desde=filtro["desde"],
                             hasta=filtro["hasta"], limite=limite)
            total += int(r.get("total") or 0)
            for p in r.get("piezas") or []:
                vistas.setdefault(p["id"], p)
    return total, sorted(vistas.values(), key=lambda p: -int(p["id"]))[:limite]


def _detalle_pieza(p: dict, con_clase: bool = True) -> str:
    fecha = f.fecha(p.get("fecha")) if p.get("fecha") else f.fecha(p.get("creado_en"))
    partes = (p.get("clase_texto") if con_clase else "", ESTADO_LEGIBLE.get(p.get("estado"), p.get("estado") or ""),
              fecha, p.get("fuente"), p.get("responsable"))
    return " · ".join(f.corto(x, 40) for x in partes if x)


def _subtitulo(filtro: dict, total: int, mostradas: int) -> str:
    partes = []
    if filtro["estados"]:
        partes.append(" o ".join(ESTADO_LEGIBLE.get(e, e).lower() for e in filtro["estados"]))
    if filtro["periodo"]:
        partes.append(filtro["periodo"])
    else:
        if filtro["desde"]:
            partes.append(f"desde {f.fecha(filtro['desde'])}")
        if filtro["hasta"]:
            partes.append(f"hasta {f.fecha(filtro['hasta'])}")
    if filtro["texto"]:
        partes.append(f"«{filtro['texto']}»")
    partes.append(f"{mostradas} de {total}" if total > mostradas else f"{total} en total")
    return " · ".join(partes)


def _titulo_de(clases: list[str], defecto: str) -> str:
    if len(clases) == 1:
        return CLASE_LEGIBLE.get(clases[0], defecto)
    if set(clases) == set(NOTICIAS):
        return "Noticias"
    if set(clases) == {"nota_de_prensa", "comunicado"}:
        return "Notas y comunicados"
    if set(clases) == {"entrevista", "agenda_de_medios"}:
        return "Entrevistas y agenda de medios"
    return defecto


async def _responder_piezas(args: str, ctx: Contexto, *, clases_fijas: tuple[str, ...] | None, titulo: str,
                            emoji: str, orden_: str, vacio: str, extras: tuple[str, ...] = (),
                            botones_extra: tuple[Boton, ...] = ()) -> Respuesta:
    """Una lista de piezas con su filtro; `extras` son secciones de otra fuente que van antes del pie."""
    filtro = _filtro_piezas(args, ctx, clases_fijas)
    total, piezas = await _listar_piezas(filtro)
    cabeza = f.encabezado(emoji, _titulo_de(filtro["clases"], titulo), _subtitulo(filtro, total, len(piezas)))
    if ctx.tema == "prensa-disenos":
        extras = (*extras, await _exportados_recientes())
    if not piezas:
        return Respuesta(f.armar(cabeza, f.nada(vacio), *extras,
                                 f.pie(f"Pruebe {orden_} todas o {orden_} con otras palabras.")),
                         botones=list(botones_extra))
    una_clase = len(filtro["clases"]) == 1
    ancho = f.ancho_de(p["id"] for p in piezas)
    filas = [f.fila(p["id"], f.corto(p.get("titular"), 90), _detalle_pieza(p, not una_clase), ancho) for p in piezas]
    return Respuesta(
        f.armar(cabeza, "\n".join(filas), *extras, _enlace(ctx, "/prensa?ver=noticias", "Abrir las noticias en Qillqa"),
                f.pie("Toque una para ver su ficha; /pieza_estado 7 en trabajo le cambia el estado.")),
        botones=[Boton(f"Ver la {p['id']}", f"/pieza {p['id']}") for p in piezas[:POR_BOTONES]] + list(botones_extra))


async def _exportados_recientes() -> str:
    """En «Prensa · Diseños»: lo último que el estudio exportó a la Mediateca (ámbito «prensa»). Sin Mediateca, nada."""
    try:
        ultimos = getattr(_mediateca(), "ultimos", None)
        if ultimos is None:
            return ""
        r = await ultimos(limite=5, tipo="foto", ambito="prensa")
    except (ModuloAusente, ValueError):
        return ""
    except Exception:  # noqa: BLE001 — una sección de más no tumba la lista de piezas
        log.warning("Prensa: no se pudieron leer los diseños exportados", exc_info=True)
        return ""
    medios = r.get("medios") or []
    return f.seccion("Diseños exportados a la Mediateca", [_linea_medio(m) for m in medios])


@orden("piezas", "prensa", "Piezas de prensa",
       ejemplo="en trabajo", alias=("disenos", "piezas_prensa"), temas=TEMAS_PIEZAS,
       frases=("piezas de prensa", "diseños de prensa",
               r"\bpiezas\s+(?P<arg>pendientes|en trabajo|registradas|publicadas|archivadas)\b"))
async def _piezas_orden(args: str, ctx: Contexto) -> Respuesta:
    return await _responder_piezas(args, ctx, clases_fijas=None, titulo="Piezas de prensa", emoji="📰",
                                   orden_="/piezas", vacio="No hay piezas con ese filtro.")


@orden("noticias", "prensa", "Noticias registradas", ejemplo="semana",
       temas=TEMAS_NOTICIAS, frases=("ultimas noticias", "noticias registradas",
                                     r"\bnoticias\s+(?P<arg>de hoy|de ayer|de (?:la|esta) semana|del mes|de este mes)\b"))
async def _noticias(args: str, ctx: Contexto) -> Respuesta:
    return await _responder_piezas(args, ctx, clases_fijas=NOTICIAS, titulo="Noticias", emoji="🗞️",
                                   orden_="/noticias", vacio="No hay noticias registradas con ese filtro.")


def _noticias_de(clase: str, orden_: str):
    async def manejar(args: str, ctx: Contexto) -> Respuesta:
        return await _responder_piezas(args, ctx, clases_fijas=(clase,), titulo=CLASE_LEGIBLE[clase], emoji="🗞️",
                                       orden_=orden_, vacio="No hay noticias registradas con ese filtro.")
    return manejar


orden("noticias_locales", "prensa", "Noticias locales y regionales", ejemplo="semana", menu=False,
      alias=("noticia_local_resumen", "noticias_regionales"), temas=("noticias",),
      frases=("noticias locales", "noticias regionales"))(_noticias_de("noticia_local", "/noticias_locales"))
orden("noticias_nacionales", "prensa", "Noticias nacionales", ejemplo="semana", menu=False,
      alias=("noticia_nacional_resumen",), temas=("noticias-nacionales",),
      frases=("noticias nacionales",))(_noticias_de("noticia_nacional", "/noticias_nacionales"))
orden("noticias_internacionales", "prensa", "Noticias internacionales", ejemplo="semana", menu=False,
      alias=("noticia_internacional_resumen",), temas=("noticias-internacionales",),
      frases=("noticias internacionales",))(_noticias_de("noticia_internacional", "/noticias_internacionales"))


@orden("notas", "prensa", "Notas de prensa y comunicados", ejemplo="pendientes", menu=False,
       alias=("comunicados", "notas_prensa"), temas=("prensa",),
       frases=("notas de prensa", "notas y comunicados",
               r"\b(?:notas|comunicados)\s+(?P<arg>pendientes|en trabajo|publicad[oa]s|archivad[oa]s)\b"))
async def _notas(args: str, ctx: Contexto) -> Respuesta:
    return await _responder_piezas(args, ctx, clases_fijas=("nota_de_prensa", "comunicado"),
                                   titulo="Notas y comunicados", emoji="📣", orden_="/notas",
                                   vacio="No hay notas ni comunicados con ese filtro.")


@orden("entrevistas", "prensa", "Entrevistas y agenda de medios",
       ejemplo="pendientes", menu=False, alias=("agenda_medios", "medios_agenda"), temas=("prensa-medios",),
       frases=("agenda de medios", "entrevistas agendadas", "proximas entrevistas"))
async def _entrevistas(args: str, ctx: Contexto) -> Respuesta:
    agendadas, botones = await _agenda_de_medios()
    return await _responder_piezas(args, ctx, clases_fijas=("entrevista", "agenda_de_medios"),
                                   titulo="Entrevistas y agenda de medios", emoji="🎙️", orden_="/entrevistas",
                                   vacio="No hay piezas de entrevistas ni de agenda de medios con ese filtro.",
                                   extras=(agendadas,), botones_extra=tuple(botones))


async def _agenda_de_medios() -> tuple[str, list[Boton]]:
    """Las actividades de tipo «medio» (medio o entrevista) de la Agenda en los próximos 30 días; sin Agenda, nada."""
    try:
        entre = getattr(contrato("agenda.v1", _AGENDA), "agenda_entre", None)
        if entre is None:
            return "", []
        desde = hoy()
        ocs = await entre(desde.isoformat(), (desde + timedelta(days=30)).isoformat(), "medio")
    except (ModuloAusente, ValueError):
        return "", []
    except Exception:  # noqa: BLE001 — sin la Agenda, la lista de piezas sale igual
        log.warning("Prensa: no se pudo leer la agenda de medios", exc_info=True)
        return "", []
    filas = []
    for o in (ocs or [])[:5]:
        cuando = f.fecha(o.get("inicio"), con_hora=not o.get("todo_el_dia"))
        detalle = " · ".join(x for x in (o.get("lugar"), o.get("modalidad"), o.get("responsable")) if x)
        filas.append(f.fila("", f"{cuando} · {f.corto(o.get('titulo'), 70)}", detalle))
    botones = [Boton(f"Actividad {o['id']}", f"/evento {o['id']}") for o in (ocs or [])[:2] if o.get("id")]
    return f.seccion("En la Agenda (próximos 30 días)", filas), botones


# La ficha y el estado de una pieza.

_SIGUIENTE = {"registrada": "en_trabajo", "en_trabajo": "publicada", "publicada": "archivada"}


def _publicado_en(lista) -> list[str]:
    lineas = []
    for x in lista or []:
        if isinstance(x, dict):
            cuando = f.fecha(x.get("fecha")) if x.get("fecha") else ""
            cabeza = " · ".join(f.e(v) for v in (x.get("medio"), cuando) if v)
            enlace = _url(x.get("enlace"))
            lineas.append("• " + " · ".join(v for v in (cabeza, enlace) if v))
        elif x:
            lineas.append(f"• {f.e(x)}")
    return [x for x in lineas if x.strip("• ")]


@orden("pieza", "prensa", "Ficha de una pieza de prensa", ejemplo="7",
       menu=False, alias=("diseno", "noticia", "noticia_local", "noticia_nacional", "noticia_internacional",
                          "entrevista", "comunicado", "pieza_ver"),
       temas=TEMAS_PIEZAS, frases=(r"\bpieza\s+(?:de prensa\s+)?(?:n(?:ro|umero)?[.°º]*\s*)?#?(?P<arg>\d+)",))
async def _pieza(args: str, ctx: Contexto) -> Respuesta | str:
    n, _resto = _numero_y_resto(args)
    if n is None:
        return f.uso("/pieza", "7", "Diga el número de la pieza (sale en /piezas).")
    p = await _consulta(_piezas(), "ficha", _PIEZAS)(n)
    temas = ", ".join(str(t) for t in p.get("temas") or [] if t)
    fecha = f.fecha(p.get("fecha")) if p.get("fecha") else ""
    # De dónde viene la noticia, en APA 7 (2026-11-16): titular, fecha, el medio en cursiva y su enlace.
    origen = apa.referencia_noticia(p.get("titular") or "", p.get("fuente") or "", str(p.get("fecha") or ""), "",
                                    p.get("enlace") or "", apa.CURSIVA) if p.get("fuente") else ""
    campos = [f.campo("Estado", ESTADO_LEGIBLE.get(p.get("estado"), p.get("estado"))), f.campo("Fecha", fecha),
              f.campo("Ámbito", p.get("ambito")), f.campo("Temas", temas),
              f.campo("Relevancia", p.get("relevancia")), f.campo("Acción sugerida", p.get("accion_sugerida")),
              f.campo("Responsable", p.get("responsable") or "sin responsable"),
              f.campo("Registro", f.fecha(p.get("creado_en"), con_hora=True))]
    enlace = _url(p.get("enlace"))
    if enlace:
        campos.append(f"• <b>Enlace:</b> {enlace}")
    if origen:
        campos.append(f.referencia(origen, "Fuente", "•"))
    titular = f"<b>{f.e(p.get('titular'))}</b>" + (f"\n<i>{f.e(f.corto(p.get('bajada'), 300))}</i>" if p.get("bajada") else "")
    cuerpo = f.e(f.corto(p.get("cuerpo"), 700)) if p.get("cuerpo") else ""
    cita = f"<i>«{f.e(f.corto(p.get('cita'), 300))}»</i>" if p.get("cita") else ""
    exportados = p.get("exportados") or []
    botones = [Boton(f"Ver el {m['id']}", f"/medio {m['id']}") for m in exportados[:2] if m.get("id")]
    siguiente = _SIGUIENTE.get(p.get("estado"))
    if siguiente:
        botones.append(Boton(f"Pasar a {ESTADO_LEGIBLE[siguiente].lower()}"[:24], f"/pieza_estado {p['id']} {siguiente}"))
    return Respuesta(
        f.armar(f.encabezado("📰", p.get("clase_texto") or "Pieza de prensa", f"N.º {p['id']}"), titular,
                "\n".join(x for x in campos if x), f.seccion("Texto", [cuerpo]), cita,
                f.seccion("Publicada en", _publicado_en(p.get("publicado_en"))),
                f.seccion("Exportado a la Mediateca", [_linea_medio(m) for m in exportados]),
                _enlace(ctx, "/prensa?ver=noticias", "Abrir las noticias en Qillqa"),
                f.pie("/pieza_estado " + str(p["id"]) + " <estado> le cambia el estado (pide confirmación).")),
        botones=botones)


async def _aplicar_estado(datos: dict, ctx: Contexto) -> Respuesta:
    c = _piezas()
    p = await _consulta(c, "cambiar_estado", _PIEZAS)(datos["numero"], datos["estado"], usuario_id=ctx.usuario_id)
    estado = ESTADO_LEGIBLE.get(p.get("estado"), p.get("estado"))
    return Respuesta(f"✅ La pieza <b>n.º {f.e(p['id'])}</b> ({f.e(f.corto(p.get('titular'), 80))}) quedó "
                     f"<b>{f.e(estado)}</b>.", botones=[Boton("Ver la pieza", f"/pieza {p['id']}")])


@orden("pieza_estado", "prensa", "Cambiar el estado de una pieza",
       ejemplo="7 en trabajo", menu=False, alias=("diseno_estado", "estado_pieza"), temas=TEMAS_PIEZAS,
       escribe=True, aplicar=_aplicar_estado,
       # El dato termina en un estado conocido: «pasa la pieza 7 a Juan para que la revise» es conversación.
       frases=(r"\b(?:pasa|pasar|cambia|cambiar|marca|marcar|deja|dejar)\s+(?:el estado de\s+)?la pieza\s+"
               r"(?:n(?:ro|umero)?[.°º]*\s*)?#?(?P<arg>\d+\s+(?:(?:a|como)\s+)?"
               r"(?:registrada|publicada|archivada|en\s+trabajo))\s*[.!]*$",))
async def _pieza_estado(args: str, ctx: Contexto):
    n, resto = _numero_y_resto(args)
    resto = re.sub(r"^(?:a|como|al?)\s+", "", resto.strip(), flags=re.I)
    if n is None or not resto:
        return f.uso("/pieza_estado", "7 en trabajo",
                     "Diga el número de la pieza y su nuevo estado: registrada, en trabajo, publicada o archivada.")
    estado = ESTADO_UNO.get(plano(resto).strip(" ."))
    if estado is None:
        raise ValueError(f"No conozco el estado «{resto}». Los que hay: registrada, en trabajo, publicada, archivada.")
    p = await _consulta(_piezas(), "ficha", _PIEZAS)(n)
    if p.get("estado") == estado:
        return f.nada(f"La pieza n.º {p['id']} ya está {ESTADO_LEGIBLE[estado].lower()}.")
    actual = ESTADO_LEGIBLE.get(p.get("estado"), p.get("estado") or "sin estado")
    resumen = (f"Pasar la pieza <b>n.º {f.e(p['id'])}</b> ({f.e(p.get('clase_texto') or 'pieza')}: "
               f"{f.e(f.corto(p.get('titular'), 90))}) de <b>{f.e(actual)}</b> a <b>{f.e(ESTADO_LEGIBLE[estado])}</b>.")
    if estado == "publicada":
        resumen += "\n<i>Solo anota el estado en Prensa: no publica nada en redes ni en la web.</i>"
    return Confirmar(resumen, {"numero": int(p["id"]), "estado": estado})


# --- fotos y videos («medios.v2») -----------------------------------------------------------------------------------

def _linea_medio(m: dict, ancho: int = 0) -> str:
    marca = "🎞️" if (m.get("medio") or "foto") == "video" else "🖼️"
    fecha = f.fecha(m.get("fecha")) if m.get("fecha") else ""
    detalle = " · ".join(f.corto(x, 40) for x in (fecha, m.get("lugar"), m.get("album"),
                                                   ESTADO_MEDIO.get(m.get("estado"), m.get("estado") or "")) if x)
    cabeza = f"{marca} <code>{f.e(str(m.get('id', '')).rjust(ancho))}</code>  {f.e(f.corto(m.get('titulo'), 80))}"
    return cabeza + (f"\n      <i>{f.e(detalle)}</i>" if detalle else "")


def _filtro_medios(args: str, ctx: Contexto, *, tipo: str, oficiales: bool) -> dict:
    """Lo que pidió la persona → los argumentos de `buscar` (o de `ultimos`, si no hay más filtro que el tipo, lo
    oficial y el ámbito). El tema pone lo suyo: en «Fotos y videos · Oficiales», solo lo oficial; en «Prensa · Diseños»
    y «Prensa · Videos», lo exportado del estudio (ámbito «prensa»)."""
    pares, libre = _pares(args, {"album", "lugar", "persona", "etiqueta", "desde", "hasta", "tipo", "ambito", "texto"})
    hallado, texto = _leer(libre, {"tipo": TIPO_DICHO, "ambito": AMBITO_DICHO, "oficial": OFICIAL_DICHO,
                                   "periodo": PERIODO_DICHO})
    ambito = "prensa" if ctx.tema in ("prensa-disenos", "prensa-videos") else "actividad"
    ambito = hallado.get("ambito") or (AMBITO_DICHO.get(plano(pares["ambito"]), pares["ambito"]) if "ambito" in pares else ambito)
    tipo_ = hallado.get("tipo") or (TIPO_DICHO.get(plano(pares["tipo"]), pares["tipo"]) if "tipo" in pares else tipo)
    album = pares.get("album", "")
    if album and "tipo" not in hallado and "tipo" not in pares:
        tipo_ = ""                        # un álbum se ve entero: fotos y videos
    filtro = {"texto": pares.get("texto") or texto, "tipo": tipo_, "etiqueta": pares.get("etiqueta", ""),
              "persona": pares.get("persona", ""), "lugar": pares.get("lugar", ""), "desde": "", "hasta": "",
              "solo_oficiales": bool(oficiales or hallado.get("oficial") or ctx.tema == "fotos-oficiales"),
              "album": album, "ambito": ambito}
    if hallado.get("periodo"):
        filtro["desde"], filtro["hasta"], _ = _periodo(hallado["periodo"])
    if pares.get("desde"):
        filtro["desde"] = _fecha_iso(pares["desde"], "Desde")
    if pares.get("hasta"):
        filtro["hasta"] = _fecha_iso(pares["hasta"], "Hasta")
    return filtro


async def _responder_medios(args: str, ctx: Contexto, *, tipo: str, oficiales: bool, titulo: str, emoji: str,
                            orden_: str) -> Respuesta:
    filtro = _filtro_medios(args, ctx, tipo=tipo, oficiales=oficiales)
    c = _mediateca()
    solo_lo_basico = not any(filtro[k] for k in ("texto", "etiqueta", "persona", "lugar", "desde", "hasta", "album"))
    if solo_lo_basico:
        r = await _consulta(c, "ultimos", _MEDIATECA)(limite=POR_LISTA, tipo=filtro["tipo"],
                                                       solo_oficiales=filtro["solo_oficiales"], ambito=filtro["ambito"])
    else:
        r = await _consulta(c, "buscar", _MEDIATECA)(**filtro, limite=POR_LISTA)
    total, medios = int(r.get("total") or 0), list(r.get("medios") or [])
    partes = [x for x in ("solo lo oficial" if filtro["solo_oficiales"] else "",
                          {"prensa": "editados en el estudio", "marca": "de la marca", "todo": "todos los ámbitos"}.get(filtro["ambito"], ""),
                          f"álbum {filtro['album']}" if filtro["album"] else "",
                          f"«{filtro['texto']}»" if filtro["texto"] else "",
                          "lo último subido" if solo_lo_basico else "") if x]
    partes.append(f"{len(medios)} de {total}" if total > len(medios) else f"{total} en total")
    cabeza = f.encabezado(emoji, titulo, " · ".join(partes))
    if not medios:
        return Respuesta(f.armar(cabeza, f.nada("No hay nada en la Mediateca con ese filtro."),
                                 f.pie(f"Pruebe {orden_} con otras palabras o /albumes.")))
    ancho = f.ancho_de(m.get("id", "") for m in medios)
    return Respuesta(
        f.armar(cabeza, "\n".join(_linea_medio(m, ancho) for m in medios),
                _enlace(ctx, "/fototeca?prensa=todo" if filtro["ambito"] == "prensa" else "/fototeca",
                        "Abrir la Mediateca"),
                f.pie("Toque uno para verlo; lo reservado no se comparte por el chat.")),
        botones=[Boton(f"Ver el {m['id']}", f"/medio {m['id']}") for m in medios[:POR_BOTONES] if m.get("id")])


@orden("fotos", "mediateca", "Fotos de la Mediateca",
       ejemplo="inauguración del puente", alias=("media_equipo", "fotos_equipo"), temas=(*TEMAS_FOTOS, "prensa-disenos"),
       # El dato, corto (de una a cuatro palabras), sin comas y hasta el final: «Foto de grupo mañana a las 9, todos
       # presentes» o «fotos del cumple, qué lindas», en respuesta al bot, son conversación.
       frases=(r"\bfotos\s+(?:de|del|sobre)\s+(?P<arg>[a-z0-9ñ]+(?:\s+[a-z0-9ñ]+){0,3})\s*[.!?]*$",
               "ultimas fotos", "fotos del equipo"))
async def _fotos(args: str, ctx: Contexto) -> Respuesta:
    titulo = "Diseños en la Mediateca" if ctx.tema == "prensa-disenos" else "Fotos"
    return await _responder_medios(args, ctx, tipo="foto", oficiales=False, titulo=titulo, emoji="🖼️", orden_="/fotos")


@orden("fotos_oficiales", "mediateca", "Fotos y videos oficiales", ejemplo="puente",
       alias=("media_oficial", "media_oficial_buscar", "oficiales"), temas=("fotos-oficiales", "prensa"),
       frases=("fotos oficiales", "material oficial", "videos oficiales"))
async def _fotos_oficiales(args: str, ctx: Contexto) -> Respuesta:
    return await _responder_medios(args, ctx, tipo="", oficiales=True, titulo="Fotos y videos oficiales", emoji="🏅",
                                   orden_="/fotos_oficiales")


@orden("videos", "mediateca", "Videos de la Mediateca", ejemplo="editados",
       temas=("prensa-videos", *TEMAS_FOTOS), frases=("ultimos videos", "videos editados", "videos del equipo"))
async def _videos(args: str, ctx: Contexto) -> Respuesta:
    titulo = "Videos editados" if ctx.tema == "prensa-videos" else "Videos"
    return await _responder_medios(args, ctx, tipo="video", oficiales=False, titulo=titulo, emoji="🎞️",
                                   orden_="/videos")


@orden("albumes", "mediateca", "Álbumes de la Mediateca", ejemplo="semana de representación",
       alias=("album",), temas=TEMAS_FOTOS, frases=("albumes de fotos", "albumes", "colecciones de fotos"))
async def _albumes(args: str, ctx: Contexto) -> Respuesta:
    texto = _sin_enlace(args)
    if texto.isdigit():                   # «/album 3»: lo que tiene ese álbum
        return await _fotos(f"album={texto}", ctx)
    r = await _consulta(_mediateca(), "albumes", _MEDIATECA)(texto=texto, limite=POR_LISTA)
    total, albumes = int(r.get("total") or 0), list(r.get("albumes") or [])
    sub = " · ".join(x for x in (f"«{texto}»" if texto else "",
                                 f"{len(albumes)} de {total}" if total > len(albumes) else f"{total} en total") if x)
    cabeza = f.encabezado("🗂️", "Álbumes", sub)
    if not albumes:
        return Respuesta(f.armar(cabeza, f.nada("No hay álbumes con ese nombre.")))
    ancho = f.ancho_de(a["id"] for a in albumes)
    filas = []
    for a in albumes:
        n = int(a.get("medios") or 0)
        detalle = " · ".join(x for x in (f"{n} {'medio' if n == 1 else 'medios'}", f.fecha(a.get("fecha")) if a.get("fecha") else "",
                                         f.corto(a.get("descripcion"), 60)) if x)
        filas.append(f.fila(a["id"], f.corto(a.get("nombre"), 70), detalle, ancho))
    return Respuesta(f.armar(cabeza, "\n".join(filas), _enlace(ctx, "/fototeca", "Abrir la Mediateca"),
                             f.pie("Toque uno para ver lo que tiene (/fotos album=3).")),
                     botones=[Boton(f.corto(f"Álbum {a['id']}", 24), f"/fotos album={a['id']}") for a in albumes[:POR_BOTONES]])


def _tam(ruta: str) -> int | None:
    """El tamaño del archivo en el disco, o None si no está."""
    try:
        return os.path.getsize(ruta) if ruta and os.path.isfile(ruta) else None
    except OSError:
        return None


def _mb(n: int) -> str:
    return f"{n / (1024 * 1024):.0f} MB" if n >= 1024 * 1024 else f"{max(1, n // 1024)} KB"


def _adjunto_medio(m: dict, original: bool) -> tuple[Adjunto | None, str]:
    """Qué se adjunta de un medio y, si no va lo pedido, por qué. Lo reservado nunca sale del sistema."""
    if m.get("estado") == "reservada":
        return None, "Está reservada: no se comparte por el chat. Véala en la Mediateca."
    tipo = m.get("medio") or "foto"
    nombre = Path(m.get("nombre_original") or f"medio-{m.get('id')}").name
    base = Path(nombre).stem or f"medio-{m.get('id')}"
    ruta_o, ruta_l = m.get("ruta_original") or "", m.get("ruta_liviana") or ""
    tam_o, tam_l = _tam(ruta_o), _tam(ruta_l)

    def tal_cual() -> Adjunto:
        return Adjunto(nombre, ruta=ruta_o, tipo=mimetypes.guess_type(nombre)[0] or "application/octet-stream")

    def liviana(sufijo: str = "") -> Adjunto:
        return Adjunto(f"{base}{sufijo}.jpg", ruta=ruta_l, tipo="image/jpeg")

    if tipo == "video":
        if tam_o is not None and tam_o <= MAX_ADJUNTO:
            return tal_cual(), ""
        if tam_l is not None:
            aviso = f"El video pesa {_mb(tam_o)}: va su portada; véalo entero en la Mediateca." if tam_o else \
                "El archivo del video no está en el disco: va su portada."
            return liviana("-portada"), aviso
        return None, "El archivo del video no está en el disco."
    if tipo == "documento":
        if original and tam_o is not None and tam_o <= MAX_ADJUNTO:
            return tal_cual(), ""
        return None, f"Es un documento de marca: pida «/medio {m.get('id')} original» para recibirlo."
    if original:
        if tam_o is not None and tam_o <= MAX_ADJUNTO:
            return tal_cual(), ""
        if tam_l is not None:
            aviso = f"El original pesa {_mb(tam_o)}: va la versión liviana." if tam_o else \
                "El original ya no está en el disco: va la versión liviana."
            return liviana(), aviso
        return None, "La imagen no está en el disco."
    if tam_l is not None:
        return liviana(), ""
    if tam_o is not None and tam_o <= MAX_ADJUNTO:
        return tal_cual(), ""
    return None, "La imagen no está en el disco."


@orden("medio", "mediateca", "Ficha de una foto o video", ejemplo="12",
       menu=False, alias=("media_oficial_ver", "media_ver", "foto", "video"),
       temas=(*TEMAS_FOTOS, "prensa-disenos", "prensa-videos"),
       frases=(r"\b(?:medio|foto|video)\s+(?:n(?:ro|umero)?[.°º]*\s*)?#?(?P<arg>\d+)\b",))
async def _medio(args: str, ctx: Contexto) -> Respuesta | str:
    n, resto = _numero_y_resto(args)
    if n is None:
        # «/video pobreza ayacucho»: con palabras y sin número es el video corto de un indicador del Observatorio
        # (2026-11-10; `/video_indicador`, en `datos.py`). «/video 12» sigue siendo el de la Mediateca.
        observatorio = buscar_orden("video_indicador") if ctx.invocada == "video" and (args or "").strip() else None
        if observatorio is not None and observatorio.manejar is not None:
            return await observatorio.manejar(args, ctx)
        return f.uso("/medio", "12", "Diga el número de la foto o del video (sale en /fotos). Con «original», el archivo tal cual.")
    m = await _consulta(_mediateca(), "ficha_medio", _MEDIATECA)(n)
    original = "original" in plano(resto)
    vinculada = ctx.usuario_id is not None
    if vinculada:
        adjunto, aviso = _adjunto_medio(m, original)
    else:
        # Una cuenta sin vincular no recibe el archivo ni los nombres de quienes aparecen (como el /pdf de Mesa).
        adjunto, aviso = None, ("Para recibir el archivo, su Telegram debe estar vinculado a su cuenta de Qillqa "
                                "(lo hace el administrador).")
    es_video = (m.get("medio") or "foto") == "video"
    medidas = f"{m.get('ancho')} × {m.get('alto')} px" if m.get("ancho") and m.get("alto") else ""
    duracion = f"{int(m['duracion']) // 60}:{int(m['duracion']) % 60:02d}" if es_video and m.get("duracion") else ""
    campos = [f.campo("Estado", ESTADO_MEDIO.get(m.get("estado"), m.get("estado"))),
              f.campo("Tomada", f.fecha(m.get("fecha"), con_hora=True) if m.get("fecha") else ""),
              f.campo("Lugar", m.get("lugar")), f.campo("Álbum", m.get("album")),
              f.campo("Personas", ", ".join(m.get("personas") or []) if vinculada else ""),
              f.campo("Etiquetas", ", ".join(m.get("etiquetas") or [])),
              f.campo("Duración", duracion), f.campo("Medidas", medidas),
              f.campo("Peso", _mb(int(m["bytes"])) if m.get("bytes") else ""),
              f.campo("Subida", f.fecha(m.get("subido_en"), con_hora=True) if m.get("subido_en") else "")]
    usos = [f"• {f.e(u.get('tipo'))}: {f.e(u.get('referencia'))}" for u in m.get("usos") or [] if u.get("tipo")]
    botones = []
    if m.get("album_id"):
        botones.append(Boton("Ver el álbum", f"/fotos album={m['album_id']}"))
    if not es_video and adjunto is not None and not original and m.get("ruta_original"):
        botones.append(Boton("El original", f"/medio {m['id']} original"))
    return Respuesta(
        f.armar(f.encabezado("🎞️" if es_video else "🖼️", m.get("titulo") or f"Medio {n}", f"N.º {m.get('id', n)}"),
                f.e(f.corto(m.get("descripcion"), 300)) if m.get("descripcion") else "",
                "\n".join(x for x in campos if x), f.seccion("Se usa en", usos[:5]),
                f.nada(aviso) if aviso else "", _enlace(ctx, "/fototeca", "Abrir la Mediateca")),
        botones=botones, adjuntos=[adjunto] if adjunto else [])


# --- /buscar ----------------------------------------------------------------------------------------------------

@buscador("Prensa", "prensa")
async def _buscar_piezas(q: str, ctx: Contexto) -> list[tuple[str, str]]:
    listar = getattr(_piezas(), "listar", None)
    if listar is None:
        return []
    try:
        r = await listar(texto=q, limite=5)
    except ValueError:
        return []
    return [(f"N.º {p['id']} · {f.e(f.corto(p.get('titular'), 70))} <i>({f.e(p.get('clase_texto') or '')})</i>",
             f"/pieza {p['id']}") for p in r.get("piezas") or []]


@buscador("Mediateca", "mediateca")
async def _buscar_medios(q: str, ctx: Contexto) -> list[tuple[str, str]]:
    buscar = getattr(_mediateca(), "buscar", None)
    if buscar is None:
        return []
    try:
        r = await buscar(texto=q, ambito="todo", limite=5)
    except ValueError:
        return []
    return [(_linea_medio(m).split("\n")[0], f"/medio {m['id']}") for m in r.get("medios") or [] if m.get("id")]
