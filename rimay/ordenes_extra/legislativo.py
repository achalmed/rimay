"""Las órdenes del Legislativo (2026-11-10): los proyectos de ley de la entidad y sus partes, los proyectos del Congreso,
sus antecedentes y los parecidos, y las sesiones del Pleno y de las comisiones.

Fuentes, solo por contrato (nada de Qillqa ni de otro módulo se importa):

- «proyectos.v1» (Proyectos de ley, de Qillqasqa): `resumenes`, `pendientes`, `observados`, `por_tema`, `partes`,
  `mapa` y, para escribir, `observar_parte`. Aprobar una parte, presentar, numerar o eliminar no se ofrece: el chat lo
  dice y da el enlace a Qillqa (/aprobar_parte).
- «normas.v1» (Yachay, de Yachay): `proyectos` (la lista y la búsqueda del Congreso), `antecedentes`
  y `parecidos` (son del equipo: se pasa siempre el `usuario_id` de quien pregunta).
- «agenda.v1» (la Agenda, de Minka): `agenda_entre` con el tipo «pleno» o «comision»; «catalogos.v1» da los nombres
  de las comisiones (para entender «/comisiones educación» y el tema de cada comisión).
- «documentos.v1» (opcional): `listar` con la cuenta de quien pregunta, para nombrar los documentos visibles de un
  proyecto en su ficha.

El tema da el contexto: en el tema de una comisión (`comision:<nombre>`), /comisiones y /sesiones muestran solo esa
comisión; en «pleno», /sesiones es el Pleno y /pls los que están en la agenda del Pleno; en «comisiones», los que están
en comisión.

Sin fuente en el sistema (no se simula): el orden del día del Pleno y de las comisiones, los acuerdos de sesión, la
bancada y el grupo parlamentario (aportes, acuerdos, posiciones), y el análisis con analista asignado y su opinión.
"""

from __future__ import annotations

import inspect
import logging
import re
from datetime import date, timedelta

from rimay import ordenes_formato as f
from rimay.intenciones import plano
from rimay.ordenes import Boton, Confirmar, Contexto, Respuesta, buscador, contrato, orden, sumar_alias
from rimay.ordenes_modulos import _DIAS, _dia_pedido, _fecha_de, _linea_actividad, _nombres, hoy

log = logging.getLogger("qillqa.telegram")

_PL = "Proyectos de ley"
_INT = "Yachay"
_AGENDA = "La Agenda"

# Claves de `chat.ORDEN_TEMAS`.
_DESPACHO = ("proyectos", "bancada", "grupo-parlamentario")
_CONGRESO = ("analisis-pl", "pleno", "comisiones", "congreso-proyectos", "bancada", "grupo-parlamentario")
_ANALISIS = ("analisis-pl", "proyectos", "congreso-proyectos")
_SESIONES = ("pleno", "comisiones", "bancada", "grupo-parlamentario", "agenda", "programacion")

DIAS_SESIONES = 30
POR_LISTA = 15
MAX_ETIQUETA = 24

_CODIGO = re.compile(r"[A-Za-z]{1,5}-\d{4}-\d{1,4}")                 # PL-2026-001 (de la entidad)
_PL_CONGRESO = re.compile(r"\d{1,5}\s*[/\-~]\s*\d{4}")                 # 1234/2025-CR, 1234-2025 (del Congreso)
# Lo que puede ir antes del número de un proyecto del Congreso: «del proyecto», «el PL», «proyecto de ley n.º».
# Se aplica sobre el texto sin tildes (`plano`, que mide lo mismo que el original).
_ANTES_DEL_PL = re.compile(r"(?:(?:el|del|de|la|al)\s+)?(?:(?:proyecto(?:\s+de\s+ley)?|pl)\b[\s.:]*)?"
                           r"(?:(?:n[.°º]*|nro\.?|numero)\s*)?")
_NUMERO_PL = re.compile(r"\d{1,5}\s*[/\-~]\s*\d{4}(?:\s*-\s*[a-z]{2,3})?\b", re.I)
# Cómo empieza una norma citada: «Ley 27444», «DS 004-2019-JUS», «D.L. 1440», «Resolución…».
_INICIO_DE_NORMA = frozenset("ley decreto ds dl du dleg resolucion rm rs rd ordenanza constitucion codigo".split())
_PALABRA = re.compile(r"[a-z0-9ñ]+")
_VACIAS = frozenset("comision comisiones de del la las los y e el en para sobre sesion sesiones".split())
_ICONO_PARTE = {"aprobada": "✅", "en_revision": "🔎", "observada": "🟠", "borrador": "▫️"}


def _llano(texto) -> str:
    return " ".join(plano(str(texto or "")).split())


def _enlace(ctx: Contexto, ruta: str, texto: str = "Abrir en Qillqa") -> str:
    return f'↗️ <a href="{f.e(ctx.base + ruta)}">{f.e(texto)}</a>' if ctx.base and ruta else ""


def _boton(etiqueta: str, orden_: str) -> Boton | None:
    """Un atajo, si cabe (la orden hasta 60 bytes)."""
    if len(orden_.encode()) > 60:
        return None
    return Boton(f.corto(etiqueta, MAX_ETIQUETA), orden_)


def _botones(*candidatos) -> list[Boton]:
    vistos, salida = set(), []
    for b in candidatos:
        if b is not None and b.orden not in vistos:
            vistos.add(b.orden)
            salida.append(b)
    return salida


def _plural(n: int, uno: str, varios: str) -> str:
    return f"{n} {uno if n == 1 else varios}"


# --- los proyectos de ley de la entidad («proyectos.v1») ------------------------------------------------------------

def _proyectos():
    return contrato("proyectos.v1", _PL)


