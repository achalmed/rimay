"""Las órdenes de Presupuesto y datos (2026-11-10): las cifras del Observatorio, la inversión pública por CUI y los
documentos presupuestales que llegaron al despacho. Viven en los temas `analisis-presupuestal`, `inversion-cui` y
`observatorio`. Todas consultan: ninguna escribe.

Todo llega por contrato, sin importar a Qillqa ni a otro módulo:

- «observatorio.v1» (Qhawana): `temas`, `buscar_indicador`, `indicador`, `resumen`, `grafico` (el PNG de una serie) y
  `video` (la ruta de un MP4 de diez segundos con la serie que se dibuja; un Qhawana sin actualizar no lo trae y se dice;
  `/video_indicador`, y `/video <palabras>` por `/medio` de la Mediateca, que es el dueño de «/video <número>»).
  Sus datos los entrega datafw y llegan hasta el departamento: de provincias y distritos no hay fuente, y se dice;
- «recibidos.v1» (Punku): `casos` (las fichas de caso de tipo proyecto de inversión, con los datos del MEF que se
  consultaron y su fecha), `listar` (los recibidos por su CUI o por su materia presupuestal), `acciones_pendientes` y
  `consolidado("casos")` (los documentos vinculados a cada caso).

Se muestra solo lo que la fuente trae, con su fecha: un monto que el MEF no dio queda sin decir, nunca en cero. Las
fichas de caso son los proyectos que sigue el despacho, no toda la inversión de un distrito: cada lista lo dice.
"""

from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal

from tiqsi import apa

from rimay import ordenes_formato as f
from rimay.intenciones import plano
from rimay.ordenes_extra import _reserva as reserva
from rimay.ordenes import (Adjunto, Boton, Confirmar, Contexto, ModuloAusente, Respuesta, buscador, capacidad, contrato,
                           modulo, orden)

_OBS = "El Observatorio"
_MESA = "La Mesa de Partes"

# Los temas del grupo (claves de `chat.ORDEN_TEMAS`).
T_PRESUPUESTO = "analisis-presupuestal"
T_INVERSION = "inversion-cui"
T_OBSERVATORIO = "observatorio"
TEMAS = (T_PRESUPUESTO, T_INVERSION, T_OBSERVATORIO)
# Los de la Mesa de Partes, donde /cui ya vivía.
_TEMAS_MESA = ("recibidos", "recibidos-region", "recibidos-fisico", "recibidos-congreso", "recibidos-atendidos",
               "atendidos-agendados", "atendidos-conocimiento")

TIPO_CUI = "proyecto_inversion"                                   # el tipo de caso cuya clave es el CUI (tipología de Punku)
MATERIAS_PRESUPUESTO = ("presupuestal", "ejecucion_presupuestal")  # las materias presupuestales de la tipología
POR_LISTA = 10
MAX_COMPARAR = 30
MAX_SERIE = 30
MIN_VIDEO = 3                                                     # puntos que pide un video (`qhawana/video.py`)
PERU = "00"
SIN_NIVEL_MENOR = ("El Observatorio llega hasta el departamento: de provincias y distritos no hay fuente. "
                   "Los proyectos con ficha de caso por lugar: /inversiones <provincia o distrito>.")
NOTA_FICHAS = "Son los proyectos con ficha de caso en Qillqa (los que sigue el despacho), no toda la inversión del lugar."
NIVELES = (("todos", "Todos los niveles"), ("nacional", "Gobierno nacional"), ("regional", "Gobiernos regionales"),
           ("local", "Gobiernos locales"))
_SEMAFORO = {"verde": "🟢", "ambar": "🟠", "amarillo": "🟡", "rojo": "🔴"}
_ESTADO_CASO = {"abierto": "Abierto", "en_seguimiento": "En seguimiento", "cerrado": "Cerrado"}

modulo("datos", "📊", "Presupuesto y datos",
       "Las cifras del Observatorio, la inversión pública por CUI y los documentos presupuestales, con su fuente y su fecha.")


# --- lo común ---------------------------------------------------------------------------------------------------------

def _obs():
    return contrato("observatorio.v1", _OBS)


def _mesa():
    return contrato("recibidos.v1", _MESA)


def _funcion(c, nombre: str, legible: str):
    """La función del contrato o `CapacidadAusente` si esta instalación aún no la ofrece (un módulo sin actualizar)."""
    return capacidad(c, nombre, legible)


def _enlace(ctx: Contexto, ruta: str, texto: str = "Abrir en Qillqa") -> str:
    return f'↗️ <a href="{f.e(ctx.base + ruta)}">{f.e(texto)}</a>' if ctx.base and ruta else ""


def etiquetas_distintas(items: list[dict], largo: int = 24) -> list[str]:
    """El texto de cada botón de una elección de indicadores (2026-11-12: «/grafico pbi» daba dos «PBI a precios
    constantes» iguales). Si dos nombres coinciden, se les suma lo primero que los distingue: el tema, la fuente, la
    unidad o, al final, la clave. Pura."""
    nombres = [str(x.get("nombre") or x.get("clave") or "") for x in items]
    salida = []
    for x, n in zip(items, nombres):
        if nombres.count(n) < 2:
            salida.append(f.corto(n, largo))
            continue
        iguales = [y for y, m in zip(items, nombres) if m == n]
        distingue = next((str(x.get(k) or "") for k in ("tema_titulo", "fuente", "unidad", "clave")
                          if len({str(y.get(k) or "") for y in iguales}) == len(iguales)), str(x.get("clave") or ""))
        distingue = f.corto(distingue, largo // 2)
        salida.append(f.corto(f"{f.corto(n, largo - len(distingue) - 3)} · {distingue}", largo))
    return salida


def _boton(etiqueta: str, orden_: str) -> list[Boton]:
    """Un botón si su orden cabe (60 bytes); si no, ninguno."""
    return [Boton(etiqueta[:24], orden_)] if len(orden_.encode()) <= 60 else []


def cifra(v, dec: int = 1) -> str:
    """La cifra como la escribe el Observatorio (coma de miles, punto decimal; un decimal como mucho desde mil)."""
    if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v or v in (float("inf"), float("-inf")):
        return ""
    try:
        dec = int(dec)
    except (TypeError, ValueError):
        dec = 1
    d = max(0, min(4, min(dec, 1) if abs(v) >= 1000 else dec))
    return format(Decimal(repr(v)).quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP), ",f")


def _partir(args: str, claves: tuple[str, ...]) -> tuple[str, dict[str, str]]:
    """«anemia 05 componente=Urbano» → ("anemia 05", {"componente": "Urbano"}): cada «clave=valor» llega hasta la clave
    siguiente o el final."""
    texto = args or ""
    marcas = [m for m in re.finditer(r"(?<!\S)(\w+)=", texto) if plano(m.group(1)) in claves]
    if not marcas:
        return " ".join(texto.split()), {}
    dichos = {}
    for i, m in enumerate(marcas):
        fin = marcas[i + 1].start() if i + 1 < len(marcas) else len(texto)
        dichos[plano(m.group(1))] = " ".join(texto[m.end():fin].split())
    return " ".join(texto[:marcas[0].start()].split()), dichos


def _es_clave(token: str) -> bool:
    """¿Es la clave de un indicador del Observatorio («ve741135e9e»)? Una palabra con letras y cifras, sin espacios."""
    return bool(re.fullmatch(r"[a-z][a-z0-9_-]{4,}", token or "")) and any(c.isdigit() for c in token)


def _anio(texto: str) -> tuple[str, str]:
    """(el año de cuatro cifras que la persona dijo, el resto del texto)."""
    m = re.search(r"(?<!\d)((?:19|20)\d{2})(?!\d)", texto or "")
    if not m:
        return "", " ".join((texto or "").split())
    return m.group(1), " ".join((texto[:m.start()] + " " + texto[m.end():]).split())


def _sin_relleno(texto: str) -> str:
    """Quita las palabras sueltas del principio y del final («de la», «el») que deja una frase."""
    palabras = (texto or "").split()
    vacias = {"de", "del", "la", "el", "los", "las", "en", "y"}
    while palabras and plano(palabras[0]) in vacias:
        palabras.pop(0)
    while palabras and plano(palabras[-1]) in vacias:
        palabras.pop()
    return " ".join(palabras)


# --- Observatorio: lo que se muestra -----------------------------------------------------------------------------------

# «Cálculo propio sobre microdatos INEI (ENAHO 2024)» es cómo se trabajó el dato, no su fuente: en el chat se dice solo
# la institución (2026-11-10, Edison: «no decir nuestros procedimientos internos»).
_PROPIO = re.compile(r"^\s*(?:c[aá]lculo|elaboraci[oó]n|estimaci[oó]n)\s+propi[ao]\s*(?:(?:sobre|con|a\s+partir\s+de|de)\s+)?"
                     r"(?:(?:los\s+)?microdatos\s+(?:del?\s+)?)?", re.IGNORECASE)


def _fuente(texto) -> str:
    """La institución de una fuente con su nombre (no la sigla, 2026-11-16), sin el «cálculo propio sobre…»."""
    t = _PROPIO.sub("", str(texto or "")).strip(" ,;·")
    t = apa._autor(t) if t else ""
    return t[:1].upper() + t[1:] if t else ""


