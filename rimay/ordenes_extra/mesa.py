"""Las órdenes de Mesa de Partes que consultan y gestionan por tema (2026-11-10, Edison: «aumente sus capacidades a
detalle»). Fuente: el contrato «recibidos.v1» de Punku (`listar`, `ficha_completa`, `exportar_csv`, `casos`,
`acciones_pendientes`, `vocabulario` y sus escrituras) y, para saber quién es quién, «identidad.v1» (`cuentas`).

- **El tema es el filtro.** En «Recibidos · Internos (Congreso)», `/recibidos` lista los del Congreso; en «Atendidos · Para
  conocimiento», los archivados para conocimiento. El reparto a los temas es el de Punku: `tema_chat` de cada recibido
  (`punku/entradas.py::tema_chat`) para los cuatro temas de lo que llega, y el estado o la atención para los de lo
  atendido (`punku/contrato.py::tema_de_muestra`).
- **Consultar es directo; gestionar pide confirmación.** Asignar, clasificar, poner plazo o materia, anotar, archivar,
  reabrir y registrar una acción de un caso: `manejar` valida y resume sin escribir; `aplicar` llama al contrato, que
  valida otra vez la cuenta y el estado. Eliminar un recibido no se ofrece.
- **La persona no se adivina.** «Rosa» se busca en las cuentas activas del equipo; si hay varias, se ofrecen como
  botones.
- **Lo de una persona no sale en un lugar compartido** (revisión del 2026-11-10): la atención ciudadana, las denuncias
  y lo que firma una persona que no es una institución van sin remitente, sin resumen, sin notas y sin archivos (ni en
  el CSV), y una búsqueda por texto o por remitente no los trae por esos datos. Es la regla de Representación, en un
  solo lugar: `_reserva.py`. Solo «Mis notas» (`ctx.privado`) los muestra.
- **Quién envía** (2026-11-11): `/recibidos organizacion|entidad|empresa|particular` (o `tipo=`) filtra por el tipo de
  remitente (`tipo_remitente` de `listar`, el `remitente_tipo` del bloque). Con una Punku que aún no lo trae, se ignora.
- **¿Se recibió impreso?** `/impreso <n.º> si|no` contesta la pregunta que el chat hace al registrar un recibido que
  parece escaneo (`rimay/impreso.py`): solo quien lo registró o un administrador, una vez.
- Los atajos del catálogo de Edison (`/mp_nacional`, `/mp_congreso`…) son alias o variantes ocultas del menú de las
  mismas órdenes. El del tema de la región se nombra con `DEPARTAMENTO_DESPACHO` (nada de la entidad en el código).
"""

from __future__ import annotations

import logging
import mimetypes
import re
import unicodedata
from datetime import date, timedelta

from rimay import ordenes_formato as f
from rimay.ordenes import Adjunto, Boton, Confirmar, Contexto, ModuloAusente, Respuesta, buscador, contrato, orden, tiene
from rimay.ordenes_extra import _reserva as reserva
from rimay.ordenes_modulos import _asunto, _dias_a, _ficha_recibido, _nombres, _plazo, _semaforo, hoy

log = logging.getLogger("qillqa.telegram")

_MESA = "La Mesa de Partes"
_CUENTAS = "El registro de cuentas de Qillqa"
POR_LISTA = 10                 # filas de una lista en el chat (el resto, en el CSV)
POR_BOTONES = 4                # atajos a la ficha bajo una lista
_POR_PERSONAS = 8              # personas que se ofrecen como botones (el motor deja 8)

# Los temas de la Mesa de Partes (claves de `chat.ORDEN_TEMAS`).
TEMAS = ("recibidos", "recibidos-region", "recibidos-fisico", "recibidos-congreso", "recibidos-atendidos",
         "atendidos-agendados", "atendidos-conocimiento")
# Los temas de lo que llega: cada recibido va a uno por su `tema_chat` (Punku).
ORIGENES = ("recibidos", "recibidos-region", "recibidos-fisico", "recibidos-congreso")

# Lo que cada tema filtra en una lista, como lo reparte Punku.
FILTRO_DEL_TEMA = {
    "recibidos": {"tema_chat": "recibidos"},
    "recibidos-region": {"tema_chat": "recibidos-region"},
    "recibidos-fisico": {"tema_chat": "recibidos-fisico"},
    "recibidos-congreso": {"tema_chat": "recibidos-congreso"},
    "recibidos-atendidos": {"estado": "respondida"},
    # «Notificaciones · Plazos» desde el 2026-11-23: lo vencido.
    "atendidos-agendados": {"vencidos": True},
    "atendidos-conocimiento": {"estado": "archivada", "atencion": "conocimiento"},
}
NOMBRE_ORIGEN = {"recibidos": "Nacional", "recibidos-region": "Región", "recibidos-fisico": "En físico",
                 "recibidos-congreso": "Internos (Congreso)"}
# Cómo se dice el origen en una orden (`origen=congreso`) → la clave del tema en Punku; «todos», sin filtro.
ORIGEN_DICHO = {"nacional": "recibidos", "nacionales": "recibidos", "entidades nacionales": "recibidos",
                "region": "recibidos-region", "regional": "recibidos-region", "la region": "recibidos-region",
                "fisico": "recibidos-fisico", "fisicos": "recibidos-fisico", "en fisico": "recibidos-fisico",
                "congreso": "recibidos-congreso", "el congreso": "recibidos-congreso", "internos": "recibidos-congreso",
                "interno": "recibidos-congreso", "todos": "", "todas": "",
                **{t: t for t in ORIGENES}}
# Las preposiciones que pueden ir antes del origen dicho como texto libre («del Congreso», «de la región»).
_ANTES_DEL_ORIGEN = re.compile(r"^(?:de(?:l|\s+la|\s+los|\s+las)?|en)\s+")
# Una fecha suelta en el texto libre de una lista (15/11, 15/11/2026, 2026-11-15): con «/» o ISO, nunca «12-2026».
_FECHA_SUELTA = re.compile(r"\d{1,2}/\d{1,2}(?:/\d{2}|/\d{4})?|\d{4}-\d{2}-\d{2}")
_ORIGEN_CORTO = {"recibidos": "nacional", "recibidos-region": "region", "recibidos-fisico": "fisico",
                 "recibidos-congreso": "congreso"}

# Quién envía (2026-11-11, contrato de los recibidos): cómo lo dice una persona → `tipo_remitente` de Punku (el
# `remitente_tipo` del bloque). El Congreso no va aquí: tiene su tema («origen=congreso»).
TIPO_DICHO = {
    "organizacion": "organizacion", "organizaciones": "organizacion",
    "entidad": "entidad_publica", "entidades": "entidad_publica", "entidad publica": "entidad_publica",
    "entidades publicas": "entidad_publica", "entidad_publica": "entidad_publica", "publica": "entidad_publica",
    "empresa": "empresa", "empresas": "empresa",
    "particular": "particular", "particulares": "particular", "persona": "particular", "personas": "particular",
    "ciudadano": "particular", "ciudadanos": "particular", "ciudadania": "particular",
}
ETIQUETA_TIPO = {"entidad_publica": "entidades públicas", "organizacion": "organizaciones", "empresa": "empresas",
                 "particular": "particulares"}
_TIPO_CORTO = {"entidad_publica": "entidad", "organizacion": "organizacion", "empresa": "empresa", "particular": "particular"}

# El estado como lo dice una persona → la clave de Punku («» = todos los estados).
ESTADO_DICHO = {
    "abiertos": "abiertas", "abiertas": "abiertas", "abierto": "abiertas", "pendientes": "abiertas",
    "por atender": "abiertas", "nuevo": "nueva", "nuevos": "nueva", "nueva": "nueva", "nuevas": "nueva",
    "en atencion": "en_atencion", "en_atencion": "en_atencion", "respondido": "respondida", "respondidos": "respondida",
    "respondida": "respondida", "respondidas": "respondida", "atendidos": "respondida", "archivado": "archivada",
    "archivados": "archivada", "archivada": "archivada", "archivadas": "archivada", "todos": "", "todas": "",
}
ETIQUETA_ESTADO = {"abiertas": "por atender", "nueva": "nuevos", "en_atencion": "en atención",
                   "respondida": "respondidos", "archivada": "archivados"}
_SIN = ("sin", "nadie", "ninguno", "ninguna", "sin responsable", "quitar")

# Los filtros de una lista: cómo se escriben (sin tildes) → cómo se llaman aquí.
CLAVES_FILTRO = {
    "entidad": "entidad", "remitente": "entidad", "materia": "materia", "distrito": "distrito",
    "provincia": "provincia", "departamento": "departamento", "lugar": "lugar", "estado": "estado",
    "desde": "desde", "hasta": "hasta", "canal": "canal", "via": "canal", "atencion": "atencion",
    "responsable": "responsable", "texto": "texto", "origen": "origen", "orden": "orden",
    "vencidos": "vencidos", "por_vencer": "por_vencer", "tipo": "tipo", "tipo_remitente": "tipo",
    # 2026-11-12: solo en el asunto o en el documento (nunca en el remitente ni en el resumen, como `texto`).
    "asunto": "asunto", "documento": "documento",
}
_PAR = re.compile(r"(?<!\S)([A-Za-zÁÉÍÓÚÜÑáéíóúüñ_]+)\s*=")


def _plano(texto) -> str:
    """Minúsculas, sin tildes y con espacios simples (la ñ se queda)."""
    t = "".join(c if c in "ñÑ" else unicodedata.normalize("NFD", c)[0] for c in str(texto or "")).lower()
    return " ".join(t.split())


def _mesa():
    return contrato("recibidos.v1", _MESA)


def _enlace(ctx: Contexto, n: int) -> str:
    """El enlace a un recibido: con la MINI APP declarada abre Qillqa DENTRO de Telegram, y si no, la web de siempre
    (2026-12-09, `qillqa/docs/plataforma/propuesta-mini-app-telegram.md`). Sigue siendo un enlace del texto: en los
    mensajes no hay botones (2026-11-10 y 2026-12-07). Los otros cinco sitios que escriben esta misma línea se
    centralizan aquí en la fase 3 de la propuesta."""
    from rimay.config import config
    from rimay.telegram import enlace_de_entidad, nombre_del_bot

    if not ctx.base:
        return ""
    url = enlace_de_entidad(f"entrada:{n}", ctx.base.rstrip("/"), nombre_del_bot(), config.telegram_mini_app)
    return f'<a href="{f.e(url or "")}">Abrir en Qillqa</a>' if url else ""


