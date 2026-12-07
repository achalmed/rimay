"""Las órdenes del Equipo (2026-11-10): quiénes somos, lo que tiene abierto cada uno, el Directorio con su búsqueda
rica, los avisos a todos y lo que Qillqa cuenta de sí misma (novedades y manual de uso). El resumen del día (`/resumen`)
y la versión (`/version`) son del grupo `general` (órdenes globales): aquí no se repiten.

Viven en los temas de la sección Equipo (`general`, `coordinacion`, `directorio`, `qillqa-novedades`). Todo llega por
contrato, sin importar a Qillqa:

- «identidad.v1»: las cuentas del equipo (`cuentas`), con nombre y cargo. La ficha trae también el DNI: aquí no se
  muestra nunca, ni el nombre de usuario;
- «directorio.v1»: `buscar_personas`, `buscar_instituciones`, `institucion`, `fichas` y `contactos` (la búsqueda de la
  pantalla de Contactos), y `crear_persona` y `editar_persona` (2026-11-12), con las validaciones de la web, para
  `/contacto_agregar` y `/contacto_actualizar`. Con un Qillqa sin ellas, las dos órdenes dicen que llegan con la próxima
  actualización y llevan a Contactos;
- «plataforma.v1»: `anuncios`, `publicar_anuncio`, `novedades` y `manual`;
- y para lo de cada uno, «tareas.v1» (`tareas_de`) y «recibidos.v1» (`todas`). Si uno falta, su parte lo dice y la
  otra sale igual.

Del Directorio, el celular y el correo alterno no salen en los temas del chat (los lee todo el grupo): solo en «Mis
notas» y con cuenta vinculada (`_ve_lo_personal`). `/responsable` ordena los cargos directivos tal como se registraron: el
Directorio no marca quién dirige una institución, y la orden no lo afirma.

Tres órdenes escriben, todas con confirmación: `/aviso <texto>` (solo quien administra; el aviso se muestra en las
pantallas de Qillqa y sale en el tema General, nunca en los demás temas), `/contacto_agregar` y `/contacto_actualizar`
(quien es del equipo; la ficha se valida y se simula antes del «sí», y la edición cambia solo lo que se escribe). En su
resumen y su respuesta, el celular y el correo alterno tampoco se repiten en los temas.
"""

from __future__ import annotations

import logging
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

from rimay import ordenes_formato as f
from rimay.intenciones import plano
from rimay.ordenes import (Boton, Confirmar, Contexto, ModuloAusente, Respuesta, buscador, capacidad, contrato, modulo,
                           orden, tiene)

log = logging.getLogger("qillqa.telegram")

ZONA = "America/Lima"

# Los temas de la sección Equipo (claves de `chat.ORDEN_TEMAS`).
_GENERAL = ("general",)
_COORDINACION = ("coordinacion",)
_DIRECTORIO = ("directorio",)
_NOVEDADES = ("qillqa-novedades",)

_CUENTAS = "La lista de cuentas de Qillqa"
_DIR = "El Directorio"
_PLATAFORMA = "La información de Qillqa"

# Un aviso a todos: el tope del servicio de avisos de Qillqa (`anuncios.LARGO_MAXIMO`) y sus horas posibles.
LARGO_AVISO = 300
HORAS_AVISO = 24
MAX_HORAS_AVISO = 168

modulo("equipo", "👥", "Equipo y Qillqa",
       "Quiénes somos, el día de la entidad, lo que tiene cada uno, los avisos a todos y las novedades y el manual de Qillqa.")


def hoy() -> date:
    return datetime.now(ZoneInfo(ZONA)).date()


def _funcion(c, nombre: str, legible: str):
    """La función `nombre` del contrato, o `CapacidadAusente` si esta instalación aún no la ofrece (un Qillqa sin
    actualizar): el motor contesta que llega con la próxima actualización, nunca con una traza."""
    return capacidad(c, nombre, legible)


def _enlace(ctx: Contexto, ruta: str, texto: str = "Abrir en Qillqa") -> str:
    return f'<a href="{f.e(ctx.base + ruta)}">{f.e(texto)}</a>' if ctx.base and ruta else ""


def _boton(etiqueta: str, orden_: str) -> Boton | None:
    """Un atajo, solo si cabe en el botón (60 bytes la orden)."""
    return Boton(etiqueta[:24], orden_) if len(orden_.encode()) <= 60 else None


def _botones(*pares) -> list[Boton]:
    return [b for b in (_boton(e, o) for e, o in pares) if b is not None]


def _numero_solo(args: str) -> int | None:
    t = (args or "").strip()
    return int(t) if t.isdigit() else None


# --- quiénes somos -------------------------------------------------------------------------------------------------

def _nombre(cuenta: dict) -> str:
    return cuenta.get("nombre") or cuenta.get("nombre_completo") or cuenta.get("usuario") or ""


def _del_equipo(cuenta: dict) -> bool:
    """Una cuenta activa que no es de invitado (con el Qillqa de antes, sin `es_invitado`, basta el rol)."""
    return bool(cuenta.get("activo")) and cuenta.get("rol") != "invitado" and not cuenta.get("es_invitado")


async def _equipo_activo() -> list[dict]:
    cuentas = await _funcion(contrato("identidad.v1", _CUENTAS), "cuentas", _CUENTAS)()
    return sorted((c for c in cuentas or [] if _del_equipo(c)), key=lambda c: plano(_nombre(c)))


@orden("equipo", "equipo", "El equipo y sus cargos", temas=_GENERAL + _COORDINACION,
       # «quién es quién» va anclada: como palabras clave se reducía a {quien, es} y se llevaba toda «¿Quién es …?».
       frases=("integrantes del equipo", "quienes somos", r"^\W*quien es quien\W*$", "miembros del equipo"))
async def _equipo(args: str, _ctx: Contexto):
    equipo = await _equipo_activo()
    if not equipo:
        return f.armar(f.encabezado("👥", "Equipo de la entidad"), f.nada("No hay cuentas activas del equipo en Qillqa."))
    filas = [f.fila(None, _nombre(c), c.get("cargo_vigente") or c.get("cargo") or "", negrita=True) for c in equipo]
    plural = "persona" if len(equipo) == 1 else "personas"
    return Respuesta(
        f.armar(f.encabezado("👥", "Equipo de la entidad", f"{len(equipo)} {plural} con cuenta en Qillqa"), "\n".join(filas),
                f.pie("Qillqa aún no registra quién atiende cada módulo: se muestra todo el equipo.") if args.strip() else "",
                f.pie("Lo que tiene cada uno: /resumen_equipo")),
        botones=_botones(("Lo de cada uno", "/resumen_equipo")))


# --- el día de la entidad y lo de cada uno -----------------------------------------------------------------------------

