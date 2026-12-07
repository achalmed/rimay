"""Las órdenes globales del asistente y la administración del bot (2026-11-10): las que valen en cualquier tema, en
Telegram y en el chat de la web. Fuentes: el propio motor (`rimay.ordenes`: el registro, los permisos, las
operaciones), la configuración de Rimay (`rimay.config`) y los contratos «identidad.v1» y «plataforma.v1» del núcleo de
Qillqa, más los de cada módulo para comprobar que lo que se abre existe.

- `/start` (también `/inicio`): la bienvenida de siempre y, debajo, quién es usted para el asistente y qué puede hacer.
- `/estado`: si Telegram está configurado, qué módulos están montados y con qué cuenta habla usted. Sin secretos.
- `/perfil` (`/sesion`) y `/permisos`: su cuenta de Qillqa y lo que puede hacer desde el chat (leer, gestionar con
  confirmación, administrar), con las mismas reglas con que el motor decide.
- `/menu [tema]`: botones con las órdenes del tema donde se escribe (o del tema que se nombre).
- `/version`: la versión de Qillqa y la del chat.
- `/resumen [sección]`: el día de la entidad, armado con las órdenes que ya existen (agenda de hoy, Mesa de Partes por
  atender, documentos por firmar, tareas), llamando a sus manejadores.
- `/abrir <referencia>`: el enlace a la ficha en la web de Qillqa (`QILLQA_URL_PUBLICA` y la página `/ir?a=…`).
- `/consultar` es otro nombre de `/buscar`; `/admin_auditoria`, otro de `/operaciones`.
- Administración (solo el administrador, fuera del menú): `/admin_estado`, `/admin_usuarios`, `/admin_usuario`
  (`/admin_permisos`) y `/admin_topics` (`/topic_config`).

Nada de esto escribe: no hay operaciones que confirmar en este grupo. `/vincular`, `/desvincular`, `/notificaciones`,
`/topic_prueba` y `/topic_reprocesar` no se hicieron: no tienen fuente en el sistema o el nombre ya es de otra orden
(ver la nota de entrega del grupo).
"""

from __future__ import annotations

import logging
import re
from datetime import datetime
from urllib.parse import quote
from zoneinfo import ZoneInfo

from rimay import ordenes
from rimay import ordenes_formato as f
from rimay.intenciones import RELLENO, plano
from rimay.ordenes import Boton, Contexto, ModuloAusente, Respuesta, contrato, modulo, orden
from rimay.ordenes_extra import _documento as _doc

log = logging.getLogger("qillqa.telegram")

ZONA = "America/Lima"

modulo("inicio", "🏠", "Inicio",
       "Lo que vale en cualquier tema: el resumen del día, su cuenta y sus permisos, el estado del asistente y los "
       "enlaces a Qillqa.")

# Dónde viven estas órdenes (claves de `chat.ORDEN_TEMAS`): son de todos los temas, pero la ayuda de un tema las pone
# primero solo donde son de casa (el General, Coordinación y Consultas), para no tapar las órdenes propias de cada tema.
_EQUIPO = ("general", "coordinacion", "consultas")
_CONSULTAS = ("consultas",)

# Los módulos que el asistente puede consultar, por su contrato, en el orden del trabajo de la entidad.
CONTRATOS = (
    ("recibidos.v1", "Mesa de Partes"), ("documentos.v1", "Gestión documental"), ("agenda.v1", "Agenda"),
    ("tareas.v1", "Tareas"), ("proyectos.v1", "Proyectos de ley"), ("semanas.v1", "Semana de representación"),
    ("normas.v1", "Yachay"), ("cuadernos.v1", "Cuadernos"), ("observatorio.v1", "Observatorio"),
    ("piezas.v1", "Piezas de prensa"), ("medios.v2", "Mediateca"), ("rendiciones.v1", "Viáticos"),
    ("directorio.v1", "Directorio"), ("calendario.v1", "Calendario"), ("biblioteca.v1", "Biblioteca"),
    ("identidad.v1", "Cuentas"), ("plataforma.v1", "Plataforma"),
)

NUNCA_DESDE_EL_CHAT = ("firmar", "numerar", "aprobar una revisión que numera", "eliminar",
                       "generar el informe de la Semana", "publicar contenido oficial")

_ROLES = {"administrador": "Administrador", "invitado": "Invitado"}


def _hoy_legible() -> str:
    return f.fecha(datetime.now(ZoneInfo(ZONA)), con_hora=True)


def _rol(rol: str) -> str:
    return _ROLES.get(rol, (rol or "").replace("_", " ").capitalize()) or "Sin rol"


def _opcional(nombre: str):
    """El contrato si está montado; None si no (o si no hay anfitrión). Nunca lanza: lo usan las órdenes que informan."""
    try:
        from tiqsi.modulo import opcional

        return opcional(nombre)
    except Exception:  # noqa: BLE001: sin anfitrión, nada está montado
        return None


async def _ficha_propia(ctx: Contexto) -> dict | None:
    """La ficha de la cuenta de quien pregunta («identidad.v1».cuenta), o None si no está resuelta o no se pudo leer."""
    if ctx.usuario_id is None:
        return None
    identidad = _opcional("identidad.v1")
    if identidad is None:
        return None
    try:
        return await identidad.cuenta(ctx.usuario_id)
    except Exception:  # noqa: BLE001: sin la ficha se responde con lo que dice el contexto
        log.exception("Órdenes: no se pudo leer la cuenta de quien pregunta")
        return None