def _numero_y_resto(args: str) -> tuple[int | None, str]:
    """«128 Rosa» → (128, "Rosa"); acepta «N.º 128». Sin número al principio, (None, args)."""
    m = re.match(r"\s*(?:n(?:ro|um(?:ero)?)?\s*[.°º]*\s*)?#?(\d+)\b[\s,:]*(.*)$", args or "", re.I | re.S)
    if not m or not m.group(1).isascii():
        return None, (args or "").strip()
    return int(m.group(1)), m.group(2).strip()


def _fecha_iso(texto: str, que: str) -> str:
    """«15/11/2026», «15/11», «2026-11-15», «hoy» o «mañana» → «2026-11-15»; si no, un `ValueError` para la persona."""
    t = _plano(texto)
    if t == "hoy":
        return hoy().isoformat()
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


# --- quién es quién (identidad.v1) -------------------------------------------------------------------------------

def _nombre(c: dict) -> str:
    return c.get("nombre") or c.get("nombre_completo") or c.get("usuario") or f"cuenta {c.get('id')}"


async def _equipo() -> list[dict]:
    """Las cuentas activas del equipo (sin invitados), por nombre."""
    cuentas = await contrato("identidad.v1", _CUENTAS).cuentas()
    activas = [c for c in cuentas or [] if c.get("activo", True) and c.get("rol") != "invitado" and not c.get("es_invitado")]
    return sorted(activas, key=lambda c: _plano(_nombre(c)))


async def personas(texto: str, ctx: Contexto) -> list[dict]:
    """Las cuentas del equipo que coinciden con lo escrito: «@usuario» o el número de cuenta (exactos), «yo», o palabras
    del nombre (cada una, el comienzo de alguna palabra del nombre o del usuario). Una sola = resuelta."""
    t = (texto or "").strip()
    equipo = await _equipo()
    p = _plano(t)
    if p in ("yo", "mi", "a mi", "mio", "mia"):
        return [c for c in equipo if c.get("id") == ctx.usuario_id]
    if p.startswith("@"):
        return [c for c in equipo if _plano(c.get("usuario")) == p[1:]]
    if p.isascii() and p.isdigit():
        return [c for c in equipo if str(c.get("id")) == p]
    palabras = [w for w in re.findall(r"[a-z0-9ñ]+", p) if w not in ("a", "de", "del", "la", "el", "para")]
    if not palabras:
        return []
    exactas = [c for c in equipo if _plano(c.get("usuario")) == p]
    if exactas:
        return exactas
    hallados = []
    for c in equipo:
        suyas = re.findall(r"[a-z0-9ñ]+", _plano(" ".join(str(c.get(k) or "") for k in ("nombre", "nombre_completo", "nombres", "usuario"))))
        if all(any(s.startswith(w) for s in suyas) for w in palabras):
            hallados.append(c)
    return hallados


def _opciones_de_personas(titulo: str, candidatas: list[dict], orden_: str) -> Respuesta:
    """Varias personas posibles: se listan (8 como mucho) y cada una es un botón que repite la orden con su @usuario. Si
    hay más, se dice cuántas y cómo pedir a quien no sale."""
    lineas, botones = [], []
    for c in candidatas[:_POR_PERSONAS]:
        cargo = c.get("cargo_vigente") or c.get("cargo") or ""
        lineas.append(f"• <b>{f.e(_nombre(c))}</b>" + (f" · {f.e(cargo)}" if cargo else "") + (f" · @{f.e(c.get('usuario'))}" if c.get("usuario") else ""))
        texto = f"{orden_} @{c.get('usuario')}" if c.get("usuario") else f"{orden_} {c.get('id')}"
        if len(texto.encode()) <= 60:
            botones.append(Boton(f.corto(_nombre(c), 24), texto))
    mas = len(candidatas) - _POR_PERSONAS
    otra = f"{orden_} <nombre o @usuario>"
    pie = (f"Toque a la persona. ¿No sale? Escriba {otra}." if mas > 0 else f"Toque a la persona o escriba {otra}.")
    return Respuesta(f.armar(f"🙋 <b>{f.e(titulo)}</b>", "\n".join(lineas),
                             f"<i>    … y {mas} más</i>" if mas > 0 else "", f.pie(pie)), botones=botones)


# --- los filtros de una lista ----------------------------------------------------------------------------------------

def partir(args: str, claves: dict[str, str] | None = None) -> tuple[str, dict[str, str]]:
    """Solo separa: «agua estado=todos entidad=Gobierno Regional» → ("agua", {"estado": "todos", "entidad": "Gobierno
    Regional"}). Qué es el texto libre lo decide `filtros_de`. `claves`: cómo se escribe cada filtro (sin tildes) → su
    nombre (por defecto, los de una lista de recibidos)."""
    claves = CLAVES_FILTRO if claves is None else claves
    texto = args or ""
    pares = list(_PAR.finditer(texto))
    libre = texto[:pares[0].start()] if pares else texto
    dichos: dict[str, str] = {}
    for i, m in enumerate(pares):
        fin = pares[i + 1].start() if i + 1 < len(pares) else len(texto)
        clave = _plano(m.group(1))
        if clave not in claves:
            raise ValueError(f"No conozco el filtro «{m.group(1)}». Filtros: {', '.join(sorted(set(claves.values())))}.")
        dichos[claves[clave]] = texto[m.end():fin].strip().strip("\"'«»“”").strip()
    return libre.strip(), dichos


def _desde_vocabulario(texto: str, opciones: dict[str, str], que: str) -> str:
    """La clave de una opción cerrada (atención, canal) dicha por su clave, su etiqueta o un trozo que solo ella tenga."""
    p = _plano(texto)
    for clave, etiqueta in opciones.items():
        if p in (_plano(clave), _plano(etiqueta), _plano(clave).replace("_", " ")):
            return clave
    trozo = [clave for clave, etiqueta in opciones.items() if p and p in _plano(etiqueta)]
    if len(trozo) == 1:
        return trozo[0]
    raise ValueError(f"{que} «{texto}» no existe. Opciones: {', '.join(opciones.values())}.")


def _pelar(libre: str, dichos: dict[str, str]) -> str:
    """Quita del texto libre lo que se reconoce sin dudas y lo pasa a `dichos`: las fechas sueltas (la primera es
    «desde», la segunda «hasta»; con desde= dicho, la suelta es «hasta») y, en un borde, un estado («Huanta
    pendientes», «nuevos agua») o «sin responsable». Devuelve lo que queda."""
    palabras = libre.split()
    fechas = [w for w in palabras if _FECHA_SUELTA.fullmatch(w.strip(",;"))]
    if fechas:
        huecos = [k for k in ("desde", "hasta") if k not in dichos]
        if len(fechas) > len(huecos):
            raise ValueError("Sobran fechas: diga una (desde) o dos (desde y hasta).")
        for clave, w in zip(huecos, fechas):
            dichos[clave] = w.strip(",;")
        palabras = [w for w in palabras if w not in fechas]
    for largo in (2, 1):
        for borde in ("fin", "inicio"):
            if len(palabras) <= largo:
                continue
            trozo = palabras[-largo:] if borde == "fin" else palabras[:largo]
            p = _plano(" ".join(trozo)).strip(",;")
            if p in ESTADO_DICHO and "estado" not in dichos:
                dichos["estado"] = p
            elif p == "sin responsable" and "responsable" not in dichos:
                dichos["responsable"] = "sin"
            else:
                continue
            palabras = palabras[:-largo] if borde == "fin" else palabras[largo:]
    return " ".join(palabras)


async def filtros_de(args: str, ctx: Contexto, preset: dict | None = None, *, libre_es: str = "texto",
                     con_tema: bool = True) -> tuple[dict, str, list[str]]:
    """Lo que se escribió tras la orden → (los filtros de `listar`, el orden, cómo se describen). Sin `preset`, el tema
    del chat filtra (`FILTRO_DEL_TEMA`); el estado, si no se dice, es «por atender»."""
    libre, dichos = partir(args)
    filtros: dict = dict(preset) if preset is not None else dict(FILTRO_DEL_TEMA.get(ctx.tema, {}) if con_tema else {})
    if "origen" in dichos:
        origen = ORIGEN_DICHO.get(_plano(dichos["origen"]))
        if origen is None:
            raise ValueError(f"El origen «{dichos['origen']}» no existe. Orígenes: nacional, region, fisico, congreso, todos.")
        filtros.pop("tema_chat", None)
        if origen:
            filtros["tema_chat"] = origen
    if "tipo" in dichos:
        tipo = TIPO_DICHO.get(_plano(dichos["tipo"]))
        if tipo is None and _plano(dichos["tipo"]) not in ("todos", "todas", ""):
            raise ValueError(f"El tipo «{dichos['tipo']}» no existe. Tipos: entidad, organizacion, empresa, particular, todos.")
        if tipo:
            filtros["tipo_remitente"] = tipo
    libre = _pelar(libre, dichos)
    if libre:
        p = _plano(libre)
        sin_prep = _ANTES_DEL_ORIGEN.sub("", p)
        origen = ORIGEN_DICHO.get(sin_prep)
        tipo = TIPO_DICHO.get(sin_prep)
        if p in ESTADO_DICHO and "estado" not in dichos:
            dichos["estado"] = libre
        elif p in _SIN and "responsable" not in dichos:
            dichos["responsable"] = "sin"
        elif p.startswith("@") and " " not in p and "responsable" not in dichos:
            dichos["responsable"] = libre
        elif origen and "origen" not in dichos:   # «/recibidos congreso», «recibidos de la región»
            filtros.pop("tema_chat", None)
            filtros["tema_chat"] = origen
        elif tipo and "tipo" not in dichos:       # «/recibidos organizacion», «recibidos de empresas»
            filtros["tipo_remitente"] = tipo
        elif libre_es in dichos:
            raise ValueError(f"Diga el {libre_es} una sola vez.")
        else:
            dichos[libre_es] = libre
    if "estado" in dichos:
        estado = ESTADO_DICHO.get(_plano(dichos["estado"]), dichos["estado"].strip())
        filtros.pop("estado", None)
        if estado:
            filtros["estado"] = estado
    elif "estado" not in filtros:
        filtros["estado"] = "abiertas"
    for clave, que in (("desde", "Desde"), ("hasta", "Hasta")):
        if dichos.get(clave):
            filtros[clave] = _fecha_iso(dichos[clave], que)
    if "atencion" in dichos or "canal" in dichos:
        vocab = await _mesa().vocabulario()
        if "atencion" in dichos:
            filtros.pop("atencion", None)
            if _plano(dichos["atencion"]) not in ("todas", "todos"):
                filtros["atencion"] = _desde_vocabulario(dichos["atencion"], vocab.get("atenciones") or {}, "El tipo de atención")
        if dichos.get("canal"):
            filtros["canal"] = _desde_vocabulario(dichos["canal"], vocab.get("vias") or {}, "El canal")
    descripcion: list[str] = []
    if dichos.get("responsable"):
        v = dichos["responsable"]
        if _plano(v) in _SIN:
            filtros["sin_responsable"] = True
        else:
            halladas = await personas(v, ctx)
            if len(halladas) != 1:
                nombres = ", ".join(f"@{c.get('usuario')}" for c in halladas[:6])
                raise ValueError(f"«{v}» puede ser {nombres}: dígalo con su @usuario." if halladas
                                 else f"No hay en el equipo una cuenta activa que coincida con «{v}».")
            filtros["responsable"] = str(halladas[0]["id"])
            descripcion.append(f"de {_nombre(halladas[0])}")
    for clave in ("vencidos", "por_vencer"):
        if clave in dichos:
            filtros[clave] = dichos[clave] or "si"
    for clave in ("entidad", "materia", "distrito", "provincia", "departamento", "lugar", "texto", "asunto", "documento"):
        if dichos.get(clave):
            filtros[clave] = dichos[clave]
    orden_ = "recientes"
    if dichos.get("orden"):
        p = _plano(dichos["orden"])
        if p in ("plazo", "plazos", "vence", "vencimiento"):
            orden_ = "plazo"
        elif p not in ("recientes", "reciente", "ultimos"):
            raise ValueError(f"El orden «{dichos['orden']}» no existe. Órdenes: recientes, plazo.")
    return filtros, orden_, _describir(filtros) + descripcion