def _apa(x: dict) -> str:
    """La referencia APA 7 de un indicador del Observatorio (la fuente del paquete, su URL y el año del estudio), con el
    título marcado para la cursiva: la misma regla que la web (`citaApa`) y las imágenes."""
    fuente = x.get("cita") or x.get("publicacion") or x.get("fuente") or ""
    if not fuente:
        return ""
    anio = str((x.get("estudio") or {}).get("fecha") or "")[:4] or None
    p = apa.partes(_PROPIO.sub("", str(fuente)).strip(" ,;·"), x.get("url") or "", anio)
    if not p.get("autor") and x.get("fuente"):   # la cita sin autor: la institución del indicador lo es
        p["autor"] = _fuente(x.get("fuente"))
    return apa.texto(p, apa.CURSIVA)


def _fuentes(lista) -> str:
    """Las fuentes de una lista, limpias y sin repetir, en su orden."""
    vistas: list[str] = []
    for x in lista or []:
        if (t := _fuente(x)) and t.lower() not in {v.lower() for v in vistas}:
            vistas.append(t)
    return ", ".join(vistas)


def _linea_item(x: dict, con_tema: bool = False) -> str:
    """Una cifra del Observatorio en dos líneas: el nombre y, debajo, la cifra con su periodo, lugar y fuente."""
    valor = f"{x.get('valor_texto')} {x.get('unidad') or ''}".strip() if x.get("valor_texto") else "sin cifra"
    detalle = " · ".join(q for q in (valor, str(x.get("periodo") or ""), x.get("territorio_nombre") or "",
                                     _fuente(x.get("fuente")), x.get("tema_titulo") if con_tema else "") if q)
    return f.fila("", f.corto(x.get("nombre"), 90), detalle, negrita=True)


def _tema_de(temas: list[dict], texto: str) -> tuple[dict | None, str]:
    """(el tema que nombra el texto, lo que queda): «pobreza cusco» → (pobreza, «cusco»)."""
    t = " ".join((texto or "").split())
    p = plano(t)
    if not p:
        return None, ""
    for tema in temas:
        for nombre in {plano(tema.get("clave") or ""), plano(tema.get("titulo") or "")} - {""}:
            if p == nombre:
                return tema, ""
            if p.startswith(nombre + " "):
                return tema, t[len(nombre) + 1:].strip()
            if p.endswith(" " + nombre):
                return tema, t[:-len(nombre) - 1].strip()
    return None, t


def _foto_html(foto: dict | None, resaltar: str = "") -> str:
    """La ejecución del presupuesto que trae el Observatorio: el avance por nivel de gobierno y, si se pide, el de un
    departamento con su puesto."""
    if not foto:
        return ""
    corte = f"al {f.fecha(foto['corte'])}" if foto.get("corte") else f"de {foto.get('anio')}"
    niveles = foto.get("niveles") or {}
    lineas = [f.campo(nombre, f"{cifra(niveles[k]['avance'])} %", "•") for k, nombre in NIVELES
              if (niveles.get(k) or {}).get("avance") is not None]
    todos = niveles.get("todos") or {}
    if todos.get("pim") is not None:
        lineas.append(f.campo("PIM de todos los niveles", f"S/ {cifra(todos['pim'], 0)} millones", "•"))
    if todos.get("dev") is not None:
        lineas.append(f.campo("Devengado de todos los niveles", f"S/ {cifra(todos['dev'], 0)} millones", "•"))
    deps = foto.get("departamentos") or {}
    if resaltar:
        clave = next((k for k, d in deps.items() if plano(d.get("n") or "") == plano(resaltar)), None)
        if clave:
            orden_ = sorted(deps, key=lambda k: -deps[k]["avance"])
            lineas.append(f"📍 <b>{f.e(deps[clave]['n'])}:</b> {f.e(cifra(deps[clave]['avance']))} %, "
                          f"puesto {orden_.index(clave) + 1} de {len(orden_)} departamentos")
    return f.armar(f.seccion(f"Ejecución del presupuesto {foto.get('anio')} ({corte}, devengado sobre PIM)", lineas),
                   f.referencia(foto.get("cita_imagen") or foto.get("cita") or apa.referencia(foto.get("fuente") or "MEF")))


def _departamento_de(foto: dict | None, texto: str) -> str:
    """El nombre del departamento que el texto nombra entero, si la foto de la ejecución lo trae."""
    p = plano(texto or "").strip()
    for d in ((foto or {}).get("departamentos") or {}).values():
        if p and plano(d.get("n") or "") == p:
            return d["n"]
    return ""


async def _departamento_del_observatorio(texto: str) -> str:
    """El departamento que el texto nombra entero, de la lista del Observatorio («observatorio.v1».departamentos,
    2026-11-12); "" si no lo nombra, si el Observatorio no está o si aún no la ofrece."""
    from rimay.ordenes import tiene

    p = plano(texto or "").strip()
    if not p:
        return ""
    try:
        o = _obs()
        lista = list(await o.departamentos()) if tiene(o, "departamentos") else []
    except (ModuloAusente, ValueError):
        return ""
    return next((d["nombre"] for d in lista if plano(d.get("nombre") or "") == p), "")


def _ficha_html(x: dict, ctx: Contexto, nota: str = "") -> str:
    nombre = x.get("nombre") or x.get("clave")
    if x.get("componente"):
        nombre += f": {x['componente']}"
    valor = f"{x.get('valor_texto')} {x.get('unidad') or ''}".strip() if x.get("valor_texto") else "sin cifra"
    corte = x.get("corte") or {}
    ultima = [f.campo(x.get("territorio_nombre") or "Perú", f"{valor} ({x.get('periodo')})" if x.get("periodo") else valor, "📍"),
              f.campo("Dato preliminar al", f.fecha(corte.get("fecha")), "⏳") if corte.get("fecha") else "",
              f"    <i>{f.e(f.corto(corte.get('nota'), 160))}</i>" if corte.get("nota") else ""]
    n = len(x.get("serie") or [])
    serie = [f.campo("Periodo", f"{x.get('desde')} a {x.get('hasta')} · {n} dato{'s' if n != 1 else ''}", "•") if n else "",
             f.campo("Frecuencia", x.get("frecuencia"), "•"),
             f.campo("Otras curvas", f.corto(", ".join(c for c in x.get("componentes") or [] if c != x.get("componente")), 160), "•")
             if len(x.get("componentes") or []) > 1 else "",
             f.cifra("Territorios con datos", len(x.get("territorios") or []), "•")]
    estudio = x.get("estudio") or {}
    titulo_estudio = " · ".join(q for q in (estudio.get("titulo"), f"versión {estudio['version']}" if estudio.get("version") else "",
                                            f.fecha(estudio.get("fecha"))) if q)
    # La fuente, en una sola referencia APA 7 entera (2026-11-16): antes, institución, cita, publicación y dirección
    # sueltas y recortadas.
    fuente = [f.referencia(_apa(x)),
              f.campo("Estudio", titulo_estudio, "•"),
              f.campo("Método", f.corto(x.get("metodo"), 220), "•"),
              f.campo("Nota", f.corto(x.get("nota"), 220), "•")]
    return f.armar(
        f.encabezado("📊", "Observatorio · Indicador", x.get("tema_titulo") or ""),
        f"<b>{f.e(nombre)}</b>",
        f"ℹ️ {f.e(nota)}" if nota else "",
        f.seccion("Última cifra", ultima),
        f.seccion("Serie", serie),
        f.seccion("Fuente", fuente),
        _enlace(ctx, x.get("enlace") or "", "Abrir en el Observatorio"),
        f.pie(f"Clave: {x.get('clave')}"),
    )


def _botones_indicador(x: dict, sin: str = "") -> list[Boton]:
    terr = "" if x.get("territorio") in ("", PERU, None) else f" {x['territorio']}"
    botones = []
    if sin != "serie":
        botones += _boton("📈 Serie", f"/serie {x['clave']}{terr}")
    if sin != "grafico":
        botones += _boton("🖼️ Gráfico", f"/grafico {x['clave']}{terr}")
    if sin != "video" and len(x.get("serie") or []) >= MIN_VIDEO:
        botones += _boton("🎬 Video", f"/video_indicador {x['clave']}{terr}")
    if sin != "indicador":
        botones += _boton("📊 Ficha", f"/indicador {x['clave']}{terr}")
    if sin != "comparar" and sum(1 for t in x.get("territorios") or [] if t.get("grupo") == "departamento") > 1:
        botones += _boton("🗺️ Por departamento", f"/comparar {x['clave']} entre departamentos")
    return botones


