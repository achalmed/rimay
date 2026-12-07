"""Cómo se ve una respuesta del bot de Telegram (2026-11-09, Edison: «las respuestas deben ser bien profesionales,
ordenadas, entendibles, bien estructuradas, con emojis cuando sea necesario o en negritas, que el mensaje no se vea solo
en un párrafo»). Todo en HTML de Telegram (b, i, code, a), escapado; puro, sin red ni base.

Una respuesta tiene la misma forma en todas las órdenes:

    📥 <b>MESA DE PARTES · POR ATENDER</b>          ← encabezado: emoji del módulo y qué es
    <i>Al 09/11/2026, 10:42 h</i>                     ← cuándo (opcional)

    <b>Resumen</b>                                     ← secciones con título
    • <b>Nuevos:</b> 4                                 ← campos «etiqueta: valor»
    • <b>Vencidos:</b> 0

    <b>Próximos plazos</b>
    1. <b>N.º 128</b> · Municipalidad de Huanta      ← elementos numerados, con su detalle tenue debajo
       <i>Plazo: 12/11/2026</i>

    ↗️ Ábralo en Qillqa: /recibido 128                ← lo que se puede hacer después
"""

from __future__ import annotations

import html
import re
from datetime import date, datetime
from zoneinfo import ZoneInfo

LIMITE = 3900   # Telegram corta en 4096; se deja aire para la firma y las etiquetas


def e(texto) -> str:
    """Escapa para el HTML de Telegram (lo que viene de la base nunca se interpreta)."""
    return html.escape(str(texto if texto is not None else ""), quote=False)


def encabezado(emoji: str, titulo: str, subtitulo: str = "") -> str:
    linea = f"{emoji} <b>{e(titulo.upper())}</b>"
    return linea + (f"\n<i>{e(subtitulo)}</i>" if subtitulo else "")


def seccion(titulo: str, lineas: list[str]) -> str:
    """Un bloque con título en negrita; vacío si no hay líneas."""
    lineas = [x for x in lineas if x]
    return f"<b>{e(titulo)}</b>\n" + "\n".join(lineas) if lineas else ""


def campo(etiqueta: str, valor, emoji: str = "•") -> str:
    """«• <b>Etiqueta:</b> valor»; nada si no hay valor (no se muestran campos vacíos)."""
    if valor is None or valor == "" or valor == []:
        return ""
    return f"{emoji} <b>{e(etiqueta)}:</b> {e(valor)}"


def cifra(etiqueta: str, n, emoji: str = "•") -> str:
    """Como `campo`, pero un 0 sí se muestra (una cifra en cero también informa)."""
    return f"{emoji} <b>{e(etiqueta)}:</b> {e(n if n is not None else 0)}"


def elemento(i: int | None, titulo: str, detalle: str = "", extra: str = "") -> str:
    """«1. <b>Título</b> · extra» y, debajo, el detalle en cursiva."""
    cabeza = (f"{i}. " if i is not None else "• ") + f"<b>{e(titulo)}</b>" + (f" · {e(extra)}" if extra else "")
    return cabeza + (f"\n    <i>{e(detalle)}</i>" if detalle else "")


_PRE = re.compile(r"(<pre>.*?</pre>)", re.DOTALL)
_SANGRIA = re.compile(r"(?m)^[ \t\u00a0\u2007\u2003]+")


def sin_sangria(texto: str) -> str:
    """El texto con cada renglón alineado a la izquierda (2026-11-10, Edison: «no eran necesarias las sangrías»). Lo de
    dentro de <pre> (las tablas de cifras) se deja como está."""
    if not texto:
        return texto
    return "".join(t if t.startswith("<pre>") else _SANGRIA.sub("", t) for t in _PRE.split(texto))


def pie(texto: str) -> str:
    return f"<i>{e(texto)}</i>"