async def _hallar(c, texto: str) -> dict | None:
    """La fila de `resumenes` de un proyecto por su código (PL-2026-001), su id o su número oficial."""
    buscado = _llano(texto).replace(" ", "")
    if not buscado:
        return None
    for x in await c.resumenes():
        claves = (x.get("codigo"), x.get("id"), x.get("numero_oficial"))
        if any(v not in (None, "") and _llano(v).replace(" ", "") == buscado for v in claves):
            return x
    return None


def _partes_en_cifras(x: dict) -> str:
    """«3 de 5 partes aprobadas · 1 observada»; vacío si no tiene partes."""
    n = x.get("n_partes") or 0
    if not n:
        return ""
    texto = f"{x.get('n_partes_aprobadas') or 0} de {n} partes aprobadas"
    obs = x.get("n_partes_observadas") or 0
    return texto + (f" · {_plural(obs, 'observada', 'observadas')}" if obs else "")


def _lista_proyectos(filas: list[dict], titulo: str, sub: str, vacio: str, nombres: dict | None = None,
                     pie: str = "") -> Respuesta:
    if not filas:
        return Respuesta(f.armar(f.encabezado("⚖️", titulo, sub), f.nada(vacio)))
    nombres = nombres or {}
    vistas = filas[:POR_LISTA]
    ancho = f.ancho_de(x.get("codigo") or x.get("id") for x in vistas)
    lineas = []
    for x in vistas:
        detalle = " · ".join(q for q in (
            x.get("estado_etiqueta") or "", f"PL {x['numero_oficial']}" if x.get("numero_oficial") else "",
            _partes_en_cifras(x), f"🙋 {nombres[x['responsable_id']]}" if nombres.get(x.get("responsable_id") or 0) else "") if q)
        lineas.append(f.fila(x.get("codigo") or x.get("id"), f.corto(x.get("titulo"), 60), detalle, ancho))
    mas = len(filas) - len(vistas)
    return Respuesta(
        f.armar(f.encabezado("⚖️", titulo, sub), "\n".join(lineas), f.pie(f"… y {mas} más.") if mas > 0 else "",
                f.pie(pie or "La ficha de uno: /proyecto <código>")),
        botones=_botones(*(_boton(x["codigo"], f"/proyecto {x['codigo']}") for x in vistas[:4] if x.get("codigo"))))


def _estado_pedido(texto: str, filas: list[dict]) -> str | None:
    """El estado (su clave) que nombra el texto, entre los que tienen los proyectos: «en comisión», «presentados»."""
    pedido = _llano(texto).rstrip("s")
    for x in filas:
        for v in (x.get("estado"), x.get("estado_etiqueta")):
            if v and _llano(str(v).replace("_", " ")).rstrip("s") == pedido:
                return x.get("estado")
    return None


@orden("proyectos", "legislativo", "Proyectos de ley de la entidad", ejemplo="observados",
       temas=_DESPACHO)
async def _proyectos_orden(args: str, _ctx: Contexto):
    c = _proyectos()
    a = args.strip()
    pedido = _llano(a)
    if pedido in ("pendiente", "pendientes", "en el despacho"):
        return _lista_proyectos(await c.pendientes(), "Proyectos de ley · Pendientes", "Siguen en el despacho",
                                "No hay proyectos pendientes en el despacho.")
    if pedido in ("observado", "observados", "observada", "observadas", "con observaciones"):
        return _lista_proyectos(await c.observados(), "Proyectos de ley · Observados", "Con alguna parte observada",
                                "Ningún proyecto tiene partes observadas.", pie="Qué corregir en cada uno: /partes <código>")
    filas = await c.resumenes()
    if not a:
        return _lista_proyectos(filas, "Proyectos de ley", f"{len(filas)} vigentes en Qillqa", "No hay proyectos de ley registrados.")
    estado = _estado_pedido(a, filas)
    if estado:
        elegidos = [x for x in filas if x.get("estado") == estado]
        return _lista_proyectos(elegidos, "Proyectos de ley", f"{elegidos[0].get('estado_etiqueta') or estado} · {len(elegidos)}",
                                "No hay proyectos en ese estado.")
    # Lo que no es un estado se busca como tema (materia, título, objetivo, problema o comisiones).
    elegidos = await c.por_tema(a)
    return _lista_proyectos(elegidos, "Proyectos de ley", f"Tema «{a}» · {len(elegidos)}", f"No hay proyectos sobre «{a}».",
                            pie="Por estado: /proyectos pendientes, /proyectos observados, /proyectos en comisión")


@orden("proyectos_pendientes", "legislativo", "Proyectos en trabajo",
       ejemplo="míos", alias=("proyecto_pendientes",), temas=_DESPACHO,
       frases=("proyectos pendientes", "proyectos de ley pendientes"))
async def _pendientes(args: str, ctx: Contexto):
    filas = await _proyectos().pendientes()
    mios = _llano(args) in ("mio", "mios", "mia", "mias", "mis", "propios", "a mi cargo")
    if mios:
        if ctx.usuario_id is None:
            return f.nada("Para ver los suyos, su cuenta de Telegram debe estar vinculada a Qillqa.")
        filas = [x for x in filas if x.get("responsable_id") == ctx.usuario_id]
    nombres = await _nombres()
    return _lista_proyectos(filas, "Proyectos de ley · Pendientes", "A su cargo" if mios else f"{len(filas)} en el despacho",
                            "No tiene proyectos pendientes a su cargo." if mios else "No hay proyectos pendientes en el despacho.",
                            nombres)


@orden("proyectos_tema", "legislativo", "Proyectos sobre un tema", ejemplo="agua potable", menu=False,
       temas=_DESPACHO,
       frases=(r"\bproyectos?(?: de ley)?(?: de la entidad)? (?:sobre|del tema|por tema)\s+(?P<arg>.+)",))
