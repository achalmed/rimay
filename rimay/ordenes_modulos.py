"""Las órdenes de cada módulo de Qillqa para el bot de Telegram (2026-11-09). Cada una lee por el contrato del módulo
(`ordenes.contrato`) y arma su respuesta con `ordenes_formato`. Al importarse, las registra en `ordenes.REGISTRO`, en el
orden de la ayuda: Mesa de Partes, Documentos, Agenda, Tareas, Legislativo, Semana de representación, Yachay,
Viáticos, Mediateca, Prensa, Directorio, Chat y Ayuda.

Al final (2026-11-10) van dos tablas: en qué temas vive cada orden (`_TEMAS_DE`) y con qué frases se la pide sin la
barra (`_FRASES_DE`, las interpreta `intenciones`). Las órdenes nuevas, que además de consultar gestionan, viven en el
paquete `ordenes_extra` y declaran lo suyo en el decorador (`temas=`, `frases=`)."""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from rimay import ordenes_formato as f
from rimay.ordenes import Contexto, buscador, contrato, modulo, orden
from rimay.ordenes_extra import _reserva as reserva

ZONA = "America/Lima"


def hoy() -> date:
    return datetime.now(ZoneInfo(ZONA)).date()


def _fecha_de(valor) -> date | None:
    if not valor:
        return None
    if isinstance(valor, datetime):
        return valor.astimezone(ZoneInfo(ZONA)).date() if valor.tzinfo else valor.date()
    if isinstance(valor, date):
        return valor
    try:
        return date.fromisoformat(str(valor)[:10])
    except ValueError:
        return None


def _numero(args: str) -> int | None:
    m = re.search(r"\d+", args or "")
    return int(m.group()) if m else None


async def _nombres() -> dict[int, str]:
    """Id de cuenta → nombre, para decir quién es el responsable (sin cuentas, nada)."""
    from tiqsi.modulo import opcional

    identidad = opcional("identidad.v1")
    if identidad is None:
        return {}
    return {c["id"]: c.get("nombre_completo") or c.get("nombre") or c.get("usuario") or "" for c in await identidad.cuentas()}


def _plazo(plazo, estado_abierto: bool = True) -> str:
    """«12/11/2026 · vence en 3 días», «… · venció hace 2 días», «… · vence hoy»."""
    d = _fecha_de(plazo)
    if d is None:
        return ""
    texto = d.strftime("%d/%m/%Y")
    if not estado_abierto:
        return texto
    n = (d - hoy()).days
    if n == 0:
        return f"{texto} · ⏰ vence hoy"
    if n < 0:
        return f"{texto} · 🔴 venció hace {-n} día{'s' if n != -1 else ''}"
    return f"{texto} · {'🟠' if n <= 3 else '🟢'} vence en {n} día{'s' if n != 1 else ''}"


# --- Mesa de Partes (Punku, «recibidos.v1») ------------------------------------------------------------------------

modulo("mesa", "📥", "Mesa de Partes", "Lo que llega al despacho: qué espera atención, sus plazos y la ficha de cada recibido.")
_MESA = "La Mesa de Partes"
_ESTADO_RECIBIDO = {"nueva": "Nuevo", "en_atencion": "En atención", "respondida": "Respondido", "archivada": "Archivado"}


def _semaforo(dias: int) -> str:
    return "🔴" if dias < 0 else "⏰" if dias == 0 else "🟠" if dias <= 3 else "🟢"


def _dias_a(valor) -> int | None:
    d = _fecha_de(valor)
    return (d - hoy()).days if d else None


def _remitente(x: dict, n: int = 40, ctx: Contexto | None = None) -> str:
    """El remitente, o «reservado» si es de la ciudadanía, una denuncia o una persona (`ordenes_extra/_reserva.py`)."""
    return f.corto(reserva.remitente(x, ctx), n)


def _asunto(x: dict, n: int = 52) -> str:
    """El asunto legible: si vino del nombre del archivo («OF 0003 2026 2027 Solicito…»), sin el código del principio."""
    a = (x.get("asunto") or "").strip()
    a = re.sub(r"^(OF|OFICIO|MEMO|CARTA)\s+((\d+|S/?N)\s+){1,4}", "", a, flags=re.I) or a
    return f.corto(a or x.get("documento") or "Sin asunto", n)


@orden("pendientes", "mesa", "Lo que espera atención y su plazo")
async def _pendientes(_args: str, _ctx: Contexto) -> str:
    r = await contrato("recibidos.v1", _MESA).resumen()
    proximos = r.get("proximos") or []
    ancho = f.ancho_de(p["id"] for p in proximos)
    filas = []
    for p in proximos:
        d = _dias_a(p.get("plazo"))
        cuando = f"{_semaforo(d)} {f.relativo(d)}" if d is not None else ""
        filas.append(f.fila(p["id"], " · ".join(q for q in (_remitente(p, 30) or "Sin remitente", cuando) if q), "", ancho))
    return f.armar(
        f.encabezado("📥", "Mesa de Partes · Por atender", f"Al {f.fecha(datetime.now(ZoneInfo(ZONA)), con_hora=True)}"),
        f.tabla([("🆕", "Nuevos", r.get("nuevas", 0)), ("🔄", "En atención", r.get("en_atencion", 0)),
                 ("🔴", "Vencidos", r.get("vencidas", 0)), ("🟠", "Por vencer", r.get("por_vencer", 0)),
                 ("📌", "Acciones de casos", r.get("acciones_pendientes", 0))]),
        f.grupo("⏳", "Próximos plazos", None, filas),
        f.pie(f"Detalle: /recibido {proximos[0]['id']} · Todo lo que vence: /vencimientos" if proximos else "Todo lo que vence: /vencimientos"),
    )


@orden("vencimientos", "mesa", "Lo vencido y lo que vence en 7 días")
async def _vencimientos(_args: str, _ctx: Contexto) -> str:
    # Todo lo abierto que requiere atención, tenga o no responsable (lo mismo que cuenta /pendientes).
    # La fecha y el «vencido» son los de la Mesa de Partes (2026-11-25): el evento, por su día; lo que solo pasó un plazo
    # sugerido es una demora y se dice aparte; lo que es para conocimiento no vence.
    abiertos = [{**x, "plazo": x.get("plazo_limite") or x.get("plazo")} for x in await contrato("recibidos.v1", _MESA).todas()
                if x.get("abierta") and x.get("plazo") and x.get("atencion") != "conocimiento"]
    demorados = [x for x in abiertos if x.get("demorada")]
    limite = hoy() + timedelta(days=7)
    lista = sorted((x for x in abiertos if not x.get("demorada") and (_fecha_de(x["plazo"]) or limite) <= limite
                    and ((_dias_a(x["plazo"]) or 0) >= 0 or x.get("vencida", True))), key=lambda x: (str(x["plazo"]), x["id"]))
    tenue = f"{len(demorados)} con demora (el plazo lo sugirió Qillqa)" if demorados else ""
    if not lista and tenue:
        return f.armar(f.encabezado("⏰", "Vencimientos · Mesa de Partes"), "✅ Nada vencido ni por vencer en los próximos 7 días.", f.pie(tenue))
    if not lista:
        return f.armar(f.encabezado("⏰", "Vencimientos · Mesa de Partes"), "✅ Nada vencido ni por vencer en los próximos 7 días.")
    ancho = f.ancho_de(x["id"] for x in lista)

    def filas(xs):
        return [f.fila(x["id"], _asunto(x), " · ".join(q for q in (_remitente(x, 34), f.relativo(_dias_a(x["plazo"]) or 0)) if q), ancho)
                for x in xs[:8]]
    vencidos = [x for x in lista if (_dias_a(x["plazo"]) or 0) < 0]
    pronto = [x for x in lista if (_dias_a(x["plazo"]) or 0) >= 0]
    return f.armar(
        f.encabezado("⏰", "Vencimientos · Mesa de Partes", f"Hasta el {limite:%d/%m/%Y}"),
        f.grupo("🔴", "Vencidos", len(vencidos), filas(vencidos), len(vencidos) - 8),
        f.grupo("🟠", "Vencen esta semana", len(pronto), filas(pronto), len(pronto) - 8),
        f.pie(" · ".join(x for x in (f"Detalle: /recibido {lista[0]['id']}", tenue) if x)),
    )