async def _resolver(c, libre: str, orden_: str, resto_orden: str = ""):
    """El indicador que la persona pidió: (clave, territorio, nota) o, si hay varios o ninguno, la `Respuesta` que lo dice.
    Una clave va directa («ve741135e9e 05»); un nombre se busca y, si casa más de uno, se ofrecen como botones."""
    palabras = libre.split()
    if not palabras:
        return Respuesta(f.uso(f"/{orden_}", "anemia cusco", "Diga qué indicador: una palabra de su nombre o su clave."))
    if _es_clave(palabras[0]):
        return palabras[0], " ".join(palabras[1:]), ""
    r = await c.buscar_indicador(libre, limite=6)
    items = list(r.get("items") or [])
    total = int(r.get("total") or 0)
    if not items:
        return Respuesta(f.armar(f.encabezado("📊", "Observatorio"),
                                 f.nada(f"El Observatorio no tiene indicadores con «{libre}». Pruebe con otra palabra."),
                                 f.pie("Los temas y sus cifras: /indicadores")))
    if total == 1:
        x = items[0]
        pedido = r.get("territorio") or ""
        if pedido and x.get("territorio") and x["territorio"] != pedido:
            return x["clave"], x["territorio"], f"No tiene datos de {r.get('territorio_nombre')}: se muestra {x.get('territorio_nombre')}."
        return x["clave"], pedido, ""
    terr = f" {r['territorio']}" if r.get("territorio") else ""
    botones = []
    for x, etiqueta in zip(items, etiquetas_distintas(items)):
        botones += _boton(etiqueta, f"/{orden_} {x['clave']}{terr}{resto_orden}")
    return Respuesta(f.armar(f.encabezado("🔎", f"Observatorio · «{f.corto(libre, 40)}»",
                                          f"{total} indicador{'es' if total != 1 else ''}"),
                             "\n".join(_linea_item(x, con_tema=True) for x in items),
                             f"<i>    … y {total - len(items)} más</i>" if total > len(items) else "",
                             f.pie("Toque uno, o afine con más palabras. Cada uno tiene su clave: "
                                   + ", ".join(x["clave"] for x in items[:3]) + "…")),
                     botones=botones)


async def _destacadas(c, ctx: Contexto, tema: dict, territorio: str = "") -> Respuesta:
    """Las cifras destacadas de un tema (las de la portada del Observatorio), en el Perú o en un territorio."""
    r = await c.resumen(territorio)
    t = next((x for x in r.get("temas") or [] if x.get("clave") == tema.get("clave")), None) or tema
    lineas = [_linea_item(x) for x in t.get("destacadas") or []]
    donde = r.get("territorio_nombre") or "Perú"
    return Respuesta(
        f.armar(f.encabezado("📊", f"Observatorio · {t.get('titulo')}", f"{donde} · datos al {f.fecha(r.get('generado'))}"),
                f.e(f.corto(t.get("descripcion"), 200)) if t.get("descripcion") else "",
                f.seccion("Cifras destacadas", lineas) or f.nada("Este tema no tiene cifras destacadas."),
                f.cifra("Indicadores del tema", t.get("indicadores"), "📚"),
                # Las instituciones del tema con su nombre, enteras (2026-11-16): no son una referencia (no traen título ni
                # año); la referencia APA de cada cifra va en su ficha (/indicador).
                f.campo("Instituciones", _fuentes(t.get("fuentes")), "🏛️"),
                _enlace(ctx, t.get("enlace") or "", "Abrir el tema en el Observatorio"),
                f.pie(f"Para buscar uno: /indicadores <palabras> · la ficha: /indicador <palabras>")),
        botones=[b for x in (t.get("destacadas") or [])[:6]
                 for b in _boton(f.corto(x.get("nombre"), 24),
                                 f"/indicador {x['clave']}" + ("" if x.get("territorio") in ("", PERU) else f" {x['territorio']}"))])


# --- Observatorio: las órdenes -----------------------------------------------------------------------------------------

@orden("observatorio", "datos", "Cifras del Observatorio", ejemplo="Cusco",
       temas=(T_OBSERVATORIO, T_PRESUPUESTO),
       frases=("observatorio", "cifras del observatorio", "datos del observatorio"))
async def _observatorio(args: str, ctx: Contexto):
    c = _obs()
    pedido = _sin_relleno(args)
    if pedido:
        tema, resto = _tema_de(await c.temas(), pedido)
        if tema is not None:
            return await _destacadas(c, ctx, tema, resto)
        if re.search(r"\b(provincias?|distritos?)\b", plano(pedido)):
            raise ValueError(SIN_NIVEL_MENOR)
    r = await c.resumen(pedido)
    bloques = []
    for t in r.get("temas") or []:
        lineas = [_linea_item(x) for x in (t.get("destacadas") or [])[:2]]
        n = t.get("indicadores") or 0
        bloques.append(f.grupo("▸", f"{t.get('titulo') or t.get('clave')} · {n} indicador{'es' if n != 1 else ''}", None, lineas))
    donde = r.get("territorio_nombre") or "Perú"
    foto = _foto_html(r.get("presupuesto"), donde if pedido else "")
    return Respuesta(
        f.armar(f.encabezado("📊", "Observatorio", f"{donde} · datos al {f.fecha(r.get('generado'))}"),
                f.tabla([("📚", "Indicadores", r.get("variables")), ("📈", "Series", r.get("indicadores")),
                         ("🧪", "Estudios", r.get("estudios"))]),
                *bloques, foto,
                _enlace(ctx, r.get("enlace") or "", "Abrir el Observatorio"),
                f.pie("Un tema: /indicadores <tema> · una cifra: /indicador <palabras> · los datos llegan hasta el departamento.")),
        botones=[b for t in (r.get("temas") or [])[:8]
                 for b in _boton(t.get("titulo") or t.get("clave"), f"/indicadores {t.get('clave')}"
                                 + (f" {r['territorio']}" if pedido and r.get("territorio") not in ("", PERU) else ""))])


@orden("indicadores", "datos", "Indicadores del Observatorio",
       ejemplo="pobreza", temas=(T_OBSERVATORIO,),
       frases=(r"^(?:los\s+)?indicadores\s+(?:del?\s+(?:la\s+|el\s+)?)?(?P<arg>.+)", "indicadores del observatorio"))
async def _indicadores(args: str, ctx: Contexto):
    c = _obs()
    pedido = _sin_relleno(args)
    temas = await c.temas()
    if not pedido:
        lineas = [f.fila("", t.get("titulo") or t.get("clave"),
                         f"{t.get('indicadores', 0)} indicadores",   # las fuentes, en APA, en la ficha del tema (2026-11-16)
                         negrita=True) for t in temas]
        return Respuesta(f.armar(f.encabezado("📊", "Observatorio · Temas"), "\n".join(lineas) or f.nada("El Observatorio no tiene temas."),
                                 f.pie("Las cifras de un tema: /indicadores <tema> · buscar: /indicadores <palabras>")),
                         botones=[b for t in temas[:8] for b in _boton(t.get("titulo") or t.get("clave"), f"/indicadores {t.get('clave')}")])
    tema, resto = _tema_de(temas, pedido)
    if tema is not None:
        return await _destacadas(c, ctx, tema, resto)
    r = await c.buscar_indicador(pedido, limite=POR_LISTA)
    items, total = list(r.get("items") or []), int(r.get("total") or 0)
    if not items:
        return f.armar(f.encabezado("📊", "Observatorio"), f.nada(f"El Observatorio no tiene indicadores con «{pedido}»."),
                       f.pie("Los temas: /indicadores"))
    terr = f" {r['territorio']}" if r.get("territorio") else ""
    return Respuesta(f.armar(f.encabezado("🔎", f"Observatorio · «{f.corto(pedido, 40)}»",
                                          f"{total} indicador{'es' if total != 1 else ''}"
                                          + (f" · {r.get('territorio_nombre')}" if r.get("territorio_nombre") else "")),
                             "\n".join(_linea_item(x, con_tema=True) for x in items),
                             f"<i>    … y {total - len(items)} más: afine con otra palabra</i>" if total > len(items) else "",
                             f.pie("La ficha de uno: toque su botón o /indicador <clave>")),
                     botones=[b for x in items[:8] for b in _boton(f.corto(x.get("nombre"), 24), f"/indicador {x['clave']}{terr}")])


@orden("indicador", "datos", "Ficha de un indicador", ejemplo="anemia cusco",
       temas=(T_OBSERVATORIO, T_PRESUPUESTO),
       frases=(r"^(?:el\s+)?indicador\s+(?:del?\s+(?:la\s+|el\s+|los\s+|las\s+)?)?(?P<arg>.+)",))
async def _indicador(args: str, ctx: Contexto):
    c = _obs()
    libre, dichos = _partir(args, ("componente",))
    libre = _sin_relleno(libre)
    if libre and not _es_clave(libre.split()[0]):
        tema, resto = _tema_de(await c.temas(), libre)
        if tema is not None and not resto:
            return await _destacadas(c, ctx, tema)
    hallado = await _resolver(c, libre, "indicador")
    if isinstance(hallado, Respuesta):
        return hallado
    clave, territorio, nota = hallado
    x = await c.indicador(clave, territorio, dichos.get("componente", ""))
    return Respuesta(_ficha_html(x, ctx, nota), botones=_botones_indicador(x, sin="indicador"))


def _en_periodo(periodo: str, desde: str, hasta: str) -> bool:
    anio = str(periodo or "")[:4]
    if not anio.isdigit():
        return True
    return (not desde or anio >= desde) and (not hasta or anio <= hasta)


@orden("serie", "datos", "Serie de un indicador",
       ejemplo="anemia cusco desde=2015", menu=False, temas=(T_OBSERVATORIO,),
       frases=(r"^(?:la\s+)?serie\s+(?:historica\s+)?(?:del?\s+(?:la\s+|el\s+|los\s+|las\s+)?)?(?P<arg>.+)",))