def _vinculadas() -> set[str]:
    """Las cuentas de Qillqa que tienen un Telegram vinculado (TELEGRAM_CUENTAS): solo los nombres de cuenta."""
    from rimay.config import config
    from rimay.telegram import cuentas_autorizadas

    return set(cuentas_autorizadas(config.telegram_cuentas).values())


# --- lo que la persona puede hacer, con las reglas del motor ----------------------------------------------------------

def puede(ctx: Contexto) -> dict[str, bool]:
    """Los tres niveles del chat para esta persona, decididos igual que el motor (`ordenes.sin_permiso`)."""
    return {"leer": ctx.rol != "invitado", "gestionar": ctx.puede_escribir(), "administrar": ctx.es_admin}


def _cuantas(ctx: Contexto) -> dict[str, int]:
    """Cuántas órdenes del registro puede usar: de consulta, con confirmación y de administración."""
    cuenta = {"consulta": 0, "gestiona": 0, "administra": 0, "sin_permiso": 0}
    for o in ordenes.REGISTRO:
        if ordenes.sin_permiso(o, ctx):
            cuenta["sin_permiso"] += 1
        elif o.permiso == "administrador":
            cuenta["administra"] += 1
        elif o.escribe:
            cuenta["gestiona"] += 1
        else:
            cuenta["consulta"] += 1
    return cuenta


def _lineas_de_permiso(ctx: Contexto) -> list[str]:
    p = puede(ctx)
    return [
        ("✅" if p["leer"] else "🔒") + " <b>Consultar</b>: listas, fichas y búsquedas de cada módulo",
        ("✅" if p["gestionar"] else "🔒") + " <b>Gestionar con confirmación</b>: crear y actualizar registros; nada cambia "
        "hasta que usted confirma",
        ("✅" if p["administrar"] else "🔒") + " <b>Administrar el asistente</b>: cuentas, temas y auditoría",
    ]


def _quien(ctx: Contexto, ficha: dict | None) -> str:
    """Una línea: con qué cuenta habla usted con el asistente."""
    if ctx.usuario_id is None:
        if ctx.origen == "telegram":
            return ("🔓 Su Telegram aún no está vinculado a una cuenta de Qillqa: puede consultar, pero no hacer cambios. "
                    "Lo vincula el administrador.")
        return "🔓 No se reconoció su cuenta de Qillqa: puede consultar, pero no hacer cambios."
    nombre = (ficha or {}).get("nombre") or (ficha or {}).get("nombre_completo") or ctx.cuenta or "su cuenta"
    return f"👤 Usted entra como <b>{f.e(nombre)}</b> · {f.e(_rol(ctx.rol))}."


def _palabras(texto: str) -> list[str]:
    """Las palabras de lo escrito, en minúsculas y sin tildes (la «ñ» se queda)."""
    return re.findall(r"[a-z0-9ñ]+", plano(texto or ""))


def _sobra(args: str, propias: frozenset[str] = frozenset()) -> bool:
    """¿Lo escrito tras una orden que no pide dato dice algo más que relleno o las palabras de la propia orden? Pasa
    cuando el motor corre una frase que empieza con el nombre de la orden («estado de mi trámite» → /estado de mi
    trámite): entonces la orden no contesta como si no lo hubiera, sino que dice que no entendió."""
    return any(p not in RELLENO and p not in propias for p in _palabras(args))


# --- /start ---------------------------------------------------------------------------------------------------------

# «/start» e «/inicio» eran otros nombres de «/ayuda»: ahora son la bienvenida con la cuenta de quien escribe.
ordenes.sumar_alias("ayuda", quitar=("start", "inicio"))


# El dato de un enlace profundo de Telegram («t.me/<bot>?start=<dato>»): una sola pieza de letras, números, «_» y «-».
_DATO_DE_ENLACE = re.compile(r"[A-Za-z0-9_-]{1,64}")


@orden("start", "inicio", "Bienvenida", alias=("inicio",), menu=False,
       temas=_EQUIPO)
async def _start(args: str, ctx: Contexto) -> Respuesta | str:
    if _DATO_DE_ENLACE.fullmatch(args.strip()):
        args = ""   # «/start abc123» desde un enlace: la bienvenida (hoy ningún enlace del sistema lleva un dato)
    if _sobra(args, frozenset({"inicio", "start", "empezar", "comenzar"})):
        return ordenes.no_entendi(ctx)      # «inicio de la sesión» no es la bienvenida
    ficha = await _ficha_propia(ctx)
    p = puede(ctx)
    if p["administrar"]:
        alcance = "Puede consultar, gestionar con confirmación y administrar el asistente. "
    elif p["gestionar"]:
        alcance = "Puede consultar y, con confirmación, gestionar desde el chat. "
    else:
        alcance = ""   # `_quien` ya dice que solo consulta
    texto = f.armar(ordenes.bienvenida(ctx), _quien(ctx, ficha) + f"\n{f.e(alcance)}Lo de este tema: /menu · Su cuenta: /perfil")
    return Respuesta(texto, botones=[Boton("Menú del tema", "/menu"), Boton("Resumen del día", "/resumen"),
                                     Boton("Mi perfil", "/perfil"), Boton("Ayuda", "/ayuda")])


# --- /perfil y /permisos --------------------------------------------------------------------------------------------

@orden("perfil", "inicio", "Mi cuenta", alias=("sesion",),
       temas=_EQUIPO, frases=("mi perfil", "mi cuenta", "quien soy"))
