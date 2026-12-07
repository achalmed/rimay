"""De una frase a una orden, sin inteligencia artificial (2026-11-10): «qué hay hoy» es `/hoy`, «estado del recibido 128»
es `/recibido 128`. Todo determinista: cada orden declara en `frases=` cómo se la pide, y aquí solo se compara.

Cuándo se mira una frase que no empieza con «/» (y solo entonces: lo demás es conversación del equipo):

- en el tema `consultas`, que existe para preguntarle al asistente;
- si va dirigida a él: empieza con «bot,», «qillqa,» o «@<usuario del bot>»;
- si, en Telegram, contesta a un mensaje del bot.

Una frase declarada es:

- **palabras clave** (`"documentos por firmar"`): coincide si todas están en la frase, en cualquier orden, sin importar
  tildes, mayúsculas ni plurales. Si la orden pide un dato (tiene `ejemplo`), el dato es el primer número de la frase
  cuando el ejemplo es un número, o lo que queda de la frase quitadas las palabras clave y las de relleno;
- **una expresión regular** (si trae paréntesis, barras u otros signos de expresión): se busca sobre la frase en
  minúsculas y sin tildes; el dato es el grupo `arg` o el primero.

Gana la orden con más palabras coincidentes (medio punto más si la orden vive en el tema donde se pregunta). Si empatan
varias, se devuelven todas y el motor las ofrece como botones; si ninguna, None y el motor muestra la ayuda del tema.

**Contestar a un mensaje del bot no basta para pedir algo** («Recibido, gracias», «hoy no puedo»): cuando esa es la única
razón para mirar la frase (fuera de `consultas` y sin el llamado al bot), `a_orden(..., estricto=True)` solo la toma si
la frase entera es el pedido. Cada palabra debe ser de la frase declarada, del dato o de relleno, y el pedido debe tener
dos palabras fijas o más, o un dato corto con número («estado del recibido 128», «recibido 128», «qué hay hoy»). Dos
palabras fijas con un participio («Documento enviado», «Plazo vencido», «Denuncias recibidas») son un acuse salvo que la
frase pregunte o pida («¿documentos enviados?», «ver denuncias recibidas»). El nombre de una orden escrito sin la barra
solo vale ahí si lo sigue un número y la orden lo espera.
"""

from __future__ import annotations

import re
import unicodedata
from functools import lru_cache

PREFIJOS = ("bot", "qillqa")
MAX_OPCIONES = 4
_SIGNOS_DE_EXPRESION = set("()[]\\?|^$+*")
_PALABRA = re.compile(r"[a-z0-9ñ]+")
_NUMERO = re.compile(r"\d[\d/.\-]*\d|\d")
_ES_NUMERO = re.compile(r"[\d/.\-]+")
_MENCION = re.compile(r"@[A-Za-z0-9_]+[,:]?\s*")

# Palabras que acompañan a un pedido y no son el dato que se busca.
RELLENO = frozenset("""
a al algo bot buenas buenos como con cual cuales dame de del dias dime el en es esta este favor gracias hay hola la las
le lo los me mi mis muestra muestrame n necesito noches nro numero para podrias por porfa puedes qillqa que quiero se
sobre son tardes tiene tienen un una ver y
""".split())


def plano(texto: str) -> str:
    """Minúsculas y sin tildes, carácter a carácter (la «ñ» se queda): el resultado mide lo mismo que el original, así
    un tramo hallado aquí se puede recortar del texto de verdad."""
    salida = []
    for c in texto or "":
        m = c.lower()
        if len(m) != 1:
            m = c
        if m != "ñ":
            base = unicodedata.normalize("NFD", m)[0]
            m = base if len(base) == 1 else m
        salida.append(m)
    return "".join(salida)


def _raiz(palabra: str) -> str:
    """Una palabra sin su plural, a grandes rasgos: «pendientes» y «pendiente», «reuniones» y «reunión» coinciden."""
    if len(palabra) > 3 and palabra.endswith("s"):
        palabra = palabra[:-1]
    if len(palabra) > 3 and palabra.endswith("e"):
        palabra = palabra[:-1]
    return palabra


