"""El motor de órdenes del asistente, uno solo para Telegram y para el chat de la web (2026-11-09, Edison: «con un solo
comando acceder a la información, herramientas y servicios de Qillqa desde Telegram… cada módulo de Qillqa debe tener sus
comandos»; 2026-11-10: las mismas órdenes en el chat de Qillqa y, además de consultar, gestionar).

Cada orden responde con lo que el módulo ofrece por su contrato («recibidos.v1», «agenda.v1»…, con
`tiqsi.modulo.opcional`): si el módulo no está montado, la orden lo dice y no falla. La respuesta tiene siempre la misma
forma (`ordenes_formato`). El menú «/» de Telegram, la ayuda y la ayuda de cada módulo salen de `REGISTRO`, en su orden.

- **Consultar es directo.** Una orden de lectura devuelve su texto (o una `Respuesta` con botones y adjuntos).
- **Gestionar pide confirmación.** Una orden que escribe (`escribe=True`) valida sin escribir y devuelve `Confirmar`; el
  motor la guarda como operación pendiente (`operaciones`) y quien la pidió la confirma o la cancela con un botón. Solo
  entonces corre `aplicar`. Todo queda en la tabla `operaciones_chat`.
- **Los permisos se validan aquí**, antes de manejar y otra vez antes de aplicar: `permiso="equipo"` (cuenta que no es
  de invitado) o `"administrador"`; escribir exige además una cuenta de Qillqa resuelta.
- **Una frase sin «/»** solo se interpreta en el tema `consultas` o cuando va dirigida al bot (`intenciones`).
- **Un módulo de antes nunca da una traza** (2026-11-10). Producción puede tener un rato el módulo sin actualizar: pedirle
  a su contrato una función que no trae lanza `FuncionAusente` (un `AttributeError`, así que `hasattr` y `getattr(c, n,
  None)` sirven para volver al camino anterior) y, si nadie la atrapa, se contesta que esa capacidad llega con la próxima
  actualización. `capacidad(c, nombre, legible)` y `tiene(c, nombre)` lo dicen de una función en particular.
- **Formulario guiado.** Una orden que escribe y llega sin datos contesta qué falta; la respuesta de quien la pidió a ese
  mensaje (mismo tema, 10 minutos) trae los datos y sigue a la confirmación (`ubicar_formulario`).

La entrada única es `atender(texto, ctx)`; `responder` se conserva para quien solo quiere el texto (las muestras).
Los grupos de órdenes de cada módulo viven en `ordenes_modulos` y en el paquete `ordenes_extra` (`ordenes_extra.cargar()`).
"""

from __future__ import annotations

import asyncio
import itertools
import logging
import re
import time
from dataclasses import dataclass, field
from typing import Awaitable, Callable

from rimay import ordenes_formato as f

log = logging.getLogger("qillqa.telegram")

PERMISOS = ("equipo", "administrador")
MAX_BOTONES = 8
MAX_ADJUNTOS = 5
MAX_ETIQUETA = 24            # lo que cabe en un botón del celular
MAX_ORDEN_BOTON = 60         # bytes: «or:» + la orden debe caber en los 64 de `callback_data`
ESPERA_BUSCADOR = 4.0        # segundos que `/buscar` espera a cada buscador
POR_BUSCADOR = 5
VENCE_FORMULARIO = 600.0     # segundos: lo que espera un formulario guiado la respuesta de quien pidió la orden
MAX_FORMULARIOS = 500


@dataclass
class Contexto:
    """Lo que una orden sabe de quien la pide y de dónde la pide."""
    cuenta: str | None = None          # usuario de Qillqa (nombre de usuario), o None
    usuario_id: int | None = None      # su id en Qillqa; None = sin resolver
    rol: str = ""                      # rol de Qillqa («administrador», «invitado»…); "" = desconocido
    origen: str = "telegram"           # «telegram» | «web»
    canal_id: int | None = None        # canal de Rimay donde se pidió; None en Telegram fuera de un canal de Qillqa (el
                                       # General, un tema sin canal, un grupo sin temas): NO quiere decir privado
    tema: str = ""                     # clave del tema (`chat.ORDEN_TEMAS`) o ""
    seccion: str = ""                  # categoría del tema o ""
    base: str = ""                     # QILLQA_URL_PUBLICA, para los enlaces
    invocada: str = ""                 # el nombre (o alias) con que se pidió la orden, sin «/» (lo pone el motor)
    privado: bool = False              # solo lo lee quien pregunta («Mis notas» de la web); Telegram nunca lo es

    @property
    def es_admin(self) -> bool:
        return self.rol == "administrador"

    def puede_escribir(self) -> bool:
        """Solo una cuenta de Qillqa resuelta y con rol conocido que no sea de invitado hace cambios desde el chat."""
        return self.usuario_id is not None and self.rol not in ("", "invitado")


@dataclass
class Boton:
    """Un atajo a otra orden: al pulsarlo corre `orden` como quien lo pulsó."""
    etiqueta: str                      # hasta 24 caracteres
    orden: str                         # p. ej. «/recibido 128» (hasta 60 bytes)


@dataclass
class Adjunto:
    """Un archivo que acompaña a la respuesta: por su ruta (no se borra ni se mueve) o por su contenido en memoria."""
    nombre: str                        # con extensión
    ruta: str | None = None
    contenido: bytes | None = None
    tipo: str = "application/octet-stream"


@dataclass
class Respuesta:
    texto: str                                             # HTML de Telegram (`ordenes_formato`)
    botones: list[Boton] = field(default_factory=list)     # hasta 8
    adjuntos: list[Adjunto] = field(default_factory=list)  # hasta 5
    operacion: int | None = None                           # operación pendiente: se pinta «Confirmar» y «Cancelar»
    cerradas: list[int] = field(default_factory=list)      # operaciones que esta respuesta cerró: sus botones se quitan
    formulario: int | None = None                          # lo pone el motor: la respuesta pide los datos de una orden

    def __post_init__(self):
        # 2026-11-10 (Edison): sin sangrías; cada renglón, alineado a la izquierda (salvo dentro de <pre>).
        self.texto = f.sin_sangria(self.texto)


@dataclass
class Confirmar:
    """Lo que devuelve `manejar` en una orden que escribe cuando todo está listo: falta solo el «sí» de la persona."""
    resumen: str                       # HTML: lo que se va a hacer, con los datos ya resueltos
    datos: dict                        # argumentos validados, serializables en JSON (los recibe `aplicar`)