async def _por_tema(args: str, _ctx: Contexto):
    a = args.strip()
    if not a:
        return f.uso("/proyectos_tema", "agua potable", "Diga el tema: una o dos palabras de la materia o del título.")
    filas = await _proyectos().por_tema(a)
    return _lista_proyectos(filas, "Proyectos de ley", f"Tema «{a}» · {len(filas)}", f"No hay proyectos sobre «{a}».")


async def _documentos_de(proyecto_id: int, ctx: Contexto, c) -> list[str]:
    """Los documentos del proyecto que se pueden mostrar aquí (la visibilidad la decide «documentos.v1»): solo lo público
    en un lugar compartido; los borradores privados de quien pregunta, solo en «Mis notas» (`ctx.privado`), como
    `documentos._vista`. Con `usuario_id`, `listar` trae también esos borradores (revisión del 2026-11-10)."""
    from tiqsi.modulo import opcional

    docs = opcional("documentos.v1")
    if docs is None:
        return []
    try:
        ids = {d.get("documento_id") for d in (await c.mapa()).get("documentos") or [] if d.get("proyecto_id") == proyecto_id}
        ids.discard(None)
        if not ids:
            return []
        vista = ctx.usuario_id if ctx.privado else None
        visibles = (await docs.listar(None, usuario_id=vista, limite=1000)).get("documentos") or []
    except Exception:  # noqa: BLE001 (sin la lista de documentos la ficha sigue)
        log.exception("Órdenes: no se pudieron leer los documentos de un proyecto")
        return []
    return [f.fila(None, d.get("corta") or d.get("numero") or f"Documento {d.get('id')}",
                   " · ".join(q for q in (d.get("estado_etiqueta") or "", f.corto(d.get("asunto"), 60)) if q))
            for d in visibles if d.get("id") in ids][:5]


@orden("proyecto", "legislativo", "Ficha de un proyecto de ley", ejemplo="PL-2026-001",
       alias=("proyecto_documentos",), temas=_DESPACHO,
       frases=(r"\bproyecto\s+(?P<arg>[a-z]{1,5}-\d{4}-\d{1,4}|pl-?\s?\d+)",))
async def _proyecto(args: str, ctx: Contexto):
    if not args.strip():
        return f.uso("/proyecto", "PL-2026-001", "Escriba el código del proyecto en Qillqa o su número oficial.")
    c = _proyectos()
    x = await _hallar(c, args)
    if x is None:
        return f.nada(f"No encontré el proyecto «{args.strip()}». La lista: /proyectos")
    r = await c.partes(x["id"])
    p, partes, avance = r.get("proyecto") or {}, r.get("partes") or [], r.get("avance") or {}
    codigo = p.get("codigo") or x.get("codigo") or str(x["id"])
    observadas = [s.get("titulo") for s in partes if s.get("estado") == "observada"]
    lineas_avance = [
        f.campo("Fases", f"{avance['fases_hechas']} de {avance['fases_total']} hechas", "🧭") if avance.get("fases_total") else "",
        f.campo("Partes obligatorias", f"{avance['partes_aprobadas']} de {avance['partes_total']} aprobadas", "🧩")
        if avance.get("partes_total") else "",
        f.campo("Partes observadas", ", ".join(observadas), "🟠") if observadas else "",
        f.cifra("Tareas abiertas", avance.get("tareas_abiertas"), "✅") if "tareas_abiertas" in avance else "",
    ]
    comisiones = x.get("comisiones")
    datos = [
        f.campo("Número oficial", p.get("numero_oficial") or x.get("numero_oficial"), "🔢"),
        f.campo("Materia", x.get("materia"), "🏷️"),
        f.campo("Comisiones", ", ".join(comisiones) if isinstance(comisiones, list) else comisiones, "👥"),
        f.campo("Responsable", p.get("responsable"), "🙋"),
        f.campo("Presentado", f.fecha(x.get("fecha_presentacion")), "📅"),
    ]
    documentos = await _documentos_de(x["id"], ctx, c) if x.get("n_documentos") else []
    numero = p.get("numero_oficial") or x.get("numero_oficial") or ""
    return Respuesta(
        f.armar(f.encabezado("⚖️", codigo, p.get("estado_etiqueta") or x.get("estado_etiqueta") or ""),
                f"<b>{f.e(p.get('titulo') or x.get('titulo'))}</b>",
                f.seccion("Datos", datos), f.seccion("Avance", lineas_avance),
                f.seccion(f"Documentos ({x.get('n_documentos')})", documentos) if documentos else "",
                _enlace(ctx, p.get("enlace") or f"/proyectos/{x['id']}")),
        botones=_botones(_boton("Ver las partes", f"/partes {codigo}"),
                         _boton("En el Congreso", f"/pl {numero}") if numero and _PL_CONGRESO.search(numero) else None,
                         _boton("Proyectos parecidos", f"/parecidos {codigo}")))


def _linea_parte(i: int, s: dict, ancho: int) -> str:
    detalle = " · ".join(q for q in (
        s.get("estado_etiqueta") or s.get("estado") or "", "obligatoria" if s.get("obligatoria") else "",
        f"🙋 {s['responsable']}" if s.get("responsable") else "", f"v{s['version']}" if s.get("version") else "",
        f"✍️ la escribe {s['editando']} ahora" if s.get("editando") else "") if q)
    linea = f.fila(i, f"{_ICONO_PARTE.get(s.get('estado'), '▫️')} {s.get('titulo') or s.get('clave')}", detalle, ancho)
    abierta = next((c for c in s.get("comentarios") or [] if not c.get("resuelto")), None)
    if abierta:
        quien = f" · {abierta['autor']}" if abierta.get("autor") else ""
        linea += f"\n      💬 «{f.e(f.corto(abierta.get('texto'), 120))}»{f.e(quien)}"
    return linea