def _ficha_recibido(x: dict, nombres: dict[int, str], ctx: Contexto | None = None) -> str:
    """La ficha breve; sin el remitente ni el resumen de lo reservado en un lugar compartido (`_reserva`)."""
    abierto = bool(x.get("abierta"))
    contenido = reserva.ve_contenido(x, ctx)
    return f.armar(
        f.encabezado("📄", f"Recibido N.º {x['id']}", _ESTADO_RECIBIDO.get(x.get("estado"), x.get("estado") or "")),
        f.seccion("Documento", [f.campo("Documento", x.get("documento"), "📑"), f.campo("Asunto", x.get("asunto"), "📝"),
                                f.campo("N.º STD", x.get("std_numero"), "🔢"),
                                f.campo("Fecha", f.fecha(x.get("fecha_documento") or x.get("fecha_recepcion")), "📅")]),
        f.seccion("Remitente", [f.campo("Quién", reserva.remitente(x, ctx), "🏛️"),
                                f.campo("Cargo", x.get("remitente_cargo") if reserva.ve_remitente(x, ctx) else "", "👤")]),
        f.seccion("Atención", [f.campo("Qué pide", x.get("etiqueta_atencion"), "🎯"),
                               f.campo("Responsable", nombres.get(x.get("responsable_id") or 0, ""), "🙋"),
                               f.campo("Plazo", _plazo(x.get("plazo"), abierto), "⏳"),
                               "✅ <b>Respondido</b> con un documento propio" if x.get("respuesta_documento_id") else ""]),
        f.seccion("Resumen", [f.e(f.corto(x.get("resumen"), 600))]) if contenido and x.get("resumen") else "",
    )


@orden("recibido", "mesa", "La ficha de un recibido por su número en Qillqa", ejemplo="128")
async def _recibido(args: str, ctx: Contexto) -> str:
    n = _numero(args)
    if n is None:
        return f.uso("/recibido", "128", "Escriba el número del recibido en Qillqa (el de la Mesa de Partes).")
    x = await contrato("recibidos.v1", _MESA).ficha(n)
    if x is None:
        return f.nada(f"No hay un recibido N.º {n} en la Mesa de Partes.")
    return _ficha_recibido(x, await _nombres(), ctx)


@orden("std", "mesa", "Buscar un recibido por su n.º STD", ejemplo="2026-0123456")
async def _std(args: str, ctx: Contexto) -> str:
    if not args.strip():
        return f.uso("/std", "0123456", "Escriba el número del STD o el número del documento (p. ej. «Oficio 245-2026»).")
    mesa = contrato("recibidos.v1", _MESA)
    x = await mesa.buscar(std=args, documento=args)
    if x is None:
        return f.nada(f"No encontré un recibido con «{args.strip()}».")
    return _ficha_recibido(await mesa.ficha(x["id"]) or x, await _nombres(), ctx)


@orden("recientes", "mesa", "Lo último que llegó")
async def _recientes(_args: str, _ctx: Contexto) -> str:
    todas = await contrato("recibidos.v1", _MESA).todas()
    ultimas = sorted(todas, key=lambda x: x["id"], reverse=True)[:10]
    if not ultimas:
        return f.armar(f.encabezado("📬", "Lo último recibido"), f.nada("Todavía no hay recibidos."))
    ancho = f.ancho_de(x["id"] for x in ultimas)
    por_dia: dict[str, list[str]] = {}
    for x in ultimas:
        d = _fecha_de(x.get("fecha_recepcion") or x.get("fecha"))
        n = (hoy() - d).days if d else None
        dia = "Hoy" if n == 0 else "Ayer" if n == 1 else f"{_DIAS[d.weekday()]} {d:%d/%m}" if d else "Sin fecha"
        estado = "" if x.get("estado") == "nueva" else _ESTADO_RECIBIDO.get(x.get("estado"), "")
        detalle = " · ".join(q for q in (_remitente(x), f"✅ {estado}" if estado == "Respondido" else estado) if q)
        por_dia.setdefault(dia, []).append(f.fila(x["id"], f.corto(x.get("documento") or x.get("asunto"), 50), detalle, ancho))
    return f.armar(f.encabezado("📬", "Lo último recibido", "Los 10 más recientes"),
                   *[f.grupo("📅", dia, None, filas) for dia, filas in por_dia.items()],
                   f.pie(f"Detalle: /recibido {ultimas[0]['id']}"))


@orden("cui", "mesa", "La ficha de un proyecto de inversión por su CUI", ejemplo="2345678")
async def _cui(args: str, _ctx: Contexto) -> str:
    clave = "".join(ch for ch in args if ch.isdigit())
    if len(clave) != 7:
        return f.uso("/cui", "2345678", "Escriba los siete dígitos del CUI.")
    c = await contrato("recibidos.v1", _MESA).caso_por_clave("cui", clave)
    if not c:
        return f.armar(f.encabezado("🏗️", f"CUI {clave}"), f.nada("No hay ficha de este CUI en Qillqa. Se crea desde Mesa de Partes › Casos y CUI."))
    semaforo = {"verde": "🟢", "ambar": "🟠", "amarillo": "🟡", "rojo": "🔴"}.get(str(c.get("semaforo") or "").lower(), "")
    return f.armar(
        f.encabezado("🏗️", f"CUI {clave}"),
        f"<b>{f.e(c.get('titulo'))}</b>",
        f.seccion("Situación", [f.campo("Situación oficial", c.get("situacion") or "Sin situación oficial registrada", semaforo or "•"),
                                f.campo("Fuente", c.get("situacion_fuente"), "🔗")]),
        f.seccion("En Qillqa", [f.cifra("Documentos del caso", c.get("documentos"), "📂"),
                                f.cifra("Acciones pendientes", c.get("pendientes"), "📌")]),
    )


# --- Agenda y Tareas (Minka, «agenda.v1» y «tareas.v1») -------------------------------------------------------------

modulo("agenda", "🗓️", "Agenda", "Las actividades de la entidad: hoy, mañana, la semana, el Pleno, las comisiones y lo por confirmar.")
modulo("tareas", "✅", "Tareas", "Lo que cada persona tiene por hacer, con sus plazos.")
_AGENDA = "La Agenda"
_ICONO_TIPO = {"pleno": "🏛️", "comision": "👥", "despacho": "🏢", "externa": "🚗", "semana_representacion": "🤝", "medio": "🎙️", "otro": "📌"}
_DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


def _linea_actividad(o: dict) -> str:
    """«<code>10:00</code>  🏛️ Sesión del Pleno» y, debajo, hasta cuándo, dónde y quién."""
    hora_ = "Día" if o.get("todo_el_dia") else f.hora(o.get("inicio"))
    fin = f.hora(o.get("fin")) if o.get("fin") and not o.get("todo_el_dia") else ""
    detalle = " · ".join(p for p in (f"hasta {fin}" if fin and fin != hora_ else "", f"📍 {f.corto(o['lugar'], 40)}" if o.get("lugar") else "",
                                     f"🙋 {o['responsable']}" if o.get("responsable") else "", "🔁 " + o["repeticion"] if o.get("repeticion") else "") if p)
    estado = f" · ⚠️ {o['estado'].upper()}" if o.get("estado") in ("suspendido", "cancelado") else ""
    return (f"<code>{f.e(hora_.rjust(5))}</code>  {_ICONO_TIPO.get(o.get('tipo'), '📌')} <b>{f.e(f.corto(o.get('titulo'), 70))}</b>{f.e(estado)}"
            + (f"\n      <i>{f.e(detalle)}</i>" if detalle else ""))


async def _agenda_dia(dia: date, titulo: str, emoji: str = "🗓️", tipo: str | None = None) -> str:
    ocs = await contrato("agenda.v1", _AGENDA).agenda_entre(dia.isoformat(), dia.isoformat(), tipo)
    sub = f"{_DIAS[dia.weekday()]} {dia:%d/%m/%Y}" + (f" · {len(ocs)} actividad{'es' if len(ocs) != 1 else ''}" if ocs else "")
    if not ocs:
        return f.armar(f.encabezado(emoji, titulo, sub), f.nada("No hay actividades confirmadas para este día."))
    return f.armar(f.encabezado(emoji, titulo, sub), "\n".join(_linea_actividad(o) for o in ocs))


@orden("hoy", "agenda", "Agenda de hoy")
async def _hoy(_args: str, _ctx: Contexto) -> str:
    return await _agenda_dia(hoy(), "Agenda de hoy")


@orden("manana", "agenda", "Agenda de mañana", alias=("mañana",))
async def _manana(_args: str, _ctx: Contexto) -> str:
    return await _agenda_dia(hoy() + timedelta(days=1), "Agenda de mañana")


def _dia_pedido(args: str) -> date | None:
    """«12/11», «12/11/2026», «2026-11-12» → fecha (el año, el de hoy si falta)."""
    a = args.strip()
    m = re.match(r"^(\d{4})-(\d{1,2})-(\d{1,2})$", a)
    if m:
        y, mo, d = map(int, m.groups())
    else:
        m = re.match(r"^(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2,4}))?$", a)
        if not m:
            return None
        d, mo = int(m.group(1)), int(m.group(2))
        y = int(m.group(3)) if m.group(3) else hoy().year
        y = y + 2000 if y < 100 else y
    try:
        return date(y, mo, d)
    except ValueError:
        return None