def _describir(filtros: dict) -> list[str]:
    """Los filtros, dichos para el subtítulo de una lista."""
    partes = []
    if filtros.get("tema_chat"):
        partes.append(NOMBRE_ORIGEN.get(filtros["tema_chat"], filtros["tema_chat"]))
    if filtros.get("tipo_remitente"):
        partes.append(f"de {ETIQUETA_TIPO.get(filtros['tipo_remitente'], filtros['tipo_remitente'])}")
    if filtros.get("estado"):
        partes.append(ETIQUETA_ESTADO.get(filtros["estado"], filtros["estado"]))
    else:
        partes.append("todos los estados")
    if filtros.get("atencion"):
        partes.append({"agendar": "para agendar", "conocimiento": "para conocimiento"}.get(filtros["atencion"], f"atención {filtros['atencion']}"))
    if filtros.get("sin_responsable"):
        partes.append("sin responsable")
    if filtros.get("vencidos"):
        partes.append("vencidos")
    if filtros.get("por_vencer"):
        partes.append("por vencer")
    for clave, rotulo in (("entidad", "entidad"), ("materia", "materia"), ("lugar", "lugar"), ("departamento", "departamento"),
                          ("provincia", "provincia"), ("distrito", "distrito"), ("canal", "canal"), ("texto", "con"),
                          ("asunto", "asunto con"), ("documento", "documento con")):
        if filtros.get(clave):
            partes.append(f"{rotulo} «{f.corto(filtros[clave], 30)}»")
    if filtros.get("desde"):
        partes.append(f"desde el {f.fecha(filtros['desde'])}")
    if filtros.get("hasta"):
        partes.append(f"hasta el {f.fecha(filtros['hasta'])}")
    return partes


def como_args(filtros: dict, orden_: str, ctx: Contexto) -> str:
    """Los filtros de vuelta como se escriben tras una orden, para repetir la lista en otra orden del mismo tema (el CSV)."""
    del_tema = FILTRO_DEL_TEMA.get(ctx.tema, {})
    partes = []
    if filtros.get("tema_chat") != del_tema.get("tema_chat"):
        partes.append(f"origen={_ORIGEN_CORTO.get(filtros.get('tema_chat'), 'todos')}")
    if filtros.get("estado", "") != del_tema.get("estado", "abiertas"):
        partes.append(f"estado={filtros.get('estado') or 'todos'}")
    if filtros.get("atencion", "") != del_tema.get("atencion", ""):
        partes.append(f"atencion={filtros.get('atencion') or 'todas'}")
    if filtros.get("tipo_remitente"):
        partes.append(f"tipo={_TIPO_CORTO.get(filtros['tipo_remitente'], filtros['tipo_remitente'])}")
    if filtros.get("sin_responsable"):
        partes.append("responsable=sin")
    elif filtros.get("responsable"):
        partes.append(f"responsable={filtros['responsable']}")
    for clave in ("vencidos", "por_vencer", "entidad", "materia", "lugar", "departamento", "provincia", "distrito",
                  "canal", "desde", "hasta", "texto", "asunto", "documento"):
        if filtros.get(clave):
            partes.append(f"{clave}={filtros[clave]}")
    if orden_ == "plazo":
        partes.append("orden=plazo")
    return " ".join(partes)


# --- las listas -------------------------------------------------------------------------------------------------

def _detalle(x: dict, ctx: Contexto) -> str:
    """Debajo de cada recibido: quién lo manda (si se puede mostrar aquí) y, si está abierto, su plazo y su responsable;
    si no, su estado."""
    partes = [f.corto(reserva.remitente(x, ctx, "entidad" if x.get("entidad") else "remitente") or "Sin remitente", 34)]
    if x.get("abierta"):
        d = _dias_a(x.get("plazo"))
        if d is not None:
            partes.append(f"{_semaforo(d)} {f.relativo(d)}")
        partes.append(x.get("responsable") or "sin responsable")
    else:
        partes.append(x.get("estado_etiqueta") or ETIQUETA_ESTADO.get(x.get("estado"), x.get("estado") or ""))
    return " · ".join(p for p in partes if p)


def _texto_libre(args: str, filtros: dict, libre_es: str) -> bool:
    """¿La búsqueda por texto salió del texto libre (no de texto=) y no hay un lugar dicho? Entonces, si no halla nada,
    puede ser un lugar («/recibidos Huanta»: Punku no busca el texto en el distrito ni en la provincia)."""
    return (libre_es == "texto" and bool(filtros.get("texto")) and not filtros.get("lugar")
            and not re.search(r"(?<!\S)texto\s*=", args or "", re.I))


def _por_lugar(filtros: dict) -> dict:
    return {**{k: v for k, v in filtros.items() if k != "texto"}, "lugar": filtros["texto"]}


def _sin_filtro_nuevo(x: ValueError, filtros: dict) -> dict | None:
    """Una Punku anterior al 2026-11-11 no conoce `tipo_remitente` y lo rechaza: los mismos filtros sin él (se ignora sin
    error), o None si el rechazo es por otra cosa."""
    if "tipo_remitente" in filtros and "«tipo_remitente» no existe" in str(x):
        log.warning("Mesa de Partes: la Punku montada aún no filtra por tipo de remitente; se lista sin ese filtro.")
        return {k: v for k, v in filtros.items() if k != "tipo_remitente"}
    # `asunto` y `documento` (2026-11-12) no se quitan en silencio: sin ellos la lista sería otra. Con «texto» se buscaría
    # también en el remitente, así que se dice qué usar.
    if any(c in filtros and f"«{c}» no existe" in str(x) for c in ("asunto", "documento")):
        raise ValueError("Esta versión de la Mesa de Partes todavía no filtra por asunto ni por documento: use texto=…") from None
    return None


async def _tolerante(fn, filtros: dict, **kw):
    """`fn(filtros, **kw)` de «recibidos.v1»; si la Punku montada no conoce un filtro nuevo, otra vez sin él."""
    try:
        return await fn(filtros, **kw)
    except ValueError as x:
        sin = _sin_filtro_nuevo(x, filtros)
        if sin is None:
            raise
        return await fn(sin, **kw)


async def _listar_punku(filtros: dict, limite: int, orden_: str) -> dict:
    return await _tolerante(_mesa().listar, filtros, limite=limite, orden=orden_)


async def listar(filtros: dict, ctx: Contexto, limite: int, orden_: str = "recientes") -> dict:
    """`listar` de «recibidos.v1» sin lo reservado que trajo la búsqueda por texto o por remitente: Punku busca el texto
    también en el remitente y en el resumen, y en un lugar compartido un nombre no debe listar lo que esa persona
    presentó (`_reserva.filtrar_filas`). Entonces pide todo lo que cumple, filtra aquí y cuenta lo que queda."""
    if not reserva.busca_por_persona(filtros, ctx):
        return await _listar_punku(filtros, limite, orden_)
    r = await _listar_punku(filtros, 5000, orden_)
    filas = reserva.filtrar_filas(list(r.get("items") or []), filtros, ctx)
    return {"total": len(filas), "items": filas[:limite]}


async def lista(args: str, ctx: Contexto, *, preset: dict | None = None, titulo: str = "Recibidos", emoji: str = "📥",
                vacio: str = "No hay recibidos con esos filtros.", libre_es: str = "texto", con_tema: bool = True,
                orden_por_defecto: str = "recientes") -> Respuesta:
    """Una lista de recibidos con sus filtros, para el chat: las 10 primeras, los atajos a su ficha y el CSV del total."""
    filtros, orden_, descripcion = await filtros_de(args, ctx, preset, libre_es=libre_es, con_tema=con_tema)
    if orden_ == "recientes" and "orden=" not in (args or ""):
        orden_ = orden_por_defecto
    r = await listar(filtros, ctx, POR_LISTA, orden_)
    if not r.get("items") and _texto_libre(args, filtros, libre_es):
        por_lugar = _por_lugar(filtros)
        r2 = await listar(por_lugar, ctx, POR_LISTA, orden_)
        if r2.get("items"):
            descripcion = _describir(por_lugar) + descripcion[len(_describir(filtros)):]
            filtros, r = por_lugar, r2
    total, items = int(r.get("total") or 0), list(r.get("items") or [])
    sub = " · ".join(descripcion)
    if not items:
        return Respuesta(f.armar(f.encabezado(emoji, f"Mesa de Partes · {titulo}", sub), f.nada(vacio),
                                 f.pie("estado=todos incluye los respondidos y archivados.") if filtros.get("estado") == "abiertas" else ""))
    ancho = f.ancho_de(x["id"] for x in items)
    filas = [f.fila(x["id"], _asunto(x), _detalle(x, ctx), ancho) for x in items]
    mas = total - len(items)
    repetir = como_args(filtros, orden_, ctx)
    pie = [f"Ficha: /recibido {items[0]['id']}"]
    if mas > 0:
        pie.append(f"Los {total} en CSV: /recibidos_csv {repetir}".rstrip())
    botones = [Boton(f"N.º {x['id']}", f"/recibido {x['id']}") for x in items[:POR_BOTONES]]
    csv = f"/recibidos_csv {repetir}".rstrip()
    if mas > 0 and len(csv.encode()) <= 60:
        botones.append(Boton(f"📊 Los {total} en CSV"[:24], csv))
    plural = "recibido" if total == 1 else "recibidos"
    return Respuesta(f.armar(f.encabezado(emoji, f"Mesa de Partes · {titulo}", f"{sub} · {total} {plural}"),
                             "\n".join(filas), f"<i>    … y {mas} más</i>" if mas > 0 else "", f.pie(" · ".join(pie))),
                     botones=botones)