async def _serie(args: str, ctx: Contexto):
    c = _obs()
    libre, dichos = _partir(args, ("componente", "desde", "hasta"))
    m = re.search(r"(?<!\d)((?:19|20)\d{2})\s*(?:-|a|al|hasta)\s*((?:19|20)\d{2})(?!\d)", libre)
    desde, hasta = dichos.get("desde", "")[:4], dichos.get("hasta", "")[:4]
    if m:
        desde, hasta = m.group(1), m.group(2)
        libre = " ".join((libre[:m.start()] + " " + libre[m.end():]).split())
    for valor in (desde, hasta):
        if valor and not re.fullmatch(r"(?:19|20)\d{2}", valor):
            raise ValueError(f"«{valor}» no es un año: el tramo va como desde=2015 hasta=2024.")
    hallado = await _resolver(c, _sin_relleno(libre), "serie")
    if isinstance(hallado, Respuesta):
        return hallado
    clave, territorio, nota = hallado
    x = await c.indicador(clave, territorio, dichos.get("componente", ""))
    puntos = [p for p in x.get("serie") or [] if _en_periodo(p.get("periodo"), desde, hasta)]
    if not puntos:
        return f.armar(f.encabezado("📈", "Observatorio · Serie"), f"<b>{f.e(x.get('nombre'))}</b>",
                       f.nada("No hay datos en ese tramo." if (desde or hasta) else "Este indicador no tiene serie."))
    antes = max(0, len(puntos) - MAX_SERIE)
    dec = x.get("decimales", 1)
    tabla = f.tabla([("", str(p.get("periodo")), cifra(p.get("valor"), dec)) for p in puntos[antes:]])
    nombre = (x.get("nombre") or clave) + (f": {x['componente']}" if x.get("componente") else "")
    corte = x.get("corte") or {}
    return Respuesta(
        f.armar(f.encabezado("📈", "Observatorio · Serie", " · ".join(q for q in (x.get("territorio_nombre"), x.get("unidad")) if q)),
                f"<b>{f.e(nombre)}</b>",
                f"ℹ️ {f.e(nota)}" if nota else "",
                tabla,
                f"<i>    … y {antes} periodos anteriores (/serie {f.e(clave)} desde=…)</i>" if antes else "",
                f.campo("Dato preliminar al", f.fecha(corte.get("fecha")), "⏳") if corte.get("fecha") else "",
                f.referencia(_apa(x)),
                _enlace(ctx, x.get("enlace") or "", "Abrir en el Observatorio")),
        botones=_botones_indicador(x, sin="serie"))


@orden("grafico", "datos", "Gráfico de un indicador", ejemplo="anemia cusco",
       temas=(T_OBSERVATORIO,), alias=("grafica",),
       frases=(r"^(?:el\s+|un\s+)?grafic[oa]\s+(?:del?\s+(?:la\s+|el\s+|los\s+|las\s+)?)?(?P<arg>.+)",))
async def _grafico(args: str, ctx: Contexto):
    c = _obs()
    libre, dichos = _partir(args, ("componente",))
    hallado = await _resolver(c, _sin_relleno(libre), "grafico")
    if isinstance(hallado, Respuesta):
        return hallado
    clave, territorio, nota = hallado
    componente = dichos.get("componente", "")
    x = await c.indicador(clave, territorio, componente)
    png = await c.grafico(clave, territorio, componente)
    nombre = (x.get("nombre") or clave) + (f": {x['componente']}" if x.get("componente") else "")
    texto = f.armar(f.encabezado("🖼️", "Observatorio · Gráfico"), f"<b>{f.e(nombre)}</b>",
                    f"ℹ️ {f.e(nota)}" if nota else "",
                    f.e(" · ".join(q for q in (x.get("territorio_nombre"), x.get("unidad"),
                                               f"{x.get('desde')} a {x.get('hasta')}" if x.get("desde") else "") if q)),
                    f.referencia(_apa(x)))
    if not png:
        return Respuesta(f.armar(texto, f.nada("No se pudo dibujar: la serie tiene menos de dos datos o este servidor no "
                                               "tiene con qué dibujar. Los datos, en la serie.")),
                         botones=_botones_indicador(x, sin="grafico"))
    return Respuesta(texto, adjuntos=[Adjunto(f"{clave}.png", contenido=png, tipo="image/png")],
                     botones=_botones_indicador(x, sin="grafico"))


@orden("video_indicador", "datos", "Video corto de un indicador", ejemplo="pobreza ayacucho",
       temas=TEMAS,
       frases=(r"^(?:el\s+|un\s+)?video\s+(?:corto\s+)?(?:del?\s+)?(?:(?:la\s+)?serie|(?:el\s+)?indicador)\s+"
               r"(?:del?\s+(?:la\s+|el\s+|los\s+|las\s+)?)?(?P<arg>.+)",))
async def _video(args: str, ctx: Contexto):
    """Diez segundos de la serie de un indicador (2026-11-10, Edison: «videos bien cortitos… muy ejecutivo y elegante para
    el despacho»): una línea y el MP4 que arma el Observatorio. Si la serie es corta o el servidor no tiene ffmpeg, se dice.
    «/video» es alias de «/medio» (la Mediateca, por número): con palabras y sin número, `/medio` lo pasa aquí."""
    c = _obs()
    hacer = _funcion(c, "video", "El video de un indicador")
    libre, dichos = _partir(args, ("componente",))
    hallado = await _resolver(c, _sin_relleno(libre), "video_indicador")
    if isinstance(hallado, Respuesta):
        return hallado
    clave, territorio, nota = hallado
    componente = dichos.get("componente", "")
    x = await c.indicador(clave, territorio, componente)
    nombre = (x.get("nombre") or clave) + (f": {x['componente']}" if x.get("componente") else "")
    donde = " · ".join(q for q in (x.get("territorio_nombre"),
                                   f"{x.get('desde')} a {x.get('hasta')}" if x.get("desde") else "") if q)
    linea = f"🎬 <b>{f.e(nombre)}</b>" + (f" · {f.e(donde)}" if donde else "")
    n = len(x.get("serie") or [])
    if n < MIN_VIDEO:
        return Respuesta(f.armar(linea, f.nada(f"La serie tiene {n} dato{'s' if n != 1 else ''}: un video pide al menos "
                                               f"{MIN_VIDEO}. Los datos, en la ficha.")),
                         botones=_botones_indicador(x, sin="video"))
    ruta = await hacer(clave, territorio, componente)
    if not ruta:
        return Respuesta(f.armar(linea, f.nada("Este servidor no tiene con qué armar videos (falta ffmpeg). "
                                               "El gráfico de la serie sí sale.")),
                         botones=_botones_indicador(x, sin="video"))
    return Respuesta(f.armar(linea, f"ℹ️ {f.e(nota)}" if nota else ""),
                     adjuntos=[Adjunto(f"{clave}.mp4", ruta=str(ruta), tipo="video/mp4")],
                     botones=_botones_indicador(x, sin="video"))


def _territorios_pedidos(texto: str) -> list[str]:
    """«Cusco, Puno y Junín» → ["Cusco", "Puno", "Junín"]."""
    partes = re.split(r"\s*(?:,|;|\s+y\s+|\s+e\s+)\s*", " ".join((texto or "").split()))
    return [p.strip() for p in partes if p.strip()]


@orden("comparar", "datos", "Comparar un indicador entre regiones",
       ejemplo="anemia entre Cusco, Puno y Junín", menu=False, temas=(T_OBSERVATORIO,),
       frases=(r"^compar(?:a|ar|e)\s+(?:el\s+|la\s+|los\s+|las\s+)?(?P<arg>.+)",))
async def _comparar(args: str, ctx: Contexto):
    c = _obs()
    texto = " ".join((args or "").split())
    if re.search(r"\b(provincias?|distritos?)\b", plano(texto)):
        if "inversion" not in plano(texto):
            raise ValueError(SIN_NIVEL_MENOR)
        # «la inversión de los distritos de una provincia»: el Observatorio no llega ahí; sí las fichas de caso por lugar.
        r = await _inversiones(texto, ctx)
        if isinstance(r, str):   # faltó el lugar: el «cómo se usa» de /inversiones va tal cual
            return r
        r.texto = f.armar(f.nada("El Observatorio llega hasta el departamento: de provincias y distritos no hay cifras. "
                                 "Esto es lo que sigue el despacho, por lugar."), r.texto)
        return r
    m = re.search(r"\s+entre\s+", plano(texto))
    if m:
        cual, lista = texto[:m.start()], texto[m.end():]
    elif texto.split() and _es_clave(texto.split()[0]):
        cual, _, lista = texto.partition(" ")
    else:
        return f.uso("/comparar", "anemia entre Cusco, Puno y Junín",
                     "Diga el indicador y, después de «entre», los departamentos (o «departamentos» para todos).")
    lista = _sin_relleno(lista)
    hallado = await _resolver(c, _sin_relleno(cual), "comparar", f" entre {lista}")
    if isinstance(hallado, Respuesta):
        return hallado
    clave = hallado[0]
    base = await c.indicador(clave)
    if not lista or plano(lista) in ("departamentos", "todos", "todos los departamentos", "regiones"):
        pedidos = [t["clave"] for t in base.get("territorios") or [] if t.get("grupo") == "departamento"]
        if not pedidos:
            return f.nada(f"«{base.get('nombre')}» no tiene datos por departamento.")
    else:
        pedidos = _territorios_pedidos(lista)
    pedidos = pedidos[:MAX_COMPARAR]
    filas, faltan = [], []
    for t in pedidos:
        try:
            x = await c.indicador(clave, t, base.get("componente") or "")
        except ValueError as error:
            faltan.append(f"{t}: {error}")
            continue
        filas.append((x.get("territorio_nombre") or t, x.get("valor"), x.get("valor_texto") or "", str(x.get("periodo") or "")))
    if not filas:
        raise ValueError(f.corto("; ".join(faltan), 600) or "No hay con qué comparar.")
    filas.sort(key=lambda r: (r[1] is None, -(r[1] or 0)))
    periodos = {r[3] for r in filas}
    tabla = f.tabla([(f"{i}.", nombre, valor + ("" if len(periodos) == 1 else f" ({periodo})"))
                     for i, (nombre, _v, valor, periodo) in enumerate(filas, 1)])
    nombre = (base.get("nombre") or clave) + (f": {base['componente']}" if base.get("componente") else "")
    return Respuesta(
        f.armar(f.encabezado("🗺️", "Observatorio · Comparar",
                             " · ".join(q for q in (base.get("unidad"), next(iter(periodos)) if len(periodos) == 1 else "") if q)),
                f"<b>{f.e(nombre)}</b>", tabla,
                f.seccion("Sin dato", [f"• {f.e(f.corto(x, 160))}" for x in faltan[:6]]),
                f.pie("De mayor a menor"), f.referencia(_apa(base)),
                _enlace(ctx, base.get("enlace") or "", "Abrir en el Observatorio")),
        botones=_botones_indicador(base, sin="comparar"))