@orden("partes", "legislativo", "Partes de un proyecto y su estado", ejemplo="PL-2026-001",
       menu=False, alias=("proyecto_versiones", "proyecto_observaciones"), temas=("proyectos",),
       frases=(r"\bpartes del (?:proyecto\s+)?(?P<arg>[a-z]{1,5}-\d{4}-\d{1,4})",))
async def _partes(args: str, ctx: Contexto):
    if not args.strip():
        return f.uso("/partes", "PL-2026-001", "Escriba el código del proyecto.")
    c = _proyectos()
    x = await _hallar(c, args)
    if x is None:
        return f.nada(f"No encontré el proyecto «{args.strip()}». La lista: /proyectos")
    r = await c.partes(x["id"])
    p, partes, avance = r.get("proyecto") or {}, r.get("partes") or [], r.get("avance") or {}
    codigo = p.get("codigo") or x.get("codigo") or str(x["id"])
    sub = (f"{avance.get('partes_aprobadas', 0)} de {avance['partes_total']} obligatorias aprobadas"
           if avance.get("partes_total") else "")
    if not partes:
        return Respuesta(f.armar(f.encabezado("🧩", f"Partes de {codigo}", sub), f.nada("Este proyecto aún no tiene partes."),
                                 _enlace(ctx, p.get("enlace") or "")))
    ancho = len(str(len(partes)))
    return Respuesta(
        f.armar(f.encabezado("🧩", f"Partes de {codigo}", sub), f"<b>{f.e(f.corto(p.get('titulo'), 120))}</b>",
                "\n".join(_linea_parte(i, s, ancho) for i, s in enumerate(partes, 1)),
                f.pie(f"Para observar una: /observar_parte {codigo} <n.º> <qué corregir>. Aprobar se hace en Qillqa."),
                _enlace(ctx, p.get("enlace") or "")),
        botones=_botones(_boton("La ficha", f"/proyecto {codigo}")))


def _parte_pedida(partes: list[dict], cual: str) -> dict | None:
    """La parte por su número en /partes (1, 2…), su clave o su título."""
    if cual.isdigit():
        n = int(cual)
        return partes[n - 1] if 1 <= n <= len(partes) else None
    buscado = _llano(cual)
    return next((s for s in partes if _llano(s.get("clave")) == buscado or _llano(s.get("titulo")) == buscado), None)


async def _aplicar_observar(datos: dict, ctx: Contexto):
    r = await _proyectos().observar_parte(datos["proyecto_id"], datos["clave"], datos["texto"], usuario_id=ctx.usuario_id)
    hecho = (r or {}).get("hecho") or {}
    parte = hecho.get("parte") or datos["parte"]
    return Respuesta(f"✅ Quedó observada «{f.e(parte)}» de <b>{f.e(datos['proyecto'])}</b>. Se avisó a quien la redacta.",
                     botones=_botones(_boton("Ver las partes", f"/partes {datos['proyecto']}")))


@orden("observar_parte", "legislativo", "Observar una parte de un proyecto",
       ejemplo="PL-2026-001 2 Falta citar la norma que se modifica", menu=False, temas=("proyectos",),
       escribe=True, aplicar=_aplicar_observar)
async def _observar(args: str, _ctx: Contexto):
    trozos = args.split(None, 2)
    if len(trozos) < 3:
        return f.uso("/observar_parte", "PL-2026-001 2 Falta citar la norma que se modifica",
                     "Diga el proyecto, la parte (su número en /partes o su clave) y qué hay que corregir.")
    codigo, cual, texto = trozos[0], trozos[1], trozos[2].strip()
    if len(texto) < 5:
        raise ValueError("Escriba qué hay que corregir, para que quien redacta la parte sepa qué cambiar.")
    c = _proyectos()
    x = await _hallar(c, codigo)
    if x is None:
        raise ValueError(f"No encontré el proyecto «{codigo}». La lista: /proyectos")
    r = await c.partes(x["id"])
    p, partes = r.get("proyecto") or {}, r.get("partes") or []
    codigo = p.get("codigo") or x.get("codigo") or codigo
    s = _parte_pedida(partes, cual)
    if s is None:
        raise ValueError(f"{codigo} no tiene una parte «{cual}». Véalas con /partes {codigo}.")
    if s.get("estado") == "observada":
        raise ValueError(f"«{s.get('titulo')}» ya está observada.")
    resumen = "\n".join((
        f"Observar la parte <b>{f.e(s.get('titulo'))}</b> ({f.e(s.get('estado_etiqueta') or s.get('estado'))}) "
        f"del proyecto <b>{f.e(codigo)}</b>.",
        f"💬 «{f.e(f.corto(texto, 300))}»",
        "<i>La observación queda como comentario de la parte y se avisa a quien la redacta.</i>",
    ))
    return Confirmar(resumen, {"proyecto": codigo, "proyecto_id": x["id"], "clave": s.get("clave"),
                               "parte": s.get("titulo") or s.get("clave"), "texto": texto})


@orden("aprobar_parte", "legislativo", "Aprobar una parte (se hace en Qillqa)", ejemplo="PL-2026-001",
       menu=False, temas=("proyectos",),
       frases=(r"\baproba?r? la parte\b", r"\baprueba la parte\b", r"\bpresentar el proyecto\b"))