async def _parte(nombre: str, coro):
    """Una parte de una respuesta: su resultado, o None si su módulo no está (o falló: se anota y el resto sale igual)."""
    try:
        return await coro
    except ModuloAusente:
        return None
    except Exception:  # noqa: BLE001: una parte rota no deja sin respuesta
        log.exception("Órdenes: no se pudo leer %s", nombre)
        return None


@orden("resumen_equipo", "equipo", "Lo abierto de cada persona", temas=_COORDINACION + _GENERAL,
       frases=("resumen del equipo", "carga del equipo", "que tiene cada uno", "pendientes del equipo"))
async def _resumen_equipo(args: str, _ctx: Contexto):
    equipo = await _equipo_activo()

    async def _tareas():
        return await contrato("tareas.v1", "Las Tareas").tareas_de(None, 500)

    async def _recibidos():
        return await contrato("recibidos.v1", "La Mesa de Partes").todas()

    tareas = await _parte("las Tareas", _tareas())
    recibidos = await _parte("la Mesa de Partes", _recibidos())
    if tareas is None and recibidos is None:
        return f.armar(f.encabezado("👥", "Resumen del equipo"),
                       f.nada("Ni las Tareas ni la Mesa de Partes están disponibles en este momento."))
    d = hoy()
    cuenta: dict[int | None, dict] = {}
    for t in tareas or []:
        c = cuenta.setdefault(t.get("responsable_id"), {"t": 0, "tv": 0, "r": 0, "rv": 0})
        c["t"] += 1
        c["tv"] += 1 if t.get("vencida") else 0
    for x in recibidos or []:
        if not x.get("abierta"):
            continue
        c = cuenta.setdefault(x.get("responsable_id"), {"t": 0, "tv": 0, "r": 0, "rv": 0})
        c["r"] += 1
        plazo = str(x.get("plazo") or "")[:10]
        try:
            c["rv"] += 1 if plazo and date.fromisoformat(plazo) < d else 0
        except ValueError:
            pass

    def detalle(c: dict) -> str:
        partes = []
        if tareas is not None and c["t"]:
            partes.append(f"{c['t']} tarea{'s' if c['t'] != 1 else ''}" + (f", {c['tv']} vencida{'s' if c['tv'] != 1 else ''}" if c["tv"] else ""))
        if recibidos is not None and c["r"]:
            partes.append(f"{c['r']} recibido{'s' if c['r'] != 1 else ''}" + (f", {c['rv']} vencido{'s' if c['rv'] != 1 else ''}" if c["rv"] else ""))
        return " · ".join(partes)

    vacio = {"t": 0, "tv": 0, "r": 0, "rv": 0}
    con_carga = [(p, cuenta.get(p["id"], vacio)) for p in equipo if detalle(cuenta.get(p["id"], vacio))]
    con_carga.sort(key=lambda pc: (-(pc[1]["tv"] + pc[1]["rv"]), -(pc[1]["t"] + pc[1]["r"]), plano(_nombre(pc[0]))))
    libres = [_nombre(p) for p in equipo if not detalle(cuenta.get(p["id"], vacio))]
    filas = [f.fila(None, _nombre(p), detalle(c), negrita=True) for p, c in con_carga]
    sin_responsable = detalle(cuenta.get(None, vacio))
    # Lo que quedó a cargo de una cuenta dada de baja o de invitado (o que ya no existe): es justo lo que hay que reasignar.
    del_equipo = {p["id"] for p in equipo}
    huerfano = dict(vacio)
    for rid, c in cuenta.items():
        if rid is not None and rid not in del_equipo:
            for k in huerfano:
                huerfano[k] += c[k]
    de_otras = detalle(huerfano)
    faltan = [n for n, v in (("Tareas", tareas), ("Mesa de Partes", recibidos)) if v is None]
    hay_algo = bool(filas or sin_responsable or de_otras)
    return f.armar(
        f.encabezado("👥", "Resumen del equipo", "Lo abierto de cada persona, primero lo vencido"),
        "\n".join(filas) if filas else ("" if hay_algo else f.nada("Nadie tiene tareas ni recibidos abiertos.")),
        f"📌 <b>Sin responsable:</b> {f.e(sin_responsable)}" if sin_responsable else "",
        f"⚠️ <b>A cargo de cuentas inactivas o de invitado:</b> {f.e(de_otras)}" if de_otras else "",
        f"🎉 <b>Sin pendientes:</b> {f.e(', '.join(libres))}" if libres and filas else "",
        f.pie(f"No disponible ahora: {', '.join(faltan)}.") if faltan else "",
        f.pie("Por período aún no: se muestra lo abierto hoy.") if args.strip() else "",
    )


# --- el Directorio --------------------------------------------------------------------------------------------------

def _institucion_de(p: dict) -> str:
    return p.get("institucion_siglas") or p.get("institucion_nombre") or p.get("organizacion") or ""


def _ve_lo_personal(ctx: Contexto) -> bool:
    """El celular y el correo alterno de una persona del Directorio son datos personales: en un tema del chat (que lee
    todo el grupo, también quien está en Telegram sin cuenta vinculada) no van; lo pide el contrato «directorio.v1»
    («en un tema público del chat no van los celulares personales; esa regla es del motor»). Solo los ve una cuenta del
    equipo vinculada en un lugar que el motor marca privado (`ctx.privado`: hoy, «Mis notas» de la web). Un `canal_id`
    en None no lo es: en Telegram es el General, un tema sin canal de Qillqa o un grupo sin temas, que lee todo el grupo
    (revisión del 2026-11-10). Mostrarlos en los temas lo decide Edison."""
    return ctx.puede_escribir() and bool(ctx.privado)


_PERSONAL_OCULTO = "Celulares y correos personales, en Contactos de Qillqa (no se muestran en los temas del chat)."


def _tiene_lo_personal(p: dict) -> bool:
    return bool(p.get("celular") or p.get("email_alterno"))


def _ficha_persona(p: dict, institucion: str = "", personal: bool = False) -> str:
    """La ficha de una persona del Directorio: lo registrado, sin inventar nada. Sin notas ni datos de la cuenta; el
    celular y el correo alterno, solo con `personal` (ver `_ve_lo_personal`)."""
    lugar = p.get("lugar") or ", ".join(x for x in (p.get("distrito"), p.get("provincia")) if x)
    telefono = p.get("telefono") or ""
    if telefono and p.get("anexo"):
        telefono = f"{telefono} (anexo {p['anexo']})"
    lineas = [f"👤 <b>{f.e(p.get('nombre'))}</b>" + (" <i>(inactiva)</i>" if p.get("activo") is False else ""),
              f.campo("Cargo", p.get("cargo"), "    💼"),
              f.campo("Institución", institucion or _institucion_de(p), "    🏛️"),
              f.campo("Área", " · ".join(x for x in (p.get("area"), p.get("oficina")) if x), "    🗂️"),
              f.campo("Celular", p.get("celular"), "    📱") if personal else "", f.campo("Teléfono", telefono, "    ☎️"),
              f.campo("Correo", p.get("email"), "    ✉️"),
              f.campo("Otro correo", p.get("email_alterno"), "    ✉️") if personal else "",
              f.campo("Lugar", lugar, "    📍")]
    return "\n".join(x for x in lineas if x)