# --- Inversión pública y CUI (fichas de caso de Punku) -----------------------------------------------------------------

async def _casos_cui(estado: str = "abiertos", texto: str = "", limite: int = 5000) -> tuple[int, list[dict]]:
    filtros = {"tipo": TIPO_CUI, "estado": estado}
    if texto:
        filtros["texto"] = texto
    r = await _funcion(_mesa(), "casos", _MESA)(filtros, limite=limite)
    return int(r.get("total") or 0), list(r.get("items") or [])


def _monto(x: dict) -> str:
    d = x.get("datos") or {}
    if d.get("monto_inversion"):
        return f"{d['monto_inversion']} (MEF)"
    if d.get("monto_despacho"):
        return f"{d['monto_despacho']} (relación de la entidad)"
    return ""


def _fila_caso(x: dict) -> str:
    lugar = ", ".join(q for q in (x.get("distrito"), x.get("provincia")) if q)
    detalle = " · ".join(q for q in (
        lugar, f.corto(x.get("entidad") or (x.get("datos") or {}).get("unidad_ejecutora"), 40), _monto(x),
        f"📌 {x['n_pendientes']} pendiente{'s' if x['n_pendientes'] != 1 else ''}" if x.get("n_pendientes") else "",
        _SEMAFORO.get(str(x.get("semaforo") or "").lower(), ""),
        "cerrado" if x.get("estado") == "cerrado" else "") if q)
    return f.fila(x.get("clave") or "", f.corto(x.get("titulo") or (x.get("datos") or {}).get("nombre_proyecto") or "Sin título", 60),
                  detalle, 7)


def _lista_casos(titulo: str, subtitulo: str, items: list[dict], vacio: str, pie_: str = "") -> Respuesta:
    if not items:
        return Respuesta(f.armar(f.encabezado("🏗️", titulo, subtitulo), f.nada(vacio)))
    van = items[:POR_LISTA]
    return Respuesta(
        f.armar(f.encabezado("🏗️", titulo, f"{len(items)} proyecto{'s' if len(items) != 1 else ''}" + (f" · {subtitulo}" if subtitulo else "")),
                "\n".join(_fila_caso(x) for x in van),
                f"<i>    … y {len(items) - len(van)} más</i>" if len(items) > len(van) else "",
                f.pie(pie_ or NOTA_FICHAS)),
        botones=[b for x in van[:6] if x.get("clave") for b in _boton(f"CUI {x['clave']}", f"/cui {x['clave']}")])


def _estado_y_resto(texto: str) -> tuple[str, str]:
    """«Santa Rosa todos» → ("todos", "Santa Rosa"): por defecto, solo los abiertos."""
    palabras = (texto or "").split()
    if palabras and plano(palabras[-1]) in ("todos", "todas"):
        return "todos", " ".join(palabras[:-1])
    if palabras and plano(palabras[-1]) in ("cerrados", "cerrado"):
        return "cerrado", " ".join(palabras[:-1])
    return "abiertos", " ".join(palabras)


def _casa(valor: str, pedido: str, exacto: bool) -> bool:
    v, p = plano(valor or "").strip(), plano(pedido or "").strip()
    return bool(v and p) and (v == p if exacto else p in v)


async def _por_lugar(campo: str, pedido: str, estado: str) -> list[dict]:
    """Las fichas cuyo distrito (o provincia) es el pedido, sin tildes ni mayúsculas; si ninguna lo es entero, las que
    lo contienen."""
    _total, items = await _casos_cui(estado)
    iguales = [x for x in items if _casa(x.get(campo), pedido, True)]
    return iguales or ([x for x in items if _casa(x.get(campo), pedido, False)] if len(plano(pedido)) >= 3 else [])


async def _por_entidad(pedido: str, estado: str) -> list[dict]:
    _total, items = await _casos_cui(estado)
    return [x for x in items if _casa(x.get("entidad"), pedido, False)
            or _casa((x.get("datos") or {}).get("unidad_ejecutora"), pedido, False)]


def _grupos_de_datos(x: dict) -> list[str]:
    """Los datos de la ficha por los grupos de la tipología, solo los que tienen valor, con su etiqueta."""
    datos = x.get("datos") or {}
    campos = x.get("campos") or {}
    vistos = {"consulta_mef"}                  # va con la fuente y su fecha
    bloques = []
    for g in x.get("grupos") or []:
        lineas = [f.campo(campos.get(k, k), f.corto(datos.get(k), 200), "•") for k in g.get("campos") or [] if k not in vistos]
        vistos |= set(g.get("campos") or [])
        bloques.append(f.seccion(g.get("etiqueta") or "Datos", lineas))
    otros = [f.campo(campos.get(k, k), f.corto(v, 200), "•") for k, v in datos.items() if k not in vistos and k in campos]
    bloques.append(f.seccion("Otros datos", otros))
    return bloques


async def _ficha_cui(clave: str, ctx: Contexto) -> Respuesta:
    c = _mesa()
    if "casos" not in dir(c):           # una Mesa de Partes sin el contrato del bot: la ficha breve de siempre
        return await _ficha_breve(c, clave)
    _total, items = await _casos_cui("todos", clave, limite=50)
    x = next((i for i in items if str(i.get("clave")) == clave), None)
    recibidos = {"total": 0, "items": []}
    try:
        recibidos = await _funcion(c, "listar", _MESA)({"identificador": "cui", "valor": clave}, limite=3)
    except ModuloAusente:
        pass
    lineas_rec = [f.fila(r["id"], f.corto(r.get("asunto") or r.get("documento") or "Sin asunto", 56),
                         " · ".join(q for q in (f.corto(reserva.remitente(r, ctx, "entidad"), 36), f.fecha(r.get("fecha_recepcion")),
                                                r.get("estado_etiqueta") or "") if q), f.ancho_de(i["id"] for i in recibidos["items"]))
                  for r in recibidos.get("items") or []]
    botones = [b for r in (recibidos.get("items") or [])[:3] for b in _boton(f"📥 Recibido {r['id']}", f"/recibido {r['id']}")]
    if x is None:
        # 2026-11-14 (Edison): un CUI que no entró por Mesa de Partes también se incorpora desde aquí, con los datos del MEF.
        crear = _boton("➕ Crear la ficha", f"/cui_crear {clave}")
        if not recibidos.get("total"):
            return Respuesta(f.armar(f.encabezado("🏗️", f"CUI {clave}"),
                                     f.nada("No hay ficha de este CUI en Qillqa ni recibidos que lo traigan."),
                                     f.pie(f"Para crearla con los datos del MEF: /cui_crear {clave}")), botones=crear)
        n = recibidos["total"]
        return Respuesta(f.armar(f.encabezado("🏗️", f"CUI {clave}"),
                                 f.nada("No tiene ficha de caso en Qillqa."),
                                 f.seccion(f"Recibidos que lo traen ({n})", lineas_rec),
                                 f.pie(f"Para crearla con los datos del MEF: /cui_crear {clave}")), botones=crear + botones)
    datos = x.get("datos") or {}
    semaforo = _SEMAFORO.get(str(x.get("semaforo") or "").lower(), "")
    lugar = ", ".join(q for q in (x.get("distrito"), x.get("provincia"), x.get("departamento")) if q)
    resumen = [f.campo("Entidad", x.get("entidad"), "🏛️"), f.campo("Ubicación", lugar, "📍"),
               f.campo("Estado de la ficha", _ESTADO_CASO.get(x.get("estado"), x.get("estado")), semaforo or "•")]
    situacion = [f.campo("Situación oficial", x.get("situacion") or "Sin situación oficial registrada", "•"),
                 f.campo("Fuente de la situación", x.get("situacion_fuente"), "🔗")]
    acciones = []
    if x.get("n_pendientes"):
        try:
            r = await _funcion(c, "acciones_pendientes", _MESA)(limite=200)
            acciones = [f.fila("", f.corto(a.get("descripcion"), 70),
                               " · ".join(q for q in (a.get("responsable"), f"plazo {f.fecha(a.get('plazo'))}" if a.get("plazo") else "",
                                                      "vencida" if a.get("vencida") else "") if q))
                        for a in r.get("items") or [] if a.get("caso_id") == x.get("id")][:3]
        except ModuloAusente:
            acciones = []
    fuente = [f.campo("Ficha", f"caso N.º {x.get('id')} de la Mesa de Partes, actualizada el {f.fecha(x.get('actualizado_en'))}"
                      if x.get("actualizado_en") else f"caso N.º {x.get('id')} de la Mesa de Partes", "🗂️"),
              f.campo("Última consulta al MEF", f.corto(datos.get("consulta_mef"), 160), "🔎")
              if datos.get("consulta_mef") else "• <i>Sin consulta al MEF registrada: los montos, si hay, son de la ficha.</i>"]
    en_qillqa = [f.cifra("Documentos del caso", x.get("n_documentos"), "📂"),
                 f.cifra("Recibidos que traen el CUI", recibidos.get("total"), "📥"),
                 f.cifra("Acciones pendientes", x.get("n_pendientes"), "📌")]
    botones = _boton("📂 Documentos", f"/cui_documentos {clave}") + botones
    if x.get("distrito"):
        botones += _boton(f"🏗️ {x['distrito']}", f"/inversiones distrito {x['distrito']}")
    return Respuesta(
        f.armar(f.encabezado("🏗️", f"CUI {clave}", x.get("tipo_etiqueta") or "Proyecto de inversión"),
                f"<b>{f.e(x.get('titulo') or datos.get('nombre_proyecto') or 'Sin título')}</b>",
                f.seccion("Resumen", resumen), f.seccion("Situación", situacion),
                *_grupos_de_datos(x),
                f.seccion("En Qillqa", en_qillqa),
                f.seccion("Recibidos con el CUI", lineas_rec),
                f.seccion("Acciones pendientes", acciones),
                f.seccion("Fuente y fecha", fuente),
                _enlace(ctx, f"/recibidos?vista=casos&caso={x.get('id')}")),
        botones=botones)