async def _aprobar(args: str, ctx: Contexto):
    ruta = "/proyectos"
    if args.strip():
        try:
            x = await _hallar(_proyectos(), args.split()[0])
            if x is not None:
                ruta = f"/proyectos/{x['id']}"
        except Exception:  # noqa: BLE001 (el aviso sale igual, sin el enlace al proyecto)
            log.warning("Órdenes: /aprobar_parte no pudo hallar el proyecto")
    return f.armar("🔒 <b>Esto no se hace desde el chat</b>",
                   "Aprobar una parte, presentar un proyecto o numerarlo se hace en Qillqa, en la ficha del proyecto: ahí "
                   "queda quién lo hizo y cuándo. Desde aquí puede observar una parte (/observar_parte).",
                   _enlace(ctx, ruta))


@buscador("Proyectos de ley", "legislativo")
async def _buscar_proyectos(q: str, _ctx: Contexto) -> list[tuple[str, str]]:
    filas = await _proyectos().por_tema(q)
    return [(f"<b>{f.e(x.get('codigo') or x.get('id'))}</b> · {f.e(f.corto(x.get('titulo'), 70))}"
             + (f" <i>({f.e(x['estado_etiqueta'])})</i>" if x.get("estado_etiqueta") else ""),
             f"/proyecto {x['codigo']}" if x.get("codigo") else "") for x in filas[:5]]


# --- los proyectos del Congreso («normas.v1») ------------------------------------------------------------------------

def _normas():
    return contrato("normas.v1", _INT)


# Las etapas del panorama del Congreso, como las nombra Yachay (`etapa` de `proyectos`).
_ETAPAS = (
    (("presentado", "presentados"), "Presentado"),
    (("en comision",), "En comisión"),
    (("con dictamen", "dictaminado", "dictaminados"), "Con dictamen"),
    (("en agenda del pleno", "agenda del pleno", "en el pleno", "en pleno"), "Agenda del Pleno"),
    (("aprobado", "aprobados"), "Aprobado"),
    (("leyes", "ley publicada", "ya son ley"), "Ley"),
    (("archivado", "archivados", "al archivo"), "Archivado"),
)
_ETAPA_DEL_TEMA = {"pleno": "Agenda del Pleno", "comisiones": "En comisión"}


def _etapa_y_texto(args: str, oficiales: tuple[str, ...] | list[str] = ()) -> tuple[str, str]:
    """(etapa, lo que queda para buscar) de «en comisión agua potable»; la etapa va al principio. `oficiales`: las que
    da Yachay («normas.v1».etapas, 2026-11-12); también valen escritas tal cual, así una etapa nueva
    del módulo se entiende sin copiarla aquí."""
    a = args.strip()
    llano = _llano(a)
    propias = tuple((((_llano(e),), e) for e in oficiales if e and not any(e == x for _f, x in _ETAPAS)))
    for formas, etapa in (*_ETAPAS, *propias):
        for forma in sorted(formas, key=len, reverse=True):
            if llano == forma or llano.startswith(forma + " "):
                return etapa, " ".join(a.split()[len(forma.split()):])
    return "", a


def _numero_pl(texto: str) -> str:
    """El número de un proyecto del Congreso que pide el texto («1234/2025-CR», «PL 1234-2025», «del proyecto
    1234/2025-CR», «proyecto de ley n.º 1234/2025»), tal como se escribió; vacío si no es eso. Un código de la entidad
    (PL-2026-001) no lo es."""
    t = texto.strip()
    if not t or _CODIGO.fullmatch(t):
        return ""
    resto = t[_ANTES_DEL_PL.match(plano(t)).end():]
    m = _NUMERO_PL.match(resto)
    return m.group(0).strip() if m else ""


@orden("pls", "legislativo", "Proyectos del Congreso", ejemplo="agua potable",
       alias=("proposiciones",), temas=_CONGRESO,
       frases=("proyectos del congreso", r"\bproposiciones (?:sobre|de)\s+(?P<arg>.+)"))
async def _pls(args: str, ctx: Contexto):
    from rimay.ordenes import tiene

    normas = _normas()
    etapa, q = _etapa_y_texto(args, await normas.etapas() if tiene(normas, "etapas") else ())
    if not etapa and not q:
        tema = "comisiones" if ctx.tema.startswith("comision:") else ctx.tema
        etapa = _ETAPA_DEL_TEMA.get(tema, "")
    r = await normas.proyectos(q=q, etapa=etapa, limite=10, usuario_id=ctx.usuario_id or 0)
    lista, total = r.get("proyectos") or [], r.get("total") or 0
    sub = " · ".join(x for x in (f"«{q}»" if q else "", etapa, _plural(total, "proyecto", "proyectos")) if x)
    if not lista:
        return Respuesta(f.armar(f.encabezado("🏛️", "Proyectos del Congreso", sub), f.nada("Sin resultados.")))
    filas = []
    for i, x in enumerate(lista, 1):
        detalle = " · ".join(q_ for q_ in (f.corto(x.get("titulo"), 110), f.fecha(x.get("fecha")), f.corto(x.get("proponente"), 30),
                                           "👁️ lo sigue" if x.get("sigo") else "") if q_)
        filas.append(f.elemento(i, f"PL {x['numero']}", detalle, (x.get("estado") or "").capitalize()))
    pie = f"Se muestran {len(lista)} de {total}: afine con más palabras." if total > len(lista) else ""
    return Respuesta(f.armar(f.encabezado("🏛️", "Proyectos del Congreso", sub), "\n".join(filas), f.pie(pie) if pie else "",
                             f.pie("Por etapa: /pls en comisión, /pls con dictamen, /pls archivados")),
                     botones=_botones(*(_boton(f"PL {x['numero']}", f"/pl {x['numero']}") for x in lista[:4])))