_FRASE_N = r"(?:n(?:ro|umero)?[.°º]*\s*)?"
# La frase de /recibidos: solo con un origen conocido y, si acaso, un estado, y nada más («recibidos del Congreso»,
# «recibidos de la región pendientes»). Así «Recibidos de conformidad, gracias», en respuesta al bot, es conversación.
_FRASE_ORIGEN = (r"(?:(?:el\s+)?congreso|internos|(?:la\s+)?region(?:al)?|fisicos?|(?:entidades\s+)?nacional(?:es)?"
                 r"|organizaciones|empresas|particulares|entidades\s+publicas)")
_FRASE_ESTADO = r"(?:pendientes|abiertos|nuevos|respondidos|archivados|todos|por\s+atender|en\s+atencion)"
_FRASE_RECIBIDOS = (rf"^(?:(?:la\s+)?lista\s+de\s+|los\s+)?recibidos\s+(?:de(?:l|\s+la|\s+los|\s+las)?\s+|en\s+)?"
                    rf"(?P<arg>{_FRASE_ORIGEN}(?:\s+{_FRASE_ESTADO})?)[\s.!?]*$")


@orden("recibidos", "mesa", "Recibidos de este tema",
       ejemplo="entidad=Municipalidad estado=todos", temas=TEMAS, frases=(_FRASE_RECIBIDOS, "lista de recibidos"))
async def _recibidos(args: str, ctx: Contexto):
    """En un tema de la Mesa de Partes, los de ese tema; fuera, todos. Por defecto, lo que espera atención."""
    titulo = {"recibidos-atendidos": "Respondidos", "atendidos-agendados": "Vencidos",
              "atendidos-conocimiento": "Para conocimiento"}.get(ctx.tema, "Recibidos")
    return await lista(args, ctx, titulo=titulo)


@orden("misrecibidos", "mesa", "Mis recibidos por atender", temas=TEMAS,
       frases=("mis recibidos", "recibidos a mi cargo"))
async def _misrecibidos(args: str, ctx: Contexto):
    if ctx.usuario_id is None:
        return f.nada("Para ver lo suyo, su Telegram debe estar vinculado a su cuenta de Qillqa (lo hace el administrador).")
    return await lista(args, ctx, preset={"responsable": str(ctx.usuario_id)}, titulo="A su cargo", emoji="🙋",
                       vacio="No tiene recibidos a su cargo que esperen atención.", orden_por_defecto="plazo")


def _origen_del_tema(ctx: Contexto) -> dict:
    return {"tema_chat": ctx.tema} if ctx.tema in ORIGENES else {}


@orden("sinresponsable", "mesa", "Recibidos sin responsable", temas=TEMAS,
       frases=("recibidos sin responsable", "recibidos sin asignar"))
async def _sinresponsable(args: str, ctx: Contexto):
    return await lista(args, ctx, preset={**_origen_del_tema(ctx), "sin_responsable": True}, titulo="Sin responsable",
                       emoji="🫥", vacio="Todo lo que espera atención tiene responsable.")


@orden("vencidos", "mesa", "Recibidos vencidos", menu=False, temas=TEMAS,
       frases=("recibidos vencidos", "recibidos con plazo vencido"))
async def _vencidos(args: str, ctx: Contexto):
    return await lista(args, ctx, preset={**_origen_del_tema(ctx), "vencidos": True}, titulo="Vencidos", emoji="🔴",
                       vacio="Nada vencido.", orden_por_defecto="plazo")


# --- la ficha y sus archivos ----------------------------------------------------------------------------------------

async def _ficha(c, n: int) -> dict | None:
    """La ficha completa (`ficha_completa`); con un Punku anterior al 2026-11-10, la de siempre (`ficha`)."""
    try:
        completa = c.ficha_completa
    except AttributeError:
        return await c.ficha(n)
    return await completa(n)


def _lugar(x: dict) -> str:
    return " · ".join(p for p in (x.get("distrito"), x.get("provincia"), x.get("departamento")) if p)


def ficha_html(x: dict, ctx: Contexto) -> str:
    """La ficha completa de un recibido, para el celular: documento, remitente, atención, casos, acciones y archivos."""
    n, abierto = x["id"], bool(x.get("abierta"))
    casos = [f"• <b>{f.e(c.get('tipo_etiqueta') or c.get('tipo') or 'Caso')} {f.e(c.get('clave') or '')}</b>"
             f" · {f.e(f.corto(c.get('titulo'), 60))} <i>(caso {f.e(c.get('id'))})</i>" for c in (x.get("casos") or [])[:5]]
    acciones = []
    for a in (x.get("acciones") or [])[:5]:
        cuando = _plazo(a.get("plazo")) if a.get("plazo") else ""
        acciones.append(f.fila(None, f.corto(a.get("descripcion"), 70),
                               " · ".join(p for p in (a.get("responsable"), cuando) if p)))
    contenido = reserva.ve_contenido(x, ctx)
    adjuntos = x.get("adjuntos") or []
    nota = "\n".join((x.get("nota") or "").strip().splitlines()[-3:]) if contenido else ""
    respondido = "✅ <b>Respondido</b> con un documento propio" if x.get("respuesta_documento_id") else ""
    return f.armar(
        f.encabezado("📄", f"Recibido N.º {n}", " · ".join(p for p in (x.get("registro"), x.get("etiqueta_estado")
                                                                        or ETIQUETA_ESTADO.get(x.get("estado"), "")) if p)),
        f.seccion("Documento", [f.campo("Documento", x.get("documento"), "📑"), f.campo("Asunto", x.get("asunto"), "📝"),
                                f.campo("Materia", x.get("etiqueta_materia"), "🏷️"), f.campo("N.º STD", x.get("std_numero"), "🔢"),
                                f.campo("Fecha", f.fecha(x.get("fecha_documento")), "📅"),
                                f.campo("Recibido", f.fecha(x.get("fecha_recepcion")), "📥"),
                                f.campo("Referencia", x.get("referencia"), "🔗")]),
        f.seccion("Remitente", [f.campo("Quién", reserva.remitente(x, ctx), "🏛️"),
                                f.campo("Cargo", x.get("remitente_cargo") if reserva.ve_remitente(x, ctx) else "", "👤"),
                                f.campo("Lugar", _lugar(x), "📍")]),
        f.seccion("Atención", [f.campo("Qué pide", x.get("etiqueta_atencion"), "🎯"),
                               f.campo("Responsable", x.get("responsable") or ("Sin responsable" if abierto else ""), "🙋"),
                               f.campo("Plazo", _plazo(x.get("plazo"), abierto), "⏳"), respondido]),
        f.seccion("Casos", casos),
        f.seccion("Acciones pendientes", acciones),
        f.seccion("Resumen", [f.e(f.corto(x.get("resumen"), 500))]) if contenido and x.get("resumen") else "",
        f.seccion("Notas", [f.e(f.corto(nota, 400))]) if nota else "",
        (f"📎 {len(adjuntos)} archivo{'s' if len(adjuntos) != 1 else ''}: /pdf {n}" if contenido else
         f"📎 {len(adjuntos)} archivo{'s' if len(adjuntos) != 1 else ''}, en Qillqa") if adjuntos else "",
        "" if contenido else f.pie(_RESERVA),
        _enlace(ctx, n),
    )


_RESERVA = "En el chat no se muestran los datos de quien escribe ni el contenido del documento."


def _botones_de_ficha(x: dict, ctx: Contexto) -> list[Boton]:
    n = x["id"]
    botones = []
    if x.get("adjuntos") and reserva.ve_contenido(x, ctx):
        botones.append(Boton("📎 Ver el documento", f"/pdf {n}"))
    if x.get("estado") == "archivada":
        botones.append(Boton("↩️ Reabrir", f"/reabrir_recibido {n}"))
    else:
        botones += [Boton("🙋 Asignar", f"/asignar_recibido {n}"), Boton("🎯 Clasificar", f"/clasificar {n}")]
    return botones


_ALIAS_VER = ("mp_nacional_ver", "mp_region_ver", "mp_fisico_ver", "mp_congreso_ver", "mp_respuesta_ver",
              "mp_conocimiento_ver")


def _alias_de_la_region(*sufijos: str) -> tuple[str, ...]:
    """Los atajos del catálogo con el nombre de la región de la entidad («mp_<región>…»), que llega del entorno
    (`DEPARTAMENTO_DESPACHO`): nada de la entidad en el código. Sin región, ninguno."""
    try:
        from rimay.config import config

        region = re.sub(r"[^a-z0-9]+", "_", _plano(config.departamento_despacho).replace("ñ", "n")).strip("_")
    except Exception:  # noqa: BLE001 (sin configuración, sin estos atajos)
        return ()
    if not region or region == "region":
        return ()
    nombres = tuple(f"mp_{region}{s}" for s in sufijos)
    return nombres if all(len(x) <= 32 for x in nombres) else ()


@orden("recibido", "mesa", "Ficha de un recibido", ejemplo="128", temas=TEMAS,
       alias=_ALIAS_VER + _alias_de_la_region("_ver"))