async def _ficha_breve(c, clave: str) -> Respuesta:
    """La ficha de antes (`caso_por_clave`): título, situación oficial y cuántos documentos y pendientes."""
    x = await c.caso_por_clave("cui", clave)
    if not x:
        return Respuesta(f.armar(f.encabezado("🏗️", f"CUI {clave}"),
                                 f.nada("No hay ficha de este CUI en Qillqa."),
                                 f.pie(f"Para crearla con los datos del MEF: /cui_crear {clave}")),
                         botones=_boton("➕ Crear la ficha", f"/cui_crear {clave}"))
    semaforo = _SEMAFORO.get(str(x.get("semaforo") or "").lower(), "")
    return Respuesta(f.armar(
        f.encabezado("🏗️", f"CUI {clave}"), f"<b>{f.e(x.get('titulo'))}</b>",
        f.seccion("Situación", [f.campo("Situación oficial", x.get("situacion") or "Sin situación oficial registrada", semaforo or "•"),
                                f.campo("Fuente", x.get("situacion_fuente"), "🔗")]),
        f.seccion("En Qillqa", [f.cifra("Documentos del caso", x.get("documentos"), "📂"),
                                f.cifra("Acciones pendientes", x.get("pendientes"), "📌")])))


def _clave_cui(texto: str) -> str:
    return "".join(ch for ch in texto or "" if ch.isascii() and ch.isdigit())


_SUBORDENES_CUI = ("distrito", "provincia", "entidad", "buscar", "pendientes", "documentos", "todos")


@orden("cui", "datos", "Ficha de un proyecto de inversión (CUI)",
       ejemplo="2345678", alias=("cui_ficha",), temas=_TEMAS_MESA + (T_INVERSION, T_PRESUPUESTO))
async def _cui(args: str, ctx: Contexto):
    palabras = (args or "").split()
    sub = plano(palabras[0]) if palabras else ""
    if sub in _SUBORDENES_CUI:
        resto = " ".join(palabras[1:])
        if sub == "documentos":
            return await _cui_documentos(resto, ctx)
        if sub == "buscar":
            return await _cui_buscar(resto, ctx)
        if sub == "entidad":
            return await _cui_entidad(resto, ctx)
        if sub in ("pendientes", "todos"):
            return await _inversiones(sub, ctx)
        return await _inversiones(f"{sub} {resto}", ctx)
    clave = _clave_cui(args)
    if len(clave) != 7:
        return f.uso("/cui", "2345678", "Escriba los siete dígitos del CUI (o /inversiones <distrito o entidad>).")
    return await _ficha_cui(clave, ctx)


_LUGAR = ("departamento", "provincia", "distrito")


def lugar_escrito(texto: str) -> dict:
    """«Ayacucho, Huanta, Luricocha» → {departamento, provincia, distrito} (lo que falte, vacío). Pura."""
    partes = [p.strip() for p in (texto or "").split(",")][:3]
    return {k: (partes[i] if i < len(partes) else "") for i, k in enumerate(_LUGAR)}


async def _aplicar_cui_crear(datos: dict, ctx: Contexto):
    r = await _funcion(_mesa(), "agregar", _MESA)("casos", datos["cui"], True, datos.get("extra") or {}, ctx.usuario_id)
    if (r or {}).get("estado") != "listo":
        raise ValueError((r or {}).get("mensaje") or "No se pudo crear la ficha.")
    return Respuesta(f"✅ {f.e(r.get('mensaje') or 'Ficha creada.')}", botones=_boton("🏗️ La ficha", f"/cui {datos['cui']}"))


@orden("cui_crear", "datos", "Crear la ficha de un CUI con los datos del MEF", ejemplo="2345678 Ayacucho, Huanta",
       menu=False, temas=_TEMAS_MESA + (T_INVERSION, T_PRESUPUESTO), escribe=True, aplicar=_aplicar_cui_crear)
async def _cui_crear(args: str, ctx: Contexto):
    """Un CUI que no entró por Mesa de Partes (2026-11-14, Edison): se consulta el MEF y se muestra lo que se creará (su
    nombre, su entidad y el lugar); con el «sí» se crea la ficha por el mismo camino que «Agregar un CUI» del consolidado
    (`recibidos.v1`.agregar). El lugar que el MEF no dice se escribe tras el CUI: «/cui_crear 2345678 Ayacucho, Huanta»."""
    m = re.match(r"\s*([\d\s.\-]{7,12}?)(?:\s+(?=\D)|$)(.*)$", args or "", re.S)
    clave = _clave_cui(m.group(1) if m else "")
    if len(clave) != 7:
        return f.uso("/cui_crear", "2345678 Ayacucho, Huanta", "Escriba los siete dígitos del CUI y, si quiere, el lugar.")
    escrito = {k: v for k, v in lugar_escrito(m.group(2)).items() if v}
    r = await _funcion(_mesa(), "agregar", _MESA)("casos", clave, False, escrito)
    estado, mensaje = (r or {}).get("estado"), (r or {}).get("mensaje") or ""
    if estado == "listo":
        return Respuesta(f.armar(f.encabezado("🏗️", f"CUI {clave}"), f.nada(f"Ya tiene ficha en Qillqa. {mensaje}".strip())),
                         botones=_boton("🏗️ La ficha", f"/cui {clave}"))
    if estado != "confirmar":
        raise ValueError(mensaje or "No se pudo consultar el CUI en el MEF.")
    pedir = {p["clave"]: str(p.get("valor") or "") for p in (r.get("pedir") or [])}
    lugar = {k: escrito.get(k) or pedir.get(k, "") for k in _LUGAR}
    if (r.get("pedir") or []) and not lugar["departamento"]:
        return f.uso("/cui_crear", f"{clave} Ayacucho, Huanta", f"{mensaje} Escriba el departamento (y la provincia y el distrito) tras el CUI.")
    lineas = [f"• {f.e(mensaje)}"]
    if r.get("pedir"):
        lineas.append(f"• Lugar: {f.e(', '.join(v for v in (lugar['distrito'], lugar['provincia'], lugar['departamento']) if v))}"
                      + (" (corríjalo con «/cui_crear CUI departamento, provincia, distrito»)" if not escrito else ""))
    return Confirmar("\n".join([f"Crear la ficha del <b>CUI {clave}</b>:", *lineas]),
                     {"cui": clave, "extra": {k: v for k, v in lugar.items() if v} if r.get("pedir") else {}})


@orden("cui_documentos", "datos", "Documentos de un CUI", ejemplo="2345678",
       menu=False, temas=(T_INVERSION,))