@orden("dia", "agenda", "La agenda de un día", ejemplo="12/11")
async def _dia(args: str, _ctx: Contexto) -> str:
    d = _dia_pedido(args)
    if d is None:
        return f.uso("/dia", "12/11", "Escriba la fecha como día/mes (o día/mes/año).")
    return await _agenda_dia(d, "Agenda del día")


async def _agenda_rango(desde: date, hasta: date, titulo: str, emoji: str, tipo: str | None = None, vacio: str = "") -> str:
    ocs = await contrato("agenda.v1", _AGENDA).agenda_entre(desde.isoformat(), hasta.isoformat(), tipo)
    sub = f"Del {desde:%d/%m} al {hasta:%d/%m/%Y}"
    if not ocs:
        return f.armar(f.encabezado(emoji, titulo, sub), f.nada(vacio or "No hay actividades confirmadas en estos días."))
    por_dia: dict[date, list[dict]] = {}
    for o in ocs:
        por_dia.setdefault(_fecha_de(o["inicio"]) or desde, []).append(o)
    bloques = [f.grupo("📅", f"{_DIAS[d.weekday()]} {d:%d/%m}", None, [_linea_actividad(o) for o in lista]) for d, lista in sorted(por_dia.items())]
    return f.armar(f.encabezado(emoji, titulo, f"{sub} · {len(ocs)} actividad{'es' if len(ocs) != 1 else ''}"), *bloques)


@orden("semana", "agenda", "La agenda de los próximos 7 días")
async def _semana(_args: str, _ctx: Contexto) -> str:
    return await _agenda_rango(hoy(), hoy() + timedelta(days=6), "Agenda de la semana", "📆")


@orden("pleno", "agenda", "Las próximas sesiones del Pleno (30 días)")
async def _pleno(_args: str, _ctx: Contexto) -> str:
    return await _agenda_rango(hoy(), hoy() + timedelta(days=30), "Sesiones del Pleno", "🏛️", "pleno", "No hay sesiones del Pleno agendadas en los próximos 30 días.")


@orden("comisiones", "agenda", "Las próximas sesiones de comisión (30 días)")
async def _comisiones(_args: str, _ctx: Contexto) -> str:
    return await _agenda_rango(hoy(), hoy() + timedelta(days=30), "Sesiones de comisión", "👥", "comision", "No hay sesiones de comisión agendadas en los próximos 30 días.")


@orden("porconfirmar", "agenda", "Las invitaciones y actividades que esperan confirmación")
async def _porconfirmar(_args: str, _ctx: Contexto) -> str:
    lista = await contrato("agenda.v1", _AGENDA).por_confirmar()
    if not lista:
        return f.armar(f.encabezado("📨", "Agenda · Por confirmar"), f.nada("No hay nada esperando confirmación."))
    filas = [f.fila(f.fecha(o["inicio"])[:5], f.corto(o["titulo"], 60),
                    " · ".join(p for p in (o.get("tipo_nombre", ""), f.hora(o["inicio"]), f.corto(o.get("lugar"), 40)) if p), 5)
             for o in lista[:15]]
    return f.armar(f.encabezado("📨", "Agenda · Por confirmar", f"{len(lista)} solicitud{'es' if len(lista) != 1 else ''}"),
                   "\n".join(filas), f.pie("Se confirman o descartan en Qillqa: Agenda › Por confirmar."))


_PRIORIDAD = {"urgente": "🔴", "alta": "🟠", "normal": "", "baja": "⚪"}
_ESTADO_TAREA = {"por_hacer": "Por hacer", "en_curso": "En curso", "en_espera": "En espera"}


def _titulo_tarea(t: dict, n: int = 58) -> str:
    """El título sin la cola repetida («Registrar en el STD Oficio N°0011… · Solicito información…» → antes del «·»)."""
    return f.corto((t.get("titulo") or "").split(" · ")[0], n)


def _tareas_por_plazo(tareas: list[dict], nombres: dict[int, str] | None = None, por_grupo: int = 6) -> tuple[str, list[str]]:
    """La tabla de cuántas hay por plazo y los grupos (lo más urgente primero), cada uno con sus primeras filas."""
    grupos: dict[str, list[dict]] = {"vencidas": [], "hoy": [], "semana": [], "despues": [], "sin": []}
    for t in tareas:
        d = _dias_a(t.get("vence_en"))
        clave = "sin" if d is None else "vencidas" if t.get("vencida") or d < 0 else "hoy" if d == 0 else "semana" if d <= 7 else "despues"
        grupos[clave].append(t)
    nombre = {"vencidas": ("🔴", "Vencidas"), "hoy": ("⏰", "Vencen hoy"), "semana": ("📅", "Esta semana"),
              "despues": ("🗓️", "Más adelante"), "sin": ("📌", "Sin fecha")}
    usados = [k for k, v in grupos.items() if v]
    # La tabla solo si hay más de un grupo (con uno solo, su encabezado ya dice cuántas).
    tabla = f.tabla([(nombre[k][0], nombre[k][1], len(grupos[k])) for k in usados]) if len(usados) > 1 else ""
    if len(usados) == 1:
        por_grupo = max(por_grupo, 8)
    bloques = []
    for k, lista in grupos.items():
        filas = []
        for t in lista[:por_grupo]:
            d = _dias_a(t.get("vence_en"))
            detalle = " · ".join(p for p in (f.relativo(d) if d is not None and k != "sin" else "",
                                             (nombres or {}).get(t.get("responsable_id") or 0, "")) if p)
            filas.append(f.fila(None, f"{_PRIORIDAD.get(t.get('prioridad'), '')} {_titulo_tarea(t)}".strip(), detalle))
        bloques.append(f.grupo(nombre[k][0], nombre[k][1], len(lista), filas, len(lista) - por_grupo))
    return tabla, bloques


@orden("mistareas", "tareas", "Sus tareas abiertas, primero lo que vence")
async def _mistareas(_args: str, ctx: Contexto) -> str:
    if not ctx.usuario_id:
        return f.nada("Para ver sus tareas, su Telegram debe estar vinculado a su cuenta de Qillqa (lo hace el administrador).")
    todas = await contrato("tareas.v1", "Las Tareas").tareas_de(ctx.usuario_id, 500)
    if not todas:
        return f.armar(f.encabezado("✅", "Mis tareas"), "🎉 No tiene tareas abiertas.")
    tabla, bloques = _tareas_por_plazo(todas, por_grupo=5)
    return f.armar(f.encabezado("✅", "Mis tareas", f"{len(todas)} abierta{'s' if len(todas) != 1 else ''}"), tabla, *bloques,
                   f.pie("Se marcan como hechas en Qillqa, en Tareas. Una por su número: /tarea 312"))


@orden("tareas", "tareas", "Las tareas abiertas del equipo que vencen primero")
async def _tareas(_args: str, _ctx: Contexto) -> str:
    todas = [t for t in await contrato("tareas.v1", "Las Tareas").tareas_de(None, 500) if t.get("vence_en")]
    if not todas:
        return f.armar(f.encabezado("📋", "Tareas del equipo"), f.nada("No hay tareas abiertas con plazo."))
    tabla, bloques = _tareas_por_plazo(todas, await _nombres(), por_grupo=4)
    return f.armar(f.encabezado("📋", "Tareas del equipo", f"{len(todas)} con plazo"), tabla, *bloques)


# --- Documentos (Qillqasqa, «documentos.v1») ------------------------------------------------------------------------

modulo("documentos", "📑", "Documentos", "Lo que el despacho redacta y envía: en qué paso está cada documento y lo que espera respuesta.")
_DOCS = "Gestión documental"
_ESTADO_DOC = {"BORRADOR": ("📝", "Borrador"), "EN_REVISION": ("👀", "En revisión"), "OBSERVADO": ("⚠️", "Observado"),
               "APROBADO": ("🔢", "Numerado, por firmar"), "FIRMADO": ("✍️", "Firmado, por enviar"), "ENVIADO": ("📤", "Enviado"),
               "OBSERVADO_ENVIADO": ("⚠️", "Observado después del envío"), "ARCHIVADO": ("🗄️", "Archivado")}


def _estado_doc(e: str) -> str:
    emoji, nombre = _ESTADO_DOC.get(e, ("•", e))
    return f"{emoji} {nombre}"


@orden("documentos", "documentos", "El tablero de documentos: cuántos hay en cada paso")
async def _documentos(_args: str, _ctx: Contexto) -> str:
    n = await contrato("documentos.v1", _DOCS).cuantos_por_estado()
    return f.armar(
        f.encabezado("📑", "Documentos · Tablero"),
        f.tabla([("👀", "En revisión", n.get("EN_REVISION", 0) + n.get("OBSERVADO", 0) + n.get("OBSERVADO_ENVIADO", 0)),
                 ("🔢", "Por firmar", n.get("APROBADO", 0)), ("✍️", "Por enviar", n.get("FIRMADO", 0)),
                 ("📤", "Enviados", n.get("ENVIADO", 0)), ("📝", "Borradores", n.get("BORRADOR", 0)),
                 ("🗄️", "Archivados", n.get("ARCHIVADO", 0))]),
        "<b>Ver cada paso</b>\n/enrevision\n/porfirmar\n/porenviar\n/esperanrespuesta",
        f.pie("Un documento por su número: /documento 245"),
    )