async def _perfil(_args: str, ctx: Contexto) -> Respuesta:
    ficha = await _ficha_propia(ctx)
    donde = "Telegram" if ctx.origen == "telegram" else "el chat de Qillqa"
    if ctx.usuario_id is None:
        return Respuesta(f.armar(f.encabezado("👤", "Mi cuenta", f"Desde {donde}"), _quien(ctx, None),
                                 f.seccion("Qué puede hacer desde el chat", _lineas_de_permiso(ctx))),
                         botones=[Boton("Mis permisos", "/permisos")])
    datos = [f.campo("Nombre", (ficha or {}).get("nombre") or (ficha or {}).get("nombre_completo"), "👤"),
             f.campo("Usuario", (ficha or {}).get("usuario") or ctx.cuenta, "🔑"),
             f.campo("Cargo", (ficha or {}).get("cargo_vigente") or (ficha or {}).get("cargo"), "💼"),
             f.campo("Rol", _rol((ficha or {}).get("rol") or ctx.rol), "🎖️")]
    if ficha is not None and not ficha.get("activo", True):
        datos.append("⏸️ <b>Su cuenta está desactivada en Qillqa.</b>")
    if ctx.origen == "telegram" and ctx.cuenta:
        datos.append("📱 Su Telegram está vinculado a esta cuenta.")
    nota = "" if ficha is not None else f.pie("Las cuentas de Qillqa no respondieron: se muestra lo que sabe el asistente.")
    return Respuesta(f.armar(f.encabezado("👤", "Mi cuenta", f"Desde {donde}"), f.seccion("Datos", datos),
                             f.seccion("Qué puede hacer desde el chat", _lineas_de_permiso(ctx)), nota),
                     botones=[Boton("Mis permisos", "/permisos"), Boton("Mis tareas", "/mistareas")])


@orden("permisos", "inicio", "Lo que puedo hacer desde el chat", menu=False,
       temas=_EQUIPO, frases=("mis permisos", "que permisos tengo"))
async def _permisos(_args: str, ctx: Contexto) -> str:
    n = _cuantas(ctx)
    total = n["consulta"] + n["gestiona"] + n["administra"]
    cifras = f.tabla([("🔎", "De consulta", n["consulta"]), ("✍️", "Con confirmación", n["gestiona"]),
                      ("🛠️", "De administración", n["administra"]), ("🔒", "Sin permiso", n["sin_permiso"])])
    return f.armar(
        f.encabezado("🔐", "Mis permisos", f"{total} órdenes a su alcance"),
        _quien(ctx, await _ficha_propia(ctx)),
        f.seccion("Desde el chat", _lineas_de_permiso(ctx)),
        cifras,
        f.seccion("Nunca desde el chat", ["Se hace en Qillqa: " + f.e(", ".join(NUNCA_DESDE_EL_CHAT)) + "."]),
        f.pie("Cada módulo valida además sus propias reglas al aplicar un cambio."),
    )


# --- /estado y /version ---------------------------------------------------------------------------------------------

def _telegram_legible() -> str:
    from rimay import telegram as tg

    if tg.lee_el_grupo():
        return "🟢 <b>Telegram:</b> configurado (envía avisos y lee el grupo)"
    if tg.activo():
        return "🟠 <b>Telegram:</b> solo envía (falta el grupo que lee)"
    return "⚪ <b>Telegram:</b> apagado en esta instalación"


def _modulos() -> tuple[list[str], list[str]]:
    """(montados, ausentes), por su nombre legible."""
    montados, ausentes = [], []
    for nombre, legible in CONTRATOS:
        (montados if _opcional(nombre) is not None else ausentes).append(legible)
    return montados, ausentes


@orden("estado", "inicio", "Estado del asistente", temas=_CONSULTAS,
       frases=("estado del asistente", "estado del bot"))
async def _estado(args: str, ctx: Contexto) -> str:
    if _sobra(args, frozenset({"estado", "asistente", "bot", "chat", "rimay", "sistema"})):
        return ordenes.no_entendi(ctx)      # «estado de mi trámite» no es el estado del asistente
    montados, ausentes = _modulos()
    cuenta = (f"👤 <b>Cuenta:</b> {f.e(ctx.cuenta or 'resuelta')} · {f.e(_rol(ctx.rol))}" if ctx.usuario_id is not None
              else "🔓 <b>Cuenta:</b> sin vincular (solo consultas)")
    return f.armar(
        f.encabezado("🩺", "Estado del asistente", _hoy_legible()),
        "\n".join([_telegram_legible(),
                   "🔗 <b>Enlaces a Qillqa:</b> " + ("configurados" if ctx.base else "sin la dirección pública"),
                   cuenta,
                   f"🧭 <b>Desde:</b> {'Telegram' if ctx.origen == 'telegram' else 'el chat de Qillqa'}"
                   + (f" · tema <code>{f.e(ctx.tema)}</code>" if ctx.tema else "")]),
        f.seccion(f"Módulos disponibles ({len(montados)})", [f.e(", ".join(montados))] if montados else ["Ninguno."]),
        f.seccion(f"No disponibles ({len(ausentes)})", [f.e(", ".join(ausentes))]) if ausentes else "",
        f.pie("Lo que depende de un módulo no disponible responde que no está, sin fallar."),
    )


@orden("version", "inicio", "Versión de Qillqa", menu=False, temas=("qillqa-novedades", "consultas"),
       frases=("que version", "version de qillqa", "version del sistema"))