@dataclass
class Orden:
    nombre: str                                     # sin «/», [a-z0-9_]
    modulo: str                                     # clave de `MODULOS`
    descripcion: str                                # para el menú «/» (corta)
    ejemplo: str = ""                               # argumento de ejemplo para la ayuda
    manejar: Callable[[str, Contexto], Awaitable] | None = None
    alias: tuple[str, ...] = field(default_factory=tuple)
    menu: bool = True                               # aparece en el menú «/» (Telegram admite 100)
    temas: tuple[str, ...] = field(default_factory=tuple)    # claves de los temas donde la orden vive
    escribe: bool = False                           # hace un cambio: pide confirmación y queda en `operaciones_chat`
    permiso: str = "equipo"                         # «equipo» | «administrador»
    aplicar: Callable[[dict, Contexto], Awaitable] | None = None
    frases: tuple = field(default_factory=tuple)    # cómo se pide en lenguaje natural (`intenciones`)
    origen: str = ""                                # el módulo de Python que la registró (para revisar el registro)


# Los módulos, en el orden en que la ayuda los muestra: (emoji, nombre, para qué).
MODULOS: dict[str, tuple[str, str, str]] = {}
REGISTRO: list[Orden] = []
# Cada vez que una orden reemplazó a otra del mismo nombre: (nombre, origen de la vieja, origen de la nueva). Las de
# `ordenes_extra` reemplazan a propósito a las de `ordenes_modulos`; que un grupo reemplace a otro grupo es un choque
# (lo vigila `tests/test_registro.py`).
REEMPLAZOS: list[tuple[str, str, str]] = []
# Los buscadores de `/buscar`: (nombre legible, módulo, función).
BUSCADORES: list[tuple[str, str, Callable[[str, Contexto], Awaitable[list]]]] = []


def modulo(clave: str, emoji: str, nombre: str, para_que: str) -> None:
    """Declara un módulo de la ayuda. La ayuda queda siempre al final."""
    MODULOS[clave] = (emoji, nombre, para_que)
    if clave != "ayuda" and "ayuda" in MODULOS:
        MODULOS["ayuda"] = MODULOS.pop("ayuda")


def orden(nombre: str, modulo_: str, descripcion: str, ejemplo: str = "", alias: tuple[str, ...] = (), menu: bool = True,
          *, temas: tuple[str, ...] = (), escribe: bool = False, permiso: str = "equipo", aplicar=None, frases: tuple = ()):
    """Decorador: registra una orden. La función recibe (argumentos, contexto).

    De lectura: devuelve el HTML de la respuesta o una `Respuesta`. Que escribe (`escribe=True`, con `aplicar=`): valida
    sin escribir y devuelve `Confirmar`, o un texto si falta algo. Registrar un nombre que ya existe lo reemplaza en su
    mismo lugar («la última gana»); lo que la nueva no declare de `temas` y `frases` lo hereda de la anterior.
    """
    if escribe and aplicar is None:
        raise ValueError(f"La orden /{nombre} escribe: necesita su función `aplicar`.")
    if permiso not in PERMISOS:
        raise ValueError(f"La orden /{nombre} declara un permiso desconocido: {permiso!r}.")

    def registrar(fn):
        nueva = Orden(nombre, modulo_, descripcion, ejemplo, fn, tuple(alias), menu,
                      tuple(temas), escribe, permiso, aplicar, tuple(frases), getattr(fn, "__module__", "") or "")
        lugar = next((i for i, o in enumerate(REGISTRO) if o.nombre == nombre), None)
        if lugar is None:
            REGISTRO.append(nueva)
        else:
            vieja = REGISTRO[lugar]
            if vieja.origen != nueva.origen:
                REEMPLAZOS.append((nombre, vieja.origen, nueva.origen))
            nueva.temas = nueva.temas or vieja.temas
            nueva.frases = nueva.frases or vieja.frases
            REGISTRO[lugar] = nueva
        return fn
    return registrar


def buscador(nombre_legible: str, modulo_: str):
    """Decorador: registra un buscador de `/buscar`. La función recibe (texto, contexto) y devuelve hasta 5 pares
    (línea en HTML, orden para abrirlo o ""). Registrar otra vez el mismo nombre lo reemplaza."""
    def registrar(fn):
        lugar = next((i for i, b in enumerate(BUSCADORES) if b[0] == nombre_legible), None)
        if lugar is None:
            BUSCADORES.append((nombre_legible, modulo_, fn))
        else:
            BUSCADORES[lugar] = (nombre_legible, modulo_, fn)
        return fn
    return registrar


def _llano(nombre: str) -> str:
    """«/Recibido@qillqa_bot» → «recibido»."""
    return nombre.lower().lstrip("/").split("@")[0]


_PARECE_ORDEN = re.compile(r"^/[a-z][a-z0-9_]{1,31}(?:@\w{1,64})?$", re.I)


def orden_desconocida(texto: str) -> str | None:
    """El nombre de la orden si `texto` empieza por una que no existe («/firmr 32» → «firmr»); None si existe o si no
    parece una orden (una ruta como «/home/x», un «/» suelto). Pura sobre el registro (2026-11-12)."""
    nombre = (texto or "").strip().partition(" ")[0]
    if not _PARECE_ORDEN.match(nombre) or buscar_orden(nombre) is not None:
        return None
    return _llano(nombre)


def respuesta_a_desconocida(nombre: str) -> str:
    """«No conozco esa orden», con las parecidas que sí existen (2026-11-12: antes, en la web, no había respuesta)."""
    import difflib

    nombres = sorted({o.nombre for o in REGISTRO if o.manejar is not None}
                     | {a for o in REGISTRO if o.manejar is not None for a in o.alias})
    cerca = difflib.get_close_matches(nombre, nombres, n=3, cutoff=0.6)
    texto = f"No conozco la orden /{nombre}."
    if cerca:
        texto += " ¿Quiso decir " + " o ".join(f"/{c}" for c in cerca) + "?"
    return texto + " Las de este tema: /ayuda."


def buscar_orden(nombre: str) -> Orden | None:
    n = _llano(nombre)
    return next((o for o in REGISTRO if o.nombre == n), None) or next((o for o in REGISTRO if n in o.alias), None)