async def _cui_documentos(args: str, ctx: Contexto):
    clave = _clave_cui(args)
    if len(clave) != 7:
        return f.uso("/cui_documentos", "2345678", "Escriba los siete dígitos del CUI.")
    filas = await _funcion(_mesa(), "consolidado", _MESA)("casos")
    x = next((r for r in filas if r.get("tipo") == TIPO_CUI and str(r.get("clave")) == clave), None)
    if x is None:
        return f.armar(f.encabezado("📂", f"CUI {clave} · Documentos"),
                       f.nada("No hay ficha de este CUI en Qillqa. Los recibidos que lo traen: /cui " + clave))

    def _lineas(valores) -> list[str]:
        valores = list(valores or [])
        lineas = [f"• {f.e(f.corto(v, 110))}" for v in valores[:8]]
        return lineas + ([f"<i>    … y {len(valores) - 8} más</i>"] if len(valores) > 8 else [])

    secciones = [f.seccion(titulo, _lineas(x.get(k))) for titulo, k in (
        ("Vinculados al caso", "documentos"), ("Oficios de la entidad", "oficios"),
        ("Recibidos que traen el CUI", "recibidos_cui"), ("Acciones pendientes", "acciones_pendientes"))]
    return Respuesta(
        f.armar(f.encabezado("📂", f"CUI {clave} · Documentos", f.corto(x.get("titulo"), 60)),
                *secciones,
                "" if any(secciones) else f.nada("El caso aún no tiene documentos vinculados."),
                f.pie(f"Fuente: {x.get('_procedencia') or 'Mesa de Partes'}"),
                _enlace(ctx, x.get("_enlace") or "")),
        botones=_boton("🏗️ La ficha", f"/cui {clave}"))


@orden("cui_buscar", "datos", "Buscar proyectos de inversión", ejemplo="agua potable",
       menu=False, temas=(T_INVERSION,))
async def _cui_buscar(args: str, ctx: Contexto):
    pedido = " ".join((args or "").split())
    if len(pedido) < 2:
        return f.uso("/cui_buscar", "agua potable", "Escriba una palabra del nombre del proyecto, su entidad o su CUI.")
    _total, items = await _casos_cui("todos", pedido, limite=50)
    return _lista_casos("Inversiones · Búsqueda", f"«{f.corto(pedido, 40)}»", items,
                        f"No hay fichas de proyectos de inversión con «{pedido}».")


@orden("cui_distrito", "datos", "Inversiones de un distrito", ejemplo="Santa Rosa", menu=False,
       temas=(T_INVERSION,))
async def _cui_distrito(args: str, ctx: Contexto):
    estado, pedido = _estado_y_resto(_sin_relleno(args))
    if not pedido:
        return f.uso("/cui_distrito", "Santa Rosa", "Escriba el distrito (al final, «todos» incluye los cerrados).")
    return _lista_casos(f"Inversiones · Distrito {pedido}", "", await _por_lugar("distrito", pedido, estado),
                        f"No hay fichas de proyectos de inversión {'abiertas ' if estado == 'abiertos' else ''}en el distrito «{pedido}».")


@orden("cui_provincia", "datos", "Inversiones de una provincia", ejemplo="Huaura",
       menu=False, temas=(T_INVERSION,))
async def _cui_provincia(args: str, ctx: Contexto):
    estado, pedido = _estado_y_resto(_sin_relleno(args))
    if not pedido:
        return f.uso("/cui_provincia", "Huaura", "Escriba la provincia (al final, «todos» incluye los cerrados).")
    return _por_distrito(f"Inversiones · Provincia {pedido}", await _por_lugar("provincia", pedido, estado),
                         f"No hay fichas de proyectos de inversión {'abiertas ' if estado == 'abiertos' else ''}en la provincia «{pedido}».")


def _por_distrito(titulo: str, items: list[dict], vacio: str) -> Respuesta:
    """La lista de una provincia, con cuántos proyectos hay en cada distrito arriba."""
    r = _lista_casos(titulo, "", items, vacio)
    if items:
        cuantos: dict[str, int] = {}
        for x in items:
            cuantos[x.get("distrito") or "Sin distrito"] = cuantos.get(x.get("distrito") or "Sin distrito", 0) + 1
        tabla = f.tabla([("•", d, n) for d, n in sorted(cuantos.items(), key=lambda kv: (-kv[1], kv[0]))[:12]])
        cabeza, _, cuerpo = r.texto.partition("\n\n")
        r.texto = f.armar(cabeza, f.seccion("Por distrito", [tabla]), cuerpo)
    return r


@orden("cui_entidad", "datos", "Inversiones de una entidad",
       ejemplo="Municipalidad Distrital de Santa Rosa", menu=False, temas=(T_INVERSION,))
async def _cui_entidad(args: str, ctx: Contexto):
    estado, pedido = _estado_y_resto(_sin_relleno(args))
    if len(plano(pedido)) < 3:
        return f.uso("/cui_entidad", "Municipalidad de Santa Rosa", "Escriba la entidad o una parte de su nombre.")
    return _lista_casos(f"Inversiones · {f.corto(pedido, 40)}", "", await _por_entidad(pedido, estado),
                        f"No hay fichas de proyectos de inversión {'abiertas ' if estado == 'abiertos' else ''}de «{pedido}».")


@orden("inversiones", "datos", "Inversión pública que seguimos",
       ejemplo="Santa Rosa", temas=(T_INVERSION, T_PRESUPUESTO),
       frases=(r"^(?:la\s+|las\s+)?inversion(?:es)?\s+(?:publicas?\s+)?(?:en|del?)\s+(?:la\s+|el\s+)?(?P<arg>.+)",
               "proyectos de inversion"))
async def _inversiones(args: str, ctx: Contexto):
    texto = _sin_relleno(args)
    p = plano(texto)
    if p in ("pendientes", "con pendientes"):
        _t, items = await _casos_cui("abiertos")
        return _lista_casos("Inversiones · Con pendientes", "", [x for x in items if x.get("n_pendientes")],
                            "Ningún proyecto de inversión abierto tiene acciones pendientes.")
    estado, texto = _estado_y_resto(texto)
    # «distrito Santa Rosa», «los distritos de la provincia de Huaura»: manda el último lugar que se nombró.
    nombrados = list(re.finditer(r"\b(provincias?|distritos?)\b(?:\s+del?)?(?:\s+(?:la|el))?\s*", plano(texto)))
    if nombrados:
        ultimo = nombrados[-1]
        campo = "provincia" if ultimo.group(1).startswith("provincia") else "distrito"
        lugar = _sin_relleno(texto[ultimo.end():])
        if not lugar:
            return f.uso("/inversiones", f"{campo} Santa Rosa", f"Diga el nombre de la {campo}." if campo == "provincia"
                         else "Diga el nombre del distrito.")
        lugar += " todos" if estado == "todos" else ""
        return await (_cui_provincia(lugar, ctx) if campo == "provincia" else _cui_distrito(lugar, ctx))
    _total, items = await _casos_cui(estado)
    if not texto:
        return _resumen_inversiones(items, estado)
    distrito = [x for x in items if _casa(x.get("distrito"), texto, True)]
    provincia = [x for x in items if _casa(x.get("provincia"), texto, True)]
    if provincia and not distrito:
        return _por_distrito(f"Inversiones · Provincia {texto}", provincia, "")
    if distrito:
        return _lista_casos(f"Inversiones · Distrito {texto}", "", distrito, "")
    entidad = [x for x in items if _casa(x.get("entidad"), texto, False)
               or _casa((x.get("datos") or {}).get("unidad_ejecutora"), texto, False)
               or _casa(x.get("distrito"), texto, False) or _casa(x.get("provincia"), texto, False)]
    return _lista_casos(f"Inversiones · {f.corto(texto, 40)}", "", entidad,
                        f"No hay fichas de proyectos de inversión {'abiertas ' if estado == 'abiertos' else ''}"
                        f"con «{texto}» en su distrito, provincia o entidad. Por nombre: /cui_buscar {texto}")


def _resumen_inversiones(items: list[dict], estado: str) -> Respuesta:
    """Cuántos proyectos con ficha hay, con pendientes, por semáforo y por provincia."""
    if not items:
        return Respuesta(f.armar(f.encabezado("🏗️", "Inversión pública"),
                                 f.nada("No hay fichas de proyectos de inversión en Qillqa. Se crean en Mesa de Partes › Casos y CUI.")))
    provincias: dict[str, int] = {}
    semaforos: dict[str, int] = {}
    for x in items:
        provincias[x.get("provincia") or "Sin provincia"] = provincias.get(x.get("provincia") or "Sin provincia", 0) + 1
        s = str(x.get("semaforo") or "").lower()
        if s:
            semaforos[s] = semaforos.get(s, 0) + 1
    cifras = [("🏗️", "Proyectos", len(items)), ("📌", "Con acciones pendientes", sum(1 for x in items if x.get("n_pendientes"))),
              ("🔎", "Con consulta al MEF", sum(1 for x in items if (x.get("datos") or {}).get("consulta_mef")))]
    cifras += [(_SEMAFORO.get(s, "•"), f"Semáforo {s}", n) for s, n in sorted(semaforos.items())]
    orden_prov = sorted(provincias.items(), key=lambda kv: (-kv[1], kv[0]))
    botones = [b for nombre, _n in orden_prov[:6] if nombre != "Sin provincia"
               for b in _boton(f"🏗️ {nombre}", f"/inversiones provincia {nombre}")]
    return Respuesta(
        f.armar(f.encabezado("🏗️", "Inversión pública", "las fichas abiertas" if estado == "abiertos" else "todas las fichas"),
                f.tabla(cifras),
                f.seccion("Por provincia", [f.tabla([("•", nombre, n) for nombre, n in orden_prov[:12]])]),
                f.pie(NOTA_FICHAS + " Un CUI: /cui <número> · un lugar: /inversiones <distrito o provincia>.")),
        botones=botones)