async def _lista_docs(estados: list[str], titulo: str, emoji: str, vacio: str) -> str:
    r = await contrato("documentos.v1", _DOCS).por_estado(estados, 12)
    if not r["total"]:
        return f.armar(f.encabezado(emoji, titulo), f.nada(vacio))
    filas = [f.fila(None, d.get("numero") or f"Documento {d['id']}",
                    " · ".join(p for p in (f.corto(d.get("asunto"), 55), f.corto(d.get("institucion"), 35),
                                           _estado_doc(d["estado"]) if len(estados) > 1 else "") if p), negrita=True)
             for d in r["documentos"]]
    mas = f.pie(f"Se muestran 12 de {r['total']}; el resto, en Qillqa.") if r["total"] > 12 else ""
    return f.armar(f.encabezado(emoji, titulo, f"{r['total']} documento{'s' if r['total'] != 1 else ''}"), "\n".join(filas), mas)


@orden("enrevision", "documentos", "Lo que está en revisión u observado")
async def _enrevision(_args: str, _ctx: Contexto) -> str:
    return await _lista_docs(["EN_REVISION", "OBSERVADO", "OBSERVADO_ENVIADO"], "Documentos en revisión", "👀", "No hay documentos en revisión ni observados.")


@orden("porfirmar", "documentos", "Lo numerado que espera la firma")
async def _porfirmar(_args: str, _ctx: Contexto) -> str:
    return await _lista_docs(["APROBADO"], "Documentos por firmar", "🔢", "No hay documentos numerados esperando la firma.")


@orden("porenviar", "documentos", "Lo firmado que falta enviar")
async def _porenviar(_args: str, _ctx: Contexto) -> str:
    return await _lista_docs(["FIRMADO"], "Documentos por enviar", "✍️", "No hay documentos firmados por enviar.")


_SITUACION = {"vencido": "🔴 Vencido", "por_vencer": "🟠 Por vencer", "en_plazo": "🟢 En plazo", "respondido": "✅ Respondido"}


@orden("esperanrespuesta", "documentos", "Lo enviado que espera respuesta y su plazo")
async def _esperan(_args: str, _ctx: Contexto) -> str:
    docs = contrato("documentos.v1", _DOCS)
    todos = await docs.esperan_respuesta(200)
    visibles = await docs.publicos([d["id"] for d in todos])
    lista = [d for d in todos if d["id"] in visibles and d.get("situacion") != "respondido"]
    if not lista:
        return f.armar(f.encabezado("📤", "Esperan respuesta"), "✅ No hay documentos enviados esperando respuesta.")
    lista.sort(key=lambda d: (str(d.get("vence") or "9999"), d["id"]))
    bloques = []
    for clave, emoji, nombre in (("vencido", "🔴", "Plazo vencido"), ("por_vencer", "🟠", "Por vencer"), ("en_plazo", "🟢", "En plazo")):
        xs = [d for d in lista if d.get("situacion") == clave]
        filas = [f.fila(None, d.get("numero") or f"Documento {d['id']}",
                        " · ".join(p for p in (f.corto(d.get("institucion") or (d.get("destinatarios") or [""])[0], 40),
                                               f.relativo(_dias_a(d.get("vence")), "venció", "vence") if d.get("vence") else "") if p), negrita=True)
                 for d in xs[:6]]
        bloques.append(f.grupo(emoji, nombre, len(xs), filas, len(xs) - 6))
    return f.armar(f.encabezado("📤", "Esperan respuesta", f"{len(lista)} documento{'s' if len(lista) != 1 else ''}"), *bloques)


@orden("documento", "documentos", "Un documento propio por su número", ejemplo="245")
async def _documento(args: str, _ctx: Contexto) -> str:
    n = _numero(args)
    if n is None:
        return f.uso("/documento", "245", "Escriba el número del documento (el número oficial, sin la serie).")
    docs = contrato("documentos.v1", _DOCS)
    d = await docs.por_numero(n)
    if d is not None and d["id"] not in await docs.publicos([d["id"]]):
        d = None   # oculto o privado: no sale a Telegram
    if d is None:
        return f.nada(f"No encontré un documento con el número {n}.")
    dest = await docs.destinatarios_de(d["id"]) or {}
    return f.armar(
        f.encabezado("📑", d.get("numero") or f"Documento {d['id']}", _estado_doc(d.get("estado", ""))),
        f.seccion("Documento", [f.campo("Asunto", d.get("asunto"), "📝")]),
        f.seccion("Para", [f"👤 {f.e(x)}" for x in dest.get("destinatarios") or []] + [f.campo("Institución", dest.get("institucion"), "🏛️")]),
        f.seccion("Con copia", [f"• {f.e(x)}" for x in dest.get("copias") or []]),
    )


@orden("expediente", "documentos", "Documento por expediente o n.º STD", ejemplo="2026-0012345")
async def _expediente(args: str, _ctx: Contexto) -> str:
    if len(args.strip()) < 3:
        return f.uso("/expediente", "2026-0012345", "Escriba el expediente o el número STD del documento.")
    docs = contrato("documentos.v1", _DOCS)
    d = await docs.por_expediente(args.strip())
    if d is not None and d["id"] not in await docs.publicos([d["id"]]):
        d = None   # oculto o privado: no sale a Telegram
    if d is None:
        return f.nada(f"No encontré un documento con el expediente «{args.strip()}».")
    return f.armar(f.encabezado("📑", d.get("numero") or f"Documento {d['id']}", _estado_doc(d.get("estado", ""))),
                   f.campo("Asunto", d.get("asunto"), "📝"))


# --- Legislativo (Qillqasqa, «proyectos.v1») -------------------------------------------------------------------------

modulo("legislativo", "⚖️", "Legislativo", "Los proyectos de ley de la entidad: en qué fase está cada uno y lo pendiente.")
_PL = "Proyectos de ley"


@orden("proyectos", "legislativo", "Los proyectos de ley de la entidad y su fase")
async def _proyectos(_args: str, _ctx: Contexto) -> str:
    lista = await contrato("proyectos.v1", _PL).para_openproject()
    if not lista:
        return f.armar(f.encabezado("⚖️", "Proyectos de ley"), f.nada("No hay proyectos de ley registrados."))
    filas = []
    for i, x in enumerate(lista[-20:][::-1], 1):
        p, fases = x["proyecto"], x["fases"]
        actual = next((fa for fa in fases if fa.get("estado") not in ("hecha", "completada", "cerrada")), None)
        hechas = sum(1 for fa in fases if fa.get("estado") in ("hecha", "completada", "cerrada"))
        detalle = " · ".join(q for q in (f"PL {p['numero_oficial']}" if p.get("numero_oficial") else "",
                                         f"Fase: {actual['nombre']}" if actual else "", f"{hechas}/{len(fases)} fases" if fases else "") if q)
        filas.append(f.fila(p.get("codigo") or p["id"], f.corto(p.get("titulo"), 60), detalle,
                            f.ancho_de(x["proyecto"].get("codigo") or x["proyecto"]["id"] for x in lista[-20:])))
    return f.armar(f.encabezado("⚖️", "Proyectos de ley", f"{len(lista)} en Qillqa"), "\n".join(filas), f.pie("Detalle de uno: /proyecto <código>"))


@orden("proyecto", "legislativo", "La ficha de un proyecto de ley: fases y tareas", ejemplo="PL-003")
async def _proyecto(args: str, _ctx: Contexto) -> str:
    if not args.strip():
        return f.uso("/proyecto", "PL-003", "Escriba el código del proyecto en Qillqa o su número oficial.")
    q = args.strip().lower()
    lista = await contrato("proyectos.v1", _PL).para_openproject()
    x = next((x for x in lista if str(x["proyecto"].get("codigo") or "").lower() == q or str(x["proyecto"].get("numero_oficial") or "").lower() == q
              or str(x["proyecto"]["id"]) == q), None)
    if x is None:
        return f.nada(f"No encontré el proyecto «{args.strip()}». La lista: /proyectos")
    p, nombres = x["proyecto"], await _nombres()
    fases = [f"{'✅' if fa.get('estado') in ('hecha', 'completada', 'cerrada') else '▫️'} {f.e(fa['nombre'])}"
             + (f" · <i>hasta {f.e(f.fecha(fa.get('limite')))}</i>" if fa.get("limite") else "") for fa in x["fases"]]
    pendientes = [f.fila(None, f.corto(t["titulo"], 60), " · ".join(q for q in (nombres.get(t.get("responsable_id") or 0, ""),
                                                                                    f"hasta {f.fecha(t.get('limite'))}" if t.get("limite") else "") if q))
                  for t in x["tareas"] if t.get("estado") not in ("hecha", "completada", "cerrada")][:10]
    return f.armar(
        f.encabezado("⚖️", p.get("codigo") or f"Proyecto {p['id']}", p.get("estado") or ""),
        f"<b>{f.e(p.get('titulo'))}</b>",
        f.seccion("Datos", [f.campo("Número oficial", p.get("numero_oficial"), "🔢"), f.campo("Comisiones", p.get("comisiones"), "👥"),
                            f.campo("Responsable", nombres.get(p.get("responsable_id") or 0, ""), "🙋")]),
        f.seccion("Fases", fases), f.seccion("Tareas pendientes", pendientes),
    )