def _largo_del_prefijo(texto: str, usuario_bot: str = "") -> int:
    """Cuántos caracteres del inicio son el llamado al bot («bot,», «qillqa,», «@usuario»); 0 si no lo llama.

    Con el nombre, solo el vocativo con coma (diseño §1.6): «Qillqa: mañana hay mantenimiento» es como el equipo rotula
    un aviso sobre el sistema, y con dos puntos el bot se quedaba con ese mensaje (revisión del 2026-11-10)."""
    t = plano(texto)
    sangria = len(t) - len(t.lstrip())
    resto = t[sangria:]
    for p in PREFIJOS:
        if resto.startswith(p) and resto[len(p):len(p) + 1] == ",":
            return sangria + len(p) + 1
    usuario = plano(usuario_bot.lstrip("@"))
    if usuario and resto.startswith("@" + usuario):
        fin = len(usuario) + 1
        if not resto[fin:fin + 1].isalnum() and resto[fin:fin + 1] != "_":
            return sangria + fin + (1 if resto[fin:fin + 1] in (",", ":") else 0)
    return 0


def tiene_prefijo(texto: str, usuario_bot: str = "") -> bool:
    """¿La frase llama al bot por su nombre al empezar?"""
    return _largo_del_prefijo(texto, usuario_bot) > 0


def es_para_el_bot(texto: str, ctx, responde_al_bot: bool = False, usuario_bot: str = "") -> bool:
    """¿Esta frase sin «/» se le está diciendo al asistente? Fuera de estas condiciones, nunca se interpreta."""
    t = (texto or "").strip()
    if not t or t.startswith("/"):
        return False
    return ctx.tema == "consultas" or responde_al_bot or tiene_prefijo(t, usuario_bot)


def _pedido(texto: str) -> str:
    """La frase sin el llamado al bot del inicio."""
    t = (texto or "").strip()
    n = _largo_del_prefijo(t)
    if n:
        return t[n:].strip()
    m = _MENCION.match(t)
    return t[m.end():].strip() if m else t


def _es_expresion(frase) -> bool:
    return isinstance(frase, str) and any(c in _SIGNOS_DE_EXPRESION for c in frase)


@lru_cache(maxsize=512)
def _expresion(frase: str) -> re.Pattern:
    sin_tildes = "".join(c if c in "ñÑ" else unicodedata.normalize("NFD", c)[0] for c in frase)
    return re.compile(sin_tildes, re.I)


@lru_cache(maxsize=512)
def _claves(frase) -> tuple[str, ...]:
    texto = " ".join(frase) if isinstance(frase, tuple) else str(frase)
    return tuple(_PALABRA.findall(plano(texto)))


def _dato_de_claves(o, original: str, claves: tuple[str, ...]) -> str:
    """El dato que acompaña a unas palabras clave, según lo que la orden espera (su `ejemplo`)."""
    if not o.ejemplo:
        return ""
    if _ES_NUMERO.fullmatch(o.ejemplo.strip()):
        m = _NUMERO.search(original)
        return m.group(0) if m else ""
    raices = {_raiz(c) for c in claves}
    resto = []
    for trozo in original.split():
        limpio = trozo.strip("¿?¡!.,;:«»\"'()")
        p = plano(limpio)
        if not limpio or p in RELLENO or _raiz(p) in raices:
            continue
        resto.append(limpio)
    return " ".join(resto)


def _coincide(o, frase, original: str, llano: str, raices: set[str]) -> tuple[float, str, int, set[int]] | None:
    """(puntos, dato, palabras fijas, posiciones cubiertas) si la frase declarada coincide con lo que se escribió. Las
    posiciones cubiertas son el inicio, en `llano`, de cada palabra que la frase declarada explica (las de una expresión,
    las palabras clave); `_estricto` las usa para saber si sobra algo."""
    if _es_expresion(frase):
        try:
            m = _expresion(frase).search(llano)
        except re.error:
            return None
        if not m:
            return None
        dato, tramo_dato = "", ""
        if m.re.groups:
            grupo = "arg" if "arg" in m.re.groupindex else 1
            if m.group(grupo) is not None:
                a, b = m.span(grupo)
                dato, tramo_dato = original[a:b].strip(" \t\n¿?¡!.,;:"), llano[a:b]
        fijas = len(_PALABRA.findall(m.group(0))) - len(_PALABRA.findall(tramo_dato))
        cubiertas = {p.start() for p in _PALABRA.finditer(llano) if m.start() <= p.start() < m.end()}
        return (float(max(1, fijas)), dato, fijas, cubiertas)
    claves = _claves(frase)
    if not claves or not all(_raiz(c) in raices for c in claves):
        return None
    propias = {_raiz(c) for c in claves}
    cubiertas = {p.start() for p in _PALABRA.finditer(llano) if _raiz(p.group(0)) in propias}
    return (float(len(claves)), _dato_de_claves(o, original, claves), len(claves), cubiertas)