async def _recibido(args: str, ctx: Contexto):
    """La ficha completa (materia, lugar, casos, acciones, notas, archivos) con botones para lo siguiente."""
    n, _ = _numero_y_resto(args)
    if n is None:
        return f.uso("/recibido", "128", "Escriba el número del recibido en Qillqa (el de la Mesa de Partes).")
    c = _mesa()
    try:
        completa = c.ficha_completa
    except AttributeError:   # Punku anterior al 2026-11-10: la ficha de siempre
        x = await c.ficha(n)
        return f.nada(f"No hay un recibido N.º {n} en la Mesa de Partes.") if x is None else _ficha_recibido(x, await _nombres(), ctx)
    x = await completa(n)
    if x is None:
        return f.nada(f"No hay un recibido N.º {n} en la Mesa de Partes.")
    return Respuesta(ficha_html(x, ctx), botones=_botones_de_ficha(x, ctx))


@orden("pdf", "mesa", "PDF de un recibido", ejemplo="128", menu=False, temas=TEMAS,
       frases=(rf"\b(?:pdf|archivo|documento|anexos?)\s+del\s+recibido\s+{_FRASE_N}(?P<arg>\d+)",))
async def _pdf(args: str, ctx: Contexto):
    n, _ = _numero_y_resto(args)
    if n is None and ctx.tema.startswith("herramientas-"):
        # «/pdf comprimir» en un tema de Tools es de la herramienta (integración del 2026-11-10): /pdf <n> sigue aquí.
        from rimay.ordenes_extra.herramientas import pdf_en_tools

        return await pdf_en_tools(args, ctx)
    if n is None:
        return f.uso("/pdf", "128", "Escriba el número del recibido cuyo documento quiere.")
    if ctx.usuario_id is None:
        return f.nada("Para recibir el documento, su Telegram debe estar vinculado a su cuenta de Qillqa (lo hace el administrador).")
    x = await _mesa().ficha_completa(n)
    if x is None:
        return f.nada(f"No hay un recibido N.º {n} en la Mesa de Partes.")
    if not reserva.ve_contenido(x, ctx):
        return Respuesta(f.armar(f.nada(f"Los archivos del recibido N.º {n} no se envían a un lugar compartido del chat: "
                                        "son de la atención ciudadana, de una denuncia o de una persona."), _enlace(ctx, n)),
                         botones=[Boton("📄 Ver la ficha", f"/recibido {n}")])
    archivos = [a for a in x.get("adjuntos") or [] if a.get("ruta")]
    if not archivos:
        return f.nada(f"El recibido N.º {n} no tiene su archivo en el archivo documental.")
    van = archivos[:5]
    adjuntos = [Adjunto(a.get("nombre") or f"recibido-{n}.pdf", ruta=a["ruta"],
                        tipo=mimetypes.guess_type(a.get("nombre") or a["ruta"])[0] or "application/octet-stream") for a in van]
    resto = len(archivos) - len(van)
    return Respuesta(f.armar(f.encabezado("📎", f"Recibido N.º {n}", f.corto(_asunto(x), 60)),
                             f.campo("Archivos", f"{len(van)}" + (f" de {len(archivos)}; el resto, en Qillqa" if resto else ""), "📂"),
                             _enlace(ctx, n)),
                     adjuntos=adjuntos, botones=[Boton("📄 Ver la ficha", f"/recibido {n}")])


class _SinCsvCompartido(Exception):
    """El CSV no se puede armar sin los datos personales: el texto de la excepción, para la persona."""


async def _csv(filtros: dict, orden_: str, ctx: Contexto) -> dict:
    """{total, nombre, contenido}: el CSV de la analítica. En «Mis notas», el de Punku tal cual. En un lugar compartido,
    sin lo reservado (`_reserva`): las filas de `exportar_filas` alineadas con las de `listar` (los dos salen del mismo
    listado, en el mismo orden), sin las que solo trajo la búsqueda por un dato personal y con el remitente, el cargo y
    el resumen vacíos en las reservadas."""
    c = _mesa()
    if reserva.privado(ctx):
        return await _tolerante(c.exportar_csv, filtros, orden=orden_)
    try:
        exportar_filas = c.exportar_filas
    except AttributeError:   # una Punku sin `exportar_filas`: no se puede quitar lo personal
        raise _SinCsvCompartido("El CSV con los datos de la ciudadanía no se envía a un lugar compartido del chat.") from None
    tabla = await _tolerante(exportar_filas, filtros, orden=orden_)
    filas = list((await _listar_punku(filtros, 5000, orden_)).get("items") or [])
    columnas, celdas = list(tabla.get("columnas") or []), list(tabla.get("filas") or [])
    i_registro = columnas.index("Registro") if "Registro" in columnas else None
    alineadas = len(filas) == len(celdas) and (i_registro is None or all(
        str(fila.get("registro") or "") == str(celda[i_registro] or "").lstrip("'") for fila, celda in zip(filas, celdas)))
    if not alineadas:   # el listado cambió entre las dos lecturas
        raise _SinCsvCompartido("Los recibidos cambiaron mientras se armaba el CSV: pídalo otra vez.")
    quedan = {id(x) for x in reserva.filtrar_filas(filas, filtros, ctx)}
    pares = [(x, celda) for x, celda in zip(filas, celdas) if id(x) in quedan]
    contenido = reserva.csv_sin_lo_personal(columnas, [celda for _, celda in pares],
                                            [not reserva.ve_contenido(x, ctx) for x, _ in pares])
    return {"total": len(pares), "nombre": f"mesa-de-partes-{hoy():%Y%m%d}.csv", "contenido": contenido}


@orden("recibidos_csv", "mesa", "Recibidos en CSV",
       ejemplo="estado=todos desde=01/11/2026", menu=False, temas=TEMAS,
       frases=("recibidos en csv", "exportar los recibidos", "exportar recibidos"))
async def _recibidos_csv(args: str, ctx: Contexto):
    if ctx.usuario_id is None:
        return f.nada("Para recibir el listado, su Telegram debe estar vinculado a su cuenta de Qillqa (lo hace el administrador).")
    filtros, orden_, descripcion = await filtros_de(args, ctx)
    try:
        r = await _csv(filtros, orden_, ctx)
    except _SinCsvCompartido as x:
        return f.armar(f.encabezado("📊", "Mesa de Partes · CSV", " · ".join(descripcion)), f.nada(str(x)),
                       f.pie("El listado completo se exporta en la Mesa de Partes de Qillqa."))
    if not int(r.get("total") or 0) and _texto_libre(args, filtros, "texto"):
        por_lugar = _por_lugar(filtros)
        r2 = await _csv(por_lugar, orden_, ctx)
        if int(r2.get("total") or 0):
            descripcion = _describir(por_lugar) + descripcion[len(_describir(filtros)):]
            r = r2
    total = int(r.get("total") or 0)
    if not total:
        return f.armar(f.encabezado("📊", "Mesa de Partes · CSV", " · ".join(descripcion)), f.nada("No hay recibidos con esos filtros."))
    plural = "recibido" if total == 1 else "recibidos"
    return Respuesta(f.armar(f.encabezado("📊", "Mesa de Partes · CSV", " · ".join(descripcion)),
                             f"{total} {plural}, con las 27 columnas de la analítica.",
                             f.pie("Se abre en Excel (separado por punto y coma).")),
                     adjuntos=[Adjunto(r.get("nombre") or "mesa-de-partes.csv", contenido=r["contenido"], tipo="text/csv")])


# --- casos y acciones -------------------------------------------------------------------------------------------

_CLAVES_CASOS = {"texto": "texto", "estado": "estado", "provincia": "provincia", "distrito": "distrito"}
_CLAVES_ACCION = {"plazo": "plazo", "responsable": "responsable", "para": "responsable", "tipo": "tipo"}


@orden("casos", "mesa", "Casos abiertos",
       ejemplo="agua", temas=TEMAS, frases=("casos abiertos", "casos de la mesa de partes"))
async def _casos(args: str, ctx: Contexto):
    libre, dichos = partir(args, _CLAVES_CASOS)
    filtros: dict = {}
    p = _plano(libre)
    if p in ("pendientes", "con pendientes"):
        filtros["pendientes"] = True
    elif p in ("todos", "todas"):
        filtros["estado"] = "todos"
    elif libre:
        filtros["texto"] = libre
    c = _mesa()
    for clave in ("provincia", "distrito"):
        if dichos.get(clave):
            filtros[clave] = dichos[clave]
    if dichos.get("estado"):
        filtros["estado"] = {"abiertos": "abiertos", "todos": "todos", "cerrados": "cerrado", "cerrado": "cerrado",
                             "en seguimiento": "en_seguimiento", "abierto": "abierto"}.get(_plano(dichos["estado"]), dichos["estado"])
    if dichos.get("texto"):
        filtros["texto"] = dichos["texto"]
    r = await c.casos(filtros, limite=POR_LISTA)
    total, items = int(r.get("total") or 0), list(r.get("items") or [])
    if not items:
        return f.armar(f.encabezado("🗂️", "Mesa de Partes · Casos"), f.nada("No hay casos con esos filtros."))
    ancho = f.ancho_de(x["id"] for x in items)
    filas = []
    for x in items:
        cifras = f"{x.get('n_documentos', 0)} doc."
        if x.get("n_pendientes"):
            cifras += f" · 📌 {x['n_pendientes']} pendiente{'s' if x['n_pendientes'] != 1 else ''}"
        detalle = " · ".join(q for q in (f"{x.get('tipo_etiqueta') or x.get('tipo') or ''} {x.get('clave') or ''}".strip(),
                                         f.corto(x.get("entidad"), 30), cifras) if q)
        filas.append(f.fila(x["id"], f.corto(x.get("titulo") or "Sin título", 60), detalle, ancho))
    mas = total - len(items)
    return f.armar(f.encabezado("🗂️", "Mesa de Partes · Casos", f"{total} caso{'s' if total != 1 else ''}"), "\n".join(filas),
                   f"<i>    … y {mas} más</i>" if mas > 0 else "",
                   f.pie("Una acción en un caso: /accion_caso <n.º del caso> <qué hay que hacer>"))


@orden("acciones", "mesa", "Acciones pendientes de los casos", ejemplo="mías", temas=TEMAS,
       frases=("acciones pendientes", "acciones de los casos"))