# /pl (la ficha de uno) es de Yachay; aquí solo se le suma el nombre del catálogo.
sumar_alias("pl", "proposicion")


def _es_norma(texto: str) -> bool:
    """¿Empieza como una norma citada? «Ley 27444», «D.S. 004-2019-JUS», «DL 1440»."""
    primera = re.split(r"[\s\d]+", _llano(texto), maxsplit=1)[0].replace(".", "")
    return primera in _INICIO_DE_NORMA


def _que_pide(args: str) -> dict:
    """De «1234/2025-CR», «Ley 27444», «tema 4» o «agua potable», los argumentos de `antecedentes`."""
    a = args.strip()
    m = re.fullmatch(r"(?:tema[:\s]*|#)(\d+)", _llano(a))
    if m:
        return {"tema": int(m.group(1))}
    m = re.match(r"tema\s+(.+)", a, re.I)
    if m:
        return {"tema": m.group(1).strip()}
    if _es_norma(a):
        return {"norma": a}
    numero = _numero_pl(a)
    if numero:
        return {"pl": numero}
    return {"tema": a}


_COMO_ANTECEDENTES = "Por norma (/antecedentes Ley 27444), por proyecto (/antecedentes 1234/2025-CR) o por tema (/antecedentes tema 4)."
_ANIO = (("ley", "es ley", "son ley"), ("avanzo", "avanzó", "avanzaron"), ("comision", "en comisión", "en comisión"),
         ("archivo", "al archivo", "al archivo"))


@orden("antecedentes", "legislativo", "Antecedentes en el Congreso",
       ejemplo="Ley 27444", alias=("analisis_antecedentes",), temas=_ANALISIS,
       frases=(r"\bantecedentes (?:de(?:l| la)?|sobre)\s+(?P<arg>.+)",))
async def _antecedentes(args: str, ctx: Contexto):
    a = args.strip()
    if not a:
        return f.uso("/antecedentes", "Ley 27444", _COMO_ANTECEDENTES)
    if a.isdigit():
        return f.uso("/antecedentes", "1234/2025-CR", "Un número solo no basta. " + _COMO_ANTECEDENTES)
    try:
        r = await _normas().antecedentes(**_que_pide(a), usuario_id=ctx.usuario_id or 0)
    except ValueError as x:
        return f.armar(f.error(str(x)), f.pie(_COMO_ANTECEDENTES))
    proyectos = r.get("proyectos") or []
    anios = []
    for fila in r.get("anios") or []:
        trozos = [f"{fila.get(k)} {uno if fila.get(k) == 1 else varios}" for k, uno, varios in _ANIO if fila.get(k)]
        if trozos:
            anios.append(f.fila(fila.get("anio"), " · ".join(trozos)))
    lineas = [f.fila(None, f"PL {x['numero']}", " · ".join(q for q in ((x.get("estado") or "").capitalize(), f.fecha(x.get("fecha")),
                                                                         f.corto(x.get("titulo"), 80)) if q), negrita=True)
              for x in proyectos[:6]]
    normas = [f"• {f.e(n.get('nombre'))}" for n in (r.get("normas") or [])[:6] if n.get("nombre")]
    total = r.get("total") or len(proyectos)
    return Respuesta(
        f.armar(f.encabezado("🗂️", "Antecedentes", f"«{a}» · {_plural(total, 'proyecto', 'proyectos')}"),
                f"<i>{f.e(r['frase'])}</i>" if r.get("frase") else "",
                f.seccion("Por año", anios), f.seccion("Proyectos", lineas), f.seccion("Normas que tocan", normas),
                f.pie(f"Se muestran 6 de {total}; el resto, en Yachay.") if total > 6 else "",
                "" if proyectos or normas else f.nada("No hay antecedentes en el Congreso.")),
        botones=_botones(*(_boton(f"PL {x['numero']}", f"/pl {x['numero']}") for x in proyectos[:4])))


@orden("parecidos", "legislativo", "Proyectos parecidos",
       ejemplo="agua potable rural", alias=("analisis_similares",), temas=_ANALISIS,
       frases=(r"\b(?:proyectos )?parecidos (?:a(?:l)?|sobre)\s+(?P<arg>.+)", r"\bya lo propuso alguien[:,]?\s+(?P<arg>.+)"))
async def _parecidos(args: str, ctx: Contexto):
    a = args.strip()
    if not a:
        return f.uso("/parecidos", "agua potable rural", "Escriba de qué trata (unas palabras), el número de un proyecto del "
                                                         "Congreso o el código de uno de la entidad.")
    cual = f"«{a}»"
    if _CODIGO.fullmatch(a):
        # Un proyecto de la entidad: ¿ya propuso alguien algo así en el Congreso? Se compara por su título.
        x = await _hallar(_proyectos(), a)
        if x is None:
            return f.nada(f"No encontré el proyecto «{a}». La lista: /proyectos")
        r = await _normas().parecidos(texto=x.get("titulo") or "", limite=5, usuario_id=ctx.usuario_id or 0)
        cual = x.get("codigo") or a
    elif _numero_pl(a):
        numero = _numero_pl(a)
        r = await _normas().parecidos(pl=numero, limite=5, usuario_id=ctx.usuario_id or 0)
        cual = f"PL {r.get('pl') or numero}"
    else:
        r = await _normas().parecidos(texto=a, limite=5, usuario_id=ctx.usuario_id or 0)
    lista = r.get("parecidos") or []
    if not lista:
        return Respuesta(f.armar(f.encabezado("🔁", "Proyectos parecidos", cual), f.nada("No hay proyectos del Congreso parecidos.")))
    filas = [f.elemento(i, f"PL {x['numero']}", " · ".join(q for q in (f.corto(x.get("titulo"), 100), f.fecha(x.get("fecha")),
                                                                        "en común: " + ", ".join(x.get("comunes") or []) if x.get("comunes") else "") if q),
                        (x.get("estado") or "").capitalize())
             for i, x in enumerate(lista, 1)]
    return Respuesta(f.armar(f.encabezado("🔁", "Proyectos parecidos", cual), "\n".join(filas),
                             f.pie("Por palabras en común (sin IA): revise cada uno.")),
                     botones=_botones(*(_boton(f"PL {x['numero']}", f"/pl {x['numero']}") for x in lista[:4])))