def sumar_alias(nombre: str, *alias: str, quitar: tuple[str, ...] = ()) -> bool:
    """Suma (o quita) otros nombres a una orden ya registrada, sea de quien sea, sin volver a registrarla: su manejador,
    sus temas y sus frases quedan como están. Un alias que ya es el nombre o un alias de OTRA orden no se suma (lo
    anota el registro): dos dueños para un nombre harían que uno gane en silencio. → si la orden existe."""
    o = next((x for x in REGISTRO if x.nombre == nombre), None)
    if o is None:
        return False
    nuevos = []
    for a in alias:
        a = _llano(a)
        otra = next((x for x in REGISTRO if x is not o and (x.nombre == a or a in x.alias)), None)
        if otra is not None:
            log.warning("Órdenes: «%s» ya es de /%s; no se suma como alias de /%s", a, otra.nombre, nombre)
        elif a != o.nombre and a not in o.alias and a not in nuevos:
            nuevos.append(a)
    o.alias = tuple(a for a in o.alias if a not in quitar) + tuple(nuevos)
    return True


# Los canales temáticos que se crean al primer uso (`chat.canal_tematico`: «comision:educacion», «pl:3», «sr:2») viven,
# para las órdenes, en el tema fijo de su clase.
TEMA_DE_PREFIJO = {"comision:": "comisiones", "pl:": "proyectos", "sr:": "representacion"}


def tema_base(tema: str) -> str:
    """La clave de tema con que se buscan las órdenes de un tema: la misma, o la del tema fijo de un canal temático."""
    for prefijo, base in TEMA_DE_PREFIJO.items():
        if (tema or "").startswith(prefijo):
            return base
    return tema or ""


def vive_en(o: Orden, tema: str) -> bool:
    """¿La orden vive en este tema (o en el tema fijo de este canal temático)?"""
    return bool(tema) and (tema in o.temas or tema_base(tema) in o.temas)


def del_tema(tema: str) -> list[Orden]:
    """Las órdenes que viven en un tema, en el orden del registro."""
    return [o for o in REGISTRO if vive_en(o, tema)]


def se_muestra(o: Orden, ctx: Contexto | None) -> bool:
    """¿La ayuda le muestra esta orden a esta persona? Las de administración, solo a quien administra (sin contexto,
    nunca: la bienvenida la lee todo el grupo). Una orden apagada o subida a administración en el centro de control, igual."""
    from rimay import control_bot

    return control_bot.nivel_de(o.nombre, o.permiso) == "equipo" or (ctx is not None and ctx.es_admin)


def _lugar_del_modulo(clave: str) -> int:
    claves = list(MODULOS)
    return claves.index(clave) if clave in claves else len(claves)


def menu() -> list[dict]:
    """El menú «/» de Telegram (setMyCommands): hasta 100 órdenes, descripción de 3 a 256 caracteres.

    Por módulo, con las comunes (comandos, cancelar, ayuda) al final y `/ayuda` la última; si no caben todas, se
    recortan las de los módulos y nunca las comunes.
    """
    visibles = sorted((o for o in REGISTRO if o.menu), key=lambda o: (_lugar_del_modulo(o.modulo), o.nombre == "ayuda"))
    comunes = [o for o in visibles if o.modulo == "ayuda"]
    resto = [o for o in visibles if o.modulo != "ayuda"]
    # Telegram rechaza el menú entero (BOT_COMMANDS_TOO_MUCH) mucho antes de las 100 órdenes: el 2026-11-10 aceptó 81
    # (5 663 caracteres) y no 82. Se reparte el espacio por turnos entre los módulos, cada uno con sus primeras órdenes,
    # hasta MENU_TOPE caracteres de nombre y descripción; las comunes siempre caben.
    def peso(o: Orden) -> int:
        return len(o.nombre) + len(o.descripcion[:256])

    libre = MENU_TOPE - sum(peso(o) for o in comunes)
    por_modulo: dict[str, list[Orden]] = {}
    for o in resto:
        por_modulo.setdefault(o.modulo, []).append(o)
    elegidas: set[int] = set()
    cupo = 100 - len(comunes)
    while cupo > 0 and any(por_modulo.values()):
        for lista in por_modulo.values():
            if not lista or cupo <= 0:
                continue
            if peso(lista[0]) <= libre:
                o = lista.pop(0)
                elegidas.add(id(o))
                libre -= peso(o)
                cupo -= 1
            else:
                lista.clear()   # la siguiente de este módulo ya no cabe: se queda con las que tiene
    return [{"command": o.nombre, "description": o.descripcion[:256]} for o in resto + comunes
            if o in comunes or id(o) in elegidas]


# El menú «/» del GRUPO de Telegram (2026-11-10, Edison: «menú corto»). Telegram no admite un menú por tema: en el grupo
# va solo lo que sirve en todos los temas, y `/menu` y `/ayuda` llevan a las órdenes del tema. El chat privado con el
# bot conserva el menú completo de `menu()`. Las demás órdenes funcionan igual aunque no estén en el menú.
MENU_GRUPO = ("menu", "ayuda", "buscar", "resumen", "cancelar")   # /comandos, solo en Novedades y tutoriales


def menu_grupo() -> list[dict]:
    """El menú corto del grupo, en el orden de `MENU_GRUPO`, con la descripción de cada orden registrada."""
    por_nombre = {o.nombre: o for o in REGISTRO}
    return [{"command": n, "description": por_nombre[n].descripcion[:256]} for n in MENU_GRUPO if n in por_nombre]


# Caracteres de nombre y descripción que el menú «/» de Telegram acepta con holgura (rechazó más de 5 663; ver `menu`).
MENU_TOPE = 4500


# --- permisos -----------------------------------------------------------------------------------------------------------

def sin_permiso(o: Orden, ctx: Contexto) -> str:
    """Por qué esta persona no puede usar la orden, o "" si puede. Se comprueba antes de manejar y antes de aplicar. Lo que
    el administrador ajustó en el centro de control de Qillqa (subir, apagar o negar una orden; `control_bot`, 2026-11-14)
    va primero; el nivel de fábrica es un piso que el ajuste no baja."""
    from rimay import control_bot

    if ajustado := control_bot.motivo(o.nombre, o.permiso, ctx.cuenta, ctx.es_admin):
        return ajustado
    if o.permiso == "administrador" and not ctx.es_admin:
        return "Esta orden es solo para el administrador de Qillqa."
    if ctx.rol == "invitado":
        return "Las cuentas de invitado no usan el asistente de la entidad."
    if o.escribe and not ctx.puede_escribir():
        return ("Para hacer cambios desde el chat hace falta una cuenta de Qillqa del equipo vinculada "
                "(la vincula el administrador). Las consultas siguen disponibles.")
    return ""


def _candado(motivo: str) -> str:
    return f.armar("🔒 <b>Sin permiso</b>", f.e(motivo))


