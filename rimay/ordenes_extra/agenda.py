"""Las órdenes de la Agenda y de las Tareas que, además de consultar, gestionan (2026-11-10). Fuente: los contratos
«agenda.v1» y «tareas.v1» de Minka (las funciones nuevas del 2026-11-10: `programacion_del_dia`, `solicitudes`,
`detalle_evento`, `solicitar`, `confirmar`, `rechazar`, `reprogramar`, `cancelar`; `listar`, `detalle_tarea`,
`crear_tarea`, `completar`, `comentar`, `asignar`, `cambiar_plazo`; y, desde el 2026-11-12, `reabrir`) y, para saber
quién es quién, «identidad.v1»
(`cuentas`). Viven en los temas de la sección Agenda: programación, agenda, solicitudes de reunión, reuniones, tareas
y plazos.

- Lecturas, directas: /programacion, /dia (o /agenda), /semana, /reuniones, /porconfirmar (o /solicitudes), /evento
  (o /actividad, /reunion), /mistareas, /tareas (o /tareas_de), /tarea, /vencidas, /enespera, /plazos.
- Cambios, con confirmación: /nueva_tarea, /completar, /reabrir_tarea, /avance, /asignar, /plazo_tarea, /solicitar_reunion,
  /confirmar_reunion, /rechazar_reunion, /reprogramar, /cancelar_actividad. Cada `manejar` lee y valida sin escribir;
  cada `aplicar` escribe por el contrato, que vuelve a validar por su cuenta.

Las fechas se escriben como en el Perú: «hoy», «mañana», «pasado mañana», «lunes», «12/11», «12/11/2026»,
«2026-11-12», «12 de noviembre»; las horas, «15:30», «3 pm», «3 de la tarde». Lo que admite dos lecturas («el martes»
dicho un martes, «a las 3», «12/01» cuando ese día ya pasó) se pregunta con botones; nunca se adivina.

Con un Minka sin actualizar (sin esas funciones nuevas), las órdenes reemplazadas siguen como estaban y las nuevas dicen
que no están disponibles (`_funcion`), sin preparar ninguna operación.

Sin fuente (no se ofrece): actas y acuerdos de una reunión, avance en porcentaje, bloqueo con motivo, confirmar la
asistencia de un participante, guardar el motivo de un rechazo (Minka lo recibe y no lo guarda).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, timedelta

from rimay import ordenes_formato as f
from rimay.intenciones import plano
from rimay.ordenes import (Adjunto, Boton, Confirmar, Contexto, Respuesta, buscador, capacidad, contrato, orden,
                           tiene)
from rimay.ordenes_modulos import _DIAS, _ICONO_TIPO, _PRIORIDAD, _agenda_rango, _fecha_de, _linea_actividad, _titulo_tarea, hoy
# Las versiones de antes de las órdenes que este grupo reemplaza: se usan si el Minka instalado aún no trae las funciones
# nuevas de su contrato (un Minka sin actualizar), para que esas órdenes sigan como estaban en vez de fallar.
from rimay.ordenes_modulos import _evento as _evento_de_antes
from rimay.ordenes_modulos import _mistareas as _mistareas_de_antes
from rimay.ordenes_modulos import _porconfirmar as _porconfirmar_de_antes
from rimay.ordenes_modulos import _tarea as _tarea_de_antes
from rimay.ordenes_modulos import _tareas as _tareas_de_antes

_AGENDA = "La Agenda"
_TAREAS = "Las Tareas"
_CUENTAS = "Las cuentas de Qillqa"
# Lo que se nombra cuando el Minka instalado aún no ofrece una función nueva («… no está disponible en este momento»).
_PROGRAMACION = "La programación del día"
_LISTA_TAREAS = "La lista de tareas por plazo, estado o persona"
_GESTION_TAREAS = "La gestión de tareas desde el chat"
_GESTION_AGENDA = "La gestión de la agenda desde el chat"
_SIN_FILTROS = ("Esta instalación de Qillqa aún no filtra las tareas por estado ni por persona: escriba la orden sola "
                "para ver la lista de siempre.")

# Los temas (claves de `chat.ORDEN_TEMAS`) donde vive cada orden.
_T_PROGRAMACION = ("programacion", "agenda")
_T_AGENDA = ("agenda", "programacion", "reuniones")
_T_SOLICITUDES = ("solicitudes-reunion", "reuniones", "agenda")
_T_REUNIONES = ("reuniones", "solicitudes-reunion", "agenda")
_T_TAREAS = ("tareas", "plazos")
_T_PLAZOS = ("plazos", "tareas")

MAX_ORDEN_BOTON = 60     # bytes (lo mismo que el motor): el botón que no cabe no se ofrece
_NUM = r"(?:n(?:ro|umero)?[.°º]*\s*)?(?P<arg>\d+)"


def _funcion(c, nombre: str, legible: str):
    """La función `nombre` del contrato, o `CapacidadAusente(legible)` si el Minka instalado aún no la ofrece: el motor
    contesta que llega con la próxima actualización, nunca con una traza (`ordenes.capacidad`)."""
    return capacidad(c, nombre, legible)


_tiene = tiene


def _bytes_ok(texto: str) -> bool:
    return len(texto.encode()) <= MAX_ORDEN_BOTON


def _boton(etiqueta: str, orden_: str) -> list[Boton]:
    """Un botón (en una lista) si su orden cabe; si no, ninguno."""
    return [Boton(etiqueta[:24], orden_)] if _bytes_ok(orden_) else []


def _abrir(ctx: Contexto, ruta: str) -> str:
    """El enlace a la pantalla de Qillqa (`ctx.base` puede faltar: entonces nada)."""
    return f'↗️ <a href="{f.e(ctx.base + ruta)}">Abrir en Qillqa</a>' if ctx.base and ruta else ""


def _numero_y_resto(args: str) -> tuple[int | None, str]:
    """«312 se llamó al gremio» → (312, «se llamó al gremio»); acepta «N.º 312»."""
    m = re.match(r"\s*(?:n(?:ro|um|umero)?\.?\s*[°º]?\s*)?(\d+)\b[\s,:;.-]*(.*)$", args or "", re.I | re.S)
    return (int(m.group(1)), m.group(2).strip()) if m else (None, (args or "").strip())


def _dia_corto(d: date) -> str:
    return f"{_DIAS[d.weekday()][:3]} {d:%d/%m/%Y}"


def _dia_largo(d: date) -> str:
    return f"{_DIAS[d.weekday()]} {d:%d/%m/%Y}"


def _cuando(dia: date, hora: str | None) -> str:
    return _dia_corto(dia) + (f", {hora} h" if hora else "")


# --- las fechas y las horas, como se escriben en el Perú --------------------------------------------------------------

_SEMANA = {"lunes": 0, "martes": 1, "miercoles": 2, "jueves": 3, "viernes": 4, "sabado": 5, "domingo": 6}
_MESES = {"enero": 1, "febrero": 2, "marzo": 3, "abril": 4, "mayo": 5, "junio": 6, "julio": 7, "agosto": 8,
          "septiembre": 9, "setiembre": 9, "octubre": 10, "noviembre": 11, "diciembre": 12}
_MANANA = ("mañana", "manana")
# Lo que puede ir delante de la fecha de un plazo sin ser parte del título: «para el lunes», «hasta el 12/11».
_ANTES_DEL_PLAZO = ("para", "el", "hasta", "vence", "plazo", "antes")


@dataclass
class _Cuando:
    """Una fecha (y quizá una hora) hallada en los tokens [desde, hasta)."""
    desde: int
    hasta: int
    dia: date | None = None
    hora: str | None = None                     # «HH:MM»
    # Si admite dos lecturas: el tramo que se reemplaza y las opciones (etiqueta, texto que lo reemplaza).
    duda: tuple[int, int, list[tuple[str, str]]] | None = None
    pregunta: str = ""


def _tokens(texto: str) -> tuple[list[str], list[str]]:
    """Los tokens del texto tal cual y, a la par, en minúsculas, sin tildes ni signos alrededor."""
    crudos = (texto or "").split()
    llanos = []
    for t in crudos:
        x = plano(t).strip(",;:¿?¡!()\"'«»")
        if x.endswith(".") and not re.fullmatch(r"(?:[ap]\.?m\.?|[ap]\.|m\.)", x):
            x = x.rstrip(".")
        llanos.append(x)
    return crudos, llanos


def _anio_de(d: int, m: int, y: int | None, futuro: bool) -> tuple[date | None, list[date]]:
    """(fecha, dudas). Sin año: el de hoy; en un cambio (futuro), si ese día ya pasó, se pregunta por el siguiente."""
    try:
        if y is not None:
            return date(y + 2000 if y < 100 else y, m, d), []
        este = date(hoy().year, m, d)
    except ValueError:
        return None, []
    if futuro and este < hoy():
        try:
            return None, [date(este.year + 1, m, d)]
        except ValueError:
            return None, []
    return este, []


def _dia_en(p: list[str], i: int, futuro: bool) -> tuple[date | None, list[date], int, str]:
    """La fecha que empieza en el token i: (fecha, dudas, índice siguiente, por qué se duda). Si no hay fecha, j == i."""
    n = len(p)
    if i >= n:
        return None, [], i, ""
    t = p[i]
    h = hoy()
    if t == "hoy":
        return h, [], i + 1, ""
    if t == "pasado" and i + 1 < n and p[i + 1] in _MANANA:
        return h + timedelta(days=2), [], i + 2, ""
    if t in _MANANA:
        return h + timedelta(days=1), [], i + 1, ""
    # «lunes», «el lunes», «este lunes», «próximo lunes»
    previo, k = "", i
    if t in ("el", "este", "esta", "proximo", "proxima") and i + 1 < n and p[i + 1] in _SEMANA:
        previo, k = t, i + 1
    if p[k] in _SEMANA:
        dif = (_SEMANA[p[k]] - h.weekday()) % 7
        if dif == 0:
            if previo in ("proximo", "proxima"):
                return h + timedelta(days=7), [], k + 1, ""
            if not futuro or previo in ("este", "esta"):
                return h, [], k + 1, ""
            return None, [h, h + timedelta(days=7)], k + 1, f"Hoy es {_DIAS[h.weekday()].lower()}"
        return h + timedelta(days=dif), [], k + 1, ""
    m = re.fullmatch(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)
    if m:
        y, mo, d = map(int, m.groups())
        dia, dudas = _anio_de(d, mo, y, futuro)
        return (dia, dudas, i + 1, "") if dia else (None, [], i, "")
    m = re.fullmatch(r"(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2}|\d{4}))?", t)
    if m:
        d, mo = int(m.group(1)), int(m.group(2))
        dia, dudas = _anio_de(d, mo, int(m.group(3)) if m.group(3) else None, futuro)
        if dia or dudas:
            return dia, dudas, i + 1, "Esa fecha ya pasó este año" if dudas else ""
        return None, [], i, ""
    # «12 de noviembre», «12 de noviembre de 2026»
    if re.fullmatch(r"\d{1,2}", t) and i + 2 < n and p[i + 1] == "de" and p[i + 2] in _MESES:
        j, y = i + 3, None
        if j + 1 < n and p[j] == "de" and re.fullmatch(r"\d{4}", p[j + 1]):
            y, j = int(p[j + 1]), j + 2
        dia, dudas = _anio_de(int(t), _MESES[p[i + 2]], y, futuro)
        if dia or dudas:
            return dia, dudas, j, "Esa fecha ya pasó este año" if dudas else ""
    return None, [], i, ""


def _hhmm(h: int, m: int) -> str | None:
    return f"{h:02d}:{m:02d}" if 0 <= h <= 23 and 0 <= m <= 59 else None


def _hora_en(p: list[str], i: int) -> tuple[str | None, list[str], int, int]:
    """La hora que empieza en el token i: (hora, dudas, índice siguiente, donde empieza el número). Si no hay, j == i.

    Claras: «15:30», «09:00», «15h», «3 pm», «3:30 p.m.», «3 de la tarde», «mediodía», «a las 15». Dudosas (se
    pregunta): «a las 3», «a las 3:30»: pueden ser de la mañana o de la tarde."""
    n = len(p)
    k = i
    con_las = False
    if k + 1 < n and p[k] == "a" and p[k + 1] in ("las", "la"):
        k, con_las = k + 2, True
    elif k < n and p[k] == "las":
        k, con_las = k + 1, True
    if k >= n:
        return None, [], i, i
    t = p[k]
    if t in ("mediodia", "medio-dia"):
        return "12:00", [], k + 1, k
    j = k + 1
    con_h = False
    m0 = re.fullmatch(r"(\d{1,2})h(\d{2})", t)
    if m0:
        t, con_h = f"{m0.group(1)}:{m0.group(2)}", True
    elif re.fullmatch(r"\d{1,2}(?::\d{2})?(?:h|hrs?)", t):
        t, con_h = re.sub(r"(?:h|hrs?)$", "", t), True
    elif j < n and re.fullmatch(r"\d{1,2}(?::\d{2})?", t) and p[j] in ("h", "hr", "hrs", "horas"):
        con_h, j = True, j + 1
    m = re.fullmatch(r"(\d{1,2})(?::(\d{2}))?(am|pm|a\.m\.?|p\.m\.?)?", t)
    if not m:
        return None, [], i, i
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    sufijo = m.group(3)
    # «3 pm», «3 p.m.», «3 p. m.»
    if sufijo is None and j < n and p[j] in ("am", "pm", "a.m.", "p.m.", "a.m", "p.m"):
        sufijo, j = p[j], j + 1
    elif sufijo is None and j + 1 < n and p[j] in ("a.", "p.") and p[j + 1] in ("m.", "m"):
        sufijo, j = p[j] + "m.", j + 2
    periodo = ""
    if sufijo is None and j + 2 < n and p[j] == "de" and p[j + 1] == "la" and p[j + 2] in ("tarde", "noche", *_MANANA, "madrugada"):
        periodo, j = p[j + 2], j + 3
    if sufijo or periodo:
        tarde = (sufijo or "").startswith("p") or periodo in ("tarde", "noche")
        if not 1 <= h <= 12:
            return None, [], i, i
        h = (h % 12) + (12 if tarde else 0)
        hora = _hhmm(h, mi)
        return (hora, [], j, k) if hora else (None, [], i, i)
    if ":" in t:
        # «15:30» y «09:00» son claras; «3:30» puede ser de la mañana o de la tarde.
        if re.fullmatch(r"\d{2}:\d{2}", t) or h >= 13 or h == 0:
            hora = _hhmm(h, mi)
            return (hora, [], j, k) if hora else (None, [], i, i)
        return None, [x for x in (_hhmm(h, mi), _hhmm(h + 12, mi)) if x], j, k
    if con_h:
        hora = _hhmm(h, mi)
        return (hora, [], j, k) if hora else (None, [], i, i)
    if not con_las:
        return None, [], i, i     # un número suelto no es una hora («Llamar 3 veces»)
    if h >= 13 or h == 0 or h == 12:
        hora = _hhmm(h, 0)
        return (hora, [], j, k) if hora else (None, [], i, i)
    if 1 <= h <= 11:
        return None, [x for x in (_hhmm(h, 0), _hhmm(h + 12, 0)) if x], j, k
    return None, [], i, i


def _armar_cuando(p: list[str], i: int, futuro: bool, con_hora: bool = True) -> _Cuando | None:
    """La fecha (y la hora, si sigue) desde el token i, o None si ahí no empieza una fecha."""
    dia, dudas_dia, j, por_que = _dia_en(p, i, futuro)
    if j == i:
        return None
    c = _Cuando(desde=i, hasta=j, dia=dia)
    if dudas_dia:
        c.duda = (i, j, [(_dia_corto(d), f"{d:%d/%m/%Y}") for d in dudas_dia])
        c.pregunta = f"{por_que}: ¿qué fecha es?" if por_que else "¿Qué fecha es?"
    if not con_hora:
        return c
    hora, dudas_hora, k, _inicio = _hora_en(p, j)
    if k > j:
        c.hasta, c.hora = k, hora
        if dudas_hora and c.duda is None:
            # Se reemplaza solo el número (y su «a las»), sin tocar lo demás.
            c.duda = (j, k, [(f"{x} h", x) for x in dudas_hora])
            c.pregunta = "¿De la mañana o de la tarde?"
    return c


def _cuando_al_inicio(p: list[str], i: int, futuro: bool) -> _Cuando | None:
    """La fecha con que empieza el texto (desde i), saltando «el» o «para el»."""
    k = i
    while k < len(p) and p[k] in ("el", "para") and not (k + 1 < len(p) and p[k] == "el" and p[k + 1] in _SEMANA):
        k += 1
    c = _armar_cuando(p, k, futuro)
    if c is not None:
        c.desde = i
    return c


def _cuando_al_final(p: list[str], desde: int, futuro: bool) -> _Cuando | None:
    """La fecha (y la hora) con que termina el texto: «… para el lunes», «… 12/11 15:00». La más larga que llegue
    justo al final. No se toma si va pegada a «de» («informe de mañana» es un título) ni si «mañana» es «la mañana»."""
    for i in range(desde, len(p)):
        if i > desde and p[i - 1] in ("de", "del", "la", "por"):
            continue
        # «pasado mañana» es un bloque: se mira desde «pasado» (y ahí rige lo de «de»), nunca desde su «mañana».
        if i > desde and p[i] in _MANANA and p[i - 1] == "pasado":
            continue
        k = i
        while k < len(p) and (p[k] in _ANTES_DEL_PLAZO or (p[k] == "del" and k > i and p[k - 1] == "antes")) \
                and not (p[k] == "el" and k + 1 < len(p) and p[k + 1] in _SEMANA):
            k += 1
        if k >= len(p):
            continue
        c = _armar_cuando(p, k, futuro)
        if c is not None and c.hasta == len(p):
            c.desde = i
            return c
    return None


def _preguntar(nombre: str, crudos: list[str], c: _Cuando, cola: str = "") -> Respuesta:
    """La pregunta de una fecha o una hora dudosa, con una opción por botón (la misma orden con el dato ya claro)."""
    a, b, opciones = c.duda
    botones, lineas = [], []
    for etiqueta, reemplazo in opciones:
        texto = " ".join([f"/{nombre}", *crudos[:a], reemplazo, *crudos[b:]] + ([cola] if cola else []))
        lineas.append(f"• {f.e(etiqueta)}: <code>{f.e(texto)}</code>")
        botones += _boton(etiqueta, texto)
    return Respuesta(f.armar(f"🤔 <b>{f.e(c.pregunta)}</b>", "\n".join(lineas),
                             f.pie("Toque una opción o escriba la orden con el dato completo.")), botones=botones)


def _fecha_iso(c: _Cuando) -> str:
    return c.dia.isoformat() + (f" {c.hora}" if c.hora else "")


def _no_en_el_pasado(c: _Cuando) -> None:
    if c.dia is not None and c.dia < hoy():
        raise ValueError(f"Esa fecha ya pasó ({c.dia:%d/%m/%Y}): escriba una de hoy en adelante.")


def _dia_de_lectura(args: str) -> date | None:
    """La fecha de una consulta («hoy», «mañana», «lunes», «12/11»): sin dudas, el día de hoy si se repite el nombre."""
    _crudos, p = _tokens(args)
    c = _cuando_al_inicio(p, 0, futuro=False)
    return c.dia if c is not None and c.hasta == len(p) else None


# --- las personas (las cuentas de Qillqa) ------------------------------------------------------------------------------

def _nombre(cuenta: dict) -> str:
    return cuenta.get("nombre") or cuenta.get("nombre_completo") or cuenta.get("usuario") or f"Cuenta {cuenta.get('id')}"


async def _persona(texto: str) -> dict | list[dict]:
    """La cuenta activa que nombra el texto («@rosa», «Rosa», «rosa quispe»): la cuenta, o la lista si son varias.
    ValueError si no hay ninguna. Con «@», el usuario exacto manda; sin él, el texto es un nombre y, si responde más de
    una cuenta (aunque una se llame así de usuario), se pregunta."""
    con_arroba = texto.strip().startswith("@")
    q = " ".join(plano(texto).strip().lstrip("@").split())
    if not q:
        raise ValueError("Falta la persona: escriba su usuario de Qillqa, por ejemplo @rosa.")
    cuentas = [x for x in await _funcion(contrato("identidad.v1", _CUENTAS), "cuentas", _CUENTAS)() if x.get("activo")]
    exactas = [x for x in cuentas if plano(x.get("usuario") or "").strip() == q]
    if con_arroba and len(exactas) == 1:
        return exactas[0]
    palabras = q.split()

    def coincide(x: dict) -> bool:
        suyas = plano(" ".join((x.get("nombre_completo") or "", x.get("nombres") or "", x.get("usuario") or ""))).split()
        return all(any(s.startswith(w) for s in suyas) for w in palabras)

    completas = [x for x in cuentas if plano(x.get("nombre_completo") or "").strip() == q]
    hallados = completas if len(completas) == 1 else exactas + [x for x in cuentas if coincide(x) and x not in exactas]
    if not hallados:
        raise ValueError(f"No encuentro a «{texto.strip()}» entre las cuentas activas de Qillqa.")
    return hallados[0] if len(hallados) == 1 else hallados


def _pregunta_persona(texto: str, candidatos: list[dict], armar_orden) -> Respuesta:
    """Varias cuentas responden al nombre: se pregunta cuál, con un botón por cuenta (`armar_orden(usuario)`)."""
    lineas, botones = [], []
    for x in candidatos[:8]:
        usuario = x.get("usuario") or ""
        orden_ = armar_orden(usuario)
        lineas.append(f"• {f.e(_nombre(x))} · <code>@{f.e(usuario)}</code>")
        botones += _boton(_nombre(x), orden_)
    return Respuesta(f.armar(f"🤔 <b>¿Quién es «{f.e(texto.strip())}»?</b>", "\n".join(lineas),
                             f.pie("Toque una opción o escriba su usuario con @.")), botones=botones)


# --- las tareas: cómo se muestran ---------------------------------------------------------------------------------------

_ESTADO_TAREA = {"por_hacer": "Por hacer", "en_curso": "En curso", "en_espera": "En espera", "hecha": "Hecha",
                 "cancelada": "Cancelada"}
_TODOS_LOS_ESTADOS = "por_hacer,en_curso,en_espera,hecha,cancelada"
# Cómo se pide un estado (en minúsculas y sin tildes).
_ESTADOS_PEDIDOS = (
    (r"por hacer", "por_hacer"), (r"en curso", "en_curso"), (r"en espera|esperando|bloqueadas?", "en_espera"),
    (r"hechas?|completadas?|terminadas?|cumplidas?", "hecha"), (r"canceladas?", "cancelada"),
    (r"todas", _TODOS_LOS_ESTADOS), (r"abiertas", ""),
)


def _dias(t: dict) -> int | None:
    d = _fecha_de(t.get("vence_fecha") or t.get("vence_en"))
    return (d - hoy()).days if d else None


def _grupo_de(t: dict) -> str:
    if t.get("estado") in ("hecha", "cancelada"):
        return "cerradas"
    d = _dias(t)
    if d is None:
        return "sin"
    if t.get("vencida") or d < 0:
        return "vencidas"
    return "hoy" if d == 0 else "semana" if d <= 7 else "despues"


_GRUPOS = {"vencidas": ("🔴", "Vencidas"), "hoy": ("⏰", "Vencen hoy"), "semana": ("📅", "En los próximos 7 días"),
           "despues": ("🗓️", "Más adelante"), "sin": ("📌", "Sin plazo"), "cerradas": ("✔️", "Cerradas")}


def _lista_tareas(fichas: list[dict], emoji: str, titulo: str, vacio: str, *, por_grupo: int = 6,
                  con_responsable: bool = True, pie: str = "") -> Respuesta:
    """Las tareas agrupadas por plazo (lo más urgente primero), cada una con su número para pedirla o cambiarla."""
    if not fichas:
        return Respuesta(f.armar(f.encabezado(emoji, titulo), f.nada(vacio)))
    grupos: dict[str, list[dict]] = {k: [] for k in _GRUPOS}
    for t in fichas:
        grupos[_grupo_de(t)].append(t)
    ancho = f.ancho_de(t.get("id") for t in fichas)
    bloques = []
    for clave, lista in grupos.items():
        filas = []
        for t in lista[:por_grupo]:
            d = _dias(t)
            detalle = " · ".join(x for x in (
                f.relativo(d) if d is not None and clave not in ("sin", "cerradas") else "",
                _ESTADO_TAREA.get(t.get("estado"), "") if t.get("estado") in ("en_curso", "en_espera", "hecha", "cancelada") else "",
                (t.get("responsable") or "sin responsable") if con_responsable else "",
            ) if x)
            texto = f"{_PRIORIDAD.get(t.get('prioridad'), '')} {_titulo_tarea(t)}".strip()
            filas.append(f.fila(t.get("id"), texto, detalle, ancho))
        emoji_g, nombre_g = _GRUPOS[clave]
        bloques.append(f.grupo(emoji_g, nombre_g, len(lista), filas, len(lista) - por_grupo))
    orden_urgente = [t for k in _GRUPOS for t in grupos[k]]
    primero = orden_urgente[0].get("id")
    botones = [b for t in orden_urgente[:4] for b in _boton(f"Tarea {t.get('id')}", f"/tarea {t.get('id')}")]
    sub = f"{len(fichas)} tarea{'s' if len(fichas) != 1 else ''}"
    return Respuesta(f.armar(f.encabezado(emoji, titulo, sub), *bloques,
                             f.pie(pie or f"Una por su número: /tarea {primero} · Hecha: /completar {primero}")),
                     botones=botones)


def _estado_pedido(args: str) -> tuple[str | None, bool, bool, str]:
    """De «rosa en curso», «sin responsable», «mías hechas»: (estado para `listar` o None, ¿sin responsable?, ¿mías?,
    lo que queda: la persona)."""
    llano = plano(args or "")
    original = args or ""
    quitar: list[tuple[int, int]] = []
    estado = None
    for patron, valor in _ESTADOS_PEDIDOS:
        m = re.search(rf"\b(?:{patron})\b", llano)
        if m and estado is None:
            estado = valor
            quitar.append(m.span())
    sin = re.search(r"\bsin responsables?\b", llano)
    if sin:
        quitar.append(sin.span())
    mias = re.search(r"\b(?:mias|mis)\b", llano)
    if mias:
        quitar.append(mias.span())
    resto = original
    for a, b in sorted(quitar, reverse=True):
        resto = resto[:a] + " " + resto[b:]
    resto = " ".join(x for x in resto.split() if plano(x) not in ("las", "de", "del", "tareas", "con", "y"))
    return (estado or None), bool(sin), bool(mias), resto


def _palabras_de_estado(args: str) -> str:
    """Las palabras de estado que se pidieron, tal cual, para repetirlas en un botón."""
    llano = plano(args or "")
    return " ".join(args[m.start():m.end()] for patron, _v in _ESTADOS_PEDIDOS
                    for m in [re.search(rf"\b(?:{patron})\b", llano)] if m)


# --- Agenda: lecturas ---------------------------------------------------------------------------------------------------

@orden("programacion", "agenda", "Programación del día", ejemplo="12/11",
       temas=_T_PROGRAMACION,
       frases=("programacion del dia",
               r"\bprogramacion (?:del? |para )?(?:el )?(?P<arg>hoy|pasado mañana|mañana|lunes|martes|miercoles|jueves|"
               r"viernes|sabado|domingo|\d{1,2}/\d{1,2}(?:/\d{2,4})?)\b"))
async def _programacion(args: str, ctx: Contexto):
    dia = hoy()
    if args.strip():
        dia = _dia_de_lectura(args)
        if dia is None:
            return f.uso("/programacion", "12/11", "Escriba el día: hoy, mañana, lunes, 12/11 o 2026-11-12.")
    datos = await _funcion(contrato("agenda.v1", _AGENDA), "programacion_del_dia", _PROGRAMACION)(dia.isoformat())
    sub = _dia_largo(dia)
    siguiente = dia + timedelta(days=1)
    botones = _boton("Día siguiente", f"/programacion {siguiente:%d/%m/%Y}") + _boton("Con detalle", f"/dia {dia:%d/%m/%Y}")
    if not datos.get("n"):
        return Respuesta(f.armar(f.encabezado("📋", "Programación del día", sub),
                                 f.nada("No hay actividades confirmadas para este día."), _abrir(ctx, datos.get("ruta") or "")),
                         botones=botones)
    actividades = datos.get("actividades") or []
    marcas = ["Día" if a.get("hora") == "Todo el día" else (a.get("hora") or "") for a in actividades]
    ancho = f.ancho_de(marcas)
    filas = [f.fila(m, f.corto(a.get("titulo"), 70), f"📍 {f.corto(a.get('lugar'), 50)}" if a.get("lugar") else "", ancho, negrita=True)
             for m, a in zip(marcas, actividades)]
    mas = int(datos.get("n") or 0) - len(actividades)
    if mas > 0:
        filas.append(f"<i>    … y {mas} más en la Agenda</i>")
    plural = "actividad" if datos["n"] == 1 else "actividades"
    return Respuesta(f.armar(f.encabezado("📋", "Programación del día", f"{sub} · {datos['n']} {plural}"), "\n".join(filas),
                             _abrir(ctx, datos.get("ruta") or ""), f.pie(f"El detalle de cada una: /dia {dia:%d/%m}")),
                     botones=botones)


_ESTADOS_AGENDA = ((r"confirmad[oa]s?", "confirmado"), (r"suspendid[oa]s?", "suspendido"),
                   (r"cancelad[oa]s?", "cancelado"), (r"realizad[oa]s?", "realizado"))
_PLURAL_ESTADO = {"confirmado": "confirmadas", "suspendido": "suspendidas", "cancelado": "canceladas",
                  "realizado": "realizadas"}


def _botones_eventos(ocs: list[dict], tope: int = 6) -> list[Boton]:
    """Un botón por actividad (las primeras), para abrir su ficha. Las series salen una vez."""
    vistos, botones = set(), []
    for o in ocs:
        if o.get("id") in vistos or len(botones) >= tope:
            continue
        vistos.add(o.get("id"))
        hora_ = "Día" if o.get("todo_el_dia") else f.hora(o.get("inicio"))
        botones += _boton(f"{hora_} {f.corto(o.get('titulo'), 16)}", f"/evento {o.get('id')}")
    return botones


@orden("dia", "agenda", "Agenda de un día",
       ejemplo="12/11", alias=("agenda",), temas=_T_AGENDA)
async def _dia(args: str, ctx: Contexto):
    llano = plano(args or "")
    estado, resto = None, args or ""
    for patron, valor in _ESTADOS_AGENDA:
        m = re.search(rf"\b(?:{patron})\b", llano)
        if m:
            estado, resto = valor, (args[:m.start()] + " " + args[m.end():])
            break
    dia = hoy()
    if resto.strip():
        dia = _dia_de_lectura(resto)
        if dia is None:
            return f.uso("/dia", "12/11", "Escriba el día (hoy, mañana, lunes, 12/11) y, si quiere, el estado: canceladas, "
                                          "suspendidas, realizadas.")
    ocs = await contrato("agenda.v1", _AGENDA).agenda_entre(dia.isoformat(), dia.isoformat())
    if estado:
        ocs = [o for o in ocs if o.get("estado") == estado]
    titulo = "Agenda del día" + (f" · {_PLURAL_ESTADO[estado]}" if estado else "")
    sub = _dia_largo(dia) + (f" · {len(ocs)} actividad{'es' if len(ocs) != 1 else ''}" if ocs else "")
    if not ocs:
        vacio = f"No hay actividades {_PLURAL_ESTADO[estado]} este día." if estado else "No hay actividades confirmadas para este día."
        return Respuesta(f.armar(f.encabezado("🗓️", titulo, sub), f.nada(vacio)))
    return Respuesta(f.armar(f.encabezado("🗓️", titulo, sub), "\n".join(_linea_actividad(o) for o in ocs),
                             f.pie("Toque una para ver su ficha.")),
                     botones=_botones_eventos(ocs))


@orden("semana", "agenda", "Agenda de 7 días", ejemplo="lunes",
       alias=("programacion_semana",))
async def _semana(args: str, _ctx: Contexto) -> str:
    desde = hoy()
    if args.strip():
        desde = _dia_de_lectura(args)
        if desde is None:
            return f.uso("/semana", "lunes", "Escriba desde qué día: hoy, mañana, lunes, 12/11.")
    return await _agenda_rango(desde, desde + timedelta(days=6), "Agenda de la semana", "📆")


_REUNIONES = ("despacho", "externa")


@orden("reuniones", "agenda", "Reuniones de los próximos 7 días", ejemplo="12/11", menu=False,
       temas=_T_REUNIONES,
       frases=("proximas reuniones", "reuniones de la semana",
               # «reuniones de hoy», «reuniones del viernes»: el día es el dato (como palabras clave se perdía).
               r"\breuniones (?:de |del |para )?(?:el )?(?P<arg>hoy|pasado mañana|pasado manana|mañana|manana|lunes|"
               r"martes|miercoles|jueves|viernes|sabado|domingo|\d{1,2}/\d{1,2}(?:/\d{2,4})?)\b"))
async def _reuniones(args: str, _ctx: Contexto):
    desde, hasta = hoy(), hoy() + timedelta(days=6)
    if args.strip():
        dia = _dia_de_lectura(args)
        if dia is None:
            return f.uso("/reuniones", "12/11", "Escriba el día (hoy, mañana, lunes, 12/11) o nada para los próximos 7 días.")
        desde = hasta = dia
    ocs = [o for o in await contrato("agenda.v1", _AGENDA).agenda_entre(desde.isoformat(), hasta.isoformat())
           if o.get("tipo") in _REUNIONES]
    sub = _dia_largo(desde) if desde == hasta else f"Del {desde:%d/%m} al {hasta:%d/%m/%Y}"
    pie = f.pie("Las solicitudes por confirmar: /solicitudes")
    if not ocs:
        return Respuesta(f.armar(f.encabezado("🤝", "Reuniones", sub), f.nada("No hay reuniones confirmadas en esos días."), pie))
    por_dia: dict[date, list[dict]] = {}
    for o in ocs:
        por_dia.setdefault(_fecha_de(o.get("inicio")) or desde, []).append(o)
    bloques = [f.grupo("📅", f"{_DIAS[d.weekday()]} {d:%d/%m}", None, [_linea_actividad(o) for o in lista])
               for d, lista in sorted(por_dia.items())]
    return Respuesta(f.armar(f.encabezado("🤝", "Reuniones", f"{sub} · {len(ocs)}"), *bloques, pie),
                     botones=_botones_eventos(ocs))


def _linea_solicitud(s: dict, ancho: int) -> str:
    d = _fecha_de(s.get("inicio"))
    cuando = (_dia_corto(d) if d else "") + ("" if s.get("todo_el_dia") else f" · {f.hora(s.get('inicio'))}")
    detalle = " · ".join(x for x in (cuando, s.get("tipo_nombre") or "", f.corto(s.get("lugar"), 40)) if x)
    choques = [c.get("titulo") for c in s.get("choques") or [] if c.get("titulo")]
    if choques:
        detalle += f" · ⚠️ choca con {f.corto(', '.join(choques), 50)}"
    if s.get("pasado"):
        detalle += " · ⌛ su fecha ya pasó"
    return f.fila(s.get("id"), f.corto(s.get("titulo"), 64), detalle, ancho)


@orden("porconfirmar", "agenda", "Lo que espera confirmación",
       alias=("solicitudes", "solicitudes_reunion", "reuniones_pendientes"), temas=_T_SOLICITUDES,
       frases=("por confirmar", "invitaciones pendientes", "reuniones por confirmar",
               # La lista, salvo que siga un número: «solicitud de reunión 7» es la ficha (/evento 7).
               r"\bsolicitud(?:es)? de reunion\b(?!\s*(?:n(?:ro|umero)?[.°º]*\s*)?\d)"))
async def _porconfirmar(args: str, ctx: Contexto):
    c = contrato("agenda.v1", _AGENDA)
    if not _tiene(c, "solicitudes"):
        return await _porconfirmar_de_antes(args, ctx)
    lista = await c.solicitudes()
    if not lista:
        return Respuesta(f.armar(f.encabezado("📨", "Agenda · Por confirmar"), f.nada("No hay nada esperando confirmación.")))
    ancho = f.ancho_de(s.get("id") for s in lista[:15])
    filas = [_linea_solicitud(s, ancho) for s in lista[:15]]
    if len(lista) > 15:
        filas.append(f"<i>    … y {len(lista) - 15} más en la Agenda</i>")
    n = lista[0].get("id")
    botones = [b for s in lista[:6] for b in _boton(f"Ver N.º {s.get('id')}", f"/evento {s.get('id')}")]
    return Respuesta(f.armar(f.encabezado("📨", "Agenda · Por confirmar", f"{len(lista)} solicitud{'es' if len(lista) != 1 else ''}"),
                             "\n".join(filas), f.pie(f"Confirmar: /confirmar_reunion {n} · Rechazar: /rechazar_reunion {n}")),
                     botones=botones)


@orden("evento", "agenda", "Ficha de una actividad",
       ejemplo="57", alias=("actividad", "reunion", "solicitud_reunion_ver"), menu=False,
       temas=_T_AGENDA + ("solicitudes-reunion",),
       # «solicitud N» sola es la de Atención ciudadana (/solicitud): aquí, solo «solicitud de reunión N».
       frases=(rf"\b(?:evento|actividad|reunion|solicitud de reunion)\s+{_NUM}",))
async def _evento(args: str, ctx: Contexto):
    n, resto = _numero_y_resto(args)
    if n is None:
        return f.uso("/evento", "57", "Escriba el número de la actividad en la Agenda.")
    c = contrato("agenda.v1", _AGENDA)
    if not _tiene(c, "detalle_evento"):
        return await _evento_de_antes(args, ctx)
    e = await c.detalle_evento(n)
    estado = e.get("estado") or ""
    todo = bool(e.get("todo_el_dia"))
    cuando = f.fecha(e.get("inicio"), con_hora=not todo) + (" · todo el día" if todo else "")
    fin = f.hora(e.get("fin")) if e.get("fin") and not todo else ""
    participantes = [p.get("nombre") for p in e.get("participantes") or [] if p.get("nombre")]
    vinculos = [f"• {f.e(f.corto(v.get('texto') or v.get('id'), 80))}" for v in e.get("vinculos") or []]
    autor = " · ".join(x for x in (f"Registró {e['creado_por_nombre']}" if e.get("creado_por_nombre") else "",
                                    f"cambió {e['actualizado_por_nombre']}" if e.get("actualizado_por_nombre") else "") if x)
    botones: list[Boton] = []
    if estado == "propuesto":
        botones += _boton("Confirmar", f"/confirmar_reunion {n}") + _boton("Rechazar", f"/rechazar_reunion {n}")
    elif estado == "descartado":
        botones += _boton("Recuperar y confirmar", f"/confirmar_reunion {n}")
    elif estado in ("confirmado", "suspendido") and not e.get("recurrencia"):
        botones += _boton("Cancelar la actividad", f"/cancelar_actividad {n}")
    adjuntos: list[Adjunto] = []
    aviso_imagen = ""
    if re.search(r"\b(?:imagen|ficha|png)\b", plano(resto)):
        ruta = await c.ficha(n)
        if ruta:
            adjuntos.append(Adjunto(f"actividad-{n}.png", ruta=ruta, tipo="image/png"))
        else:
            aviso_imagen = f.nada("No se pudo dibujar la ficha en imagen.")
    else:
        botones += _boton("Ficha en imagen", f"/evento {n} imagen")
    texto = f.armar(
        f.encabezado(_ICONO_TIPO.get(e.get("tipo"), "📌"), f"Actividad N.º {n}", e.get("estado_nombre") or estado.capitalize()),
        f"<b>{f.e(e.get('titulo'))}</b>",
        f.seccion("Cuándo y dónde", [f.campo("Cuándo", cuando, "📅"), f.campo("Hasta", fin if fin and fin != f.hora(e.get("inicio")) else "", "🕒"),
                                     f.campo("Tipo", e.get("tipo_nombre"), "🏷️"), f.campo("Lugar", e.get("lugar"), "📍"),
                                     f.campo("Modalidad", (e.get("modalidad") or "").capitalize(), "💻"),
                                     f.campo("Enlace", e.get("enlace"), "🔗"), f.campo("Se repite", e.get("repeticion"), "🔁")]),
        f.seccion("Quién va", [f.campo("Responsable", e.get("responsable"), "🙋"),
                               f.campo("Participan", ", ".join(participantes), "👥")]),
        f.seccion("Vinculado con", vinculos),
        f.seccion("Detalle", [f.e(f.corto(e.get("descripcion"), 500))]) if e.get("descripcion") else "",
        f.pie(autor) if autor else "",
        _abrir(ctx, f"/agenda?evento={n}"),
        aviso_imagen,
    )
    return Respuesta(texto, botones=botones, adjuntos=adjuntos)


# --- Tareas: lecturas ---------------------------------------------------------------------------------------------------

async def _listar(**filtros) -> list[dict]:
    return await _funcion(contrato("tareas.v1", _TAREAS), "listar", _LISTA_TAREAS)(**filtros)


@orden("mistareas", "tareas", "Mis tareas abiertas",
       temas=_T_TAREAS)
async def _mistareas(args: str, ctx: Contexto):
    if not ctx.usuario_id:
        return f.nada("Para ver sus tareas, su Telegram debe estar vinculado a su cuenta de Qillqa (lo hace el administrador).")
    if not _tiene(contrato("tareas.v1", _TAREAS), "listar"):
        if args.strip():
            raise ValueError(_SIN_FILTROS)
        return await _mistareas_de_antes(args, ctx)
    estado, _sin, _mias, _resto = _estado_pedido(args)
    fichas = await _listar(responsable_id=ctx.usuario_id, estado=estado)
    titulo = "Mis tareas" + (f" · {_ESTADO_TAREA[estado].lower()}" if estado in _ESTADO_TAREA else "")
    vacio = "🎉 No tiene tareas abiertas." if not estado else "No tiene tareas en ese estado."
    if not fichas and not estado:
        return f.armar(f.encabezado("✅", "Mis tareas"), vacio)
    return _lista_tareas(fichas, "✅", titulo, vacio, por_grupo=5, con_responsable=False)


@orden("tareas", "tareas", "Tareas del equipo", ejemplo="@rosa en curso",
       alias=("tareas_de",), temas=_T_TAREAS)
async def _tareas(args: str, ctx: Contexto):
    if not _tiene(contrato("tareas.v1", _TAREAS), "listar"):
        if args.strip():
            raise ValueError(_SIN_FILTROS)
        return await _tareas_de_antes(args, ctx)
    estado, sin, mias, resto = _estado_pedido(args)
    persona = None
    if mias:
        if not ctx.usuario_id:
            return f.nada("Para ver sus tareas, su Telegram debe estar vinculado a su cuenta de Qillqa (lo hace el administrador).")
        persona = {"id": ctx.usuario_id, "nombre": "usted"}
    elif resto and not sin:
        hallado = await _persona(resto)
        if isinstance(hallado, list):
            palabras = _palabras_de_estado(args)
            return _pregunta_persona(resto, hallado, lambda u: f"/tareas @{u} {palabras}".strip())
        persona = hallado
    filtros: dict = {"estado": estado}
    if persona:
        filtros["responsable_id"] = persona["id"]
    if sin:
        filtros["sin_responsable"] = True
    fichas = await _listar(**filtros)
    quien = (f" de {_nombre(persona)}" if persona and persona.get("nombre") != "usted" else " propias" if persona else
             " sin responsable" if sin else " del equipo")
    titulo = f"Tareas{quien}" + (f" · {_ESTADO_TAREA[estado].lower()}" if estado in _ESTADO_TAREA else "")
    vacio = "No hay tareas abiertas." if not estado else "No hay tareas en ese estado."
    return _lista_tareas(fichas, "📋", titulo, vacio, por_grupo=4, con_responsable=not persona)


@orden("tarea", "tareas", "Ficha de una tarea", ejemplo="312", menu=False,
       temas=_T_TAREAS)
async def _tarea(args: str, ctx: Contexto):
    n, _resto = _numero_y_resto(args)
    if n is None:
        return f.uso("/tarea", "312", "Escriba el número de la tarea.")
    c = contrato("tareas.v1", _TAREAS)
    if not _tiene(c, "detalle_tarea"):
        return await _tarea_de_antes(args, ctx)
    t = await c.detalle_tarea(n, usuario_id=ctx.usuario_id)
    abierta = t.get("estado") not in ("hecha", "cancelada")
    estado = {"hecha": "✅ Hecha", "cancelada": "✖️ Cancelada"}.get(t.get("estado"), _ESTADO_TAREA.get(t.get("estado"), t.get("estado") or ""))
    d = _dias(t)
    vence = ""
    if t.get("vence_fecha"):
        vence = f.fecha(t.get("vence_en"), con_hora=bool(t.get("con_hora")))
        if abierta and d is not None:
            vence += f" · {'🔴 ' if t.get('vencida') else ''}{f.relativo(d)}"
    comentarios = t.get("comentarios") or []
    avances = [c for c in comentarios if not c.get("sistema")]
    historial = [c for c in comentarios if c.get("sistema")]
    lineas_avance = [f"• <i>{f.e(f.fecha(c.get('creado_en')))} · {f.e(c.get('usuario') or 'Sistema')}</i>\n   {f.e(f.corto(c.get('texto'), 300))}"
                     for c in avances[-5:]]
    if len(avances) > 5:
        lineas_avance.insert(0, f"<i>… {len(avances) - 5} anteriores en Qillqa</i>")
    lineas_hist = [f"• <i>{f.e(f.fecha(c.get('creado_en')))}</i> {f.e(f.corto(c.get('texto'), 120))}" for c in historial[-3:]]
    vinculos = [f"• {f.e(f.corto(v.get('texto') or v.get('id'), 80))}" for v in t.get("vinculos") or []]
    botones: list[Boton] = []
    if abierta and not t.get("automatica"):
        botones += _boton("Marcar como hecha", f"/completar {n}")
    elif not abierta and not t.get("automatica") and _tiene(c, "reabrir"):
        botones += _boton("Reabrir", f"/reabrir_tarea {n}")
    pie = ("Es automática: se cierra sola cuando su documento avanza." if t.get("automatica") and abierta else
           f"Avance: /avance {n} <texto> · Plazo: /plazo_tarea {n} <fecha>" if abierta else "")
    texto = f.armar(
        f.encabezado("✅", f"Tarea N.º {n}", estado),
        f"<b>{f.e(t.get('titulo'))}</b>",
        f.seccion("Datos", [f.campo("Responsable", t.get("responsable") or "sin responsable", "🙋"),
                            f.campo("Vence", vence, "⏳"),
                            f.campo("Prioridad", (t.get("prioridad") or "").capitalize(), _PRIORIDAD.get(t.get("prioridad")) or "•"),
                            f.campo("Lista", t.get("lista"), "🗂️"),
                            f.campo("La encargó", t.get("creado_por_nombre"), "✍️")]),
        f.seccion("Vinculada con", vinculos),
        f.seccion("Detalle", [f.e(f.corto(t.get("descripcion"), 500))]) if t.get("descripcion") else "",
        f.seccion(f"Avances ({len(avances)})", lineas_avance),
        f.seccion("Historial", lineas_hist),
        _abrir(ctx, f"/tareas?tarea={n}"),
        f.pie(pie) if pie else "",
    )
    return Respuesta(texto, botones=botones)


async def _de_persona(args: str, nombre_orden: str) -> tuple[dict | None, Respuesta | None]:
    """La persona opcional de una lista («/vencidas rosa»): (cuenta o None, pregunta si hay varias)."""
    if not args.strip():
        return None, None
    hallado = await _persona(args)
    if isinstance(hallado, list):
        return None, _pregunta_persona(args, hallado, lambda u: f"/{nombre_orden} @{u}")
    return hallado, None


@orden("vencidas", "tareas", "Tareas vencidas", ejemplo="@rosa", menu=False,
       alias=("plazos_vencidos",), temas=_T_PLAZOS, frases=("tareas vencidas", "tareas atrasadas"))
async def _vencidas(args: str, _ctx: Contexto):
    persona, pregunta = await _de_persona(args, "vencidas")
    if pregunta:
        return pregunta
    fichas = await _listar(vencidas=True, **({"responsable_id": persona["id"]} if persona else {}))
    titulo = "Tareas vencidas" + (f" de {_nombre(persona)}" if persona else "")
    return _lista_tareas(fichas, "🔴", titulo, "No hay tareas vencidas. 🎉", por_grupo=10, con_responsable=not persona)


@orden("enespera", "tareas", "Tareas en espera", ejemplo="@rosa", menu=False,
       temas=_T_TAREAS, frases=("tareas en espera", "tareas bloqueadas"))
async def _enespera(args: str, _ctx: Contexto):
    persona, pregunta = await _de_persona(args, "enespera")
    if pregunta:
        return pregunta
    fichas = await _listar(estado="en_espera", **({"responsable_id": persona["id"]} if persona else {}))
    titulo = "Tareas en espera" + (f" de {_nombre(persona)}" if persona else "")
    return _lista_tareas(fichas, "⏸️", titulo, "No hay tareas en espera.", por_grupo=8, con_responsable=not persona)


@orden("plazos", "tareas", "Tareas que vencen pronto", ejemplo="7",
       temas=_T_PLAZOS, frases=("plazos por vencer", "proximos plazos", "proximos vencimientos de tareas"))
async def _plazos(args: str, _ctx: Contexto):
    m = re.search(r"\d+", args or "")
    dias = int(m.group()) if m else 7
    if not 0 <= dias <= 366:
        return f.uso("/plazos", "7", "Los días van de 0 (hoy) a 366.")
    fichas = await _listar(por_vencer_dias=dias)
    titulo = "Plazos de hoy" if dias == 0 else f"Plazos de los próximos {dias} día{'s' if dias != 1 else ''}"
    return _lista_tareas(fichas, "⏳", titulo, "No vence ninguna tarea en esos días.", por_grupo=10,
                         pie="Lo ya vencido: /vencidas · Los recibidos: /vencimientos")


@buscador("Tareas", "tareas")
async def _buscar_tareas(q: str, _ctx: Contexto) -> list[tuple[str, str]]:
    fichas = await _listar(q=q, limite=5)
    return [(f"N.º {t.get('id')} · {f.e(_titulo_tarea(t, 70))}"
             + (f" <i>({f.e(t.get('responsable'))})</i>" if t.get("responsable") else ""), f"/tarea {t.get('id')}")
            for t in fichas[:5]]


# --- Tareas: cambios con confirmación -----------------------------------------------------------------------------------

def _resumen_tarea(t: dict, mayuscula: bool = False) -> str:
    return f"{'La' if mayuscula else 'la'} tarea <b>N.º {t.get('id')}</b> «{f.e(_titulo_tarea(t, 90))}»"


async def _aplicar_nueva(datos: dict, ctx: Contexto):
    crear = _funcion(contrato("tareas.v1", _TAREAS), "crear_tarea", _GESTION_TAREAS)
    t = await crear(datos["titulo"], usuario_id=ctx.usuario_id, responsable_id=datos.get("responsable_id"),
                    vence=datos.get("vence"))
    detalle = " · ".join(x for x in (t.get("responsable") or "", f"vence {f.fecha(t.get('vence_en'), con_hora=bool(t.get('con_hora')))}"
                                      if t.get("vence_en") else "") if x)
    return Respuesta(f.armar(f"✅ Tarea <b>N.º {t.get('id')}</b> creada: «{f.e(_titulo_tarea(t, 90))}».",
                             f.pie(detalle) if detalle else ""),
                     botones=_boton("Ver la tarea", f"/tarea {t.get('id')}"))


@orden("nueva_tarea", "tareas", "Crear una tarea",
       ejemplo="Llamar al gremio @rosa mañana", alias=("tarea_crear",), temas=_T_TAREAS,
       escribe=True, aplicar=_aplicar_nueva,
       frases=(r"^(?:nueva tarea|crea(?:r)? (?:una )?(?:nueva )?tarea)[:,]?\s+(?P<arg>.+)$",))
async def _nueva_tarea(args: str, ctx: Contexto):
    # Con las Tareas apagadas (o sin la función en el Minka instalado), ni se prepara la operación.
    _funcion(contrato("tareas.v1", _TAREAS), "crear_tarea", _GESTION_TAREAS)
    crudos, p = _tokens(args)
    if not crudos:
        return f.uso("/nueva_tarea", "Llamar al gremio @rosa mañana", "Escriba lo que hay que hacer; si quiere, a quién "
                                                                      "(con @) y para cuándo.")
    menciones = [i for i, t in enumerate(crudos) if t.startswith("@") and len(t.strip("@,;:.")) > 0]
    if len(menciones) > 1:
        raise ValueError("Una tarea tiene un solo responsable: nombre a una persona con @.")
    mencion = crudos[menciones[0]].rstrip(",;:.") if menciones else ""
    if menciones:
        del crudos[menciones[0]]
        del p[menciones[0]]
    responsable = None
    if mencion:
        hallado = await _persona(mencion)
        if isinstance(hallado, list):
            sin_mencion = " ".join(crudos)
            return _pregunta_persona(mencion, hallado, lambda u: f"/nueva_tarea {sin_mencion} @{u}")
        responsable = hallado
    c = _cuando_al_final(p, 0, futuro=True)
    if c is not None and c.duda:
        return _preguntar("nueva_tarea", crudos, c, cola=mencion)
    titulo_crudo = crudos[:c.desde] if c is not None else crudos
    titulo = " ".join(titulo_crudo).strip(" ,;:-")
    if not titulo:
        return f.uso("/nueva_tarea", "Llamar al gremio @rosa mañana", "Falta el título: lo que hay que hacer.")
    if len(titulo) > 1000:
        raise ValueError("El título de la tarea es muy largo: 1000 caracteres como mucho.")
    if c is not None:
        _no_en_el_pasado(c)
    responsable_id = responsable["id"] if responsable else ctx.usuario_id
    quien = _nombre(responsable) if responsable and responsable["id"] != ctx.usuario_id else "usted"
    resumen = f.armar(f"Crear la tarea «<b>{f.e(titulo)}</b>».",
                      "\n".join(x for x in (f.campo("Responsable", quien, "🙋"),
                                            f.campo("Vence", _cuando(c.dia, c.hora) if c else "sin plazo", "⏳")) if x))
    return Confirmar(resumen, {"titulo": titulo, "responsable_id": responsable_id, "vence": _fecha_iso(c) if c else None})


async def _detalle_para_cambiar(n: int, ctx: Contexto, funcion: str) -> dict:
    """La tarea para un cambio, si el Minka instalado ofrece `detalle_tarea` y la función `funcion` que lo aplicará;
    si no, ModuloAusente (y no se prepara ninguna operación)."""
    c = contrato("tareas.v1", _TAREAS)
    _funcion(c, funcion, _GESTION_TAREAS)
    return await _funcion(c, "detalle_tarea", _GESTION_TAREAS)(n, usuario_id=ctx.usuario_id)


def _como_reabrir(n: int) -> str:
    """Cómo se reabre una tarea cerrada: con /reabrir_tarea si el Minka instalado ofrece `reabrir` (2026-11-12); si no,
    como siempre, desde Tareas."""
    return f"se reabre con /reabrir_tarea {n}" if _tiene(contrato("tareas.v1", _TAREAS), "reabrir") else "se reabre desde Tareas"


async def _tarea_abierta(n: int, ctx: Contexto, que: str, funcion: str) -> dict:
    """La tarea, o ValueError si no se puede `que` («completarla»): no existe o está cerrada."""
    t = await _detalle_para_cambiar(n, ctx, funcion)
    if t.get("estado") == "hecha":
        if funcion == "completar":
            raise ValueError(f"La tarea N.º {n} ya está hecha.")
        raise ValueError(f"La tarea N.º {n} ya está hecha: {_como_reabrir(n)} antes de {que}.")
    if t.get("estado") == "cancelada":
        raise ValueError(f"La tarea N.º {n} está cancelada: {_como_reabrir(n)} antes de {que}.")
    return t


async def _aplicar_completar(datos: dict, ctx: Contexto):
    t = await _funcion(contrato("tareas.v1", _TAREAS), "completar", _GESTION_TAREAS)(datos["tarea"], usuario_id=ctx.usuario_id)
    return f"✅ {_resumen_tarea(t, True)} quedó como <b>hecha</b>."


@orden("completar", "tareas", "Marcar una tarea como hecha", ejemplo="312", menu=False, alias=("tarea_completar",),
       temas=_T_TAREAS, escribe=True, aplicar=_aplicar_completar,
       frases=(rf"\b(?:completa(?:r)?|marca(?:r)? como hecha|da(?:r)? por hecha) la tarea\s+{_NUM}",))
async def _completar(args: str, ctx: Contexto):
    n, _resto = _numero_y_resto(args)
    if n is None:
        return f.uso("/completar", "312", "Escriba el número de la tarea.")
    t = await _tarea_abierta(n, ctx, "completarla", "completar")
    if t.get("automatica"):
        raise ValueError("Es una tarea automática: se cierra sola cuando su documento avanza (se atiende el recibido, "
                         "se firma, se envía).")
    return Confirmar(f.armar(f"Marcar como <b>hecha</b> {_resumen_tarea(t)}.",
                             f.campo("Responsable", t.get("responsable") or "sin responsable", "🙋")),
                     {"tarea": n})


async def _aplicar_reabrir(datos: dict, ctx: Contexto):
    t = await _funcion(contrato("tareas.v1", _TAREAS), "reabrir", _GESTION_TAREAS)(datos["tarea"], usuario_id=ctx.usuario_id)
    return f"↩️ {_resumen_tarea(t, True)} volvió a <b>por hacer</b>."


@orden("reabrir_tarea", "tareas", "Reabrir una tarea hecha o cancelada", ejemplo="312", menu=False, alias=("tarea_reabrir",),
       temas=_T_TAREAS, escribe=True, aplicar=_aplicar_reabrir,
       frases=(rf"\b(?:reabr(?:e|ir)|volver a abrir|vuelve a abrir) la tarea\s+{_NUM}",))
async def _reabrir_tarea(args: str, ctx: Contexto):
    """Lo hecho o cancelado vuelve a «Por hacer» (2026-11-12, `tareas.v1`.`reabrir`). Con un Minka que aún no lo
    ofrece, se dice lo de siempre (se reabre desde Tareas) y no se prepara ninguna operación."""
    n, _resto = _numero_y_resto(args)
    if n is None:
        return f.uso("/reabrir_tarea", "312", "Escriba el número de la tarea.")
    if not _tiene(contrato("tareas.v1", _TAREAS), "reabrir"):
        return Respuesta(f.armar(f"La tarea N.º {n} se reabre desde Tareas.", _abrir(ctx, f"/tareas?tarea={n}")))
    t = await _detalle_para_cambiar(n, ctx, "reabrir")
    if t.get("estado") not in ("hecha", "cancelada"):
        estado = _ESTADO_TAREA.get(t.get("estado"), t.get("estado") or "")
        raise ValueError(f"La tarea N.º {n} no está cerrada: sigue «{estado}».")
    if t.get("automatica"):
        raise ValueError("Es una tarea automática: se abre y se cierra sola con su documento.")
    return Confirmar(f.armar(f"Reabrir {_resumen_tarea(t)}: vuelve a <b>por hacer</b>.",
                             f.campo("Estado", _ESTADO_TAREA.get(t.get("estado"), ""), "📍"),
                             f.campo("Responsable", t.get("responsable") or "sin responsable", "🙋")),
                     {"tarea": n})


async def _aplicar_avance(datos: dict, ctx: Contexto):
    comentar = _funcion(contrato("tareas.v1", _TAREAS), "comentar", _GESTION_TAREAS)
    t = await comentar(datos["tarea"], datos["texto"], usuario_id=ctx.usuario_id)
    n = len([c for c in t.get("comentarios") or [] if not c.get("sistema")])
    return Respuesta(f"✅ Avance registrado en {_resumen_tarea(t)} ({n} en total).",
                     botones=_boton("Ver la tarea", f"/tarea {t.get('id')}"))


@orden("avance", "tareas", "Anotar un avance en una tarea",
       ejemplo="312 Se llamó a la municipalidad", menu=False, alias=("tarea_avance",), temas=_T_TAREAS,
       escribe=True, aplicar=_aplicar_avance)
async def _avance(args: str, ctx: Contexto):
    n, texto = _numero_y_resto(args)
    if n is None or not texto:
        return f.uso("/avance", "312 Se llamó a la municipalidad", "Escriba el número de la tarea y lo que se avanzó.")
    if re.fullmatch(r"\d{1,3}\s*%?|\d{1,3}\s*(?:por ?ciento)", texto.strip(), re.I):
        raise ValueError("Qillqa no lleva el avance en porcentaje: cuente en palabras lo que se avanzó (queda como "
                         "comentario de la tarea).")
    if len(texto) > 5000:
        raise ValueError("El avance es muy largo: 5000 caracteres como mucho.")
    t = await _detalle_para_cambiar(n, ctx, "comentar")
    return Confirmar(f.armar(f"Registrar un avance en {_resumen_tarea(t)}:", f"<i>{f.e(f.corto(texto, 600))}</i>",
                             f.pie("Lo verán en su campana quien la tiene y quien la encargó.")),
                     {"tarea": n, "texto": texto})


async def _aplicar_asignar(datos: dict, ctx: Contexto):
    asignar = _funcion(contrato("tareas.v1", _TAREAS), "asignar", _GESTION_TAREAS)
    t = await asignar(datos["tarea"], datos["responsable_id"], usuario_id=ctx.usuario_id)
    return f"✅ {_resumen_tarea(t, True)} ahora es de <b>{f.e(t.get('responsable') or datos.get('nombre'))}</b>."


@orden("asignar", "tareas", "Asignar una tarea", ejemplo="312 @rosa", menu=False, alias=("tarea_asignar",),
       temas=_T_TAREAS, escribe=True, aplicar=_aplicar_asignar)
async def _asignar(args: str, ctx: Contexto):
    n, resto = _numero_y_resto(args)
    if n is None or not resto:
        return f.uso("/asignar", "312 @rosa", "Escriba el número de la tarea y a quién se asigna.")
    t = await _tarea_abierta(n, ctx, "asignarla", "asignar")
    hallado = await _persona(resto)
    if isinstance(hallado, list):
        return _pregunta_persona(resto, hallado, lambda u: f"/asignar {n} @{u}")
    if t.get("responsable_id") == hallado["id"]:
        raise ValueError(f"{_nombre(hallado)} ya es la responsable de la tarea N.º {n}.")
    antes = t.get("responsable") or "sin responsable"
    return Confirmar(f.armar(f"Asignar {_resumen_tarea(t)} a <b>{f.e(_nombre(hallado))}</b>.", f.campo("Antes", antes, "🙋")),
                     {"tarea": n, "responsable_id": hallado["id"], "nombre": _nombre(hallado)})


_SIN_PLAZO = re.compile(r"^(?:quitar(?: el)?(?: plazo)?|sin (?:plazo|fecha)|ninguno|ninguna|nada)$")


async def _aplicar_plazo(datos: dict, ctx: Contexto):
    cambiar = _funcion(contrato("tareas.v1", _TAREAS), "cambiar_plazo", _GESTION_TAREAS)
    t = await cambiar(datos["tarea"], datos.get("fecha"), usuario_id=ctx.usuario_id)
    nuevo = f.fecha(t.get("vence_en"), con_hora=bool(t.get("con_hora"))) if t.get("vence_en") else "sin plazo"
    return f"✅ {_resumen_tarea(t, True)}: plazo <b>{f.e(nuevo)}</b>."


@orden("plazo_tarea", "tareas", "Cambiar el plazo de una tarea", ejemplo="312 viernes", menu=False,
       alias=("plazo_actualizar", "plazo_reprogramar"), temas=_T_PLAZOS, escribe=True, aplicar=_aplicar_plazo)
async def _plazo_tarea(args: str, ctx: Contexto):
    n, resto = _numero_y_resto(args)
    if n is None or not resto:
        return f.uso("/plazo_tarea", "312 viernes", "Escriba el número de la tarea y la nueva fecha (o «quitar»).")
    t = await _tarea_abierta(n, ctx, "cambiarle el plazo", "cambiar_plazo")
    antes = f.fecha(t.get("vence_en"), con_hora=bool(t.get("con_hora"))) if t.get("vence_en") else "sin plazo"
    if _SIN_PLAZO.match(plano(resto).strip()):
        if not t.get("vence_en"):
            raise ValueError(f"La tarea N.º {n} no tiene plazo.")
        return Confirmar(f.armar(f"Quitar el plazo de {_resumen_tarea(t)}.", f.campo("Antes", antes, "⏳")),
                         {"tarea": n, "fecha": None})
    crudos, p = _tokens(resto)
    c = _cuando_al_inicio(p, 0, futuro=True)
    if c is None or c.hasta != len(p):
        return f.uso("/plazo_tarea", f"{n} viernes", "No entendí la fecha: escriba hoy, mañana, lunes, 12/11 o 2026-11-12 "
                                                     "(y, si quiere, la hora: 15:30).")
    if c.duda:
        return _preguntar("plazo_tarea", [str(n), *crudos], _Cuando(c.desde + 1, c.hasta + 1, c.dia, c.hora,
                                                                    (c.duda[0] + 1, c.duda[1] + 1, c.duda[2]), c.pregunta))
    _no_en_el_pasado(c)
    return Confirmar(f.armar(f"Cambiar el plazo de {_resumen_tarea(t)}.",
                             "\n".join((f.campo("Antes", antes, "⏳"), f.campo("Ahora", _cuando(c.dia, c.hora), "📅")))),
                     {"tarea": n, "fecha": _fecha_iso(c)})


# --- Agenda: cambios con confirmación -----------------------------------------------------------------------------------

def _resumen_evento(e: dict) -> str:
    todo = bool(e.get("todo_el_dia"))
    cuando = f.fecha(e.get("inicio"), con_hora=not todo) + (" · todo el día" if todo else "")
    return f"<b>N.º {e.get('id')}</b> «{f.e(f.corto(e.get('titulo'), 90))}» ({f.e(cuando)})"


async def _aplicar_solicitar(datos: dict, ctx: Contexto):
    solicitar = _funcion(contrato("agenda.v1", _AGENDA), "solicitar", _GESTION_AGENDA)
    e = await solicitar(datos["titulo"], datos["inicio"], usuario_id=ctx.usuario_id)
    return Respuesta(f.armar(f"✅ Solicitud {_resumen_evento(e)} registrada, <b>por confirmar</b>.",
                             f.pie("Entra al calendario cuando alguien la confirme.")),
                     botones=_boton("Ver la solicitud", f"/evento {e.get('id')}"))


@orden("solicitar_reunion", "agenda", "Pedir una reunión",
       ejemplo="lunes 10:00 Reunión con la junta vecinal", menu=False, temas=_T_SOLICITUDES,
       escribe=True, aplicar=_aplicar_solicitar)
async def _solicitar_reunion(args: str, ctx: Contexto):
    ejemplo = "lunes 10:00 Reunión con la junta vecinal"
    # Con la Agenda apagada (o sin la función en el Minka instalado), ni se prepara la operación.
    _funcion(contrato("agenda.v1", _AGENDA), "solicitar", _GESTION_AGENDA)
    crudos, p = _tokens(args)
    if not crudos:
        return f.uso("/solicitar_reunion", ejemplo, "Escriba la fecha, la hora y el asunto de la reunión.")
    c = _cuando_al_inicio(p, 0, futuro=True)
    if c is None:
        return f.uso("/solicitar_reunion", ejemplo, "Empiece por la fecha: hoy, mañana, lunes, 12/11 o 2026-11-12.")
    if c.duda:
        return _preguntar("solicitar_reunion", crudos, c)
    resto = c.hasta
    todo_el_dia = False
    if c.hora is None:
        if p[resto:resto + 3] == ["todo", "el", "dia"]:
            todo_el_dia, resto = True, resto + 3
        else:
            return f.uso("/solicitar_reunion", ejemplo, "Después de la fecha va la hora (10:00, 3 pm o «todo el día»).")
    asunto = " ".join(crudos[resto:]).strip(" ,;:-")
    if not asunto:
        return f.uso("/solicitar_reunion", ejemplo, "Falta el asunto: de qué es la reunión o con quién.")
    if len(asunto) > 300:
        raise ValueError("El asunto es muy largo: 300 caracteres como mucho.")
    _no_en_el_pasado(c)
    inicio = c.dia.isoformat() if todo_el_dia else _fecha_iso(c)
    resumen = f.armar(f"Registrar una solicitud de reunión <b>por confirmar</b>: «{f.e(asunto)}».",
                      f.campo("Cuándo", _cuando(c.dia, c.hora) if not todo_el_dia else f"{_dia_corto(c.dia)}, todo el día", "📅"),
                      f.pie("Queda en «Por confirmar»; entra al calendario cuando se confirme."))
    return Confirmar(resumen, {"titulo": asunto, "inicio": inicio})


async def _choques_de(n: int) -> list[str]:
    """Lo que ya ocupa en la agenda la hora de una solicitud (de `solicitudes()`); vacío si no está en la lista."""
    for s in await _funcion(contrato("agenda.v1", _AGENDA), "solicitudes", _GESTION_AGENDA)():
        if s.get("id") == n:
            return [c.get("titulo") for c in s.get("choques") or [] if c.get("titulo")]
    return []


async def _evento_para_cambiar(n: int, funcion: str) -> dict:
    """La actividad para un cambio, si el Minka instalado ofrece `detalle_evento` y la función `funcion` que lo aplicará;
    si no, ModuloAusente (y no se prepara ninguna operación)."""
    c = contrato("agenda.v1", _AGENDA)
    _funcion(c, funcion, _GESTION_AGENDA)
    return await _funcion(c, "detalle_evento", _GESTION_AGENDA)(n)


async def _aplicar_confirmar(datos: dict, ctx: Contexto):
    e = await _funcion(contrato("agenda.v1", _AGENDA), "confirmar", _GESTION_AGENDA)(datos["evento"], usuario_id=ctx.usuario_id)
    return Respuesta(f"✅ {_resumen_evento(e)} quedó <b>confirmada</b> en el calendario.",
                     botones=_boton("Ver la actividad", f"/evento {e.get('id')}"))


@orden("confirmar_reunion", "agenda", "Confirmar una reunión", ejemplo="57", menu=False,
       alias=("actividad_confirmar", "solicitud_reunion_aprobar"), temas=_T_SOLICITUDES,
       escribe=True, aplicar=_aplicar_confirmar,
       frases=(rf"\bconfirma(?:r)? la (?:reunion|solicitud de reunion|actividad)\s+{_NUM}",))
async def _confirmar_reunion(args: str, ctx: Contexto):
    n, _resto = _numero_y_resto(args)
    if n is None:
        return f.uso("/confirmar_reunion", "57", "Escriba el número de la solicitud (lo da /solicitudes).")
    e = await _evento_para_cambiar(n, "confirmar")
    if e.get("estado") not in ("propuesto", "descartado"):
        raise ValueError(f"La actividad N.º {n} ya está en el calendario ({(e.get('estado_nombre') or e.get('estado') or '').lower()}): "
                         "no hay nada que confirmar.")
    choques = await _choques_de(n) if e.get("estado") == "propuesto" else []
    lineas = [f"Confirmar {_resumen_evento(e)}: pasa al calendario."]
    if e.get("estado") == "descartado":
        lineas.append(f.pie("Estaba descartada: se recupera."))
    if choques:
        lineas.append(f"⚠️ <b>Choca con:</b> {f.e(f.corto(', '.join(choques), 200))}")
    return Confirmar(f.armar(*lineas), {"evento": n})


async def _aplicar_rechazar(datos: dict, ctx: Contexto):
    rechazar = _funcion(contrato("agenda.v1", _AGENDA), "rechazar", _GESTION_AGENDA)
    e = await rechazar(datos["evento"], usuario_id=ctx.usuario_id, motivo=datos.get("motivo") or "")
    return f"✅ Solicitud {_resumen_evento(e)} <b>descartada</b>: queda fuera de la lista y del calendario."


@orden("rechazar_reunion", "agenda", "Descartar una solicitud de reunión", ejemplo="57", menu=False,
       alias=("solicitud_reunion_rechazar",), temas=_T_SOLICITUDES, escribe=True, aplicar=_aplicar_rechazar,
       # «la solicitud N» sola es la de Atención ciudadana: aquí, «la reunión N» o «la solicitud de reunión N».
       frases=(rf"\b(?:rechaza(?:r)?|descarta(?:r)?) la (?:reunion|solicitud de reunion)\s+{_NUM}",))
async def _rechazar_reunion(args: str, ctx: Contexto):
    n, motivo = _numero_y_resto(args)
    if n is None:
        return f.uso("/rechazar_reunion", "57", "Escriba el número de la solicitud y, si quiere, el motivo.")
    e = await _evento_para_cambiar(n, "rechazar")
    if e.get("estado") == "descartado":
        raise ValueError(f"La solicitud N.º {n} ya estaba descartada.")
    if e.get("estado") != "propuesto":
        return Respuesta(f.error(f"Solo se rechaza lo que está por confirmar; la actividad N.º {n} ya está en el "
                                 f"calendario y se cancela."), botones=_boton("Cancelarla", f"/cancelar_actividad {n}"))
    lineas = [f"Descartar la solicitud {_resumen_evento(e)}: queda fuera de la lista y del calendario."]
    if motivo:
        lineas += [f.campo("Motivo", f.corto(motivo, 300), "📝"),
                   f.pie("La Agenda no guarda el motivo: queda solo en el registro de esta operación del chat.")]
    return Confirmar(f.armar(*lineas), {"evento": n, "motivo": motivo[:300]})


async def _aplicar_reprogramar(datos: dict, ctx: Contexto):
    reprogramar = _funcion(contrato("agenda.v1", _AGENDA), "reprogramar", _GESTION_AGENDA)
    e = await reprogramar(datos["evento"], datos["inicio"], None, usuario_id=ctx.usuario_id)
    return Respuesta(f"✅ Actividad {_resumen_evento(e)} <b>reprogramada</b>.",
                     botones=_boton("Ver la actividad", f"/evento {e.get('id')}"))


@orden("reprogramar", "agenda", "Cambiar fecha u hora de una actividad", ejemplo="57 jueves 15:00",
       menu=False, temas=_T_AGENDA + ("solicitudes-reunion",), escribe=True, aplicar=_aplicar_reprogramar)
async def _reprogramar(args: str, ctx: Contexto):
    n, resto = _numero_y_resto(args)
    if n is None or not resto:
        return f.uso("/reprogramar", "57 jueves 15:00", "Escriba el número de la actividad, la nueva fecha y, si cambia, la hora.")
    e = await _evento_para_cambiar(n, "reprogramar")
    if e.get("recurrencia"):
        raise ValueError("Es una serie de la agenda (se repite): se reprograma desde la Agenda, que deja elegir la fecha "
                         "o toda la serie.")
    if e.get("estado") in ("cancelado", "descartado", "realizado"):
        raise ValueError(f"La actividad está como «{(e.get('estado_nombre') or e.get('estado')).lower()}»: no se reprograma "
                         "(se reactiva desde la Agenda).")
    crudos, p = _tokens(resto)
    c = _cuando_al_inicio(p, 0, futuro=True)
    if c is None or c.hasta != len(p):
        return f.uso("/reprogramar", f"{n} jueves 15:00", "No entendí la fecha: escriba hoy, mañana, jueves, 12/11 o "
                                                          "2026-11-12 y, si cambia, la hora (15:00, 3 pm).")
    if c.duda:
        return _preguntar("reprogramar", [str(n), *crudos], _Cuando(c.desde + 1, c.hasta + 1, c.dia, c.hora,
                                                                    (c.duda[0] + 1, c.duda[1] + 1, c.duda[2]), c.pregunta))
    _no_en_el_pasado(c)
    todo = bool(e.get("todo_el_dia"))
    if c.hora:
        nuevo = _cuando(c.dia, c.hora)
    else:
        nuevo = _dia_corto(c.dia) + (", todo el día" if todo else f", {f.hora(e.get('inicio'))} h (la misma hora)")
    return Confirmar(f.armar(f"Reprogramar {_resumen_evento(e)}.", f.campo("Nueva fecha", nuevo, "📅"),
                             f.pie("Se conserva su duración; los recordatorios vuelven a avisar.")),
                     {"evento": n, "inicio": _fecha_iso(c)})


async def _aplicar_cancelar(datos: dict, ctx: Contexto):
    e = await _funcion(contrato("agenda.v1", _AGENDA), "cancelar", _GESTION_AGENDA)(datos["evento"], usuario_id=ctx.usuario_id)
    return f"✅ Actividad {_resumen_evento(e)} <b>cancelada</b>: queda con su historia, fuera de la programación."


@orden("cancelar_actividad", "agenda", "Cancelar una actividad", ejemplo="57", menu=False,
       alias=("actividad_cancelar",), temas=_T_AGENDA, escribe=True, aplicar=_aplicar_cancelar,
       frases=(rf"\bcancela(?:r)? la (?:actividad|reunion)\s+{_NUM}",))
async def _cancelar_actividad(args: str, ctx: Contexto):
    n, _resto = _numero_y_resto(args)
    if n is None:
        return f.uso("/cancelar_actividad", "57", "Escriba el número de la actividad.")
    e = await _evento_para_cambiar(n, "cancelar")
    estado = e.get("estado")
    if estado in ("propuesto", "descartado"):
        return Respuesta(f.error(f"La N.º {n} es una solicitud: no se cancela, se rechaza (o se confirma)."),
                         botones=_boton("Rechazarla", f"/rechazar_reunion {n}") if estado == "propuesto" else [])
    if e.get("recurrencia"):
        raise ValueError("Es una serie de la agenda (se repite): se cancela desde la Agenda, que deja elegir la fecha o "
                         "toda la serie.")
    if estado == "cancelado":
        raise ValueError(f"La actividad N.º {n} ya estaba cancelada.")
    if estado == "realizado":
        raise ValueError(f"La actividad N.º {n} ya se realizó: no se cancela.")
    return Confirmar(f.armar(f"Cancelar la actividad {_resumen_evento(e)}.",
                             f.pie("Queda con su historia, fuera de la programación del día y de los recordatorios.")),
                     {"evento": n})