# --- Semana de representación (Qillqasqa, «semanas.v1») ----------------------------------------------------------------

modulo("semana", "🤝", "Semana de representación", "La semana de representación vigente o la próxima: lugares y actividades.")


@orden("semanasr", "semana", "La semana de representación vigente o la próxima, con sus actividades")
async def _semanasr(_args: str, _ctx: Contexto) -> str:
    sr = contrato("semanas.v1", "La Semana de representación")
    h = hoy()
    periodos = await sr.periodos((h - timedelta(days=1)).isoformat(), (h + timedelta(days=90)).isoformat())
    if not periodos:
        return f.armar(f.encabezado("🤝", "Semana de representación"), f.nada("No hay una semana de representación vigente ni programada en los próximos 90 días."))
    s = periodos[0]
    ficha_ = await sr.ficha(s["id"]) or {}
    acts = await sr.actividades(s["id"])
    vigente = s["inicio"] <= h.isoformat() <= s["fin"]
    por_dia: dict[str, list[str]] = {}
    for a in acts:
        lugar = ", ".join(p for p in (a.get("lugar"), a.get("distrito"), a.get("provincia")) if p)
        hora_ = a.get("hora_inicio") or ""
        por_dia.setdefault(a.get("fecha") or "", []).append(f.fila((hora_ or "—")[:5], f.corto(a.get("titulo"), 60), f"📍 {f.corto(lugar, 50)}" if lugar else "", 5))
    bloques = [f.grupo("📅", f"{_DIAS[_fecha_de(d).weekday()]} {_fecha_de(d):%d/%m}" if _fecha_de(d) else "Sin fecha", None, filas)
               for d, filas in sorted(por_dia.items())]
    return f.armar(
        f.encabezado("🤝", f"Semana de representación {s.get('codigo') or ''}".strip(), "Vigente" if vigente else "Próxima"),
        f.seccion("Datos", [f.campo("Tema", ficha_.get("tema"), "🎯"), f.campo("Del", f"{f.fecha(s['inicio'])} al {f.fecha(s['fin'])}", "📅"),
                            f.campo("Región", ficha_.get("region"), "🗺️"), f.campo("Provincias", ", ".join(ficha_.get("provincias") or []), "📍")]),
        *(bloques or [f.nada("Aún no tiene actividades registradas.")]),
    )


# --- Yachay («normas.v1»; antes «Inteligencia Legislativa») -----------------------------------------------------

modulo("inteligencia", "🧠", "Yachay",
       "El acervo normativo: normas y su vigencia, proyectos del Congreso, El Peruano del día y la búsqueda en todo el acervo.")
_INT = "Yachay"
_VIGENCIA = {"vigente": "🟢 Vigente", "derogada": "🔴 Derogada", "derogada_parcial": "🟠 Derogada en parte", "modificada": "🟡 Modificada",
             "suspendida": "⏸️ Suspendida", "sin_confirmar": "⚪ Sin confirmar"}


def _enlace(ctx: Contexto, ruta: str) -> str:
    return f'<a href="{f.e(ctx.base + ruta)}">Abrir en Qillqa</a>' if ctx.base and ruta else ""


@orden("norma", "inteligencia", "Una norma y su vigencia (ley, decreto, resolución)", ejemplo="Ley 31433")
async def _norma(args: str, ctx: Contexto) -> str:
    if len(args.strip()) < 3:
        return f.uso("/norma", "Ley 31433", "Escriba la norma como se cita: «Ley 31433», «DS 004-2019-JUS», «DL 1440».")
    n = await contrato("normas.v1", _INT).ficha(args.strip())
    if n is None:
        return f.nada(f"«{args.strip()}» no está en el acervo de Yachay.")
    v = n.get("vigencia") or {}
    estado = _VIGENCIA.get(v.get("estado"), v.get("estado") or "")
    return f.armar(
        f.encabezado("📜", n.get("legible") or n["clave"], estado),
        f"<b>{f.e(n.get('titulo'))}</b>" if n.get("titulo") else "",
        f.seccion("Datos", [f.campo("Publicada", f.fecha(n.get("publicada")), "📅"), f.campo("Tipo", n.get("tipo"), "🏷️"),
                            f.campo("Propuesta de vigencia", v.get("propuesto"), "🔎") if v.get("propuesto") else ""]),
        _enlace(ctx, n.get("ruta", "")),
    )


@orden("pl", "inteligencia", "Un proyecto de ley del Congreso por su número", ejemplo="1234/2025-CR")
async def _pl(args: str, ctx: Contexto) -> str:
    if not re.search(r"\d", args):
        return f.uso("/pl", "1234/2025-CR", "Escriba el número del proyecto de ley del Congreso.")
    p = await contrato("normas.v1", _INT).proyecto(args.strip())
    if p is None:
        return f.nada(f"No encontré el proyecto «{args.strip()}» entre los del Congreso que tiene Qillqa.")
    return f.armar(f.encabezado("🏛️", f"Proyecto de ley {p['numero']}", p.get("estado") or ""),
                   f"<b>{f.e(p.get('titulo'))}</b>",
                   f.seccion("Datos", [f.campo("Fecha", f.fecha(p.get("fecha")), "📅"), f.campo("Proponente", p.get("proponente"), "👤")]),
                   _enlace(ctx, p.get("ruta", "")))


_TIPO_ACERVO = {"pl_congreso": "Proyecto del Congreso", "norma": "Norma", "elperuano": "El Peruano", "recibido": "Recibido",
                "documento": "Documento de la entidad", "proyecto": "Proyecto de ley de la entidad", "libro": "Libro", "informe": "Informe",
                "nota": "Nota de cuaderno", "articulo": "Artículo"}


@orden("acervo", "inteligencia", "Busca en todo el acervo: normas, El Peruano, documentos", ejemplo="agua potable rural")
async def _acervo(args: str, ctx: Contexto) -> str:
    if len(args.strip()) < 3:
        return f.uso("/acervo", "agua potable rural", "Escriba lo que busca (palabras o una frase entre comillas).")
    r = await contrato("normas.v1", _INT).buscar_acervo(args.strip(), None, 5)
    if not r["total"]:
        return f.armar(f.encabezado("🔎", "Búsqueda en el acervo", f"«{args.strip()}»"), f.nada("Sin resultados."))
    filas = []
    for i, x in enumerate(r["resultados"], 1):
        meta = " · ".join(p for p in (_TIPO_ACERVO.get(x.get("tipo"), (x.get("tipo") or "").replace("_", " ").capitalize()), f.fecha(x.get("fecha"))) if p)
        filas.append(f"{i}. <b>{f.e(f.corto(x['titulo'], 80))}</b>\n      <i>{f.e(meta)}</i>"
                     + (f"\n      «{f.e(f.corto(x.get('pasaje'), 150))}»" if x.get("pasaje") else ""))
    return f.armar(f.encabezado("🔎", "Búsqueda en el acervo", f"«{args.strip()}» · {r['total']} resultado{'s' if r['total'] != 1 else ''}"),
                   "\n\n".join(filas), f.pie("Los 5 más pertinentes; el resto, en Yachay."))


def _norma_corta(titulo: str) -> tuple[str, str]:
    """«Decreto Legislativo N.° 1744: Decreto Legislativo que modifica…» → («Decreto Legislativo N.° 1744», «que modifica…»)."""
    cabeza, _, resto = (titulo or "").partition(":")
    return (cabeza.strip(), resto.strip()) if resto else (f.corto(titulo, 60), "")


@orden("elperuano", "inteligencia", "El Peruano de los últimos días")
async def _elperuano(_args: str, _ctx: Contexto) -> str:
    r = await contrato("normas.v1", _INT).resumen_hoy()
    lista = r.get("peruano") or []
    if not lista:
        return f.armar(f.encabezado("📰", "El Peruano"), f.nada("No hay normas de El Peruano de los últimos días en el acervo."))

    def filas(xs):
        salida = []
        for p in xs:
            nombre, que = _norma_corta(p["titulo"])
            toca = ", ".join(t["nombre"] for t in p.get("tocan") or [])
            detalle = " · ".join(q for q in (f.corto(que, 70), f"toca {toca}" if toca else f.corto(p.get("entidad"), 35)) if q)
            salida.append(f.fila(None, nombre, detalle, negrita=True))
        return salida
    tocan = [p for p in lista if p.get("tocan")]
    otras = [p for p in lista if not p.get("tocan")]
    return f.armar(f.encabezado("📰", "El Peruano", "Los últimos días"),
                   f.grupo("⚠️", "Tocan normas de la entidad", len(tocan), filas(tocan)),
                   f.grupo("📄", "Otras publicaciones", len(otras), filas(otras[:6]), len(otras) - 6))