# --- la entrada única --------------------------------------------------------------------------------------------------

GENERICO = "No se pudo completar la consulta. Inténtelo de nuevo en un momento; si sigue, avise al administrador."


def _a_respuesta(r) -> Respuesta:
    """Lo que devuelve una orden (texto o `Respuesta`), como `Respuesta` con sus topes."""
    if isinstance(r, Respuesta):
        r.botones = [b for b in r.botones if b.etiqueta and b.orden][:MAX_BOTONES]
        r.adjuntos = list(r.adjuntos)[:MAX_ADJUNTOS]
        return r
    return Respuesta(str(r) if r else f.nada("Sin resultados."))


def _destino(texto: str, ctx: Contexto, responde_al_bot: bool, usuario_bot: str, responde_a=None):
    """A dónde va un texto: ("orden", Orden, argumentos), ("formulario", Orden, datos, id), ("opciones", [órdenes]),
    ("ayuda",) o None (no es para el bot)."""
    t = (texto or "").strip()
    if not t:
        return None
    if not t.startswith("/") and responde_a is not None:
        fid = _formulario_de(ctx, responde_a)
        if fid is not None:
            o = buscar_orden(_FORMULARIOS[fid].orden)
            if o is not None and o.manejar is not None:
                return ("formulario", o, t, fid)
    if t.startswith("/"):
        nombre, _, resto = t.partition(" ")
        o = buscar_orden(nombre)
        return None if o is None or o.manejar is None else ("orden", o, resto.strip(), _llano(nombre))
    from rimay import intenciones

    if not intenciones.es_para_el_bot(t, ctx, responde_al_bot, usuario_bot):
        return None
    # Si la única razón para mirar la frase es que contesta a un mensaje del bot, solo vale un pedido entero: «Recibido,
    # gracias» u «hoy no puedo» son conversación.
    solo_responde = ctx.tema != "consultas" and not intenciones.tiene_prefijo(t, usuario_bot)
    hallado = intenciones.a_orden(t, ctx, estricto=solo_responde)
    if isinstance(hallado, str):
        nombre, _, resto = hallado.partition(" ")
        o = buscar_orden(nombre)
        if o is not None and o.manejar is not None:
            return ("orden", o, resto.strip(), _llano(nombre))
        hallado = None
    if hallado:
        return ("opciones", list(hallado))
    # No se entendió. Si la única razón para mirar la frase es que contesta a un mensaje del bot (un aviso, por ejemplo),
    # es conversación: no se le responde con la ayuda.
    if solo_responde:
        return None
    return ("ayuda",)


def es_para_el_motor(texto: str, ctx: Contexto, *, responde_al_bot: bool = False, usuario_bot: str = "",
                     responde_a=None) -> bool:
    """¿`atender` contestaría a este texto? Lo usan Telegram y la web para decidir antes de publicar o reenviar."""
    try:
        return _destino(texto, ctx, responde_al_bot, usuario_bot, responde_a) is not None
    except Exception:  # noqa: BLE001 — ante la duda, es conversación
        log.exception("Órdenes: no se pudo decidir si un texto era para el asistente")
        return False


async def atender(texto: str, ctx: Contexto, *, responde_al_bot: bool = False, usuario_bot: str = "",
                  responde_a=None) -> Respuesta | None:
    """La respuesta del asistente a un texto, o None si no era para él (conversación, orden desconocida).

    Una orden que escribe devuelve el resumen de lo que hará y, en `operacion`, el id de la operación pendiente: quien
    pinta la respuesta (Telegram o la web) pone «Confirmar» y «Cancelar».

    `responde_a`: el id del mensaje del asistente al que contesta este (en Telegram, el `message_id` citado; en la web,
    el mensaje citado o el del hilo). Si ese mensaje pedía los datos de una orden (un formulario guiado), lo escrito
    son esos datos.
    """
    destino = _destino(texto, ctx, responde_al_bot, usuario_bot, responde_a)
    if destino is None:
        return None
    from rimay import control_bot

    await control_bot.leer()   # los permisos que el administrador ajustó (copia de unos segundos)
    if destino[0] == "orden":
        ctx.invocada = destino[3]
        return await _correr(destino[1], destino[2], ctx)
    if destino[0] == "formulario":
        if _FORMULARIOS.pop(destino[3], None) is None:   # otro mensaje ya lo usó: este es conversación
            return None
        from rimay.intenciones import plano

        if plano(destino[2]).strip(" .!¡") in _DESISTE:
            return Respuesta(f"✖️ Listo: no se preparó /{f.e(destino[1].nombre)}. No se hizo ningún cambio.")
        ctx.invocada = destino[1].nombre
        return await _correr(destino[1], destino[2], ctx)
    if destino[0] == "opciones":
        return _opciones(destino[1])
    return Respuesta(no_entendi(ctx))


async def responder(texto: str, ctx: Contexto) -> str | None:
    """El HTML de la respuesta a una orden, o None si el texto no es una orden conocida (solo el texto: sin botones)."""
    r = await atender(texto, ctx)
    return None if r is None else r.texto


async def _correr(o: Orden, args: str, ctx: Contexto) -> Respuesta:
    from rimay import operaciones

    motivo = sin_permiso(o, ctx)
    if motivo:
        if o.escribe or o.permiso == "administrador":
            await operaciones.registrar_rechazo(o.nombre, args, motivo, ctx)
        return Respuesta(_candado(motivo))
    try:
        r = await o.manejar(args, ctx)
    except ModuloAusente as x:
        if o.escribe:
            await operaciones.registrar_rechazo(o.nombre, args, f"{x} no está disponible", ctx)
        return Respuesta(f.nada(x.aviso()))
    except FuncionAusente as x:
        log.warning("Órdenes: /%s pidió «%s», que el módulo montado aún no ofrece", o.nombre, x.funcion)
        if o.escribe:
            await operaciones.registrar_rechazo(o.nombre, args, f"{x} no está disponible", ctx)
        return Respuesta(f.nada(x.aviso()))
    except (ValueError, PermissionError) as x:
        log.warning("Órdenes: /%s no procede (%s)", o.nombre, type(x).__name__)
        return Respuesta(f.error(str(x) or GENERICO))
    except Exception:  # noqa: BLE001 — una consulta rota no tumba el puente
        log.exception("Telegram: la orden /%s falló", o.nombre)
        return Respuesta(f.error(GENERICO))
    if not isinstance(r, Confirmar):
        respuesta = _a_respuesta(r)
        if o.escribe and not args.strip():
            _con_formulario(respuesta, o, ctx)
        return respuesta
    if not o.escribe or o.aplicar is None:
        log.error("Órdenes: /%s devolvió una confirmación sin ser una orden que escribe", o.nombre)
        return Respuesta(f.error(GENERICO))
    try:
        op_id = await operaciones.pendiente(o.nombre, r.datos, r.resumen, ctx, args)
    except Exception:  # noqa: BLE001 — sin registro no hay confirmación: no se escribe a ciegas
        log.exception("Órdenes: no se pudo registrar la operación de /%s", o.nombre)
        return Respuesta(f.error("No se pudo preparar la operación. Inténtelo de nuevo en un momento."))
    return Respuesta(f.confirmacion(r.resumen), operacion=op_id)