def _linea_institucion(i: dict) -> str:
    siglas = f" ({f.e(i['siglas'])})" if i.get("siglas") and i.get("siglas") != i.get("nombre") else ""
    lugar = f"\n      <i>{f.e(i['lugar'])}</i>" if i.get("lugar") else ""
    return f"🏛️ <b>{f.e(i.get('nombre'))}</b>{siglas}{lugar}"


@orden("contacto", "directorio", "Buscar en el directorio", ejemplo="Gobierno Regional de Ayacucho",
       temas=_DIRECTORIO + _COORDINACION)
async def _contacto(args: str, ctx: Contexto):
    q = args.strip()
    if len(q) < 2:
        return f.uso("/contacto", "Gobierno Regional de Ayacucho",
                     "Escriba el nombre, el apellido, el cargo o la institución (al menos dos letras).")
    d = contrato("directorio.v1", _DIR)
    personas = await _funcion(d, "buscar_personas", _DIR)(q, 8)
    instituciones = await _funcion(d, "buscar_instituciones", _DIR)(q, 5)
    cabeza = f.encabezado("📇", "Directorio", f"«{q}»")
    if not personas and not instituciones:
        return f.armar(cabeza, f.nada("No hay coincidencias en el directorio."), _enlace(ctx, "/directorio", "Buscar en Qillqa"))
    personal = _ve_lo_personal(ctx)
    fichas = [_ficha_persona(p, personal=personal) for p in personas[:4]]
    oculto = not personal and any(_tiene_lo_personal(p) for p in personas[:4])
    otras = [f.fila(None, p.get("nombre") or "", " · ".join(x for x in (p.get("cargo"), _institucion_de(p)) if x)) for p in personas[4:]]
    botones = [("👤 " + f.corto(p.get("nombre"), 20), f"/persona {p['id']}") for p in personas[4:] if p.get("id")]
    botones += [("🏛️ " + f.corto(i.get("siglas") or i.get("nombre"), 20), f"/entidad {i['id']}") for i in instituciones if i.get("id")]
    return Respuesta(
        f.armar(cabeza,
                f.seccion("Personas", ["\n\n".join(fichas)]) if fichas else "",
                f.seccion("También", otras),
                f.seccion("Instituciones", [_linea_institucion(i) for i in instituciones]),
                f.pie(_PERSONAL_OCULTO) if oculto else "",
                f.pie("Toque una institución para ver su mesa de partes y su gente.") if instituciones else ""),
        botones=_botones(*botones))


@orden("persona", "directorio", "Ficha de una persona del directorio", ejemplo="245", menu=False,
       temas=_DIRECTORIO)
async def _persona(args: str, ctx: Contexto):
    n = _numero_solo(args)
    if n is None:
        return f.uso("/persona", "245", "Escriba el número de la ficha (sale en /contacto). Para buscar por nombre: /contacto.")
    d = contrato("directorio.v1", _DIR)
    fichas = await _funcion(d, "fichas", _DIR)(personas=[n])
    personas = (fichas or {}).get("personas") or {}
    p = personas.get(n) or personas.get(str(n))
    if p is None:
        return f.nada(f"No hay una persona con el número {n} en el directorio.")
    institucion = ""
    if p.get("institucion_id"):
        insts = ((await d.fichas(instituciones=[p["institucion_id"]])) or {}).get("instituciones") or {}
        i = insts.get(p["institucion_id"]) or insts.get(str(p["institucion_id"])) or {}
        institucion = i.get("siglas") or i.get("nombre") or ""
    botones = _botones(("🏛️ Su institución", f"/entidad {p['institucion_id']}")) if p.get("institucion_id") else []
    personal = _ve_lo_personal(ctx)
    return Respuesta(f.armar(f.encabezado("📇", "Directorio"), _ficha_persona(p, institucion, personal=personal),
                             f.pie(_PERSONAL_OCULTO) if not personal and _tiene_lo_personal(p) else "",
                             _enlace(ctx, "/directorio")),
                     botones=botones)


def _ficha_institucion(i: dict, ctx: Contexto) -> str:
    matriz = i.get("matriz") or {}
    mesa = [f.campo("En línea", i.get("url_mesa_partes"), "    🌐"), f.campo("Correo", i.get("email_mesa_partes"), "    ✉️"),
            f.campo("Horario", i.get("horario"), "    🕘")]
    datos = [f.campo("Tipo", " · ".join(x for x in (i.get("tipo"), i.get("sector"), i.get("nivel_gobierno")) if x), "🏷️"),
             f.campo("Depende de", matriz.get("siglas") or matriz.get("nombre"), "🔗"),
             f.campo("Lugar", i.get("lugar"), "📍"), f.campo("Dirección", i.get("direccion"), "🏠"),
             f.campo("Teléfono", i.get("telefono"), "☎️"), f.campo("Correo", i.get("email"), "✉️"),
             f.campo("Página", i.get("url_oficial"), "🌐"), f.campo("RUC", i.get("ruc"), "🧾")]
    personas = i.get("personas") or []
    total = int(i.get("total_personas") or len(personas))
    filas = [f.fila(None, p.get("nombre") or "", " · ".join(x for x in (p.get("cargo"), p.get("area")) if x)) for p in personas[:8]]
    return f.armar(
        f.encabezado("🏛️", i.get("nombre") or "Institución", i.get("siglas") or ""),
        f.seccion("Datos", datos),
        f.seccion("Mesa de partes", mesa),
        f.grupo("👥", "Personas registradas", total, filas, total - len(filas)),
        _enlace(ctx, "/directorio?pestana=instituciones"),
    )


async def _una_institucion(q: str, d) -> tuple[dict | None, list[dict]]:
    """La institución que pide un texto: la exacta por siglas o nombre, o la única hallada; si no, las opciones."""
    halladas = await _funcion(d, "buscar_instituciones", _DIR)(q, 6)
    if not halladas:
        return None, []
    buscado = plano(q)
    exacta = [i for i in halladas if buscado in (plano(i.get("siglas") or ""), plano(i.get("nombre") or ""))]
    if len(exacta) == 1 or len(halladas) == 1:
        return (exacta or halladas)[0], halladas
    return None, halladas


def _opciones_de_institucion(q: str, halladas: list[dict], orden_: str) -> Respuesta:
    return Respuesta(
        f.armar(f.encabezado("🏛️", "Instituciones", f"«{q}»"), "\n".join(_linea_institucion(i) for i in halladas),
                f.pie("Hay varias: toque la que busca.")),
        botones=_botones(*[(f.corto(i.get("siglas") or i.get("nombre"), 24), f"/{orden_} {i['id']}") for i in halladas if i.get("id")]))