def referencia(texto_marcado: str, etiqueta: str = "Fuente", emoji: str = "🏛️") -> str:
    """Una fuente como referencia APA 7 entera (2026-11-16, Edison: «estrictamente en sistema APA»): el texto se escapa y
    lo marcado con `tiqsi.apa.CURSIVA` (el título) va en cursiva; nunca se recorta. Nada si no hay fuente."""
    t = " ".join(str(texto_marcado or "").split())
    if not t:
        return ""
    return f"{emoji} <b>{e(etiqueta)}:</b> " + e(t).replace("\x01", "<i>").replace("\x02", "</i>")


def orden(texto: str) -> str:
    """Una orden sugerida (Telegram la vuelve tocable)."""
    return texto


def armar(*bloques: str) -> str:
    """Une los bloques con una línea en blanco, sin bloques vacíos."""
    return "\n\n".join(b for b in bloques if b and b.strip())


def partir(texto: str, limite: int = LIMITE) -> list[str]:
    """Un mensaje largo en varios, cortando entre bloques o líneas (nunca dentro de una etiqueta)."""
    if len(texto) <= limite:
        return [texto]
    partes, actual = [], ""
    for bloque in texto.split("\n\n"):
        trozos = [bloque] if len(bloque) <= limite else bloque.split("\n")
        for t in trozos:
            sep = "\n\n" if t is bloque else "\n"
            if actual and len(actual) + len(sep) + len(t) > limite:
                partes.append(actual)
                actual = t
            else:
                actual = f"{actual}{sep}{t}" if actual else t
    if actual:
        partes.append(actual)
    return partes


def fecha(valor, con_hora: bool = False, zona: str = "America/Lima") -> str:
    """«09/11/2026» o «09/11/2026, 10:42 h»; lo que no es fecha, tal cual."""
    if valor in (None, ""):
        return ""
    try:
        if isinstance(valor, datetime):
            d = valor
        elif isinstance(valor, date):
            return valor.strftime("%d/%m/%Y")
        else:
            d = datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
        if d.tzinfo is not None:
            d = d.astimezone(ZoneInfo(zona))
        if con_hora and (d.hour or d.minute):
            return d.strftime("%d/%m/%Y, %H:%M h")
        return d.strftime("%d/%m/%Y")
    except (ValueError, TypeError):
        return str(valor)


def hora(valor, zona: str = "America/Lima") -> str:
    try:
        d = valor if isinstance(valor, datetime) else datetime.fromisoformat(str(valor).replace("Z", "+00:00"))
        if d.tzinfo is not None:
            d = d.astimezone(ZoneInfo(zona))
        return d.strftime("%H:%M")
    except (ValueError, TypeError):
        return ""


def corto(texto, n: int = 120) -> str:
    t = " ".join(str(texto or "").split())
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


def nada(texto: str) -> str:
    """Una respuesta sin resultados: dicha con claridad, no como error."""
    return f"ℹ️ {e(texto)}"


def error(texto: str) -> str:
    return f"⚠️ {e(texto)}"


def uso(orden_: str, ejemplo: str, explicacion: str) -> str:
    """Cómo se usa una orden a la que le faltó su dato."""
    return armar(f"✍️ <b>Falta un dato</b>", f"{e(explicacion)}", f"<b>Ejemplo:</b> <code>{e(orden_)} {e(ejemplo)}</code>")


# --- lo alineado y lo agrupado (2026-11-09, Edison: «los números alineados verticalmente… que no se vea abrumador») ----

def tabla(filas: list[tuple[str, str, object]]) -> str:
    """Cifras alineadas en columna, en un bloque de ancho fijo: [(emoji, etiqueta, valor)] →

        🆕 Nuevos         17
        🔴 Vencidos        7
    """
    filas = [(em, str(et), "" if v is None else str(v)) for em, et, v in filas]
    if not filas:
        return ""
    ancho = max(len(et) for _, et, _ in filas)
    ancho_v = max(len(v) for _, _, v in filas)
    return "<pre>" + "\n".join(e(f"{em} {et.ljust(ancho)}  {v.rjust(ancho_v)}") for em, et, v in filas) + "</pre>"