# --- el formulario guiado (2026-11-10, Edison: «el bot inicia una conversación guiada para completar los campos que
# falten») ------------------------------------------------------------------------------------------------------------
#
# Una orden que escribe y llega sola («/nueva_tarea») contesta qué le falta y un ejemplo. Si quien la pidió responde a
# ese mensaje del asistente, en el mismo tema y dentro de 10 minutos, lo que escribe son los datos: corre
# «/nueva_tarea <lo escrito>» y sigue el camino de siempre (el resumen con «Confirmar» y «Cancelar»). Sin IA: el texto
# va tal cual a la orden. Vive en la memoria del proceso (tras un reinicio, se escribe la orden con sus datos); quien
# pinta la respuesta anota en qué mensajes salió (`ubicar_formulario`).

@dataclass
class _Formulario:
    orden: str
    usuario_id: int | None
    cuenta: str | None
    origen: str
    canal_id: int | None
    abierto: float


_FORMULARIOS: dict[int, _Formulario] = {}
_MENSAJES_DE_FORMULARIO: dict[tuple[str, str], int] = {}
_NUMERO_DE_FORMULARIO = itertools.count(1)
_DESISTE = frozenset(("cancelar", "cancela", "no", "nada", "dejalo", "olvidalo", "ya no"))
PISTA_FORMULARIO = "↩️ Responda a este mensaje con los datos (en los próximos 10 minutos) y se lo preparo para confirmar."


def _vigente(fm: _Formulario) -> bool:
    return time.monotonic() - fm.abierto <= VENCE_FORMULARIO


def _limpiar_formularios() -> None:
    for fid in [k for k, fm in _FORMULARIOS.items() if not _vigente(fm)]:
        _FORMULARIOS.pop(fid, None)
    while len(_FORMULARIOS) > MAX_FORMULARIOS:
        _FORMULARIOS.pop(next(iter(_FORMULARIOS)))
    vivos = set(_FORMULARIOS)
    for clave in [k for k, fid in _MENSAJES_DE_FORMULARIO.items() if fid not in vivos]:
        _MENSAJES_DE_FORMULARIO.pop(clave, None)


def _con_formulario(respuesta: Respuesta, o: Orden, ctx: Contexto) -> None:
    """Deja abierto el formulario de una orden que escribe y llegó sin datos, y lo dice al pie de la respuesta."""
    if ctx.usuario_id is None and not ctx.cuenta:
        return
    _limpiar_formularios()
    fid = next(_NUMERO_DE_FORMULARIO)
    _FORMULARIOS[fid] = _Formulario(o.nombre, ctx.usuario_id, ctx.cuenta, ctx.origen, ctx.canal_id, time.monotonic())
    respuesta.formulario = fid
    respuesta.texto = f.armar(respuesta.texto, f.pie(PISTA_FORMULARIO))


def ubicar_formulario(fid: int | None, origen: str, mensaje_id) -> None:
    """Anota que el formulario `fid` salió en este mensaje (de Telegram o de la web): contestarle es completarlo."""
    if fid is None or mensaje_id is None or fid not in _FORMULARIOS:
        return
    _MENSAJES_DE_FORMULARIO[(origen, str(mensaje_id))] = fid


def _formulario_de(ctx: Contexto, responde_a) -> int | None:
    """El formulario abierto que contesta este mensaje: el de ese mensaje del asistente, vigente, del mismo tema y de la
    misma persona (por su cuenta de Qillqa o, en Telegram antes de resolverla, por su nombre de usuario)."""
    fid = _MENSAJES_DE_FORMULARIO.get((ctx.origen, str(responde_a)))
    fm = _FORMULARIOS.get(fid) if fid is not None else None
    if fm is None or not _vigente(fm) or fm.origen != ctx.origen:
        return None
    # El mismo tema. En Telegram, el General se sitúa después de esta primera mirada (canal None): la respuesta citada
    # ya es del mismo hilo que el mensaje del asistente.
    if ctx.canal_id is not None and fm.canal_id is not None and fm.canal_id != ctx.canal_id:
        return None
    if fm.usuario_id is not None and ctx.usuario_id is not None:
        misma = fm.usuario_id == ctx.usuario_id
    else:
        misma = bool(fm.cuenta) and fm.cuenta == ctx.cuenta
    return fid if misma else None


def _opciones(ordenes_: list[str]) -> Respuesta:
    """Una frase que pudo ser varias cosas: se ofrecen como botones."""
    lineas, botones = [], []
    for texto in ordenes_[:MAX_BOTONES]:
        o = buscar_orden(texto.partition(" ")[0])
        if o is None:
            continue
        lineas.append(f"{f.e(texto)} · {f.e(o.descripcion)}")
        botones.append(Boton(texto[:MAX_ETIQUETA], texto))
    return Respuesta(f.armar("🤔 <b>¿Qué desea consultar?</b>", "\n".join(lineas), f.pie("Toque una opción.")), botones=botones)


class ModuloAusente(Exception):
    """El contrato que la orden necesita no está montado (el módulo está apagado o no existe en esta instalación)."""

    def aviso(self) -> str:
        """Lo que se le dice a la persona."""
        return f"{self} no está disponible en este momento en Qillqa."


_AVISO_CAPACIDAD = "{} no está disponible todavía en esta instalación de Qillqa: llega con la próxima actualización."


class CapacidadAusente(ModuloAusente, AttributeError):
    """El módulo está montado pero su contrato aún no trae la función que la orden necesita: producción puede tener un
    rato el módulo de antes de la última actualización (2026-11-10). La lanza `capacidad()`. Como `ModuloAusente`, la
    atrapa quien ya se las arreglaba sin el módulo; el motor contesta que esa capacidad llega con la próxima
    actualización, nunca con una traza."""

    def __init__(self, legible: str, funcion: str = ""):
        super().__init__(legible)
        self.funcion = funcion

    def aviso(self) -> str:
        return _AVISO_CAPACIDAD.format(self)