@orden("entidad", "directorio", "Ficha de una institución", ejemplo="MEF",
       alias=("institucion",), temas=_DIRECTORIO,
       frases=(r"\b(?:entidad|institucion)\s+(?P<arg>.+)", r"\bmesa de partes de(?:l| la)?\s+(?P<arg>.+)"))
async def _entidad(args: str, ctx: Contexto):
    q = args.strip()
    if len(q) < 2 and not q.isdigit():
        return f.uso("/entidad", "MEF", "Escriba el nombre, las siglas, el lugar o el RUC de la institución.")
    d = contrato("directorio.v1", _DIR)
    n = _numero_solo(q)
    if n is not None and len(q) < 11:          # un número corto es el de la ficha; uno de 11 cifras, un RUC
        i = await _funcion(d, "institucion", _DIR)(n)
        if i is None:
            return f.nada(f"No hay una institución con el número {n} en el directorio.")
        return _ficha_institucion(i, ctx)
    elegida, halladas = await _una_institucion(q, d)
    if not halladas:
        return f.armar(f.encabezado("🏛️", "Instituciones", f"«{q}»"), f.nada("No hay instituciones con ese texto."),
                       _enlace(ctx, "/directorio?pestana=instituciones", "Buscar en Qillqa"))
    if elegida is None:
        return _opciones_de_institucion(q, halladas, "entidad")
    i = await d.institucion(elegida["id"])
    return _ficha_institucion(i or elegida, ctx)


# El Directorio no marca quién dirige una institución: solo el cargo de cada persona, como se escribió. Por eso
# /responsable no afirma «quien la dirige»: ordena primero los cargos de titular de una entidad (sin calificativo, al
# principio del cargo: «Alcalde provincial», no «Teniente alcalde») y después los demás cargos directivos (jefes,
# directores, gerentes, presidentes de algo), bajo «Cargos directivos registrados». Se comparan sin tildes ni mayúsculas.
_TITULAR = re.compile(r"^(?:alcalde|alcaldesa|gobernador|gobernadora|ministro|ministra|rector|rectora|superintendente|"
                      r"titular de la entidad|contralor(?:a)? general de la republica|defensor(?:a)? del pueblo|"
                      r"fiscal de la nacion)\b")
_DIRECTIVO = re.compile(r"^(?:presidente|presidenta|director|directora|jefe|jefa|gerente|decano|decana|titular|"
                        r"secretari[oa] general|prefect[oa]|subprefect[oa]|vicegobernador(?:a)?|viceministr[oa]|"
                        r"teniente alcalde|contralor(?:a)?|fiscal superior|administrador(?:a)?|coordinador(?:a)? general)\b")

# Lo que se pide de un recibido, un documento, un expediente o una tarea no es de una institución (con o sin artículo,
# en singular o plural).
_NO_ES_INSTITUCION = r"(?:(?:la|el|los|las)\s+)?(?:recibido|documento|expediente|tarea|exp)s?\b"


def _rango_directivo(cargo: str) -> int | None:
    """0 = cargo de titular de la entidad; 1 = otro cargo directivo; None = ninguno."""
    c = plano(cargo or "")
    if _TITULAR.match(c):
        return 0
    if _DIRECTIVO.match(c):
        return 1
    return None


@orden("responsable", "directorio", "Autoridades de una institución",
       ejemplo="Municipalidad de Huanta", menu=False, temas=_DIRECTORIO + _COORDINACION,
       frases=(r"\b(?:quien es el |el )?responsable de(?:l|\s+la|\s+las|\s+los|\s+el)?\s+(?!" + _NO_ES_INSTITUCION + r")(?P<arg>.+)",
               r"\bquien (?:dirige|encabeza) (?:a |al |la |el )?(?P<arg>.+)"))
async def _responsable(args: str, ctx: Contexto):
    q = args.strip()
    if len(q) < 2 and not q.isdigit():
        return f.uso("/responsable", "Municipalidad de Huanta", "Escriba la institución (nombre, siglas o lugar).")
    if re.match(r"^" + _NO_ES_INSTITUCION, plano(q)) or re.fullmatch(r"[\w]+-\d{4}-\d+", q):
        return f.armar(f.nada("El responsable de un recibido, un documento o una tarea sale en su ficha."),
                       "Pruebe con /recibido 128, /expediente 2026-0012345 o /documento 245.")
    d = contrato("directorio.v1", _DIR)
    n = _numero_solo(q)
    if n is not None and len(q) < 11:
        i = await _funcion(d, "institucion", _DIR)(n)
        if i is None:
            return f.nada(f"No hay una institución con el número {n} en el directorio.")
    else:
        elegida, halladas = await _una_institucion(q, d)
        if not halladas:
            return f.nada(f"No hay instituciones con «{q}» en el directorio.")
        if elegida is None:
            return _opciones_de_institucion(q, halladas, "responsable")
        i = await _funcion(d, "institucion", _DIR)(elegida["id"]) or elegida
    personas = i.get("personas") or []
    # `institucion()` trae como mucho PERSONAS_DEL_RESUMEN (30) personas, por nombre; el total viene aparte. Desde el
    # 2026-11-12, `personas_de` las trae todas (hasta 500), así que se revisan los cargos de toda la institución.
    total = max(int(i.get("total_personas") or 0), len(personas))
    if tiene(d, "personas_de") and i.get("id") is not None:
        todas = await d.personas_de(i["id"], limite=500)
        if todas is not None:
            personas, total = list(todas.get("personas") or []), int(todas.get("total") or 0)
            total = max(total, len(personas))
    incompleta = total > len(personas)
    con_rango = sorted(((r, k, p) for k, p in enumerate(personas) if (r := _rango_directivo(p.get("cargo"))) is not None),
                       key=lambda x: (x[0], x[1]))
    directivos = [p for _, _, p in con_rango]
    resto = [p for p in personas if not any(p is x for x in directivos)]
    fila = lambda p: f.fila(None, p.get("nombre") or "", " · ".join(x for x in (p.get("cargo"), p.get("area")) if x), negrita=True)  # noqa: E731
    mostrados = resto[:6]
    if directivos:
        cuerpo = f.seccion("Cargos directivos registrados", [fila(p) for p in directivos])
    elif incompleta:
        cuerpo = f.nada(f"No hay un cargo directivo entre las {len(personas)} primeras personas registradas "
                        f"(por nombre) de {total}. Vea la lista completa en Qillqa.")
    else:
        cuerpo = f.nada("Entre las personas registradas no hay un cargo directivo.")
    titulares = sum(1 for r, _, _ in con_rango if r == 0)
    return Respuesta(
        f.armar(f.encabezado("🧭", "Responsable", i.get("siglas") or i.get("nombre") or ""),
                f"🏛️ <b>{f.e(i.get('nombre'))}</b>",
                cuerpo,
                f.pie(f"Hay {titulares} cargos de titular registrados: revise cuál está vigente.") if titulares > 1 else "",
                f.grupo("👥", "Más personas registradas", None, [fila(p) for p in mostrados],
                        total - len(directivos) - len(mostrados)) if mostrados else "",
                f.pie(f"Se revisaron las {len(personas)} primeras personas (por nombre) de {total}.") if incompleta and directivos else "",
                f.pie(f"{total} persona{'s' if total != 1 else ''} activa{'s' if total != 1 else ''} en el directorio. "
                      "Según el cargo registrado: el directorio no marca quién dirige, ni quién de la entidad atiende "
                      "a cada institución."),
                _enlace(ctx, "/directorio?pestana=instituciones") if incompleta else ""),
        botones=_botones(("🏛️ Ficha completa", f"/entidad {i['id']}")) if i.get("id") else [])