# --- las sesiones del Pleno y de las comisiones («agenda.v1», «catalogos.v1») -----------------------------------------

def _palabras(texto) -> list[str]:
    return [w for w in _PALABRA.findall(_llano(texto)) if w not in _VACIAS]


async def _catalogo() -> list[str]:
    """Las comisiones del catálogo legislativo, o ninguna si no está montado."""
    from tiqsi.modulo import opcional

    c = opcional("catalogos.v1")
    if c is None:
        return []
    try:
        r = c.comisiones()
        if inspect.isawaitable(r):
            r = await r
        return [str(x) for x in r or [] if x]
    except Exception:  # noqa: BLE001 (sin catálogo se filtra por las palabras escritas)
        log.exception("Órdenes: no se pudo leer el catálogo de comisiones")
        return []


def _distintivas(nombre: str, catalogo: list[str]) -> list[str]:
    """Las primeras palabras del nombre que bastan para no confundirla con otra comisión del catálogo («salud»;
    «defensa nacional» y no solo «defensa»)."""
    propias = _palabras(nombre)
    otras = [_palabras(n) for n in catalogo if n != nombre]
    for k in range(1, len(propias) + 1):
        if not any(o[:k] == propias[:k] for o in otras):
            return propias[:k]
    return propias


def _contiene(palabras: list[str], texto: str) -> bool:
    """¿Están todas las palabras en el texto? Una palabra pedida vale también como comienzo («educ» → «educación»)."""
    del_texto = _PALABRA.findall(_llano(texto))
    return bool(palabras) and all(any(t == p or t.startswith(p) for t in del_texto) for p in palabras)


def _comision_del_tema(clave: str, catalogo: list[str]) -> str:
    """La comisión del catálogo cuyo tema es `comision:<clave>`. El tema nace de `chat.slug(nombre)` (sin tildes, sin
    «Comisión de», cortado a 60): se compara con la misma regla, y por prefijo si el corte o una versión vieja del slug
    dejaron uno más corto que el otro (solo si queda una)."""
    from rimay.chat import slug

    if not clave:
        return ""
    exacta = [n for n in catalogo if slug(n) == clave]
    if len(exacta) == 1:
        return exacta[0]
    prefijo = [n for n in catalogo if slug(n).startswith(clave) or clave.startswith(slug(n))]
    return prefijo[0] if len(prefijo) == 1 else ""


async def _comision_pedida(texto: str, ctx: Contexto) -> tuple[str, list[str], list[str], bool]:
    """(nombre para mostrar, palabras con que se filtra, opciones si es ambigua, ¿no se reconoció?) de lo escrito o del
    tema de la comisión. Con el catálogo a mano, lo que no nombra ninguna comisión se dice; sin él, se filtra por las
    palabras escritas."""
    catalogo = await _catalogo()
    if texto:
        pedidas = _palabras(texto)
        if not pedidas:
            return "", [], [], False
        candidatas = [n for n in catalogo if _contiene(pedidas, n)]
        if len(candidatas) == 1:
            return candidatas[0], _distintivas(candidatas[0], catalogo), [], False
        if len(candidatas) > 1:
            return "", [], candidatas, False
        if catalogo:
            return "", [], [], True
        return f"«{texto}»", pedidas, [], False
    if ctx.tema.startswith("comision:"):
        clave = ctx.tema.split(":", 1)[1]
        nombre = _comision_del_tema(clave, catalogo)
        if nombre:
            return nombre, _distintivas(nombre, catalogo), [], False
        # Sin catálogo (o una comisión que ya no está en él): todas las palabras del tema, no solo la primera.
        del_tema = [w for w in clave.split("-") if w and w not in _VACIAS]
        return " ".join(del_tema).capitalize(), del_tema, [], False
    return "", [], [], False


_ANTES_DE_LA_FECHA = frozenset("de del para el la los las dia este esta".split())


def _fecha_pedida(texto: str) -> date | None:
    """«hoy», «mañana», «pasado mañana», «de mañana», «12/11», «el 12/11/2026» → fecha; None si no es una fecha."""
    palabras = texto.split()
    while palabras and _llano(palabras[0]) in _ANTES_DE_LA_FECHA:
        palabras = palabras[1:]
    a = _llano(" ".join(palabras))
    if not a:
        return None
    relativas = {"hoy": 0, "manana": 1, "mañana": 1, "pasado manana": 2, "pasado mañana": 2}
    if a in relativas:
        return hoy() + timedelta(days=relativas[a])
    return _dia_pedido(a)


def _separar_fecha(texto: str) -> tuple[date | None, str]:
    """(fecha, lo demás) de «salud mañana» o «defensa nacional 12/11»: la fecha va al final, o es todo el texto."""
    a = texto.strip()
    dia = _fecha_pedida(a)
    if dia or not a:
        return dia, "" if dia else a
    palabras = a.split()
    for k in (2, 1):
        if len(palabras) > k:
            dia = _fecha_pedida(" ".join(palabras[-k:]))
            if dia:
                resto = palabras[:-k]
                while resto and _llano(resto[-1]) in _ANTES_DE_LA_FECHA:
                    resto = resto[:-1]
                return dia, " ".join(resto)
    return None, a