async def _acciones(args: str, ctx: Contexto):
    p = _plano(args)
    responsable = entrada = None
    titulo = "Acciones pendientes"
    if p in ("mias", "mis", "mias pendientes", "yo"):
        if ctx.usuario_id is None:
            return f.nada("Para ver las suyas, su Telegram debe estar vinculado a su cuenta de Qillqa (lo hace el administrador).")
        responsable, titulo = ctx.usuario_id, "Sus acciones pendientes"
    elif p:
        n, _ = _numero_y_resto(args)
        if n is None:
            return f.uso("/acciones", "mías", "Sin nada, todas; «mías», las suyas; un número, las de los casos de ese recibido.")
        entrada, titulo = n, f"Acciones del recibido N.º {n}"
    r = await _mesa().acciones_pendientes(responsable_id=responsable, entrada_id=entrada, limite=POR_LISTA)
    total, items = int(r.get("total") or 0), list(r.get("items") or [])
    if not items:
        return f.armar(f.encabezado("📌", titulo), f.nada("No hay acciones pendientes."))
    marcas = [f.fecha(a.get("plazo"))[:5] if a.get("plazo") else "s/f" for a in items]
    ancho = f.ancho_de(marcas)
    filas = []
    for a, marca in zip(items, marcas):
        d = _dias_a(a.get("plazo"))
        cuando = f"{_semaforo(d)} {f.relativo(d)}" if d is not None else ""
        caso = f"{a.get('caso_tipo_etiqueta') or ''} {a.get('caso_clave') or ''}".strip()
        filas.append(f.fila(marca, f.corto(a.get("descripcion"), 64),
                            " · ".join(q for q in (caso, a.get("responsable") or "sin responsable", cuando) if q), ancho))
    mas = total - len(items)
    return f.armar(f.encabezado("📌", titulo, f"{total} pendiente{'s' if total != 1 else ''}"), "\n".join(filas),
                   f"<i>    … y {mas} más</i>" if mas > 0 else "",
                   f.pie("Nueva acción: /accion_caso <n.º del caso> <qué hay que hacer>"))


# --- las escrituras (con confirmación) -------------------------------------------------------------------------------

async def _ficha_para_cambiar(args: str, orden_: str, ejemplo: str, explicacion: str):
    """(número, ficha, lo que sigue al número) o la respuesta que dice qué falta."""
    n, resto = _numero_y_resto(args)
    if n is None:
        return None, f.uso(orden_, ejemplo, explicacion), ""
    x = await _ficha(_mesa(), n)
    if x is None:
        return None, f.nada(f"No hay un recibido N.º {n} en la Mesa de Partes."), ""
    return n, x, resto


def _quien_es(x: dict, ctx: Contexto) -> str:
    quien = reserva.remitente(x, ctx)
    return f"<b>N.º {x['id']}</b> · {f.e(_asunto(x, 70))}" + (f"\n<i>{f.e(f.corto(quien, 60))}</i>" if quien else "")


def _resumen(cabeza: str, *resto: str) -> str:
    """Lo que se va a hacer, compacto para el celular: la cabeza, los datos uno debajo de otro y la nota final."""
    lineas = [b for b in resto if b]
    pies = [b for b in lineas if b.startswith("<i>") and b.endswith("</i>")]
    return f.armar(cabeza, "\n".join(b for b in lineas if b not in pies), *pies)


def _hecho(texto: str, x: dict) -> Respuesta:
    return Respuesta(f.armar(f"✅ {texto}", f.campo("Estado", x.get("etiqueta_estado") or ETIQUETA_ESTADO.get(x.get("estado"), ""))),
                     botones=[Boton("📄 Ver la ficha", f"/recibido {x.get('id')}")])


async def _aplicar_asignar(datos: dict, ctx: Contexto):
    x = await _mesa().asignar_responsable(datos["numero"], datos["responsable_id"], usuario_id=ctx.usuario_id)
    if datos["responsable_id"] is None:
        return _hecho(f"El recibido <b>N.º {x['id']}</b> quedó sin responsable.", x)
    return _hecho(f"Recibido <b>N.º {x['id']}</b> a cargo de <b>{f.e(x.get('responsable') or datos.get('nombre'))}</b>.", x)


@orden("asignar_recibido", "mesa", "Asignar un recibido", ejemplo="128 Rosa", menu=False,
       temas=TEMAS, escribe=True, aplicar=_aplicar_asignar,
       alias=("mp_nacional_derivar", "mp_region_derivar", "mp_congreso_derivar", "mp_fisico_derivar", "derivar_recibido")
       + _alias_de_la_region("_derivar"),
       frases=(rf"\b(?:asigna|asignar|deriva|derivar)\s+el\s+recibido\s+{_FRASE_N}(?P<arg>\d+\s+(?:a\s+)?\S.*)",))
async def _asignar(args: str, ctx: Contexto):
    n, x, resto = await _ficha_para_cambiar(args, "/asignar_recibido", "128 Rosa",
                                            "Diga el número del recibido y a quién se lo asigna (su nombre o @usuario; «sin» lo deja sin responsable).")
    if n is None:
        return x
    resto = re.sub(r"^(?:a|para)\s+", "", resto, flags=re.I).strip()
    actual = x.get("responsable") or ""
    if not resto:
        return _opciones_de_personas(f"¿A quién se asigna el recibido N.º {n}?", await _equipo(), f"/asignar_recibido {n}")
    if _plano(resto) in _SIN:
        if not x.get("responsable_id"):
            return f.nada("El recibido no tiene responsable que quitar.")
        return Confirmar(_resumen(f"Dejar sin responsable el recibido {_quien_es(x, ctx)}", f.campo("Responsable hoy", actual, "🙋")),
                         {"numero": n, "responsable_id": None, "nombre": ""})
    halladas = await personas(resto, ctx)
    if not halladas:
        raise ValueError(f"No hay en el equipo una cuenta activa que coincida con «{resto}».")
    if len(halladas) > 1:
        return _opciones_de_personas(f"«{resto}» puede ser más de una persona", halladas, f"/asignar_recibido {n}")
    p = halladas[0]
    if p.get("id") == x.get("responsable_id"):
        return f.nada(f"{_nombre(p)} ya es la responsable del recibido N.º {n}.")
    return Confirmar(
        _resumen(f"Asignar el recibido {_quien_es(x, ctx)}", f.campo("A cargo de", _nombre(p), "🙋"),
                f.campo("Responsable hoy", actual or "Sin responsable", "↪️"),
                f.pie("Si era nuevo pasa a «En atención», y a la persona le llega el aviso.")),
        {"numero": n, "responsable_id": int(p["id"]), "nombre": _nombre(p)})


async def _aplicar_clasificar(datos: dict, ctx: Contexto):
    x = await _mesa().clasificar_atencion(datos["numero"], datos["atencion"], usuario_id=ctx.usuario_id)
    return _hecho(f"Recibido <b>N.º {x['id']}</b> clasificado: <b>{f.e(x.get('etiqueta_atencion') or datos.get('etiqueta'))}</b>.", x)


@orden("clasificar", "mesa", "Clasificar la atención de un recibido",
       ejemplo="128 conocimiento", menu=False, temas=TEMAS, escribe=True, aplicar=_aplicar_clasificar,
       alias=("clasificar_recibido",))
async def _clasificar(args: str, ctx: Contexto):
    n, x, resto = await _ficha_para_cambiar(args, "/clasificar", "128 conocimiento",
                                            "Diga el número del recibido y su atención (responder, agendar, emitir opinión, interceder o para conocimiento).")
    if n is None:
        return x
    atenciones = (await _mesa().vocabulario()).get("atenciones") or {}
    if not resto:
        botones = [Boton(f.corto(etiqueta, 24), f"/clasificar {n} {clave}") for clave, etiqueta in atenciones.items()]
        return Respuesta(f.armar(f"🎯 <b>¿Cómo se atiende el recibido N.º {n}?</b>",
                                 f.campo("Hoy", x.get("etiqueta_atencion")), f.pie("Toque una opción.")), botones=botones)
    clave = _desde_vocabulario(resto, atenciones, "El tipo de atención")
    etiqueta = atenciones.get(clave, clave)
    if clave == x.get("atencion"):
        return f.nada(f"El recibido N.º {n} ya está como «{etiqueta}».")
    return Confirmar(_resumen(f"Clasificar el recibido {_quien_es(x, ctx)}", f.campo("Atención", etiqueta, "🎯"),
                             f.campo("Hoy", x.get("etiqueta_atencion"), "↪️"),
                             f.pie("Queda como decidido por una persona.")),
                     {"numero": n, "atencion": clave, "etiqueta": etiqueta})


async def _aplicar_plazo(datos: dict, ctx: Contexto):
    x = await _mesa().cambiar_plazo(datos["numero"], datos["plazo"], usuario_id=ctx.usuario_id)
    if datos["plazo"] is None:
        return _hecho(f"El recibido <b>N.º {x['id']}</b> quedó sin plazo.", x)
    return _hecho(f"Plazo del recibido <b>N.º {x['id']}</b>: <b>{f.e(_plazo(x.get('plazo') or datos['plazo']))}</b>.", x)


@orden("plazo_recibido", "mesa", "Cambiar el plazo de un recibido", ejemplo="128 15/11/2026", menu=False,
       temas=TEMAS, escribe=True, aplicar=_aplicar_plazo)
async def _plazo_recibido(args: str, ctx: Contexto):
    n, x, resto = await _ficha_para_cambiar(args, "/plazo_recibido", "128 15/11/2026",
                                            "Diga el número del recibido y la fecha del plazo («sin» lo quita).")
    if n is None:
        return x
    if not resto:
        return f.uso("/plazo_recibido", f"{n} 15/11/2026", "Falta la fecha del plazo («sin» lo quita).")
    actual = _plazo(x.get("plazo"), bool(x.get("abierta"))) or "Sin plazo"
    if _plano(resto) in _SIN:
        if not x.get("plazo"):
            return f.nada("El recibido no tiene plazo que quitar.")
        return Confirmar(_resumen(f"Quitar el plazo del recibido {_quien_es(x, ctx)}", f.campo("Plazo hoy", actual, "↪️")),
                         {"numero": n, "plazo": None})
    nuevo = _fecha_iso(resto, "El plazo")
    if nuevo == str(x.get("plazo") or "")[:10]:
        return f.nada(f"El recibido N.º {n} ya tiene ese plazo.")
    aviso = "⚠️ Esa fecha ya pasó: quedará vencido." if date.fromisoformat(nuevo) < hoy() else ""
    return Confirmar(_resumen(f"Cambiar el plazo del recibido {_quien_es(x, ctx)}", f.campo("Plazo nuevo", _plazo(nuevo), "⏳"),
                             f.campo("Plazo hoy", actual, "↪️"), aviso, f.pie("Si vence, vuelve a avisar.")),
                     {"numero": n, "plazo": nuevo})