async def _version(args: str, ctx: Contexto) -> Respuesta | str:
    if _sobra(args, frozenset({"version", "versiones", "qillqa", "sistema", "chat", "rimay", "asistente", "bot",
                               "actual", "instalada"})):
        return ordenes.no_entendi(ctx)      # «versión del proyecto» no es la versión de Qillqa
    lineas = []
    plataforma = _opcional("plataforma.v1")
    v = None
    if plataforma is not None:
        try:
            v = await plataforma.version()
        except Exception:  # noqa: BLE001: una superficie anterior (sin `version`) o un fallo: la versión no se dice
            log.exception("Órdenes: /version no pudo leer «plataforma.v1».version")
            v = None
    if v:
        commit = str(v.get("commit") or "")[:7]
        lineas += [f.campo("Qillqa", v.get("version"), "🏛️"),
                   f.campo("Código", " · ".join(x for x in (commit, f.fecha(v.get("fecha_commit"), con_hora=True)) if x), "🔢"),
                   f.campo("En marcha desde", f.fecha(v.get("arranque"), con_hora=True), "⏱️")]
    else:
        lineas.append("ℹ️ La versión de Qillqa no está disponible en este momento.")
    try:
        from rimay.manifiesto import VERSION as VERSION_CHAT

        lineas.append(f.campo("Chat (Rimay)", VERSION_CHAT, "💬"))
    except Exception:  # noqa: BLE001: sin el manifiesto, la versión del chat no se dice
        pass
    lineas.append(f.cifra("Órdenes del asistente", len(ordenes.REGISTRO), "🧭"))
    botones = [Boton("Novedades", "/novedades")] if ordenes.buscar_orden("novedades") else []
    return Respuesta(f.armar(f.encabezado("🏷️", "Versión"), "\n".join(x for x in lineas if x)), botones=botones)


# --- /menu ----------------------------------------------------------------------------------------------------------

# Lo esencial fuera de un tema: lo que más se consulta, si está registrado.
ESENCIALES = ("resumen", "hoy", "pendientes", "mistareas", "porfirmar", "esperanrespuesta", "semana", "perfil")


def _tema_pedido(texto: str) -> str | None:
    """La clave de un tema (`chat.ORDEN_TEMAS`) a partir de lo que se escribió: la clave o casi («Recibidos congreso»)."""
    from rimay import chat as svc

    t = (texto or "").strip().lower()
    if t in svc.ORDEN_TEMAS:
        return t
    s = svc.slug(t)
    return s if s in svc.ORDEN_TEMAS else None


def _linea(o) -> str:
    """«/orden ejemplo · descripción» (la forma de la ayuda)."""
    ejemplo = f" {o.ejemplo}" if o.ejemplo else ""
    return f"/{o.nombre}{f.e(ejemplo)} · {f.e(o.descripcion)}"


def _corta(o) -> str:
    """«/orden · descripción», sin el ejemplo: la forma breve de /menu (2026-11-10, Edison: «conciso, no abrumador»).
    El ejemplo de cada una lo da /ayuda."""
    return f"/{o.nombre} · {f.e(o.descripcion)}"


def _botones_de(lista) -> list[Boton]:
    return [Boton(f"/{o.nombre}"[:ordenes.MAX_ETIQUETA], f"/{o.nombre}") for o in lista][:ordenes.MAX_BOTONES]


@orden("menu", "inicio", "Órdenes de este tema", ejemplo="agenda", temas=_EQUIPO,
       frases=("menu del tema", "menu de ordenes"))
async def _menu(args: str, ctx: Contexto) -> Respuesta | str:
    pedido = args.strip()
    tema = ctx.tema
    if pedido:
        tema = _tema_pedido(pedido)
        if tema is None:
            return f.armar(f.nada(f"No conozco el tema «{pedido}»."),
                           "Escriba /menu dentro del tema, o su clave: <code>/menu agenda</code>, <code>/menu recibidos</code>.")
    propias = [o for o in ordenes.del_tema(tema) if o.nombre not in ("menu", "start") and not ordenes.sin_permiso(o, ctx)] if tema else []
    if not propias:
        esenciales = [o for o in (ordenes.buscar_orden(n) for n in ESENCIALES) if o is not None and not ordenes.sin_permiso(o, ctx)]
        sub = f"El tema «{tema}» no tiene órdenes propias" if tema else "Lo más consultado"
        return Respuesta(f.armar(f.encabezado("🧭", "Menú", sub), "\n".join(_corta(o) for o in esenciales),
                                 f.pie("Dentro de un tema, /menu muestra lo de ese tema.")),
                         botones=_botones_de(esenciales))
    directas = [o for o in propias if not o.ejemplo and not o.escribe]
    con_dato = [o for o in propias if o.ejemplo and not o.escribe]
    cambios = [o for o in propias if o.escribe]
    return Respuesta(
        f.armar(f.encabezado("🧭", "Menú del tema", tema),
                f.seccion("Con un toque", [_corta(o) for o in directas]),
                f.seccion("Con un dato", [_corta(o) for o in con_dato]),
                f.seccion("Gestionar (pide confirmación)", [_corta(o) for o in cambios]),
                f.pie("El ejemplo de cada una: /ayuda. En cualquier tema: /buscar, /resumen.")),
        botones=_botones_de(directas))


# --- /resumen: el día de la entidad, con las órdenes de siempre ------------------------------------------------------