_FAVORITOS = ("favorito", "favoritos", "frecuentes", "frecuente", "mios", "mis")
_DESTACADOS = ("destacado", "destacados")


@orden("contactos", "directorio", "Mis contactos favoritos", ejemplo="prensa",
       alias=("contactos_frecuentes",), menu=False, temas=_DIRECTORIO,
       frases=("mis contactos", "contactos favoritos", "contactos frecuentes", r"\bcontactos de(?:l| la)? grupo\s+(?P<arg>.+)"))
async def _contactos(args: str, ctx: Contexto):
    d = contrato("directorio.v1", _DIR)
    pedido = plano(args.strip())
    todos = await _funcion(d, "contactos", _DIR)(ctx.usuario_id)
    if not pedido or pedido in _FAVORITOS or pedido in _DESTACADOS:
        if not ctx.usuario_id:
            return f.nada("Sus contactos favoritos se ven con su cuenta de Qillqa vinculada (lo hace el administrador). "
                          "Un grupo: /contactos prensa")
        if pedido in _DESTACADOS:
            elegidos, titulo = [c for c in todos if c.get("destacado")], "Contactos destacados"
        elif pedido:
            elegidos, titulo = [c for c in todos if c.get("favorito")], "Mis contactos favoritos"
        else:
            elegidos, titulo = [c for c in todos if c.get("favorito") or c.get("destacado")], "Mis contactos"
        vacio = "No tiene contactos marcados. Se marcan con la estrella en Contactos de Qillqa."
    else:
        elegidos = [c for c in todos if any(pedido == plano(e) or pedido in plano(e) for e in c.get("etiquetas") or [])]
        titulo, vacio = f"Grupo «{args.strip()}»", ""
        if not elegidos:
            cuentas: dict[str, int] = {}
            for c in todos:
                for e in c.get("etiquetas") or []:
                    cuentas[e] = cuentas.get(e, 0) + 1
            grupos = sorted(cuentas, key=lambda e: (-cuentas[e], plano(e)))[:15]
            return f.armar(f.encabezado("📇", "Contactos", titulo), f.nada("No hay contactos con ese grupo."),
                           f"<b>Grupos que hay:</b> {f.e(', '.join(grupos))}" if grupos else "")
    if not elegidos:
        return f.armar(f.encabezado("📇", "Contactos", titulo), f.nada(vacio), _enlace(ctx, "/directorio"))
    elegidos = sorted(elegidos, key=lambda c: plano(c.get("nombre") or ""))
    ids = sorted({c["institucion_id"] for c in elegidos[:20] if c.get("institucion_id")})
    insts = ((await _funcion(d, "fichas", _DIR)(instituciones=ids)) or {}).get("instituciones") or {} if ids else {}

    def donde(c: dict) -> str:
        i = insts.get(c.get("institucion_id")) or insts.get(str(c.get("institucion_id"))) or {}
        return i.get("siglas") or i.get("nombre") or c.get("organizacion_siglas") or c.get("organizacion") or ""

    filas = [f.fila(None, c.get("nombre") or "", " · ".join(x for x in (c.get("cargo"), donde(c)) if x), negrita=True)
             for c in elegidos[:20]]
    return Respuesta(
        f.armar(f.encabezado("📇", "Contactos", f"{titulo} · {len(elegidos)}"), "\n".join(filas),
                f.pie(f"Se muestran 20 de {len(elegidos)}.") if len(elegidos) > 20 else "",
                f.pie("Toque un nombre para ver cómo comunicarse.")),
        botones=_botones(*[("👤 " + f.corto(c.get("nombre"), 20), f"/persona {c['id']}") for c in elegidos[:8] if c.get("id")]))


@buscador("Directorio", "directorio")
async def _buscar_en_el_directorio(q: str, _ctx: Contexto) -> list[tuple[str, str]]:
    d = contrato("directorio.v1", _DIR)
    personas = await _funcion(d, "buscar_personas", _DIR)(q, 3)
    instituciones = await _funcion(d, "buscar_instituciones", _DIR)(q, 2)
    salida = [(f"👤 <b>{f.e(p.get('nombre'))}</b>" + (f" · {f.e(f.corto(p.get('cargo'), 40))}" if p.get("cargo") else "")
               + (f" · {f.e(_institucion_de(p))}" if _institucion_de(p) else ""), f"/persona {p['id']}" if p.get("id") else "")
              for p in personas]
    salida += [(f"🏛️ <b>{f.e(i.get('nombre'))}</b>" + (f" ({f.e(i['siglas'])})" if i.get("siglas") else ""),
                f"/entidad {i['id']}" if i.get("id") else "") for i in instituciones]
    return salida[:5]


# --- agregar y corregir un contacto (2026-11-12) ----------------------------------------------------------------------
#
# «directorio.v1».`crear_persona` y `editar_persona` validan como la web (nombre, teléfonos, lugar, cargo sin lugar, lo
# que dicta una cuenta de Qillqa) y no crean duplicados; con `simular=True` responden cómo quedaría la ficha sin
# escribir, y eso es el primer paso de la confirmación. La edición es PARCIAL: solo cambia lo que se escribe. Lo que se
# escribe va como «clave=valor»; un «-» vacía el campo. En los temas, el celular, el otro celular y el otro correo no se
# repiten (`_ve_lo_personal`): se dice que se guardan, no cuáles son.