async def _aplicar_materia(datos: dict, ctx: Contexto):
    x = await _mesa().cambiar_materia(datos["numero"], datos["materia"], usuario_id=ctx.usuario_id)
    if datos["materia"] is None:
        return _hecho(f"El recibido <b>N.º {x['id']}</b> quedó sin materia.", x)
    return _hecho(f"Materia del recibido <b>N.º {x['id']}</b>: <b>{f.e(x.get('etiqueta_materia') or datos.get('etiqueta'))}</b>.", x)


@orden("materia", "mesa", "Cambiar la materia de un recibido", ejemplo="128 obra pública",
       menu=False, temas=TEMAS, escribe=True, aplicar=_aplicar_materia, alias=("materia_recibido",))
async def _materia(args: str, ctx: Contexto):
    n, x, resto = await _ficha_para_cambiar(args, "/materia", "128 obra pública",
                                            "Diga el número del recibido y su materia («sin» la quita).")
    if n is None:
        return x
    materias = (await _mesa().vocabulario()).get("materias") or {}
    if not resto:
        return f.armar(f.uso("/materia", f"{n} {next(iter(materias.values()), 'obra pública')}", "Falta la materia."),
                       f.seccion("Materias", [f.e(f.corto(", ".join(materias.values()), 900))]))
    if _plano(resto) in _SIN:
        if not x.get("tipo_documental"):
            return f.nada("El recibido no tiene materia que quitar.")
        return Confirmar(_resumen(f"Quitar la materia del recibido {_quien_es(x, ctx)}", f.campo("Materia hoy", x.get("etiqueta_materia"), "↪️")),
                         {"numero": n, "materia": None, "etiqueta": ""})
    p = _plano(resto)
    exactas = [k for k, v in materias.items() if p in (_plano(k), _plano(v), _plano(k).replace("_", " "))]
    candidatas = exactas or [k for k, v in materias.items() if p in _plano(v) or p in _plano(k).replace("_", " ")]
    if not candidatas:
        raise ValueError(f"La materia «{resto}» no existe. Use /materia {n} para ver las materias.")
    if len(candidatas) > 1:
        botones = [Boton(f.corto(materias[k], 24), f"/materia {n} {k}") for k in candidatas[:8] if len(f"/materia {n} {k}".encode()) <= 60]
        return Respuesta(f.armar(f"🏷️ <b>«{f.e(resto)}» puede ser más de una materia</b>",
                                 "\n".join(f"• {f.e(materias[k])}" for k in candidatas[:8]), f.pie("Toque la que corresponde.")),
                         botones=botones)
    clave = candidatas[0]
    if clave == x.get("tipo_documental"):
        return f.nada(f"El recibido N.º {n} ya tiene la materia «{materias[clave]}».")
    return Confirmar(_resumen(f"Cambiar la materia del recibido {_quien_es(x, ctx)}", f.campo("Materia", materias[clave], "🏷️"),
                             f.campo("Hoy", x.get("etiqueta_materia") or "Sin materia", "↪️")),
                     {"numero": n, "materia": clave, "etiqueta": materias[clave]})


async def _aplicar_nota(datos: dict, ctx: Contexto):
    x = await _mesa().anotar(datos["numero"], datos["texto"], usuario_id=ctx.usuario_id)
    return _hecho(f"Nota añadida al recibido <b>N.º {x['id']}</b>.", x)


@orden("nota_recibido", "mesa", "Anotar en un recibido", ejemplo="128 Se llamó a la entidad",
       menu=False, temas=TEMAS, escribe=True, aplicar=_aplicar_nota, alias=("anotar_recibido",))
async def _nota(args: str, ctx: Contexto):
    n, x, resto = await _ficha_para_cambiar(args, "/nota_recibido", "128 Se llamó a la entidad",
                                            "Diga el número del recibido y la nota.")
    if n is None:
        return x
    texto = " ".join(resto.split())
    if not texto:
        return f.uso("/nota_recibido", f"{n} Se llamó a la entidad", "Falta la nota.")
    if len(texto) > 2000:
        raise ValueError("La nota es muy larga: 2000 caracteres como mucho.")
    return Confirmar(_resumen(f"Añadir una nota al recibido {_quien_es(x, ctx)}", f"📝 «{f.e(texto)}»",
                             f.pie("Queda al final de sus notas, con la fecha y su nombre.")),
                     {"numero": n, "texto": texto})


async def _aplicar_archivar(datos: dict, ctx: Contexto):
    x = await _mesa().archivar(datos["numero"], usuario_id=ctx.usuario_id, motivo=datos.get("motivo") or "")
    return _hecho(f"Recibido <b>N.º {x['id']}</b> archivado. Se reabre con /reabrir_recibido {x['id']}.", x)


@orden("archivar_recibido", "mesa", "Archivar un recibido", ejemplo="128 Duplicado",
       menu=False, temas=TEMAS, escribe=True, aplicar=_aplicar_archivar, alias=("mp_conocimiento_archivar",),
       frases=(rf"\barchiva(?:r)?\s+el\s+recibido\s+{_FRASE_N}(?P<arg>\d+.*)",))
async def _archivar(args: str, ctx: Contexto):
    n, x, motivo = await _ficha_para_cambiar(args, "/archivar_recibido", "128 Para conocimiento, sin pedido",
                                             "Diga el número del recibido y, si quiere, el motivo (queda en sus notas).")
    if n is None:
        return x
    if x.get("estado") == "archivada":
        return f.nada(f"El recibido N.º {n} ya está archivado.")
    motivo = " ".join(motivo.split())
    pide = x.get("atencion") not in ("conocimiento", None, "") and not x.get("respuesta_documento_id")
    return Confirmar(
        _resumen(f"Archivar el recibido {_quien_es(x, ctx)}", f.campo("Motivo (interno)", motivo, "🗒️"),
                f"⚠️ Pide «{f.e(x.get('etiqueta_atencion') or x.get('atencion'))}» y no tiene respuesta." if pide else "",
                "🌐 Su remitente sigue el trámite en la mesa virtual: verá que se archivó, sin el motivo." if x.get("seguimiento_publico") else "",
                f.pie(f"No se borra nada: se reabre con /reabrir_recibido {n}.")),
        {"numero": n, "motivo": motivo})


async def _aplicar_reabrir(datos: dict, ctx: Contexto):
    x = await _mesa().reabrir(datos["numero"], usuario_id=ctx.usuario_id)
    return _hecho(f"Recibido <b>N.º {x['id']}</b> reabierto.", x)


@orden("reabrir_recibido", "mesa", "Reabrir un recibido", ejemplo="128", menu=False, temas=TEMAS,
       escribe=True, aplicar=_aplicar_reabrir, alias=("mp_conocimiento_recuperar",),
       frases=(rf"\b(?:reabre|reabrir|recupera|recuperar)\s+el\s+recibido\s+{_FRASE_N}(?P<arg>\d+)",))
async def _reabrir(args: str, ctx: Contexto):
    n, x, _ = await _ficha_para_cambiar(args, "/reabrir_recibido", "128", "Diga el número del recibido archivado.")
    if n is None:
        return x
    if x.get("estado") != "archivada":
        return f.nada(f"El recibido N.º {n} no está archivado: no hay nada que reabrir.")
    return Confirmar(_resumen(f"Reabrir el recibido {_quien_es(x, ctx)}",
                             f.pie("Vuelve a «En atención» si tiene responsable o respuesta; si no, a «Nueva».")),
                     {"numero": n})


async def _aplicar_accion(datos: dict, ctx: Contexto):
    a = await _mesa().registrar_accion(datos["caso"], datos["texto"], usuario_id=ctx.usuario_id, tipo=datos.get("tipo") or "accion",
                                       plazo=datos.get("plazo") or "", responsable_id=datos.get("responsable_id"))
    caso = f"{a.get('caso_clave') or ''} {f.corto(a.get('caso_titulo'), 50)}".strip()
    return f.armar(f"✅ Acción registrada en el caso <b>{f.e(caso or datos['caso'])}</b>.",
                   f.campo("Plazo", _plazo(a.get("plazo")) if a.get("plazo") else ""), f.pie("Las pendientes: /acciones"))


@orden("accion_caso", "mesa", "Registrar una acción en un caso",
       ejemplo="12 Reiterar el pedido plazo=20/11/2026", menu=False, temas=TEMAS, escribe=True, aplicar=_aplicar_accion)
async def _accion_caso(args: str, ctx: Contexto):
    caso_id, resto = _numero_y_resto(args)
    if caso_id is None:
        return f.uso("/accion_caso", "12 Reiterar el pedido plazo=20/11/2026",
                     "Diga el número del caso (sale en /casos y en la ficha del recibido) y qué hay que hacer.")
    libre, dichos = partir(resto, _CLAVES_ACCION)
    texto = " ".join(libre.split())
    if not texto:
        return f.uso("/accion_caso", f"{caso_id} Reiterar el pedido", "Falta qué hay que hacer.")
    c = _mesa()
    casos = (await c.casos({"estado": "todos"}, limite=5000)).get("items") or []
    caso = next((x for x in casos if x.get("id") == caso_id), None)
    if caso is None:
        return f.nada(f"No hay un caso N.º {caso_id}. Los casos salen en /casos.")
    datos: dict = {"caso": caso_id, "texto": texto, "plazo": "", "responsable_id": None, "tipo": "accion"}
    resumen = [f"Registrar una acción en el caso <b>{f.e(caso.get('tipo_etiqueta') or '')} {f.e(caso.get('clave') or '')}</b>"
               f" · {f.e(f.corto(caso.get('titulo'), 60))}", f"📌 «{f.e(texto)}»"]
    if dichos.get("tipo"):
        tipos = (await c.vocabulario()).get("tipos_accion") or {}
        datos["tipo"] = _desde_vocabulario(dichos["tipo"], tipos, "El tipo de acción")
        resumen.append(f.campo("Tipo", tipos.get(datos["tipo"]), "🏷️"))
    if dichos.get("plazo"):
        datos["plazo"] = _fecha_iso(dichos["plazo"], "El plazo")
        resumen.append(f.campo("Plazo", _plazo(datos["plazo"]), "⏳"))
    if dichos.get("responsable"):
        halladas = await personas(dichos["responsable"], ctx)
        if len(halladas) != 1:
            nombres = ", ".join(f"@{c_.get('usuario')}" for c_ in halladas[:6])
            raise ValueError(f"«{dichos['responsable']}» puede ser {nombres}: dígalo con su @usuario." if halladas
                             else f"No hay en el equipo una cuenta activa que coincida con «{dichos['responsable']}».")
        datos["responsable_id"] = int(halladas[0]["id"])
        resumen.append(f.campo("A cargo de", _nombre(halladas[0]), "🙋"))
    resumen.append(f.pie("Queda pendiente en el caso" + (", y a la persona le llega el aviso." if datos["responsable_id"] else ".")))
    return Confirmar(_resumen(*resumen), datos)