def grupo(emoji: str, titulo: str, n: int | None, filas: list[str], mas: int = 0) -> str:
    """Un grupo de una lista: «🔴 <b>Vencidos</b> (7)», sus filas y, si sobran, «… y 4 más»."""
    filas = [x for x in filas if x]
    if not filas:
        return ""
    cabeza = f"{emoji} <b>{e(titulo)}</b>" + (f"  <i>({n})</i>" if n is not None else "")
    return cabeza + "\n" + "\n".join(filas) + (f"\n<i>    … y {mas} más</i>" if mas > 0 else "")


def fila(marca, texto: str, detalle: str = "", ancho: int = 0, negrita: bool = False) -> str:
    """Una fila de lista: la marca (un número o una hora) en ancho fijo, para que los textos queden en columna, y debajo
    el detalle breve en cursiva: «<code> 12</code>  Texto» / «      <i>detalle</i>»."""
    m = str(marca if marca is not None else "")
    cabeza = (f"<code>{e(m.rjust(ancho))}</code>  " if m else "• ") + (f"<b>{e(texto)}</b>" if negrita else e(texto))
    return cabeza + (f"\n      <i>{e(detalle)}</i>" if detalle else "")


def relativo(dias: int, pasado: str = "venció", futuro: str = "vence") -> str:
    """«venció hace 3 días», «vence hoy», «vence mañana», «vence en 5 días» (dias = fecha − hoy)."""
    if dias == 0:
        return f"{futuro} hoy"
    if dias == 1:
        return f"{futuro} mañana"
    if dias == -1:
        return f"{pasado} ayer"
    if dias < 0:
        return f"{pasado} hace {-dias} días"
    return f"{futuro} en {dias} días"


def ancho_de(valores) -> int:
    return max((len(str(v)) for v in valores), default=0)


# --- la confirmación de un cambio y el paso al chat de la web (2026-11-10) -----------------------------------------------

def confirmacion(resumen: str) -> str:
    """Lo que se muestra antes de aplicar un cambio: qué se va a hacer (`resumen`, ya en HTML) y cómo se confirma."""
    return armar("✍️ <b>Confirme el cambio</b>", resumen,
                 pie("Nada cambia hasta que confirme. La confirmación vence en 10 minutos."))


_ENLACE = re.compile(r"<a\s+[^>]*?href\s*=\s*(?:\"([^\"]*)\"|'([^']*)')[^>]*>(.*?)</a>", re.I | re.S)
_NEGRITA = re.compile(r"<(b|strong)(?:\s[^>]*)?>(.*?)</\1\s*>", re.I | re.S)
_ETIQUETA = re.compile(r"</?[a-zA-Z][^>]*>")


def _sin_etiquetas(texto: str) -> str:
    return _ETIQUETA.sub("", texto)


def a_web(texto: str) -> str:
    """El HTML de Telegram, como texto para el chat de la web, que solo pinta `*negrita*`, saltos de línea, viñetas y
    las URL: la negrita pasa a asteriscos, un enlace a «texto: url» (o solo la url), y la cursiva, el código y lo demás
    quedan en texto llano, con las entidades ya desescapadas."""
    def enlace(m: re.Match) -> str:
        url = html.unescape(m.group(1) or m.group(2) or "").strip()
        nombre = _sin_etiquetas(m.group(3)).strip()
        if not url:
            return nombre
        return url if not nombre or html.unescape(nombre) == url else f"{nombre}: {url}"

    def negrita(m: re.Match) -> str:
        dentro = _sin_etiquetas(m.group(2))
        nucleo = dentro.strip()
        if not nucleo:
            return dentro
        # Los asteriscos van pegados al texto y línea por línea: así los reconoce el chat.
        lineas = [f"*{x.strip()}*" if x.strip() else x for x in nucleo.split("\n")]
        antes = dentro[: len(dentro) - len(dentro.lstrip())]
        despues = dentro[len(dentro.rstrip()):]
        return antes + "\n".join(lineas) + despues

    t = str(texto or "")
    t = re.sub(r"<br\s*/?>", "\n", t, flags=re.I)
    t = _ENLACE.sub(enlace, t)
    t = _NEGRITA.sub(negrita, t)
    t = _sin_etiquetas(t)
    t = html.unescape(t)
    return "\n".join(x.rstrip() for x in t.split("\n")).strip()