@orden("alertas", "inteligencia", "Normas de la entidad que cambiaron y documentos afectados")
async def _alertas(_args: str, _ctx: Contexto) -> str:
    r = await contrato("normas.v1", _INT).resumen_hoy()
    c = r.get("cifras") or {}
    alertas = [f.fila(None, f.corto(a["documento"], 60), "; ".join(f"{n['nombre']}: {n['motivo']}" for n in (a.get("normas") or [])[:2]), negrita=True)
               for a in (r.get("alertas") or [])[:5]]
    cambios = [f.fila(f.fecha(x.get("fecha"))[:5], f.corto(x["texto"], 80), "" if x.get("seguro") else "falta confirmarlo", 5)
               for x in (r.get("cambios") or [])[:4]]
    congreso = [f.fila(None, f"PL {x['numero']}", " · ".join(q for q in ((x.get("estado") or "").capitalize(), f.corto(x.get("titulo"), 60)) if q), negrita=True)
                for x in (r.get("congreso") or [])[:4]]
    return f.armar(
        f.encabezado("🧠", "Yachay · Hoy", f.fecha(r.get("fecha"))),
        f"<i>{f.e(r.get('frase'))}</i>" if r.get("frase") else "",
        f.tabla([("🚨", "Alertas abiertas", c.get("alertas", 0)), ("🔎", "Por revisar", c.get("por_revisar", 0)),
                 ("📜", "Normas que cita el despacho", c.get("normas_citadas", 0))]),
        f.grupo("🚨", "Documentos con normas que cambiaron", len(r.get("alertas") or []), alertas, len(r.get("alertas") or []) - 5),
        f.grupo("🔄", "Cambios recientes", None, cambios),
        f.grupo("🏛️", "En el Congreso", None, congreso),
    )


@orden("cuadernos", "inteligencia", "Los cuadernos de estudio publicados por tema")
async def _cuadernos(_args: str, ctx: Contexto) -> str:
    temas = await contrato("cuadernos.v1", "Los cuadernos de Yachay").temas()
    if not temas:
        return f.armar(f.encabezado("📓", "Cuadernos"), f.nada("Aún no hay cuadernos publicados."))
    filas = [f.fila(None, t["titulo"], f.corto(t.get("resumen"), 100), negrita=True) for t in temas[:15]]
    return f.armar(f.encabezado("📓", "Cuadernos de estudio", f"{len(temas)} tema{'s' if len(temas) != 1 else ''}"), "\n".join(filas))


# --- un evento y una tarea por su número ------------------------------------------------------------------------------

@orden("evento", "agenda", "La ficha de una actividad de la Agenda por su número", ejemplo="57")
async def _evento(args: str, _ctx: Contexto) -> str:
    n = _numero(args)
    if n is None:
        return f.uso("/evento", "57", "Escriba el número de la actividad en la Agenda.")
    e = await contrato("agenda.v1", _AGENDA).evento(n)
    if e is None or e.get("estado") in ("propuesto", "descartado"):
        return f.nada(f"No hay una actividad confirmada N.º {n} en la Agenda.")
    nombres = await _nombres()
    quienes = [p.get("nombre") or nombres.get(p.get("usuario_id") or 0, "") for p in e.get("participantes") or []]
    cuando = f.fecha(e.get("inicio"), con_hora=not e.get("todo_el_dia")) + (" · todo el día" if e.get("todo_el_dia") else "")
    return f.armar(
        f.encabezado(_ICONO_TIPO.get(e.get("tipo"), "📌"), f"Actividad N.º {n}", (e.get("estado") or "").capitalize()),
        f"<b>{f.e(e.get('titulo'))}</b>",
        f.seccion("Cuándo y dónde", [f.campo("Cuándo", cuando, "📅"), f.campo("Hasta", f.hora(e.get("fin")) if e.get("fin") and not e.get("todo_el_dia") else "", "🕒"),
                                     f.campo("Lugar", e.get("lugar"), "📍"), f.campo("Modalidad", (e.get("modalidad") or "").capitalize(), "💻"),
                                     f.campo("Enlace", e.get("enlace"), "🔗"), f.campo("Se repite", e.get("repeticion"), "🔁")]),
        f.seccion("Quién va", [f.campo("Responsable", nombres.get(e.get("responsable_id") or 0, ""), "🙋"),
                               f.campo("Participan", ", ".join(q for q in quienes if q), "👥")]),
        f.seccion("Detalle", [f.e(f.corto(e.get("descripcion"), 500))]) if e.get("descripcion") else "",
    )


@orden("tarea", "tareas", "La ficha de una tarea por su número", ejemplo="312")
async def _tarea(args: str, _ctx: Contexto) -> str:
    n = _numero(args)
    if n is None:
        return f.uso("/tarea", "312", "Escriba el número de la tarea.")
    t = await contrato("tareas.v1", "Las Tareas").tarea(n)
    if t is None or t.get("eliminado_en"):
        return f.nada(f"No hay una tarea N.º {n}.")
    nombres = await _nombres()
    estado = {"hecha": "✅ Hecha", "cancelada": "✖️ Cancelada"}.get(t.get("estado"), _ESTADO_TAREA.get(t.get("estado"), t.get("estado") or ""))
    return f.armar(
        f.encabezado("✅", f"Tarea N.º {n}", estado),
        f"<b>{f.e(t.get('titulo'))}</b>",
        f.seccion("Datos", [f.campo("Responsable", nombres.get(t.get("responsable_id") or 0, ""), "🙋"),
                            f.campo("Vence", f.fecha(t.get("vence_en"), con_hora=bool(t.get("con_hora"))), "⏳"),
                            f.campo("Prioridad", (t.get("prioridad") or "").capitalize(), _PRIORIDAD.get(t.get("prioridad")) or "•")]),
        f.seccion("Detalle", [f.e(f.corto(t.get("descripcion"), 500))]) if t.get("descripcion") else "",
    )


# --- Viáticos (Yupay, «rendiciones.v1») -------------------------------------------------------------------------------

modulo("viaticos", "🧾", "Viáticos", "Las rendiciones de cuentas de viáticos y en qué estado está cada una.")


@orden("rendiciones", "viaticos", "Mis rendiciones de viáticos")
async def _rendiciones(_args: str, ctx: Contexto) -> str:
    from types import SimpleNamespace

    if not ctx.usuario_id:
        return f.nada("Para ver sus rendiciones, su Telegram debe estar vinculado a su cuenta de Qillqa (lo hace el administrador).")
    cuenta = await contrato("identidad.v1", "Las cuentas").cuenta(ctx.usuario_id)
    lista = await contrato("rendiciones.v1", "Viáticos").visibles(SimpleNamespace(id=ctx.usuario_id, rol=(cuenta or {}).get("rol") or ""))
    if not lista:
        return f.armar(f.encabezado("🧾", "Rendiciones de viáticos"), f.nada("No tiene rendiciones registradas."))
    ancho = f.ancho_de(r.get("codigo") or r["id"] for r in lista[:15])
    filas = [f.fila(r.get("codigo") or r["id"], f.corto(r.get("titulo") or r.get("corto"), 55),
                    " · ".join(p for p in (r.get("estado"), r.get("comisionado")) if p), ancho) for r in lista[:15]]
    return f.armar(f.encabezado("🧾", "Rendiciones de viáticos", f"{len(lista)} en total"), "\n".join(filas),
                   f.pie(f"Se muestran 15 de {len(lista)}.") if len(lista) > 15 else "")


# --- Directorio, calendario y biblioteca (Qillqa) -------------------------------------------------------------------

modulo("directorio", "📇", "Directorio y consulta",
       "Personas e instituciones del directorio, feriados y días hábiles, y la biblioteca de referencias.")


def _sin_tildes(t: str) -> str:
    import unicodedata

    return "".join(c for c in unicodedata.normalize("NFD", (t or "").lower()) if unicodedata.category(c) != "Mn").strip()