# La clave que se escribe (sin tildes ni mayúsculas) → el campo de la ficha. `institucion` se resuelve aparte.
CLAVES_FICHA = {
    "nombre": "nombre", "nombres": "nombres", "apellidos": "apellidos", "tratamiento": "tratamiento", "cargo": "cargo",
    "celular": "celular", "otro_celular": "celular2", "celular2": "celular2", "telefono": "telefono", "anexo": "anexo",
    "correo": "email", "email": "email", "otro_correo": "email_alterno", "area": "area", "oficina": "oficina",
    "lugar": "lugar", "direccion": "direccion", "organizacion": "organizacion", "cargo_organizacion": "organizacion_cargo",
    "formacion": "formacion", "notas": "notas",
}
_ROTULOS_FICHA = {
    "nombre": "Nombre", "nombres": "Nombres", "apellidos": "Apellidos", "tratamiento": "Tratamiento", "cargo": "Cargo",
    "institucion_id": "Institución", "celular": "Celular", "celular2": "Otro celular", "telefono": "Teléfono",
    "anexo": "Anexo", "email": "Correo", "email_alterno": "Otro correo", "area": "Área", "oficina": "Oficina",
    "lugar": "Lugar", "direccion": "Dirección", "organizacion": "Organización", "organizacion_cargo": "Cargo en la organización",
    "formacion": "Formación", "notas": "Notas",
}
# Lo personal de una ficha: no se repite en un tema del chat.
_PERSONALES = ("celular", "celular2", "email_alterno")
_PAR_FICHA = re.compile(r"(?<![\w=])([^\W\d][\w]*)\s*=")
_VACIAR = "-"
_CLAVES_EN_TEXTO = "cargo, institucion, celular, telefono, anexo, correo, area, oficina, lugar, organizacion, notas"
_SIN_ESCRITURA = ("Agregar o corregir un contacto desde el chat llega con la próxima actualización de Qillqa. "
                  "Mientras tanto, se hace en Contactos.")


def partir_ficha(texto: str) -> tuple[str, dict[str, str]]:
    """«Ana Rojas cargo=Asesora, celular=999» → («Ana Rojas», {"cargo": "Asesora", "celular": "999"}): el texto antes
    de la primera clave y cada «clave=valor» hasta la siguiente (sin la coma o el punto y coma del final). Las claves,
    sin tildes ni mayúsculas. Pura."""
    texto = (texto or "").strip()
    claves = list(_PAR_FICHA.finditer(texto))
    pares: dict[str, str] = {}
    for i, m in enumerate(claves):
        fin = claves[i + 1].start() if i + 1 < len(claves) else len(texto)
        pares[plano(m.group(1)).replace(" ", "_")] = " ".join(texto[m.end():fin].split()).strip(" ,;")
    libre = texto[:claves[0].start()] if claves else texto
    return " ".join(libre.split()).strip(" ,;"), pares


def campos_de_ficha(pares: dict[str, str]) -> tuple[dict, str | None]:
    """Los pares escritos → (campos de la ficha, el texto de `institucion` o None). ValueError con la clave que no se
    conoce. «-» vacía el campo. Pura."""
    ajenas = sorted(k for k in pares if k not in CLAVES_FICHA and k not in ("institucion", "entidad"))
    if ajenas:
        raise ValueError(f"No conozco «{', '.join(ajenas)}». Se puede escribir: {_CLAVES_EN_TEXTO}.")
    campos = {CLAVES_FICHA[k]: ("" if v == _VACIAR else v) for k, v in pares.items() if k in CLAVES_FICHA}
    institucion = pares.get("institucion", pares.get("entidad"))
    return campos, institucion


async def _institucion_de_texto(texto: str, d) -> int | None:
    """El número de la institución escrita: su número, o la única (o la exacta) que casa con el texto. ValueError si no
    hay ninguna o hay varias (con cuáles). «-» la quita (None)."""
    t = (texto or "").strip()
    if t in ("", _VACIAR):
        return None
    if t.isdigit():
        return int(t)
    elegida, halladas = await _una_institucion(t, d)
    if elegida is not None and elegida.get("id"):
        return int(elegida["id"])
    if not halladas:
        raise ValueError(f"No hay una institución «{t}» en el directorio. Búsquela con /entidad o escriba su número.")
    nombres = "; ".join(f"{i.get('siglas') or i.get('nombre')} (n.º {i.get('id')})" for i in halladas[:5])
    raise ValueError(f"Hay varias instituciones para «{t}»: {nombres}. Escriba institucion=<número>.")


def _valor_visible(campo: str, valor, personal: bool, instituciones: dict[int, str]) -> str:
    if campo == "institucion_id":
        return instituciones.get(valor, f"n.º {valor}") if valor else "(sin institución)"
    if valor in ("", None, []):
        return "(vacío)"
    if campo in _PERSONALES and not personal:
        return "(se guarda; no se muestra en los temas del chat)"
    return ", ".join(valor) if isinstance(valor, list) else str(valor)


def _lineas_de(ficha: dict, campos, personal: bool, instituciones: dict[int, str]) -> list[str]:
    return [f"• <b>{f.e(_ROTULOS_FICHA[c])}:</b> {f.e(_valor_visible(c, ficha.get(c), personal, instituciones))}"
            for c in campos if c in _ROTULOS_FICHA]


async def _nombres_de_instituciones(d, *ids) -> dict[int, str]:
    ids = sorted({int(i) for i in ids if i})
    if not ids or not tiene(d, "fichas"):
        return {}
    insts = ((await d.fichas(instituciones=ids)) or {}).get("instituciones") or {}
    salida = {}
    for i in ids:
        x = insts.get(i) or insts.get(str(i)) or {}
        if x:
            salida[i] = x.get("siglas") or x.get("nombre") or f"n.º {i}"
    return salida


def _sin_escritura(ctx: Contexto) -> str:
    return f.armar(f.nada(_SIN_ESCRITURA), _enlace(ctx, "/directorio", "Abrir Contactos"))


async def _aplicar_contacto_agregar(datos: dict, ctx: Contexto):
    d = contrato("directorio.v1", _DIR)
    r = await _funcion(d, "crear_persona", _DIR)(datos["campos"], ctx.usuario_id)
    p = (r or {}).get("persona") or {}
    personal = _ve_lo_personal(ctx)
    insts = await _nombres_de_instituciones(d, p.get("institucion_id"))
    return Respuesta(
        f.armar(f"✅ <b>Contacto agregado</b> (n.º {f.e(p.get('id'))})",
                _ficha_persona(p, insts.get(p.get("institucion_id"), ""), personal=personal),
                f.pie(_PERSONAL_OCULTO) if not personal and _tiene_lo_personal(p) else ""),
        botones=_botones(("👤 Ver la ficha", f"/persona {p['id']}")) if p.get("id") else [])


@orden("contacto_agregar", "directorio", "Agregar un contacto al directorio",
       ejemplo="Ana Rojas Paz cargo=Asesora, institucion=MEF, celular=999000111", menu=False, temas=_DIRECTORIO,
       escribe=True, aplicar=_aplicar_contacto_agregar)