# Cada parte del resumen es una orden que ya existe (la primera que esté registrada, sin dato obligatorio): (módulo de
# la ayuda, órdenes candidatas, botón para seguir).
PARTES_DEL_DIA = (
    ("agenda", ("hoy",), Boton("La semana", "/semana")),
    ("mesa", ("pendientes",), Boton("Vencimientos", "/vencimientos")),
    ("documentos", ("porfirmar",), Boton("Documentos", "/documentos")),
    ("tareas", ("vencidas", "tareas"), Boton("Mis tareas", "/mistareas")),
)
# La sección de un tema → la parte que va primero cuando el resumen se pide dentro de ese tema.
_PARTE_DE_SECCION = {"Agenda": "agenda", "Mesa de Partes": "mesa", "Documentos": "documentos"}
# Lo que se dice con «resumen» y no nombra una sección: con ellas va el resumen entero («/resumen de hoy»).
_SECCION = {"documento": "documentos", "firma": "documentos", "firmas": "documentos", "porfirmar": "documentos",
            "firmar": "documentos", "recibido": "mesa", "evento": "agenda", "actividades": "agenda", "tarea": "tareas"}
_DEL_DIA = frozenset({"resumen", "hoy", "dia", "diario", "ahora", "despacho", "entidad", "entero", "completo", "todo", "general",
                      "jornada"})


async def _una_parte(o, ctx: Contexto) -> str:
    """El texto de una orden de lectura corrida como si la pidiera esta persona ("" si no puede o pide un dato)."""
    if ordenes.sin_permiso(o, ctx):
        return ""
    try:
        r = await o.manejar("", ctx)
    except ModuloAusente as x:
        return f.nada(f"{x} no está disponible en este momento en Qillqa.")
    except (ValueError, PermissionError) as x:
        return f.error(str(x))
    except Exception:  # noqa: BLE001: una parte rota no deja sin resumen a las demás
        log.exception("Órdenes: /resumen no pudo leer /%s", o.nombre)
        return f.error(f"No se pudo leer /{o.nombre} en este momento.")
    texto = r.texto if isinstance(r, Respuesta) else r if isinstance(r, str) else ""
    # Una orden que pide un dato obligatorio no es parte del resumen: se prueba la siguiente candidata.
    return "" if texto.startswith("✍️ <b>Falta un dato</b>") else texto


async def _parte(nombres: tuple[str, ...], ctx: Contexto) -> str:
    """El texto de la primera orden de `nombres` que está registrada y responde sin pedir un dato."""
    for nombre in nombres:
        o = ordenes.buscar_orden(nombre)
        if o is None or o.manejar is None or o.escribe or o.nombre != nombre:
            continue
        texto = await _una_parte(o, ctx)
        if texto:
            return texto
    return ""


@orden("resumen", "inicio", "Resumen del día", ejemplo="agenda",
       temas=_EQUIPO, frases=("resumen del dia", "resumen de hoy", "resumen de la entidad"))
async def _resumen(args: str, ctx: Contexto) -> Respuesta | str:
    partes = list(PARTES_DEL_DIA)
    claves = {p[0] for p in partes}
    palabras = _palabras(args)
    # «/resumen agenda», «resumen de la agenda»: las secciones que se nombren. Las palabras de tiempo y de relleno
    # («de hoy», «del día») no nombran nada: con ellas va el resumen entero.
    nombradas = {c for c in (_SECCION.get(w) or ordenes.ALIAS_MODULO.get(w, w) for w in palabras) if c in claves}
    if nombradas:
        partes = [p for p in partes if p[0] in nombradas]
    elif any(w not in RELLENO and w not in _DEL_DIA for w in palabras):
        return Respuesta(
            f.armar(f.encabezado("🗞️", "Resumen del día"),
                    f"ℹ️ El resumen es el del día: entero o de una sección (agenda, mesa, documentos o tareas). "
                    f"No tiene una parte «{f.e(args.strip())}».",
                    f.pie("Toque el que quiere, o escriba /resumen solo.")),
            botones=[Boton("Resumen entero", "/resumen")] + [Boton(f"De {c}", f"/resumen {c}") for c, _n, _b in partes])
    primera = _PARTE_DE_SECCION.get(ctx.seccion)
    partes.sort(key=lambda p: p[0] != primera)
    import asyncio

    textos = await asyncio.gather(*(_parte(nombres, ctx) for _clave, nombres, _b in partes))
    bloques = [t for t in textos if t]
    if not bloques:
        return f.armar(f.encabezado("🗞️", "Resumen del día", _hoy_legible()), f.nada("No hay nada que resumir por ahora."))
    return Respuesta(f.armar(f.encabezado("🗞️", "Resumen del día", _hoy_legible()), *bloques),
                     botones=[b for _c, _n, b in partes if ordenes.buscar_orden(b.orden)])


# --- /abrir: el enlace a la ficha en la web de Qillqa ---------------------------------------------------------------

# Prefijos que la página `/ir?a=<prefijo>:<id>` de la web sabe abrir (la misma regla que los vínculos del chat).
PREFIJOS = {"doc", "pl", "sr", "persona", "inst", "tarea", "evento", "entrada", "rend"}
_REFERENCIA = re.compile(r"^(?P<clase>[a-zñ]+)\s*(?:n(?:ro|umero|úmero)?[.°º]*)?\s*(?P<id>[\w./-]+)$", re.I)
_DOCUMENTO = re.compile(r"^(?:el |la )?(?:documento|doc)\b\s*(?P<resto>.*)$", re.I)
_CLASES = {"recibido": "recibido", "entrada": "recibido", "documento": "documento", "doc": "documento",
           "tarea": "tarea", "evento": "evento", "actividad": "evento", "proyecto": "proyecto"}