class FuncionAusente(AttributeError):
    """Lo que lanza un contrato de `contrato()` al pedirle una función que el módulo montado aún no trae. Es un
    `AttributeError` y nada más, a propósito: `hasattr`, `getattr(c, n, None)` y los `except AttributeError` (o
    `except Exception`) con que una orden vuelve a su camino de antes siguen igual. Si nadie la atrapa, el motor contesta
    como a `CapacidadAusente`: «llega con la próxima actualización», sin traza ni `AttributeError` a la vista."""

    def __init__(self, legible: str, funcion: str):
        super().__init__(funcion)
        self.legible, self.funcion = legible, funcion

    def __str__(self) -> str:
        return self.legible

    def aviso(self) -> str:
        return _AVISO_CAPACIDAD.format(self.legible)


class _Contrato:
    """El contrato de un módulo tal como lo ve una orden: el mismo objeto, salvo que pedirle una función que no tiene
    lanza `FuncionAusente` (con el nombre legible del módulo) en vez de un `AttributeError` suelto."""

    __slots__ = ("_c", "_nombre", "_legible")

    def __init__(self, c, nombre: str, legible: str):
        object.__setattr__(self, "_c", c)
        object.__setattr__(self, "_nombre", nombre)
        object.__setattr__(self, "_legible", legible)

    def __getattr__(self, atributo: str):
        try:
            return getattr(self._c, atributo)
        except FuncionAusente:
            raise
        except AttributeError:
            if atributo.startswith("__"):
                raise
            raise FuncionAusente(self._legible, atributo) from None

    def __dir__(self):
        return dir(self._c)

    def __repr__(self) -> str:
        return f"<contrato {self._nombre}: {self._c!r}>"


def contrato(nombre: str, legible: str):
    """El contrato o `ModuloAusente` con el nombre legible del módulo. Una función que el contrato montado aún no trae
    lanza `FuncionAusente` al pedirla (ver `capacidad` y `tiene`)."""
    from tiqsi.modulo import opcional

    c = opcional(nombre)
    if c is None:
        raise ModuloAusente(legible)
    return c if isinstance(c, _Contrato) else _Contrato(c, nombre, legible)


def capacidad(c, funcion: str, legible: str):
    """La función `funcion` del contrato `c`, o `CapacidadAusente(legible)` si el módulo montado aún no la trae. Sirve
    para nombrar lo que falta con más precisión que el módulo entero («La lista de tareas por plazo…»)."""
    fn = getattr(c, funcion, None)
    if fn is None:
        log.warning("Órdenes: el contrato montado aún no ofrece «%s» (módulo sin actualizar)", funcion)
        raise CapacidadAusente(legible, funcion)
    return fn


def tiene(c, funcion: str) -> bool:
    """¿El contrato montado trae esta función? Para volver al camino de antes con un módulo sin actualizar."""
    return getattr(c, funcion, None) is not None


# --- la bienvenida y la ayuda ------------------------------------------------------------------------------------

# Palabras con que se pide la ayuda de un módulo: «/ayuda mesa», «/ayuda agenda»… (también vale la clave del módulo).
ALIAS_MODULO = {
    "mesa": "mesa", "mesa de partes": "mesa", "recibidos": "mesa", "partes": "mesa",
    "documentos": "documentos", "docs": "documentos", "oficios": "documentos",
    "agenda": "agenda", "eventos": "agenda", "tareas": "tareas",
    "legislativo": "legislativo", "proyectos": "legislativo", "pl": "legislativo",
    "semana": "semana", "representacion": "semana", "representación": "semana", "sr": "semana",
    "inteligencia": "inteligencia", "normas": "inteligencia", "yachay": "inteligencia",
    "viaticos": "viaticos", "viáticos": "viaticos", "rendiciones": "viaticos",
    "mediateca": "mediateca", "fotos": "mediateca", "prensa": "prensa",
    "directorio": "directorio", "personas": "directorio", "instituciones": "directorio",
    "chat": "chat", "general": "chat",
    # Los módulos de los grupos de `ordenes_extra` (integración del 2026-11-10); la ayuda solo los ofrece si existen.
    "atencion": "semana", "atención": "semana", "denuncias": "semana", "fiscalizacion": "semana", "fiscalización": "semana",
    "datos": "datos", "presupuesto": "datos", "observatorio": "datos", "inversiones": "datos", "inversion": "datos",
    "inversión": "datos", "cui": "datos",
    "equipo": "equipo", "coordinacion": "equipo", "coordinación": "equipo", "avisos": "equipo",
    "inicio": "inicio", "cuenta": "inicio", "perfil": "inicio",
    "herramientas": "herramientas", "tools": "herramientas", "pdf": "herramientas", "descargas": "herramientas",
    "noticias": "prensa", "piezas": "prensa", "medios": "mediateca", "videos": "mediateca",
    "comisiones": "legislativo", "congreso": "legislativo", "cuadernos": "inteligencia", "el peruano": "inteligencia",
}

LIMITE_BIENVENIDA = 3800   # Telegram corta en 4096: pasada esta medida, las órdenes de cada módulo van en una línea


def _linea_orden(o: Orden) -> str:
    """«/orden ejemplo · descripción». Sin marca al final (2026-11-10, Edison): las que hacen un cambio van en su propia
    sección, «Gestionar (pide confirmación)»."""
    ejemplo = f" {o.ejemplo}" if o.ejemplo else ""
    return f"/{o.nombre}{f.e(ejemplo)} · {f.e(o.descripcion)}"


GESTIONAR = "Gestionar (pide confirmación)"


def _secciones(titulo: str, propias: list[Orden]) -> list[str]:
    """Las consultas bajo `titulo` y las que hacen un cambio aparte, bajo «Gestionar (pide confirmación)»."""
    return [f.seccion(titulo, [_linea_orden(o) for o in propias if not o.escribe]),
            f.seccion(GESTIONAR, [_linea_orden(o) for o in propias if o.escribe])]


def _de_la_bienvenida(clave: str, ctx: Contexto | None = None) -> list[str]:
    """Las órdenes de un módulo que la bienvenida nombra: las del menú «/» (todas, si ninguna va al menú)."""
    todas = [o for o in REGISTRO if o.modulo == clave and se_muestra(o, ctx)]
    return [f"/{o.nombre}" for o in todas if o.menu] or [f"/{o.nombre}" for o in todas]