@orden("contacto", "directorio", "Busca una persona o institución en el directorio", ejemplo="Gobierno Regional de Ayacucho")
async def _contacto(args: str, _ctx: Contexto) -> str:
    if len(args.strip()) < 3:
        return f.uso("/contacto", "Gobierno Regional de Ayacucho", "Escriba el nombre, el apellido o la institución (al menos tres letras).")
    d = contrato("directorio.v1", "El Directorio")
    r = await d.buscar(_sin_tildes(args), 30)
    personas, instituciones = r.get("personas") or [], r.get("instituciones") or []
    if not personas and not instituciones:
        return f.armar(f.encabezado("📇", "Directorio", f"«{args.strip()}»"), f.nada("No hay coincidencias en el directorio."))
    fichas = await d.fichas(personas=[p["id"] for p in personas[:6]], instituciones=[p.get("institucion_id") for p in personas[:6] if p.get("institucion_id")] + [i["id"] for i in instituciones[:6]])
    pf, inf = fichas.get("personas") or {}, fichas.get("instituciones") or {}
    bloques_p = []
    for p in personas[:6]:
        x = pf.get(p["id"]) or p
        inst = inf.get(x.get("institucion_id") or 0, {})
        lineas = [f"👤 <b>{f.e(x.get('nombre'))}</b>", f.campo("Cargo", x.get("cargo"), "    💼"),
                  f.campo("Institución", (inst.get("siglas") or inst.get("nombre") or x.get("organizacion") or ""), "    🏛️"),
                  f.campo("Celular", x.get("celular"), "    📱"), f.campo("Teléfono", x.get("telefono"), "    ☎️"),
                  f.campo("Correo", x.get("email"), "    ✉️"), f.campo("Lugar", ", ".join(q for q in (x.get("distrito"), x.get("provincia")) if q), "    📍")]
        bloques_p.append("\n".join(q for q in lineas if q))
    lista_i = [f"🏛️ <b>{f.e(i.get('nombre'))}</b>" + (f" ({f.e(i['siglas'])})" if i.get("siglas") else "") + (f" · RUC {f.e(i['ruc'])}" if i.get("ruc") else "")
               for i in instituciones[:6]]
    return f.armar(f.encabezado("📇", "Directorio", f"«{args.strip()}»"),
                   f.seccion("Personas", ["\n\n".join(bloques_p)]) if bloques_p else "",
                   f.seccion("Instituciones", lista_i),
                   f.pie("Se muestran las 6 primeras de cada clase.") if len(personas) > 6 or len(instituciones) > 6 else "")


@orden("feriados", "directorio", "Feriados de los próximos 60 días")
async def _feriados(_args: str, _ctx: Contexto) -> str:
    lista = contrato("calendario.v1", "El calendario").entre(hoy(), hoy() + timedelta(days=60))
    if not lista:
        return f.armar(f.encabezado("🎌", "Feriados"), f.nada("No hay feriados ni días no laborables en los próximos 60 días."))
    icono = {"feriado": "🎌", "no_laborable": "🏖️", "civica": "🇵🇪"}
    filas = [f"<code>{f.e(f.fecha(x['fecha'])[:5])}</code>  {icono.get(x.get('tipo'), '📅')} {f.e(x.get('nombre'))}"
             + (f" <i>({f.e(_DIAS[_fecha_de(x['fecha']).weekday()].lower())})</i>" if _fecha_de(x["fecha"]) else "") for x in lista]
    return f.armar(f.encabezado("🎌", "Feriados y días no laborables", "Los próximos 60 días"), "\n".join(filas))


@orden("habiles", "directorio", "Fecha tras N días hábiles", ejemplo="15")
async def _habiles(args: str, _ctx: Contexto) -> str:
    n = _numero(args)
    if n is None or not 1 <= n <= 365:
        return f.uso("/habiles", "15", "Escriba cuántos días hábiles cuenta el plazo (de 1 a 365).")
    d = contrato("calendario.v1", "El calendario").dias_habiles(hoy(), n)
    return f.armar(f.encabezado("📅", "Plazo en días hábiles"),
                   f"Contando <b>{n} día{'s' if n != 1 else ''} hábil{'es' if n != 1 else ''}</b> desde hoy ({f.e(hoy().strftime('%d/%m/%Y'))}), el plazo vence el "
                   f"<b>{f.e(_DIAS[d.weekday()].lower())} {f.e(d.strftime('%d/%m/%Y'))}</b>.",
                   f.pie("Sin sábados, domingos, feriados ni días no laborables."))


@orden("obra", "directorio", "Buscar en la biblioteca", ejemplo="descentralización fiscal")
async def _obra(args: str, _ctx: Contexto) -> str:
    import asyncio

    if len(args.strip()) < 3:
        return f.uso("/obra", "descentralización fiscal", "Escriba el título, el autor o el tema.")
    obras = await asyncio.to_thread(contrato("biblioteca.v1", "La biblioteca").buscar_obras, args.strip(), 5)
    if not obras:
        return f.armar(f.encabezado("📚", "Biblioteca", f"«{args.strip()}»"), f.nada("No hay obras con ese texto."))
    filas = [f.fila(None, f.corto(o.get("titulo"), 80),
                    " · ".join(str(p) for p in (f.corto(", ".join(o.get("autores") or []) if isinstance(o.get("autores"), list) else o.get("autores"), 50),
                                                o.get("anio")) if p), negrita=True)
             for o in obras]
    return f.armar(f.encabezado("📚", "Biblioteca", f"«{args.strip()}»"), "\n".join(filas))


# --- Chat (Rimay) ----------------------------------------------------------------------------------------------------

modulo("chat", "💬", "Chat", "Lo conversado en el chat de Qillqa.")


async def _autor_del_chat(ctx: Contexto):
    """La cuenta con que se mira el chat: la de quien pregunta (en Telegram, la vinculada a su número)."""
    from rimay import telegram as tg

    return await tg._autor(ctx.cuenta)


def _es_del_asistente(h: dict) -> bool:
    """¿Este mensaje del chat es una consulta al asistente o su respuesta? (puro). En la web la orden y la respuesta se
    publican en el tema (2026-11-10): sin este filtro, «/buscar riego» se hallaba a sí mismo y a las respuestas de antes
    («Mesa de Partes · Recibidos…») y tapaba lo conversado (prueba aislada del 2026-11-10)."""
    from rimay import ordenes_web
    from rimay.intenciones import tiene_prefijo

    if not h.get("autor_id"):
        return (h.get("tarjeta") or {}).get("firma") == ordenes_web.FIRMA
    texto = (h.get("texto") or "").strip()
    return texto.startswith("/") or tiene_prefijo(texto)


@buscador("Chat", "chat")
async def _buscar_en_el_chat(q: str, ctx: Contexto) -> list[tuple[str, str]]:
    """Lo conversado en los temas del equipo (nunca directos, grupos ni «Mis notas»), como un buscador más de /buscar.
    Lo que se le pidió al asistente y lo que él contestó no es conversación: no se cuenta."""
    from rimay import chat as svc
    from rimay.db import SesionRimay
    from rimay.modelos import Canal
    from sqlalchemy import select

    autor = await _autor_del_chat(ctx)
    if autor is None:
        return []
    async with SesionRimay() as s:
        hallados = await svc.buscar(s, autor, q, 30, solo_publicos=True)   # nunca directos ni notas
        hallados = [h for h in hallados if not _es_del_asistente(h)][:5]
        nombres = {c.id: c.nombre for c in (await s.execute(select(Canal).where(Canal.id.in_({h["canal_id"] for h in hallados})))).scalars()} if hallados else {}
    filas = []
    for h in hallados:
        lineas = [ln.strip(" ·") for ln in svc.texto_llano(h.get("texto") or "").replace(" · ", "\n").splitlines() if ln.strip(" ·")]
        quien = h.get("autor") if h.get("autor_id") else "Aviso del sistema"
        donde = f"{nombres.get(h.get('canal_id'), 'Chat')} · {f.fecha(h.get('creado_en'), con_hora=True)}"
        if h.get("autor_id"):     # un mensaje de una persona: su texto, breve
            cuerpo = f.e(f.corto(" ".join(lineas), 140))
        else:                     # un aviso: su titular y el documento al que se refiere
            titular = lineas[0] if lineas else ""
            dato = next((ln for ln in lineas[1:] if re.match(r"^\W*\s*(Oficio|OFICIO|Memorando|Carta|Documento|Proyecto|Expediente|📑|📄)", ln)), lineas[1] if len(lineas) > 1 else "")
            cuerpo = f"<b>{f.e(f.corto(titular, 60))}</b>" + (f"\n      {f.e(f.corto(dato, 70))}" if dato else "")
        filas.append((f"<i>{f.e(quien)} · {f.e(donde)}</i>\n      {cuerpo}", ""))
    return filas


@orden("buscar", "chat", "Buscar en todo Qillqa", ejemplo="presupuesto",
       frases=(r"^(?:busca|buscar|buscame|encuentra)\s+(?P<arg>.+)",))