async def _contacto_agregar(args: str, ctx: Contexto):
    d = contrato("directorio.v1", _DIR)
    if not tiene(d, "crear_persona"):
        return _sin_escritura(ctx)
    nombre, pares = partir_ficha(args)
    if not nombre and not pares:
        return f.uso("/contacto_agregar", "Ana Rojas Paz cargo=Asesora, institucion=MEF, celular=999000111",
                     "Escriba el nombre completo y, si quiere, los datos como clave=valor "
                     f"({_CLAVES_EN_TEXTO}). No se agrega a quien ya está: se le corrige con /contacto_actualizar.")
    campos, institucion = campos_de_ficha(pares)
    if nombre:
        campos.setdefault("nombre", nombre)
    if institucion is not None:
        campos["institucion_id"] = await _institucion_de_texto(institucion, d)
    r = await d.crear_persona(campos, ctx.usuario_id, simular=True)
    p = (r or {}).get("persona") or {}
    personal = _ve_lo_personal(ctx)
    insts = await _nombres_de_instituciones(d, p.get("institucion_id"))
    mostrados = [c for c in _ROTULOS_FICHA if c not in ("nombres", "apellidos") and p.get(c) not in ("", None, [])]
    return Confirmar(
        f.armar(f"Agregar al directorio a <b>{f.e(p.get('nombre'))}</b>:",
                "\n".join(_lineas_de(p, [c for c in mostrados if c != "nombre"], personal, insts)),
                "• Se anota en la bitácora del Directorio."),
        {"campos": campos})


async def _aplicar_contacto_actualizar(datos: dict, ctx: Contexto):
    d = contrato("directorio.v1", _DIR)
    try:
        r = await _funcion(d, "editar_persona", _DIR)(int(datos["persona_id"]), datos["cambios"], ctx.usuario_id)
    except LookupError as x:   # se dio de baja entre el resumen y el «sí»
        raise ValueError(str(x) or "La persona ya no está en el directorio.") from None
    p = (r or {}).get("persona") or {}
    cambiados = [c for c in (r or {}).get("cambiados") or [] if c in _ROTULOS_FICHA]
    personal = _ve_lo_personal(ctx)
    insts = await _nombres_de_instituciones(d, p.get("institucion_id"))
    if not cambiados:
        return f.nada(f"La ficha de «{p.get('nombre') or ''}» ya estaba así: no se cambió nada.")
    return Respuesta(
        f.armar(f"✅ <b>Ficha actualizada</b>: {f.e(p.get('nombre'))} (n.º {f.e(p.get('id'))})",
                "\n".join(_lineas_de(p, cambiados, personal, insts))),
        botones=_botones(("👤 Ver la ficha", f"/persona {p['id']}")) if p.get("id") else [])


@orden("contacto_actualizar", "directorio", "Corregir la ficha de un contacto",
       ejemplo="245 cargo=Director general, correo=dgeneral@ejemplo.pe", menu=False, temas=_DIRECTORIO,
       escribe=True, aplicar=_aplicar_contacto_actualizar)
async def _contacto_actualizar(args: str, ctx: Contexto):
    d = contrato("directorio.v1", _DIR)
    if not tiene(d, "editar_persona"):
        return _sin_escritura(ctx)
    m = re.match(r"^\s*(\d+)\b(.*)$", args or "", re.S)
    ejemplo = "245 cargo=Director general, correo=dgeneral@ejemplo.pe"
    if m is None:
        return f.uso("/contacto_actualizar", ejemplo,
                     "Escriba el número de la ficha (sale en /contacto) y lo que cambia como clave=valor "
                     f"({_CLAVES_EN_TEXTO}); un «-» vacía el campo. Solo cambia lo que escriba.")
    persona_id = int(m.group(1))
    libre, pares = partir_ficha(m.group(2))
    if libre:
        raise ValueError(f"No sé qué campo es «{libre}»: escriba lo que cambia como clave=valor (por ejemplo, cargo=Asesora).")
    if not pares:
        return f.uso("/contacto_actualizar", ejemplo, "Falta lo que cambia, como clave=valor. Solo cambia lo que escriba.")
    cambios, institucion = campos_de_ficha(pares)
    if institucion is not None:
        cambios["institucion_id"] = await _institucion_de_texto(institucion, d)
    try:
        r = await d.editar_persona(persona_id, cambios, ctx.usuario_id, simular=True)
    except LookupError:
        return f.nada(f"No hay una persona activa con el número {persona_id} en el directorio.")
    p = (r or {}).get("persona") or {}
    cambiados = [c for c in (r or {}).get("cambiados") or [] if c in _ROTULOS_FICHA]
    if not cambiados:
        return f.nada(f"La ficha de «{p.get('nombre') or ''}» ya dice eso: no hay nada que cambiar.")
    personal = _ve_lo_personal(ctx)
    insts = await _nombres_de_instituciones(d, p.get("institucion_id"))
    return Confirmar(
        f.armar(f"Corregir la ficha de <b>{f.e(p.get('nombre'))}</b> (n.º {persona_id}):",
                "\n".join(_lineas_de(p, cambiados, personal, insts)),
                "• Lo demás de la ficha queda como está. Se anota en la bitácora del Directorio."),
        {"persona_id": persona_id, "cambios": cambios})


# --- los avisos a todos -------------------------------------------------------------------------------------------------

def _plataforma():
    return contrato("plataforma.v1", _PLATAFORMA)


@orden("avisos", "equipo", "Avisos vigentes", temas=_GENERAL + _COORDINACION,
       frases=("avisos vigentes", "avisos de la entidad", "hay algun aviso", "aviso vigente"))
async def _avisos(_args: str, ctx: Contexto):
    vigentes = await _funcion(_plataforma(), "anuncios", _PLATAFORMA)()
    cabeza = f.encabezado("📣", "Avisos a todos")
    if not vigentes:
        return f.armar(cabeza, f.nada("No hay avisos vigentes."),
                       f.pie("Publicar uno (quien administra): /aviso <texto>") if ctx.es_admin else "")
    bloques = []
    for a in vigentes:
        cuando = " · ".join(x for x in (f"desde {f.fecha(a.get('creado_en'), con_hora=True)}" if a.get("creado_en") else "",
                                        f"hasta {f.fecha(a.get('vence_en'), con_hora=True)}" if a.get("vence_en") else "") if x)
        bloques.append(f"📣 <b>{f.e(a.get('texto'))}</b>" + (f"\n      <i>{f.e(cuando)}</i>" if cuando else ""))
    return f.armar(cabeza, "\n\n".join(bloques),
                   f.pie("Uno nuevo reemplaza al vigente: /aviso <texto>") if ctx.es_admin else "")


def _horas_y_texto(args: str) -> tuple[int, str]:
    """«/aviso 48h Texto» → (48, «Texto»); sin horas, las de siempre."""
    m = re.match(r"^\s*(\d{1,3})\s*h(?:oras?)?\b[\s:,.-]*(.*)$", args or "", re.I | re.S)
    if m:
        return max(1, min(int(m.group(1)), MAX_HORAS_AVISO)), m.group(2)
    return HORAS_AVISO, args or ""