async def _resolver(clase: str, ident: str) -> tuple[str, str, str] | str:
    """(referencia para `/ir`, nombre legible, orden de la ficha) o el mensaje de por qué no se puede abrir."""
    numero = int(ident) if ident.isdigit() else None
    if clase == "proyecto":
        q = ident.lower()
        lista = await contrato("proyectos.v1", "Proyectos de ley").para_openproject()
        x = next((x["proyecto"] for x in lista if q in (str(x["proyecto"].get("codigo") or "").lower(),
                                                         str(x["proyecto"].get("numero_oficial") or "").lower(),
                                                         str(x["proyecto"]["id"]))), None)
        if x is None:
            return f"No encontré el proyecto «{ident}». La lista: /proyectos"
        return f"pl:{x['id']}", f"el proyecto {x.get('codigo') or x['id']}", f"/proyecto {x.get('codigo') or x['id']}"
    if numero is None:
        return f"Escriba el número: «/abrir {clase} 128»."
    if clase == "recibido":
        x = await contrato("recibidos.v1", "La Mesa de Partes").ficha(numero)
        if x is None:
            return f"No hay un recibido N.º {numero} en la Mesa de Partes."
        return f"entrada:{x['id']}", f"el recibido N.º {x['id']}", f"/recibido {x['id']}"
    if clase == "tarea":
        t = await contrato("tareas.v1", "Las Tareas").tarea(numero)
        if t is None or t.get("eliminado_en"):
            return f"No hay una tarea N.º {numero}."
        return f"tarea:{numero}", f"la tarea N.º {numero}", f"/tarea {numero}"
    e = await contrato("agenda.v1", "La Agenda").evento(numero)
    if e is None or e.get("estado") in ("propuesto", "descartado"):
        return f"No hay una actividad confirmada N.º {numero} en la Agenda."
    return f"evento:{numero}", f"la actividad N.º {numero}", f"/evento {numero}"


# Un documento se nombra igual que en el grupo de Documentos: «245», «OF 245», «oficio 245-2026» o su id en Qillqa
# («#88»). La referencia y la búsqueda de los que llevan ese número son las de `_documento.py`, en un solo lugar.


async def _documento_visible(c, doc_id: int, ctx: Contexto) -> bool:
    """¿Se puede abrir aquí ese documento? Lo público, siempre; un borrador privado, solo en un lugar que el motor marca
    privado (`ctx.privado`: «Mis notas» de la web) y si es de quien pregunta (lo decide el contrato: `ficha_completa`
    lanza ValueError si esa cuenta no lo ve). Un `canal_id` en None no es privado: en Telegram es el General o un tema
    sin canal, que lee todo el grupo."""
    if doc_id in await c.publicos([doc_id]):
        return True
    if not ctx.privado or ctx.usuario_id is None:
        return False
    try:
        await c.ficha_completa(doc_id, usuario_id=ctx.usuario_id)
        return True
    except (ValueError, PermissionError, AttributeError):
        return False


async def _resolver_documento(texto: str, ctx: Contexto) -> tuple[str, str, str] | Respuesta | str:
    """El documento que se nombró, como `_resolver`; si varios llevan ese número, la respuesta que los ofrece."""
    ref = _doc.referencia(texto)
    if ref is None:
        return "Diga el número del documento (245, OF 245, oficio 245-2026) o su id en Qillqa (#88)."
    if ref[0] == "id":
        doc_id = ref[1]
        if not await _documento_visible(contrato("documentos.v1", _doc.DOCS), doc_id, ctx):
            return f"No encontré un documento con el id #{doc_id} que se pueda abrir aquí."
        return f"doc:{doc_id}", f"el documento #{doc_id}", f"/documento #{doc_id}"
    # En un lugar compartido, solo lo público; en «Mis notas» (`ctx.privado`), también los borradores propios.
    hallados = await _doc.candidatos(ref, ctx.usuario_id if ctx.privado else None)
    n = ref[1]
    if not hallados:
        return f"No encontré un documento con el número {n}."
    if len(hallados) > 1:
        filas_ = [f.fila(None, _doc.corta(d), f.corto(d.get("asunto"), 50), negrita=True) for d in hallados[:6]]
        return Respuesta(f.armar(f.encabezado("🤔", "Varios documentos", f"con el número {n}"), "\n".join(filas_),
                                 f.pie("Toque el que quiere abrir.")),
                         botones=[Boton(_doc.corta(d)[:ordenes.MAX_ETIQUETA], f"/abrir documento #{d['id']}")
                                  for d in hallados[:6]])
    d = hallados[0]
    return f"doc:{d['id']}", f"el documento {_doc.corta(d)}", f"/documento #{d['id']}"


def enlace(base: str, referencia: str) -> str:
    """La dirección que abre una ficha en la web de Qillqa (puro)."""
    return f"{base.rstrip('/')}/ir?a={quote(referencia, safe=':')}"


@orden("abrir", "inicio", "Enlace a un registro en Qillqa", ejemplo="recibido 128", temas=_EQUIPO,
       frases=(r"^(?:abre|abrir|abreme)\s+(?:el |la )?(?P<arg>(?:recibido|documento|tarea|evento|actividad|proyecto)\s+[\w./#-]+(?:\s+[\w./-]+)?)$",))