async def _buscar(args: str, ctx: Contexto):
    """Una búsqueda en todos los módulos que registraron su buscador (`ordenes.buscador`); el chat es uno más."""
    from rimay import ordenes

    r = await ordenes.buscar_en_todo(args, ctx)
    if len(args.strip()) >= 2 and await _autor_del_chat(ctx) is None:
        r.texto = f.armar(r.texto, f.pie("El chat no se incluyó: su Telegram debe estar vinculado a su cuenta de Qillqa "
                                         "(lo hace el administrador)."))
    return r


# La ayuda, al final de la lista de módulos.
from rimay import ordenes as _ordenes  # noqa: E402

# Las secciones en el orden de la ayuda (el del trabajo de la entidad), la ayuda al final.
_ORDEN_MODULOS = ("mesa", "documentos", "agenda", "tareas", "legislativo", "semana", "inteligencia", "viaticos", "directorio", "chat", "ayuda")
for _clave in _ORDEN_MODULOS:
    if _clave in _ordenes.MODULOS:
        _ordenes.MODULOS[_clave] = _ordenes.MODULOS.pop(_clave)
_ordenes.REGISTRO.sort(key=lambda o: _ORDEN_MODULOS.index(o.modulo) if o.modulo in _ORDEN_MODULOS else len(_ORDEN_MODULOS))


# --- dónde vive cada orden y cómo se la pide (2026-11-10) -------------------------------------------------------------

# Las claves de tema de cada sección van con «_T_»: los nombres sin prefijo (`_MESA`, `_AGENDA`…) son los nombres
# legibles que las órdenes de arriba pasan a `contrato()` cuando corren. Reasignarlos aquí hacía que, con un módulo
# apagado, la respuesta dijera «('programacion', 'agenda', …) no está disponible» (2026-11-10).

_T_MESA = ("recibidos", "recibidos-region", "recibidos-fisico", "recibidos-congreso", "recibidos-atendidos",
           "atendidos-agendados", "atendidos-conocimiento")
_T_DOCUMENTOS = ("borradores", "documentos-listos", "documentos-enviados", "seguimiento", "respuestas-congreso",
                 "respuestas-externas", "respuestas-pedidos", "documentos")
_T_AGENDA = ("programacion", "agenda", "solicitudes-reunion", "reuniones", "tareas", "plazos")
_T_LEGISLATIVO = ("pleno", "comisiones", "proyectos", "analisis-pl", "bancada", "grupo-parlamentario")
_T_INTELIGENCIA = ("inteligencia", "normas-del-dia", "congreso-proyectos", "cuadernos")
_T_PRESUPUESTO = ("analisis-presupuestal", "inversion-cui", "observatorio")
_T_REPRESENTACION = ("representacion", "atencion", "denuncias")

# Los temas (claves de `chat.ORDEN_TEMAS`) donde cada orden es de casa: la ayuda del tema la pone primero.
_TEMAS_DE = {
    **{n: _T_MESA for n in ("pendientes", "vencimientos", "recibido", "std", "recientes")},
    "cui": _T_MESA + _T_PRESUPUESTO,
    **{n: _T_DOCUMENTOS for n in ("documentos", "enrevision", "porfirmar", "porenviar", "esperanrespuesta", "documento",
                                "expediente")},
    **{n: _T_AGENDA for n in ("hoy", "manana", "dia", "semana", "porconfirmar", "evento", "mistareas", "tareas", "tarea")},
    "pleno": _T_AGENDA + _T_LEGISLATIVO,
    "comisiones": _T_AGENDA + _T_LEGISLATIVO,
    "proyectos": _T_LEGISLATIVO,
    "proyecto": _T_LEGISLATIVO,
    "pl": _T_LEGISLATIVO + _T_INTELIGENCIA,
    **{n: _T_INTELIGENCIA for n in ("norma", "acervo", "elperuano", "alertas", "cuadernos")},
    "semanasr": _T_REPRESENTACION,
    "contacto": ("directorio",),
}

# Cómo se pide cada orden sin la barra: palabras clave (todas deben estar) o una expresión con el dato entre paréntesis.
# Se comparan sin tildes ni mayúsculas (`intenciones`).
_FRASES_DE = {
    "pendientes": ("mesa de partes", "recibidos pendientes", "por atender", "pendientes"),
    "vencimientos": ("vencimientos", "que vence", "plazos vencidos", "por vencer"),
    "recibido": (r"(?:estado|ficha|detalle)\s+del?\s+recibido\s+(?:n(?:ro|umero)?[.°º]*\s*)?(?P<arg>\d+)", r"\brecibido\s+(?:n(?:ro|umero)?[.°º]*\s*)?(?P<arg>\d+)"),
    "std": (r"\bstd\s+(?P<arg>[\w./-]+)",),
    "recientes": ("ultimos recibidos", "que llego", "recibidos recientes", "ultimos documentos que llegaron"),
    "cui": (r"\bcui\s+(?P<arg>\d+)",),
    "hoy": ("que hay hoy", "agenda de hoy", "actividades de hoy", "hoy"),
    "manana": ("que hay mañana", "agenda de mañana", "mañana"),
    "dia": (r"(?:agenda|que hay)\s+(?:de[l]?|para|el)\s+(?:el\s+|dia\s+)*(?P<arg>\d{1,2}/\d{1,2}(?:/\d{2,4})?)",),
    "semana": ("agenda de la semana", "que hay esta semana", "esta semana"),
    "pleno": ("sesiones del pleno", "cuando hay pleno", "pleno"),
    "comisiones": ("sesiones de comision", "comisiones"),
    "porconfirmar": ("por confirmar", "invitaciones pendientes"),
    "mistareas": ("mis tareas", "que tengo pendiente", "que tengo que hacer", "mis pendientes",
                  # Las comunes que no casaban (2026-11-12): «bot, ¿qué tareas tengo?».
                  "que tareas tengo", "tareas tengo", "tengo tareas", "tareas pendientes tengo"),
    "tareas": ("tareas del equipo", "tareas abiertas"),
    "documentos": ("tablero de documentos", "como van los documentos", "estado de los documentos"),
    "enrevision": ("documentos en revision", "en revision", "documentos observados"),
    "porfirmar": ("documentos por firmar", "por firmar", "falta firmar"),
    "porenviar": ("documentos por enviar", "por enviar", "falta enviar"),
    "esperanrespuesta": ("esperan respuesta", "sin respuesta", "pendientes de respuesta"),
    "documento": (r"(?:estado|ficha|detalle)\s+del?\s+documento\s+(?:n(?:ro|umero)?[.°º]*\s*)?(?P<arg>\d+)", r"\bdocumento\s+(?:n(?:ro|umero)?[.°º]*\s*)?(?P<arg>\d+)"),
    "expediente": (r"\bexpediente\s+(?:n(?:ro|umero)?[.°º]*\s*)?(?P<arg>\d[\w./-]*)",),
    "proyectos": ("proyectos de ley de la entidad", "nuestros proyectos de ley", "proyectos de ley"),
    "proyecto": (r"\bproyecto\s+(?P<arg>pl-?\s?\d+)",),
    "semanasr": ("semana de representacion",),
    "norma": (r"\b(?:norma|vigencia de(?: la)?)\s+(?P<arg>.+)",),
    "pl": (r"\b(?:pl|proyecto de ley)\s+(?:n(?:ro|umero)?[.°º]*\s*)?(?P<arg>\d+/\d{4}(?:-\w+)?)",),
    "acervo": (r"\b(?:busca|buscar) en el acervo\s+(?P<arg>.+)", r"\bacervo\s+(?P<arg>.+)"),
    "elperuano": ("el peruano", "normas del dia", "normas de hoy"),
    "alertas": ("alertas normativas", "normas que cambiaron", "alertas"),
    "cuadernos": ("cuadernos de estudio", "cuadernos"),
    "evento": (r"\b(?:evento|actividad)\s+(?:n(?:ro|umero)?[.°º]*\s*)?(?P<arg>\d+)",),
    "tarea": (r"\btarea\s+(?:n(?:ro|umero)?[.°º]*\s*)?(?P<arg>\d+)",),
    "rendiciones": ("rendiciones de viaticos", "mis rendiciones", "rendiciones"),
    "contacto": (r"\b(?:contacto|telefono|correo)\s+de(?:l| la| los| las)?\s+(?P<arg>.+)", r"\bcontacto\s+(?P<arg>.+)"),
    "feriados": ("feriados", "dias no laborables"),
    "habiles": (r"(?P<arg>\d+)\s+dias\s+habiles",),
    "obra": (r"\b(?:libro|libros|articulo|articulos|bibliografia)\s+(?:de|sobre)\s+(?P<arg>.+)",),
}

for _nombre, _temas in _TEMAS_DE.items():
    _o = _ordenes.buscar_orden(_nombre)
    if _o is not None and not _o.temas:
        _o.temas = tuple(_temas)
for _nombre, _frases in _FRASES_DE.items():
    _o = _ordenes.buscar_orden(_nombre)
    if _o is not None and not _o.frases:
        _o.frases = tuple(_frases)