async def _aplicar_aviso(datos: dict, ctx: Contexto):
    r = await _funcion(_plataforma(), "publicar_anuncio", _PLATAFORMA)(
        datos["texto"], usuario_id=ctx.usuario_id, accion="entendido", horas=int(datos["horas"]), chat=True)
    a = (r or {}).get("anuncio") or {}
    hasta = f" hasta el {f.fecha(a.get('vence_en'), con_hora=True)}" if a.get("vence_en") else ""
    donde = " y salió en el tema General" if (r or {}).get("chat") else ""
    return f.armar("✅ <b>Aviso publicado</b>", f"«{f.e(a.get('texto') or datos['texto'])}»",
                   f.e(f"Se muestra en las pantallas de Qillqa{hasta}{donde}."))


@orden("aviso", "equipo", "Publicar un aviso a todos",
       ejemplo="Mañana no hay atención presencial.", menu=False, temas=_GENERAL,
       escribe=True, permiso="administrador", aplicar=_aplicar_aviso,
       frases=(r"^\W*(?:publica|publicar|pon|poner)\s+(?:un\s+)?aviso(?:\s+a\s+todos)?\s*[:,]?\s+(?P<arg>.+)",))
async def _aviso(args: str, ctx: Contexto):
    horas, texto = _horas_y_texto(args)
    texto = " ".join(texto.split())
    if not texto:
        return f.uso("/aviso", "Mañana no hay atención presencial.",
                     f"Escriba el texto del aviso (hasta {LARGO_AVISO} caracteres). Para que dure más: /aviso 48h Texto.")
    if len(texto) > LARGO_AVISO:
        raise ValueError(f"El aviso tiene {len(texto)} caracteres: como mucho {LARGO_AVISO}. Acórtelo y vuelva a pedirlo.")
    plataforma = _plataforma()
    _funcion(plataforma, "publicar_anuncio", _PLATAFORMA)   # sin la función, «no disponible» antes de pedir el sí

    async def _vigentes():
        return await _funcion(plataforma, "anuncios", _PLATAFORMA)()

    vigente = await _parte("los avisos vigentes", _vigentes())   # sin leerlos, el resumen no nombra al que reemplaza
    anterior = (vigente or [None])[0]
    return Confirmar(
        f.armar(f"Publicar un <b>aviso a todos</b>:\n«{f.e(texto)}»",
                "\n".join(x for x in (
                    f"• Se muestra en el centro de cada pantalla de Qillqa durante {horas} hora{'s' if horas != 1 else ''}.",
                    "• Sale también en el tema General (en Qillqa y en Telegram); en ningún otro tema.",
                    f"• Reemplaza al aviso vigente: «{f.e(f.corto(anterior.get('texto'), 120))}»." if anterior else "") if x)),
        {"texto": texto, "horas": horas})


# --- Qillqa: novedades, versión y manual -----------------------------------------------------------------------------

@orden("novedades", "equipo", "Novedades de Qillqa", temas=_NOVEDADES + _GENERAL,
       frases=("novedades de qillqa", "que hay de nuevo", "novedades del sistema", "que cambio en qillqa"))
async def _novedades(args: str, _ctx: Contexto):
    pedida = args.strip().lstrip("vV")
    novedades = _funcion(_plataforma(), "novedades", _PLATAFORMA)
    n, por_version = None, False
    if pedida:
        try:   # las de una versión anterior (2026-11-12, «plataforma.v1».novedades(version=)); un núcleo anterior no la acepta
            n, por_version = await novedades(version=pedida), True
        except TypeError:
            n = None
    if n is None:
        n = await novedades()
    version = str((n or {}).get("version") or "")
    items = [x for x in (n or {}).get("items") or [] if x]
    legible = "en preparación" if plano(version) in ("unreleased", "") else version
    if not items:
        if por_version:
            return f.armar(f.encabezado("🆕", "Novedades de Qillqa"), f.nada(f"No encuentro la versión {pedida}."),
                           f.pie("Las de ahora: /novedades"))
        return f.armar(f.encabezado("🆕", "Novedades de Qillqa"), f.nada("Aún no hay novedades publicadas."))
    otra = bool(pedida) and not por_version and plano(pedida) not in plano(version)
    filas = [f"• {f.e(f.corto(x, 220))}" for x in items[:8]]
    return Respuesta(
        f.armar(f.encabezado("🆕", "Novedades de Qillqa", f"Versión {legible}"), "\n".join(filas),
                f"<i>    … y {len(items) - 8} más</i>" if len(items) > 8 else "",
                f.pie(f"Solo se consultan las novedades de la versión actual ({legible}).") if otra else "",
                f.pie("Cómo se usa algo: /tutorial mesa de partes")),
        botones=_botones(("Versión", "/version")))


def _tema_del_manual(args: str) -> str:
    return " ".join(args.replace("_", " ").strip(" \t\n¿?¡!.,;:").split())


@orden("tutorial", "equipo", "Cómo se hace algo en Qillqa", ejemplo="mesa de partes",
       alias=("manual", "faq"), temas=_NOVEDADES + _GENERAL,
       frases=(r"^\W*como\s+(?:se\s+)?(?P<arg>(?:registr|cre|hag|hac|sub|envi|firm|agreg|anad|us|cambi|pong|pon|bus|"
               r"configur|vincul|compart|export|import|adjunt|archiv|asign|descarg|imprim|recuper|entr|activ)\w*\s+.+)",
               r"\b(?:tutorial|manual) de(?:l| la)?\s+(?P<arg>.+)"))
async def _tutorial(args: str, _ctx: Contexto):
    tema = _tema_del_manual(args)
    if len(tema) < 3:
        return f.uso("/tutorial", "mesa de partes",
                     "Diga sobre qué: un módulo («mesa de partes», «agenda», «viáticos») o una tarea («crear un documento»).")
    manual = _funcion(_plataforma(), "manual", _PLATAFORMA)
    secciones = await manual(tema, 3)
    palabras = tema.split()
    if not secciones and len(palabras) > 2:          # «registro un documento recibido»: sin el verbo
        secciones = await manual(" ".join(palabras[1:]), 3)
    cabeza = f.encabezado("📘", "Manual de uso", f"«{tema}»")
    if not secciones:
        return f.armar(cabeza, f.nada("El manual no tiene una sección con todas esas palabras."),
                       "Pruebe con menos palabras: /tutorial mesa de partes, /tutorial agenda, /tutorial firmar.")
    bloques = []
    for s in secciones:
        parte = f"\n<i>{f.e(s.get('parte'))}</i>" if s.get("parte") else ""
        bloques.append(f"📖 <b>{f.e(s.get('titulo'))}</b>{parte}\n{f.e(s.get('texto'))}")
    return f.armar(cabeza, "\n\n".join(bloques), f.pie("Del manual de uso de Qillqa. Las órdenes del bot: /comandos"))