# --- Análisis presupuestal (recibidos de materia presupuestal) --------------------------------------------------------

async def _presupuestales(filtros: dict, orden_: str = "recientes") -> tuple[int, list[dict]]:
    """Los recibidos de las dos materias presupuestales (presupuesto y ejecución presupuestal), del más nuevo al más viejo
    (o por plazo)."""
    listar = _funcion(_mesa(), "listar", _MESA)
    total, items = 0, []
    for materia in MATERIAS_PRESUPUESTO:
        r = await listar({**filtros, "materia": materia}, limite=200, orden=orden_)
        total += int(r.get("total") or 0)
        items += list(r.get("items") or [])
    if orden_ == "plazo":
        items.sort(key=lambda x: (not x.get("plazo"), x.get("plazo") or "", -int(x.get("id") or 0)))
    else:
        items.sort(key=lambda x: -int(x.get("id") or 0))
    return total, items


def _fila_recibido(x: dict, ancho: int) -> str:
    detalle = " · ".join(q for q in (
        f.corto(reserva.remitente(x, None, "entidad"), 40), x.get("tipo_documental_etiqueta") or "", f.fecha(x.get("fecha_recepcion")),
        x.get("estado_etiqueta") or "", x.get("pedido_etiqueta") or "",
        (f"plazo {f.fecha(x.get('plazo'))}" + (" 🔴" if x.get("vencida") else "")) if x.get("plazo") and x.get("abierta") else "") if q)
    return f.fila(x.get("id"), f.corto(x.get("asunto") or x.get("documento") or "Sin asunto", 60), detalle, ancho)


def _bloque_recibidos(total: int, items: list[dict]) -> tuple[str, list[Boton]]:
    van = items[:POR_LISTA]
    ancho = f.ancho_de(x["id"] for x in van)
    html = f.armar("\n".join(_fila_recibido(x, ancho) for x in van),
                   f"<i>    … y {total - len(van)} más</i>" if total > len(van) else "")
    return html, [b for x in van[:6] for b in _boton(f"📥 Recibido {x['id']}", f"/recibido {x['id']}")]


def _lista_recibidos(titulo: str, subtitulo: str, total: int, items: list[dict], vacio: str, pie_: str) -> str | Respuesta:
    if not items:
        return f.armar(f.encabezado("💰", titulo, subtitulo), f.nada(vacio))
    html, botones = _bloque_recibidos(total, items)
    cabeza = f"{total} documento{'s' if total != 1 else ''}" + (f" · {subtitulo}" if subtitulo else "")
    return Respuesta(f.armar(f.encabezado("💰", titulo, cabeza), html, f.pie(pie_)), botones=botones)


@orden("presupuesto", "datos", "Ejecución del presupuesto",
       ejemplo="Municipalidad de Santa Rosa 2026", alias=("presupuesto_documentos",), temas=TEMAS,
       frases=(r"^(?:el\s+)?presupuesto\s+(?:del?\s+(?:la\s+|el\s+)?)(?P<arg>.+)", "ejecucion presupuestal", "ejecucion del presupuesto",
               "documentos presupuestales"))
async def _presupuesto(args: str, ctx: Contexto):
    from rimay.config import config

    texto = _sin_relleno(args)
    p = plano(texto)
    if p in ("pendientes", "por atender"):
        return await _presupuesto_pendientes("", ctx)
    if p in ("pedidos", "respuestas"):
        return await _presupuesto_pedidos("", ctx)
    anio, entidad = _anio(texto)
    entidad = _sin_relleno(entidad)
    # La foto de la ejecución se pide con año o sin él: es la que dice qué nombre es un departamento, y así la misma
    # pregunta filtra igual en los dos casos. Un Observatorio apagado o sin datos no se lleva los documentos recibidos.
    foto, aviso = None, ""
    try:
        foto = (await _obs().resumen()).get("presupuesto")
    except ModuloAusente:
        aviso = "El Observatorio no está disponible: falta la ejecución del presupuesto."
    except ValueError as error:
        aviso = str(error)
    # Si la foto no lo trae (no hay ejecución, o es de otro año), la lista de departamentos del Observatorio (2026-11-12).
    departamento = (_departamento_de(foto, entidad) or await _departamento_del_observatorio(entidad)) if entidad else ""
    ejecucion = ""
    if anio:
        foto = None              # la foto es del ejercicio en curso: con año se listan solo los documentos de ese año
    else:
        ejecucion = f.nada(aviso) if aviso else _foto_html(foto, departamento if entidad else (config.departamento_despacho or ""))
    filtros: dict = {}
    if entidad:
        # Un departamento se busca por el lugar del recibido; lo demás, por su remitente.
        filtros["lugar" if departamento and plano(departamento) == plano(entidad) else "entidad"] = entidad
    if anio:
        filtros.update(desde=f"{anio}-01-01", hasta=f"{anio}-12-31")
    else:
        filtros["estado"] = "abiertas"
    total, items = await _presupuestales(filtros, "recientes" if anio else "plazo")
    que = f"recibidos en {anio}" if anio else "que esperan atención"
    if items:
        html, botones = _bloque_recibidos(total, items)
        documentos = f.seccion(f"Documentos presupuestales {que} ({total})", [html])
    else:
        botones = []
        documentos = f.nada(f"No hay documentos presupuestales{f' de «{entidad}»' if entidad else ''} {que}.")
    return Respuesta(
        f.armar(f.encabezado("💰", "Presupuesto", f.corto(entidad, 40) if entidad else ""), ejecucion, documentos,
                f.pie("De cada entidad, Qillqa no guarda el PIA ni el PIM: se listan los documentos presupuestales que llegaron"
                      + (" (por fecha de recepción, no por ejercicio fiscal)." if anio else "; los de un año: /presupuesto <año>.")),
                _enlace(ctx, (foto or {}).get("enlace") or "", "La ejecución en el Observatorio")),
        botones=botones)


@orden("presupuesto_pendientes", "datos", "Documentos presupuestales por atender",
       ejemplo="Gobierno Regional", menu=False, temas=(T_PRESUPUESTO,),
       frases=("documentos presupuestales pendientes", "presupuestales por atender"))
async def _presupuesto_pendientes(args: str, ctx: Contexto):
    entidad = _sin_relleno(args)
    filtros = {"estado": "abiertas", **({"entidad": entidad} if entidad else {})}
    total, items = await _presupuestales(filtros, "plazo")
    return _lista_recibidos("Presupuesto · Por atender", f.corto(entidad, 40), total, items,
                            "No hay documentos presupuestales que esperen atención" + (f" de «{entidad}»." if entidad else "."),
                            "Primero lo que vence. La ficha: /recibido <n.º>")


@orden("presupuesto_pedidos", "datos", "Respuestas presupuestales a pedidos",
       ejemplo="pendientes", menu=False, temas=(T_PRESUPUESTO,),
       frases=("respuestas presupuestales", "pedidos presupuestales"))
async def _presupuesto_pedidos(args: str, ctx: Contexto):
    pedido = _sin_relleno(args)
    filtros: dict = {"pedido": "todos"}
    if plano(pedido) in ("pendientes", "abiertos", "abiertas", "por atender"):
        filtros["estado"] = "abiertas"
    elif pedido:
        filtros["entidad"] = pedido
    total, items = await _presupuestales(filtros)
    return _lista_recibidos("Presupuesto · Respuestas a pedidos", "que esperan atención" if filtros.get("estado") else f.corto(pedido, 40),
                            total, items, "No hay respuestas presupuestales a pedidos de la entidad con ese filtro.",
                            "Lo que responde a un pedido de información de la entidad. Lo enviado que aún espera: /enseguimiento")


# --- /buscar ------------------------------------------------------------------------------------------------------------

@buscador("Observatorio", "datos")
async def _buscar_observatorio(q: str, ctx: Contexto) -> list[tuple[str, str]]:
    try:
        r = await _obs().buscar_indicador(q, limite=3)
    except (ValueError, ModuloAusente):
        return []
    filas = []
    for x in r.get("items") or []:
        valor = f"{x.get('valor_texto')} {x.get('unidad') or ''}".strip() if x.get("valor_texto") else ""
        detalle = " · ".join(v for v in (valor, str(x.get("periodo") or ""), x.get("territorio_nombre") or "") if v)
        terr = "" if x.get("territorio") in ("", PERU, None) else f" {x['territorio']}"
        filas.append((f"<b>{f.e(f.corto(x.get('nombre'), 70))}</b>" + (f" · {f.e(detalle)}" if detalle else ""),
                      f"/indicador {x['clave']}{terr}"))
    return filas


@buscador("Proyectos de inversión", "datos")
async def _buscar_inversiones(q: str, ctx: Contexto) -> list[tuple[str, str]]:
    try:
        _total, items = await _casos_cui("todos", q, limite=3)
    except (ValueError, ModuloAusente):
        return []
    return [(f"CUI {f.e(x.get('clave'))} · {f.e(f.corto(x.get('titulo'), 70))}", f"/cui {x.get('clave')}")
            for x in items if x.get("clave")]