async def _abrir(args: str, ctx: Contexto) -> Respuesta | str:
    a = args.strip()
    crudo = re.fullmatch(r"([a-z]+):(\d+)", a.lower())
    if crudo and crudo.group(1) in PREFIJOS:
        referencia, legible, ficha = a.lower(), a.lower(), ""
    else:
        doc = _DOCUMENTO.match(a)
        m = None if doc else _REFERENCIA.match(a)
        clase = "documento" if doc else _CLASES.get(m.group("clase").lower()) if m else None
        if clase is None:
            return f.uso("/abrir", "recibido 128",
                          "Diga qué abrir y su número: recibido, documento, tarea, evento (o actividad) o proyecto.")
        hallado = await (_resolver_documento(doc.group("resto"), ctx) if doc else _resolver(clase, m.group("id")))
        if isinstance(hallado, Respuesta):
            return hallado
        if isinstance(hallado, str):
            return f.nada(hallado)
        referencia, legible, ficha = hallado
    botones = [Boton("Ver la ficha aquí", ficha)] if ficha else []
    if not ctx.base:
        return Respuesta(f.armar(f.encabezado("↗️", "Abrir en Qillqa"),
                                 f.nada("Esta instalación no tiene configurada la dirección pública de Qillqa: no puedo dar el enlace."),
                                 f.pie(f"La ficha, aquí: {ficha}") if ficha else ""), botones=botones)
    url = enlace(ctx.base, referencia)
    return Respuesta(f.armar(f.encabezado("↗️", "Abrir en Qillqa"),
                             f'<a href="{f.e(url)}">Abrir {f.e(legible)} en Qillqa</a>',
                             f.pie("Se abre con su sesión de Qillqa; sin sesión, pide entrar primero.")), botones=botones)


# --- otros nombres de órdenes que ya existen --------------------------------------------------------------------------

ordenes.sumar_alias("buscar", "consultar")
ordenes.sumar_alias("operaciones", "admin_auditoria")


# --- administración del asistente (solo el administrador, fuera del menú) --------------------------------------------

_MARCA_OP = {"pendiente": "⏳", "hecha": "✅", "cancelada": "✖️", "vencida": "⌛", "rechazada": "🔒", "fallida": "⚠️"}


@orden("admin_estado", "inicio", "(Administración) Estado con cifras", menu=False,
       permiso="administrador")
async def _admin_estado(_args: str, ctx: Contexto) -> str:
    from rimay import operaciones
    from rimay.config import config

    montados, ausentes = _modulos()
    vinculadas = _vinculadas()
    try:
        ultimas = await operaciones.ultimas(50)
    except Exception:  # noqa: BLE001: sin la tabla, el resto del estado sigue valiendo
        log.exception("Órdenes: /admin_estado no pudo leer las operaciones")
        ultimas = None
    por_estado: dict[str, int] = {}
    for op in ultimas or []:
        por_estado[op.get("estado") or ""] = por_estado.get(op.get("estado") or "", 0) + 1
    ops = (f.tabla([(_MARCA_OP.get(e, "•"), e.capitalize(), n) for e, n in sorted(por_estado.items())]) if por_estado
           else f.nada("No se pudieron leer las operaciones.") if ultimas is None else f.nada("Todavía no hay operaciones."))
    return f.armar(
        f.encabezado("🛠️", "Administración · Estado", _hoy_legible()),
        "\n".join([_telegram_legible(),
                   f"📱 <b>Telegram vinculados:</b> {len(vinculadas)} cuenta{'s' if len(vinculadas) != 1 else ''}"
                   if config.telegram_cuentas else "📱 <b>Telegram vinculados:</b> sin lista (escribe el grupo entero, a nombre del puente)",
                   "🤖 <b>Cuenta del puente:</b> " + ("configurada" if config.telegram_usuario else "la del primer administrador"),
                   "🔗 <b>Dirección pública:</b> " + ("configurada" if ctx.base or config.qillqa_url_publica else "sin configurar")]),
        f.tabla([("🧭", "Órdenes", len(ordenes.REGISTRO)), ("📋", "En el menú «/»", len(ordenes.menu())),
                 ("🔎", "Buscadores", len(ordenes.BUSCADORES)), ("🟢", "Módulos montados", len(montados)),
                 ("⚪", "Módulos ausentes", len(ausentes))]),
        f.seccion("No disponibles", [f.e(", ".join(ausentes))]) if ausentes else "",
        f.seccion("Operaciones (las últimas 50)", [ops]),
        f.pie("El detalle de las operaciones: /operaciones · Las cuentas: /admin_usuarios · Los temas: /admin_topics"),
    )


_FILTROS_CUENTA = {"activas": "activas", "activos": "activas", "inactivas": "inactivas", "inactivos": "inactivas",
                   "telegram": "telegram", "vinculadas": "telegram", "vinculados": "telegram"}


@orden("admin_usuarios", "inicio", "(Administración) Cuentas de Qillqa",
       ejemplo="activas", menu=False, permiso="administrador")
async def _admin_usuarios(args: str, _ctx: Contexto) -> str:
    cuentas = list(await contrato("identidad.v1", "Las cuentas de Qillqa").cuentas())
    vinculadas = _vinculadas()
    filtro = args.strip().lower()
    clase = _FILTROS_CUENTA.get(filtro)
    if filtro and clase is None:
        cuentas = [c for c in cuentas if (c.get("rol") or "").lower() == filtro]
    elif clase == "activas":
        cuentas = [c for c in cuentas if c.get("activo")]
    elif clase == "inactivas":
        cuentas = [c for c in cuentas if not c.get("activo")]
    elif clase == "telegram":
        cuentas = [c for c in cuentas if c.get("usuario") in vinculadas]
    if not cuentas:
        return f.armar(f.encabezado("👥", "Administración · Cuentas"), f.nada("No hay cuentas con ese filtro."))
    activas = [c for c in cuentas if c.get("activo")]
    inactivas = [c for c in cuentas if not c.get("activo")]

    def filas(xs):
        return [f.fila(None, c.get("nombre") or c.get("nombre_completo") or c.get("usuario") or "",
                       " · ".join(p for p in (c.get("usuario") or "", _rol(c.get("rol") or ""), c.get("cargo_vigente") or "",
                                              "📱 Telegram" if c.get("usuario") in vinculadas else "") if p))
                for c in xs]
    return f.armar(
        f.encabezado("👥", "Administración · Cuentas", f"{len(cuentas)} cuenta{'s' if len(cuentas) != 1 else ''}"),
        f.grupo("✅", "Activas", len(activas), filas(activas)),
        f.grupo("⏸️", "Desactivadas", len(inactivas), filas(inactivas)),
        f.pie("Sin datos de contacto. Filtros: activas, inactivas, telegram o un rol. Una cuenta: /admin_usuario <usuario>"),
    )