async def _sesiones(ctx: Contexto, args: str, tipos: tuple[str, ...], titulo: str, emoji: str, vacio: str,
                    por_comision: bool) -> Respuesta:
    a = args.strip()
    aviso = ""
    nombre, filtro, opciones, desconocida = "", [], [], False
    if por_comision and "comision" in tipos:
        dia, resto = _separar_fecha(a)
        nombre, filtro, opciones, desconocida = await _comision_pedida(resto, ctx)
        if desconocida:
            aviso = f"No reconozco la comisión «{resto}»: van todas las sesiones de comisión."
    else:
        dia = _fecha_pedida(a) if a else None
        if a and not dia:
            aviso = f"No entendí la fecha «{a}»: van los próximos {DIAS_SESIONES} días."
    if opciones:
        botones = [_boton(n.replace("Comisión de ", ""), f"/comisiones {' '.join(_distintivas(n, opciones))}") for n in opciones[:8]]
        return Respuesta(f.armar("🤔 <b>¿Qué comisión?</b>", "\n".join(f"• {f.e(n)}" for n in opciones[:8]),
                                 f.pie("Toque una o escriba más palabras del nombre.")), botones=_botones(*botones))
    desde, hasta = (dia, dia) if dia else (hoy(), hoy() + timedelta(days=DIAS_SESIONES))
    agenda = contrato("agenda.v1", _AGENDA)
    ocs = []
    for tipo in tipos:
        ocs.extend(await agenda.agenda_entre(desde.isoformat(), hasta.isoformat(), tipo))
    if filtro:
        ocs = [o for o in ocs if _contiene(filtro, f"{o.get('titulo') or ''} {o.get('lugar') or ''}")]
    ocs.sort(key=lambda o: str(o.get("inicio") or ""))
    rango = f"{_DIAS[desde.weekday()]} {desde:%d/%m/%Y}" if dia else f"Del {desde:%d/%m} al {hasta:%d/%m/%Y}"
    sub = " · ".join(x for x in (nombre.replace("Comisión de ", ""), rango, _plural(len(ocs), "sesión", "sesiones") if ocs else "") if x)
    if not ocs:
        return Respuesta(f.armar(f.encabezado(emoji, titulo, sub), f.pie(aviso) if aviso else "", f.nada(vacio)))
    por_dia: dict[date, list[dict]] = {}
    for o in ocs:
        por_dia.setdefault(_fecha_de(o.get("inicio")) or desde, []).append(o)
    bloques = [f.grupo("📅", f"{_DIAS[d.weekday()]} {d:%d/%m}", None, [_linea_actividad(o) for o in lista])
               for d, lista in sorted(por_dia.items())]
    return Respuesta(
        f.armar(f.encabezado(emoji, titulo, sub), f.pie(aviso) if aviso else "", *bloques,
                f.pie("El orden del día de cada sesión no está en Qillqa: véalo en la citación.")),
        botones=_botones(*(_boton(f"{f.hora(o.get('inicio'))} {o.get('titulo') or ''}".strip(), f"/evento {o['id']}")
                           for o in ocs[:4] if o.get("id") is not None)))


# Una fecha dicha en la frase: «hoy», «mañana», «pasado mañana», «12/11» (sobre el texto sin tildes; la «ñ» se queda).
# Va primero en `frases`: con los mismos puntos, gana la primera de la orden, y esta trae la fecha.
_FECHA_EN_FRASE = r"(?:de|del|para|el|la)\s+)*(?P<arg>hoy|pasado (?:mañana|manana)|mañana|manana|\d{1,2}/\d{1,2}(?:/\d{2,4})?)\b"


@orden("pleno", "agenda", "Sesiones del Pleno", ejemplo="12/11",
       frases=(r"\b(?:(?:cuando )?hay )?(?:sesion(?:es)? del )?pleno\s+(?:" + _FECHA_EN_FRASE,
               "sesiones del pleno", "cuando hay pleno", "pleno"))
async def _pleno(args: str, ctx: Contexto):
    return await _sesiones(ctx, args, ("pleno",), "Sesiones del Pleno", "🏛️",
                           "No hay sesiones del Pleno en la Agenda para esos días.", por_comision=False)


# Sin la palabra suelta «comisiones» como frase: con el ejemplo, todo lo que sobra («proyectos en comisión») pasaría
# como nombre de comisión. «comisiones» sola llega igual, porque es el nombre de la orden.
@orden("comisiones", "agenda", "Sesiones de comisión", ejemplo="salud",
       alias=("comision",),
       frases=(r"\b(?:sesion(?:es)? de )?comision(?:es)?\s+(?:" + _FECHA_EN_FRASE,
               r"\bsesiones de la comision de\s+(?P<arg>.+)", "sesiones de comision"))
async def _comisiones(args: str, ctx: Contexto):
    return await _sesiones(ctx, args, ("comision",), "Sesiones de comisión", "👥",
                           "No hay sesiones de comisión en la Agenda para esos días.", por_comision=True)


@orden("sesiones", "legislativo", "Sesiones del Pleno y comisiones", ejemplo="12/11", menu=False,
       temas=_SESIONES, frases=("proximas sesiones", "sesiones de la semana"))
async def _sesiones_orden(args: str, ctx: Contexto):
    if ctx.tema == "pleno":
        return await _pleno(args, ctx)
    if ctx.tema == "comisiones" or ctx.tema.startswith("comision:"):
        return await _comisiones(args, ctx)
    return await _sesiones(ctx, args, ("pleno", "comision"), "Sesiones del Congreso", "🏛️",
                           "No hay sesiones del Pleno ni de comisión en la Agenda para esos días.", por_comision=False)