# --- registrar: por el archivo, no por una orden -------------------------------------------------------------------

@orden("registrar_recibido", "mesa", "Cómo registrar un recibido", menu=False, temas=TEMAS,
       alias=("mp_nacional_registrar", "mp_region_registrar", "mp_fisico_registrar", "mp_congreso_registrar")
       + _alias_de_la_region("_registrar"))
async def _registrar(_args: str, ctx: Contexto):
    """Un recibido entra por su archivo: el chat ya lo registra (Telegram, con la cuenta vinculada) o lo ofrece (la web)."""
    return f.armar(
        f.encabezado("📥", "Registrar un recibido"),
        "Envíe el archivo del documento (PDF, Word o una foto) a este tema:",
        "• <b>En Telegram</b>, con su cuenta vinculada, se registra solo en la Mesa de Partes con su ficha automática.\n"
        "• <b>En el chat de Qillqa</b>, el mensaje ofrece «Registrar».",
        f.pie("Después revise la ficha con /recibido <n.º> y asígnela con /asignar_recibido."),
    )


_SI = ("si", "sí", "s", "impreso", "fisico", "fisica", "en fisico")
_NO = ("no", "n", "digital", "virtual")


@orden("impreso", "mesa", "¿Se recibió impreso?", ejemplo="128 si", menu=False)
async def _impreso(args: str, ctx: Contexto):
    """La respuesta a «¿Se recibió impreso?» que el chat pregunta al registrar un recibido que parece escaneo (la usan
    los botones Sí y No de la web): solo quien lo registró o un administrador, una vez (`rimay/impreso.py`)."""
    from rimay import impreso

    n, resto = _numero_y_resto(args)
    p = _plano(resto)
    if n is None or p not in (*_SI, *_NO):
        return f.uso("/impreso", "128 si", "El número del recibido y si llegó impreso: si o no.")
    try:
        texto, abierta = await impreso.responder(n, p in _SI, ctx.usuario_id, ctx.es_admin)
    except impreso.NoProcede as x:
        return f.nada(str(x))
    await impreso.quitar_de_la_web(abierta)
    return f.e(texto)


# --- los atajos del catálogo: la misma lista con el filtro de su tema ------------------------------------------------

def _variante(nombre: str, descripcion: str, preset: dict, titulo: str, alias: tuple[str, ...] = (),
              libre_es: str = "texto"):
    @orden(nombre, "mesa", descripcion, alias=alias, menu=False)
    async def _lista_del_tema(args: str, ctx: Contexto):
        return await lista(args, ctx, preset=preset, titulo=titulo, libre_es=libre_es)
    return _lista_del_tema


# Lo que el catálogo documenta tras cada atajo: [estado] en la lista del origen, [responsable] en sus «_pendientes»,
# [provincia] o [distrito] en los de la región, [desde] [hasta] (fechas de recepción) en los de lo atendido. El estado
# y las fechas sueltas se reconocen en cualquier lista (`_pelar`); la persona, solo donde el catálogo la pide.
_NAC, _REG, _FIS, _CON = ({"tema_chat": t} for t in ORIGENES)
_variante("mp_nacional", "Recibidos nacionales",
          _NAC, "Nacional")
_variante("mp_nacional_pendientes", "Nacionales por atender",
          _NAC, "Nacional", libre_es="responsable")
_variante("mp_region", "Recibidos de la región",
          _REG, "Región", alias=("mp_region_pendientes",) + _alias_de_la_region("", "_pendientes"), libre_es="lugar")
_variante("mp_fisico", "Recibidos en físico", _FIS, "En físico")
_variante("mp_fisico_pendientes", "Físicos por atender", _FIS, "En físico",
          libre_es="responsable")
_variante("mp_congreso", "Recibidos internos (Congreso)",
          _CON, "Internos (Congreso)")
_variante("mp_congreso_pendientes", "Internos (Congreso) por atender", _CON,
          "Internos (Congreso)", libre_es="responsable")
_variante("mp_respondidos", "Recibidos respondidos",
          {"estado": "respondida"}, "Respondidos")
_variante("mp_agendados", "Recibidos para agendar",
          {"atencion": "agendar"}, "Agendados")
_variante("mp_agendado_pendientes", "Para agendar por atender",
          {"atencion": "agendar"}, "Agendados", libre_es="responsable")
_variante("mp_conocimiento", "Recibidos para conocimiento",
          {"estado": "archivada", "atencion": "conocimiento"}, "Para conocimiento")


# --- /buscar ------------------------------------------------------------------------------------------------------

@buscador("Recibidos", "mesa")
async def _buscar_recibidos(q: str, ctx: Contexto) -> list[tuple[str, str]]:
    r = await listar({"texto": q}, ctx, 5)
    return [(f"N.º {x['id']} · {f.e(_asunto(x, 60))}\n      <i>{f.e(f.corto(reserva.remitente(x, ctx, 'entidad'), 50))} · "
             f"{f.e(x.get('estado_etiqueta') or ETIQUETA_ESTADO.get(x.get('estado'), ''))}</i>", f"/recibido {x['id']}")
            for x in r.get("items") or []]


# --- vincular un recibido con un documento propio (2026-11-12, `recibidos.v1.vincular_documento`) -------------------
# Dos sentidos, dos órdenes, para que nunca se confundan: el recibido RESPONDE a un documento nuestro («respondido»: su
# «Responde a nuestro documento») o un documento nuestro ATIENDE el recibido («responde»: su «Vincular un documento», y
# el estado del recibido sigue al del oficio). Es el mismo servicio que la ficha de la Mesa de Partes.

_SENTIDO = {"respondido": ("Responde a", "responde a nuestro"), "responde": ("Lo atiende", "queda atendido por")}
_DOC = "Gestión documental"


async def _documento_propio(texto: str, ctx: Contexto) -> dict | Respuesta:
    """El documento propio que se escribió («#245», «OF-0204», «OF-204-2026»), lo que esa cuenta ve, o la respuesta
    que pide elegir o dice que no está. Por su #número, la ficha; por su código, `por_codigo` de «documentos.v1»."""
    c = contrato("documentos.v1", _DOC)
    t = (texto or "").strip()
    m = re.fullmatch(r"#\s*(\d+)", t)
    if m:
        try:
            d = await c.ficha_completa(int(m.group(1)), usuario_id=ctx.usuario_id)
        except ValueError:
            return f.nada(f"No hay un documento propio #{m.group(1)} que usted pueda ver.")
        return {"id": d["id"], "corta": d.get("corta") or d.get("vigente") or f"Documento {d['id']}", "asunto": d.get("asunto")}
    if not tiene(c, "por_codigo"):
        return f.nada("Escriba el documento con su #número (lo muestra /documento): esta versión de Gestión documental "
                      "todavía no lo busca por su código.")
    hallados = list((await c.por_codigo(t, usuario_id=ctx.usuario_id, limite=8)).get("documentos") or [])
    if not hallados:
        return f.nada(f"No encontré un documento propio «{t}».")
    if len(hallados) > 1:
        return Respuesta(f.armar(f"📑 <b>«{f.e(t)}» puede ser más de un documento</b>",
                                 "\n".join(f"• <b>{f.e(d.get('corta') or d['id'])}</b> · {f.e(f.corto(d.get('asunto'), 60))}"
                                           for d in hallados),
                                 f.pie("Repita la orden con el #número del que corresponde.")))
    return hallados[0]


async def _aplicar_vincular(datos: dict, ctx: Contexto):
    x = await _mesa().vincular_documento(datos["numero"], datos["documento_id"], datos["vinculo"], usuario_id=ctx.usuario_id)
    verbo = _SENTIDO[datos["vinculo"]][1]
    return _hecho(f"El recibido <b>N.º {datos['numero']}</b> {verbo} <b>{f.e(datos['corta'])}</b>.", {**x, "id": datos["numero"]})


async def _vincular(args: str, ctx: Contexto, vinculo: str, orden_: str):
    if ctx.usuario_id is None:
        return f.nada("Para vincular hace falta su cuenta de Qillqa vinculada (la vincula el administrador).")
    if not tiene(_mesa(), "vincular_documento"):
        return f.nada("Esta versión de la Mesa de Partes todavía no vincula desde el chat: hágalo en la ficha del recibido.")
    n, x, resto = await _ficha_para_cambiar(args, f"/{orden_}", "128 OF-0204",
                                            "Diga el número del recibido y el documento propio (su código o su #número).")
    if n is None:
        return x
    if not resto:
        return f.uso(f"/{orden_}", f"{n} OF-0204", "Falta el documento propio (su código o su #número).")
    try:
        d = await _documento_propio(resto, ctx)
    except ModuloAusente:
        return f.nada("Gestión documental no está encendida: no hay documentos propios que vincular.")
    if isinstance(d, (Respuesta, str)):
        return d
    rotulo, _ = _SENTIDO[vinculo]
    return Confirmar(_resumen(f"Vincular el recibido {_quien_es(x, ctx)}",
                              f.campo(rotulo, f"{d.get('corta') or d['id']} · {f.corto(d.get('asunto'), 60)}", "📑"),
                              f.pie("Se registra en la Mesa de Partes como en su ficha.")),
                     {"numero": n, "documento_id": int(d["id"]), "vinculo": vinculo, "corta": str(d.get("corta") or d["id"])})


@orden("vincular_respuesta", "mesa", "El recibido responde a un documento nuestro", ejemplo="128 OF-0204",
       menu=False, temas=TEMAS, escribe=True, aplicar=_aplicar_vincular, alias=("responde_a",))
async def _vincular_respuesta(args: str, ctx: Contexto):
    return await _vincular(args, ctx, "respondido", "vincular_respuesta")


@orden("vincular_atencion", "mesa", "Un documento nuestro atiende el recibido", ejemplo="128 OF-0204",
       menu=False, temas=TEMAS, escribe=True, aplicar=_aplicar_vincular, alias=("atendido_por",))
async def _vincular_atencion(args: str, ctx: Contexto):
    return await _vincular(args, ctx, "responde", "vincular_atencion")