@orden("admin_usuario", "inicio", "(Administración) Una cuenta", ejemplo="ana",
       alias=("admin_permisos",), menu=False, permiso="administrador")
async def _admin_usuario(args: str, _ctx: Contexto) -> str:
    usuario = args.strip().lstrip("@")
    if not usuario:
        return f.uso("/admin_usuario", "ana", "Escriba el nombre de usuario de la cuenta en Qillqa.")
    identidad = contrato("identidad.v1", "Las cuentas de Qillqa")
    por_usuario = getattr(identidad, "por_usuario", None)
    if por_usuario is not None:
        c = await por_usuario(usuario)
    else:   # una superficie anterior, sin `por_usuario`
        c = next((x for x in await identidad.cuentas() if (x.get("usuario") or "").lower() == usuario.lower()), None)
    if c is None:
        return f.nada(f"No hay una cuenta «{usuario}» en Qillqa.")
    otro = Contexto(cuenta=c.get("usuario"), usuario_id=c.get("id") if c.get("activo") else None,
                    rol=(c.get("rol") or "") if c.get("activo") else "")
    vinculada = c.get("usuario") in _vinculadas()
    return f.armar(
        f.encabezado("👤", f"Cuenta · {c.get('usuario') or usuario}", "Activa" if c.get("activo") else "Desactivada"),
        f.seccion("Datos", [f.campo("Nombre", c.get("nombre") or c.get("nombre_completo"), "👤"),
                            f.campo("Cargo", c.get("cargo_vigente") or c.get("cargo"), "💼"),
                            f.campo("Rol", _rol(c.get("rol") or ""), "🎖️"),
                            "📱 Tiene un Telegram vinculado." if vinculada else "📵 Sin Telegram vinculado."]),
        f.seccion("Desde el chat", _lineas_de_permiso(otro) if c.get("activo") else ["🔒 Una cuenta desactivada no usa el asistente."]),
        f.pie("El Telegram se vincula en la configuración del puente (lo hace quien administra el servidor)."),
    )


async def _temas_y_hilos() -> tuple[list, dict[str, int], bool]:
    """Los temas del equipo (nunca directos, grupos ni privados), el mapa tema de Qillqa → tema de Telegram
    (`telegram.temas_del_grupo`) y si hay un mapa del grupo configurado. Solo lee."""
    from sqlalchemy import select

    from rimay import telegram as tg
    from rimay.db import SesionRimay
    from rimay.modelos import Canal

    async with SesionRimay() as s:
        temas = list((await s.execute(select(Canal).where(Canal.clase == "tema", Canal.visibilidad == "equipo",
                                                          Canal.archivado.is_(False)))).scalars())
    hilos = await tg.temas_del_grupo()
    return temas, hilos, bool(hilos)


@orden("admin_topics", "inicio", "(Administración) Temas y su enlace a Telegram", ejemplo="agenda",
       alias=("admin_temas", "topic_config"), menu=False, permiso="administrador")
async def _admin_topics(args: str, _ctx: Contexto) -> str:
    from rimay import chat as svc
    from rimay import telegram as tg

    temas, hilos, del_grupo = await _temas_y_hilos()
    pedido = args.strip()
    if pedido:
        clave = _tema_pedido(pedido)
        temas = [c for c in temas if c.clave == (clave or pedido) or svc.slug(c.nombre) == svc.slug(pedido)]
        if not temas:
            return f.nada(f"No hay un tema «{pedido}» en Qillqa. La lista: /admin_topics")

    def marca(c) -> str:
        if tg.es_general(c):
            return "es el General del grupo"
        if c.en_telegram is False or not tg.es_tema_publico(c):
            return "⚪ no sale a Telegram"
        return "📱 con tema en Telegram" if str(c.id) in hilos else "▫️ aún sin tema en Telegram"

    lugar = {k: i for i, k in enumerate(svc.ORDEN_TEMAS)}
    por_seccion: dict[str, list[str]] = {}
    for c in sorted(temas, key=lambda c: (lugar.get(c.clave, 999), c.nombre or "")):
        por_seccion.setdefault(svc.seccion_de(c) or "Otros temas", []).append(
            f"• {f.e(c.nombre)} · <code>{f.e(c.clave or str(c.id))}</code>\n      <i>{f.e(marca(c))}</i>")
    faltan = [k for k in svc.ORDEN_TEMAS if k not in {c.clave for c in temas}] if not pedido else []
    con_hilo = sum(1 for c in temas if str(c.id) in hilos)
    return f.armar(
        f.encabezado("🗂️", "Administración · Temas", f"{len(temas)} temas · {con_hilo} con tema en Telegram"),
        *[f.seccion(s, lineas) for s, lineas in por_seccion.items()],
        f.seccion("Claves sin tema en Qillqa", [f.e(", ".join(faltan))]) if faltan else "",
        "" if del_grupo or not tg.lee_el_grupo() else f.nada("Aún no hay temas de Telegram guardados para el grupo configurado."),
        f.pie("En Telegram, /temas lista los temas y /vincular <clave> dentro de un tema lo adopta."),
    )