def _dato_corto(dato: str) -> bool:
    """¿El dato es un número o casi («128», «10/11», «PL 123»)? Es lo único que una respuesta al bot puede traer."""
    return bool(dato) and any(c.isdigit() for c in dato) and len(dato.split()) <= 2


# Un participio («enviado», «vencidos», «recibidas»): con él, dos palabras fijas suelen ser un acuse («Documento
# enviado», «Plazo vencido», «Denuncias recibidas»), no un pedido.
_PARTICIPIO = re.compile(r"[a-zñ]{2,}(?:ad|id)[oa]s?")
# Lo que convierte esas mismas palabras en un pedido: una pregunta o un verbo de pedir.
_PIDE = frozenset("""
cual cuales cuando cuanta cuantas cuanto cuantos dame dime donde hay lista listado muestra muestrame necesito que quiero
busca buscame tengo tenemos ver
""".split())


def _es_acuse(llano: str, cubiertas: set[int]) -> bool:
    """¿La frase es un acuse («Documento enviado», «Plazo vencido», «Reunión confirmada»)? Corta (tres palabras que no
    son de relleno, a lo más), sin números, sin pregunta ni verbo de pedir, y con un participio de la frase declarada
    después de la primera palabra: «recibidos del Congreso» empieza con el participio y es un nombre, no un acuse."""
    if "?" in llano or "¿" in llano or any(c.isdigit() for c in llano):
        return False
    palabras = [p for p in _PALABRA.finditer(llano) if p.group(0) not in RELLENO]
    if not palabras or len(palabras) > 3 or any(p.group(0) in _PIDE for p in _PALABRA.finditer(llano)):
        return False
    return any(p.start() in cubiertas and _PARTICIPIO.fullmatch(p.group(0)) for p in palabras[1:])


def _estricto(llano: str, fijas: int, dato: str, cubiertas: set[int]) -> bool:
    """¿La frase entera es el pedido? Sin palabras de más (salvo las de relleno y las del dato corto) y con dos palabras
    fijas o un dato corto con número. Dos palabras fijas con un participio y sin pregunta («Documento enviado») son un
    acuse: no valen sin un número."""
    corto = _dato_corto(dato)
    numeros = {p for p in _PALABRA.findall(plano(dato))} if corto else set()
    for p in _PALABRA.finditer(llano):
        palabra = p.group(0)
        if p.start() in cubiertas or palabra in RELLENO or palabra in numeros:
            continue
        return False
    if corto:
        return True
    return fijas >= 2 and not _es_acuse(llano, cubiertas)


def a_orden(texto: str, ctx, *, estricto: bool = False) -> str | list[str] | None:
    """La orden que pide una frase: «/hoy», «/recibido 128»; varias si es ambigua; None si no se entiende.

    `estricto`: la frase solo contesta a un mensaje del bot (ver el principio de este archivo); lo que no sea un pedido
    entero es conversación."""
    from rimay import ordenes

    original = _pedido(texto)
    if not original:
        return None
    llano = plano(original)
    palabras = _PALABRA.findall(llano)
    raices = {_raiz(p) for p in palabras}
    candidatas: list[tuple[float, str]] = []
    for o in ordenes.REGISTRO:
        if o.manejar is None:
            continue
        mejor = None
        for frase in o.frases:
            hallado = _coincide(o, frase, original, llano, raices)
            if hallado and (mejor is None or hallado[0] > mejor[0]):
                mejor = hallado
        if mejor is None:
            continue
        puntos, dato, fijas, cubiertas = mejor
        if estricto and not _estricto(llano, fijas, dato, cubiertas):
            continue
        if ordenes.vive_en(o, ctx.tema):
            puntos += 0.5
        candidatas.append((puntos, f"/{o.nombre} {dato}".strip()))
    if not candidatas:
        # «hoy», «recibido 128»: el nombre de una orden, escrito sin la barra.
        if palabras:
            o = ordenes.buscar_orden(palabras[0])
            if o is not None and o.manejar is not None:
                resto = original.split(None, 1)[1].strip() if len(original.split(None, 1)) > 1 else ""
                if estricto and not (o.ejemplo and _ES_NUMERO.fullmatch(o.ejemplo.strip())
                                     and _ES_NUMERO.fullmatch(resto.strip(" ¿?¡!.,;:"))):
                    return None   # «Recibido, gracias»: un acuse de recibo, no un pedido
                return f"/{o.nombre} {resto}".strip()
        return None
    tope = max(p for p, _ in candidatas)
    ganadoras = [orden_ for p, orden_ in candidatas if p == tope]
    return ganadoras[0] if len(ganadoras) == 1 else ganadoras[:MAX_OPCIONES]