def bienvenida(ctx: Contexto | None = None) -> str:
    """/start y /ayuda: una presentación breve y, por módulo, sus órdenes una debajo de otra (2026-11-09, Edison: «los
    puntos 1, 2 y 3 resumirlos en uno solo… los comandos uno debajo de otro, sin la descripción»). Nombra las órdenes
    del menú «/»; si con las de los grupos nuevos no cupiera en un mensaje, las de cada módulo van en una línea."""
    def armar(separador: str) -> str:
        bloques = []
        for clave, (emoji, nombre, _para) in MODULOS.items():
            if clave == "ayuda":
                continue
            nombres = _de_la_bienvenida(clave, ctx)
            if nombres:
                bloques.append(f"{emoji} <b>{f.e(nombre)}</b>\n" + separador.join(nombres))
        return f.armar(
            f.encabezado("🏛️", "Qillqa · Asistente de la entidad"),
            "¡Bienvenido! Este grupo está conectado con <b>Qillqa</b>: cada tema conversa con el chat de la entidad, los "
            "avisos del sistema llegan al día y los archivos que envíe se registran solos.",
            *bloques,
            "ℹ️ <code>/ayuda mesa</code> (o <code>agenda</code>, <code>documentos</code>…) explica cada orden con un "
            "ejemplo; /comandos las lista todas.",
            f.pie("Las consultas son directas; los cambios piden confirmación. Para las cuentas del equipo."),
        )
    texto = armar("\n")
    return texto if len(texto) <= LIMITE_BIENVENIDA else armar("  ")


def ayuda_de(modulo_: str, ctx: Contexto | None = None) -> str:
    pedido = modulo_.strip().lower()
    clave = ALIAS_MODULO.get(pedido, pedido)
    if clave not in MODULOS:
        nombres = ", ".join(f"<code>{k}</code>" for k in MODULOS)
        return f.armar(f.nada(f"No conozco el módulo «{modulo_}»."), f"Puede pedir la ayuda de: {nombres}.")
    emoji, nombre, para_que = MODULOS[clave]
    propias = [o for o in REGISTRO if o.modulo == clave and se_muestra(o, ctx)]
    if not propias:
        return f.armar(f.encabezado(emoji, nombre), f.e(para_que), f.nada("No hay órdenes de este módulo para usted."))
    return f.armar(f.encabezado(emoji, nombre), f.e(para_que), *_secciones("Órdenes", propias),
                   f.pie("Toque una orden para usarla; las que piden un dato llevan su ejemplo."))


def ayuda_del_tema(ctx: Contexto) -> str:
    """La ayuda dentro de un tema: primero lo que se puede hacer ahí, después los demás módulos. Fuera de un tema (o en
    uno sin órdenes propias), la bienvenida de siempre."""
    propias = [o for o in del_tema(ctx.tema) if se_muestra(o, ctx)]
    if not propias:
        return bienvenida(ctx)
    # Solo lo de este tema (2026-11-10, Edison): las órdenes de los demás temas salen en la ayuda de cada uno; listarlas
    # aquí llenaba el tema y tapaba lo importante.
    return f.armar(
        f.encabezado("❓", "Ayuda de este tema"),
        *_secciones("En este tema puede", propias),
        f.pie("Las que piden un dato llevan su ejemplo."),
    )


def no_entendi(ctx: Contexto) -> str:
    """Lo que se contesta a una frase para el bot que no llevó a ninguna orden: la ayuda del tema, en corto."""
    propias = [o for o in del_tema(ctx.tema) if se_muestra(o, ctx)]
    lineas = [_linea_orden(o) for o in (propias or [o for o in REGISTRO if o.menu and o.modulo != "ayuda"
                                                     and se_muestra(o, ctx)][:8])]
    return f.armar(
        "🤔 <b>No entendí la consulta</b>",
        f.seccion("En este tema puede" if propias else "Puede probar con", lineas),
        f.pie("Escriba /ayuda para ver todo lo que hay."),
    )


modulo("ayuda", "❓", "Ayuda", "Qué hace este grupo y cómo se usan las órdenes.")


@orden("ayuda", "ayuda", "Ayuda de este tema", alias=("start", "help", "inicio"),
       frases=("ayuda", "que puedes hacer", "que sabes hacer", "como funciona"))
async def _ayuda(args: str, ctx: Contexto) -> str:
    return ayuda_de(args, ctx) if args else ayuda_del_tema(ctx)


# La lista completa vive en un solo tema (2026-11-10, Edison): en los demás llenaba el chat y hacía perder lo del tema.
TEMA_COMANDOS = "qillqa-novedades"


@orden("comandos", "ayuda", "Todas las órdenes", alias=("ordenes",), temas=(TEMA_COMANDOS,),
       frases=("comandos", "todas las ordenes", "lista de ordenes"))
async def _comandos(_args: str, ctx: Contexto) -> str:
    if ctx.tema and ctx.tema != TEMA_COMANDOS:
        return ("📋 La lista de todas las órdenes está en el tema <b>Qillqa · Novedades y tutoriales</b>. "
                "Las de este tema: /ayuda")
    bloques, total = [], 0
    for clave, (emoji, nombre, _para) in MODULOS.items():
        propias = [o for o in REGISTRO if o.modulo == clave and se_muestra(o, ctx)]
        total += len(propias)
        if propias:
            lineas = [_linea_orden(o) for o in propias if not o.escribe]
            cambios = [_linea_orden(o) for o in propias if o.escribe]
            if cambios:
                lineas += [f"<i>{GESTIONAR}</i>", *cambios]
            bloques.append(f"{emoji} <b>{f.e(nombre)}</b>\n" + "\n".join(lineas))
    return f.armar(f.encabezado("📋", "Todas las órdenes", f"{total} en total"), *bloques,
                   f.pie("Las de «Gestionar» hacen un cambio y lo piden confirmar antes."))


# --- /buscar: una búsqueda, todos los módulos ---------------------------------------------------------------------------

async def _un_buscador(nombre: str, fn, q: str, ctx: Contexto) -> list[tuple[str, str]]:
    try:
        hallados = await asyncio.wait_for(fn(q, ctx), ESPERA_BUSCADOR)
    except ModuloAusente:
        return []
    except asyncio.TimeoutError:
        log.warning("Órdenes: el buscador «%s» tardó más de %s s", nombre, ESPERA_BUSCADOR)
        return []
    except Exception:  # noqa: BLE001 — un buscador roto no deja sin respuesta a los demás
        log.exception("Órdenes: el buscador «%s» falló", nombre)
        return []
    return [(str(linea), str(abrir or "")) for linea, abrir in list(hallados or [])[:POR_BUSCADOR] if linea]


def etiqueta_de_abrir(abrir: str) -> str:
    """El texto del botón de un resultado de /buscar (2026-11-12): «/recibido 32» → «Recibido N.º 32», como lo nombra su
    línea, en vez de la orden cruda. Pura."""
    nombre, _, arg = (abrir or "").strip().partition(" ")
    nombre = _llano(nombre).replace("_", " ").strip()
    arg = arg.strip().lstrip("#").strip()
    cosa = nombre[:1].upper() + nombre[1:] if nombre else "Abrir"
    if arg.isdigit():
        return f"{cosa} N.º {arg}"[:MAX_ETIQUETA]
    return (f"{cosa} {arg}" if arg else cosa)[:MAX_ETIQUETA]


async def buscar_en_todo(q: str, ctx: Contexto) -> Respuesta:
    """Reparte la búsqueda a los buscadores registrados, a la vez, y agrupa lo hallado por dónde se encontró."""
    q = (q or "").strip()
    if len(q) < 2:
        return Respuesta(f.uso("/buscar", "presupuesto", "Escriba qué busca: un nombre, un número o unas palabras."))
    por_buscador = await asyncio.gather(*(_un_buscador(nombre, fn, q, ctx) for nombre, _m, fn in BUSCADORES))
    bloques, botones, total = [], [], 0
    for (nombre, clave, _fn), hallados in zip(list(BUSCADORES), por_buscador):
        if not hallados:
            continue
        total += len(hallados)
        emoji = MODULOS.get(clave, ("🔎",))[0]
        bloques.append(f"{emoji} <b>{f.e(nombre)}</b>  <i>({len(hallados)})</i>\n" + "\n".join(linea for linea, _a in hallados))
        for _linea, abrir in hallados:
            if abrir and len(botones) < MAX_BOTONES and len(abrir.encode()) <= MAX_ORDEN_BOTON:
                botones.append(Boton(etiqueta_de_abrir(abrir), abrir))
    if not total:
        return Respuesta(f.armar(f.encabezado("🔎", "Búsqueda", f"«{q}»"), f.nada("Nada con ese texto.")))
    plural = "resultado" if total == 1 else "resultados"
    return Respuesta(f.armar(f.encabezado("🔎", "Búsqueda", f"«{q}» · {total} {plural}"), "\n\n".join(bloques)), botones=botones)


# --- las operaciones hechas desde el chat ---------------------------------------------------------------------------------

_MARCA_ESTADO = {"pendiente": "⏳", "hecha": "✅", "cancelada": "✖️", "vencida": "⌛", "rechazada": "🔒", "fallida": "⚠️"}


@orden("operaciones", "ayuda", "Últimas operaciones desde el chat", menu=False, permiso="administrador")
async def _operaciones(args: str, _ctx: Contexto) -> str:
    from rimay import operaciones

    limite = int(args) if args.strip().isdigit() else 20
    filas = await operaciones.ultimas(max(1, min(limite, 50)))
    if not filas:
        return f.armar(f.encabezado("🧾", "Operaciones desde el chat"), f.nada("Todavía no se hizo ninguna."))
    bloques = []
    for op in filas:
        quien = op.get("cuenta") or "sin cuenta"
        donde = " · ".join(x for x in (op.get("origen") or "", op.get("tema") or "") if x)
        detalle = f.corto(op.get("error") or op.get("resultado") or op.get("argumentos") or "", 110)
        linea = (f"{_MARCA_ESTADO.get(op.get('estado'), '•')} <b>/{f.e(op.get('orden'))}</b> · {f.e(op.get('estado'))} · "
                 f"{f.e(quien)}\n      <i>n.º {op.get('id')} · {f.e(donde)} · {f.fecha(op.get('creada_en'), con_hora=True)}</i>")
        bloques.append(linea + (f"\n      {f.e(detalle)}" if detalle else ""))
    return f.armar(f.encabezado("🧾", "Operaciones desde el chat", f"las últimas {len(filas)}"), "\n".join(bloques))


def cerrar_formularios_de(usuario_id: int | None) -> int:
    """Cierra los formularios guiados que esta persona dejó abiertos (`/cancelar`). → cuántos."""
    if usuario_id is None:
        return 0
    suyos = [k for k, fm in _FORMULARIOS.items() if fm.usuario_id == usuario_id and _vigente(fm)]
    for k in suyos:
        _FORMULARIOS.pop(k, None)
    return len(suyos)


def texto_de_cancelar(canceladas: int, vencidas: int, formularios: int) -> str:
    """Lo que dice `/cancelar` (2026-11-12): que cancela TODO lo pendiente de la persona, en cualquier tema. Pura."""
    if not (canceladas or vencidas or formularios):
        return "No tiene nada pendiente de confirmar en ningún tema."
    partes = []
    if canceladas:
        partes.append("1 operación" if canceladas == 1 else f"{canceladas} operaciones")
    if formularios:
        partes.append("1 formulario a medio llenar" if formularios == 1 else f"{formularios} formularios a medio llenar")
    texto = ("Se canceló todo lo suyo pendiente de confirmar, en todos los temas: " + " y ".join(partes) + "."
             if partes else "No quedaba nada por cancelar.")
    if vencidas:
        texto += " " + ("1 operación ya había vencido." if vencidas == 1 else f"{vencidas} operaciones ya habían vencido.")
    return texto + " No se hizo ningún cambio."


@orden("cancelar", "ayuda", "Cancelar todo lo suyo pendiente de confirmar",
       frases=("cancelar", "cancela la operacion", "cancela todo"))
async def _cancelar(_args: str, ctx: Contexto) -> Respuesta:
    from rimay import operaciones

    if ctx.usuario_id is None:
        return Respuesta(f.nada("Su cuenta de Telegram no está vinculada a una de Qillqa: no hay nada suyo que cancelar."))
    d = await operaciones.cancelar_detalle(ctx)
    formularios = cerrar_formularios_de(ctx.usuario_id)
    texto = texto_de_cancelar(len(d["canceladas"]), len(d["vencidas"]), formularios)
    ids = d["canceladas"] + d["vencidas"]
    if not ids and not formularios:
        return Respuesta(f.nada(texto))
    return Respuesta(f"✖️ {f.e(texto)}", cerradas=ids)
