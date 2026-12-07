"""rimay/herramientas.py — los cuatro temas de Herramientas del chat, operativos (2026-11-09, Edison: «en los topics de
herramienta cómo interactuamos… implementemos según sea el caso, de manera que todos los topics ya estén operativos»;
2026-11-10: más operaciones de Raphi, con sus datos, y las órdenes del asistente sobre el mismo camino).

Se manda un archivo (o un enlace) al tema y el bot devuelve el resultado EN EL MISMO TEMA, desde Telegram o desde la web:

- «Tools · PDF» (`herramientas-pdf`): un PDF → comprimir (también «a 2 MB»), ocr (también «en inglés»), word, texto,
  separar («cada 5», «1-3; 4-10»), imágenes («1-5 en jpg»), información; con «más», extraer páginas («3-7»), revisar
  (dañado o no), reparar, PDF/A y «para la web»; varios: también unir. Un Word, Excel, PowerPoint, odt, rtf, txt, csv,
  html o epub → pdf; imágenes → pdf.
- «Tools · Descargar video y audio» (`herramientas-descargas`): un enlace → video (por omisión, 1080; «720», «480»,
  «máxima»; «subtítulos»; «tramo 1:00-2:30») o audio (mp3; «m4a», «opus», «flac», «wav»).
- «Tools · Transcribir» (`herramientas-transcribir`): un audio, una nota de voz o un video → el texto, los subtítulos
  (SRT; «vtt») o la traducción al inglés; el idioma del audio, por palabra («en inglés», «idioma pt»).
- «Tools · Imágenes» (`herramientas-imagenes`): imágenes → comprimir («calidad 60», «sin pérdida»), redes (1080 de
  ancho), redimensionar («1080x1080», «50 %»), recortar («4:5», «cuadrada», «historias»), png, jpg, webp.

Cómo se elige: si el texto o la leyenda trae la palabra («comprimir», «ocr»…), se hace eso; si hay una sola opción lógica,
se hace directo; si hay varias, el bot responde con un menú (en Telegram, botones `hz:<mensaje_id>:<clave>`; en la web,
acciones `herramienta` del mensaje), y vale también responder con la palabra. Cada opción corre una vez: al usarla sale del
menú. Los datos de una opción (páginas, proporción, medida, calidad) se leen del texto, sin inteligencia artificial; si una
opción no puede correr sin su dato (extraer, separar, recortar, redimensionar), el bot hace una SEGUNDA pregunta con
botones (claves `<opción>.<valor>`, p. ej. `recortar.4x5`), que también se contesta escribiendo el dato («3-7»).

El motor es Raphi, por su contrato «pdf.v1» (`tiqsi.modulo.opcional`; sin él, el bot dice que la herramienta no está
disponible). Corre en segundo plano, en una carpeta temporal; cada salida se guarda como archivo del chat y se publica en
el tema como mensaje del sistema firmado «Herramientas» (con sus archivos para la web y, en Telegram, subidos como
documentos). Lo que Raphi dice (`datos` y `mensajes`: páginas, peso, si está dañado, «revise el diseño») llega al resumen;
una consulta sin archivo (información, revisar) es un resultado más.

Cada corrida queda en `TRABAJOS` (quién la pidió, qué, sobre qué, cómo terminó y qué archivos dejó), en memoria: la
consultan las órdenes `/trabajos`, `/trabajo` y `/resultado` (`ordenes_extra/herramientas.py`); un reinicio la vacía.
`pedir` es la entrada de esas órdenes (/pdf_comprimir, /imagen recortar 4:5, /descargar <enlace>): el mismo camino que el
botón o la palabra. Lo puro (qué opciones, qué palabra, qué dato, qué enlaces, el resumen) está arriba y se prueba sin base.
"""
from __future__ import annotations

import asyncio
import ipaddress
import json
import logging
import re
import shutil
import socket
import tempfile
import unicodedata
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

log = logging.getLogger("qillqa.chat")

# --- lo puro ---------------------------------------------------------------------------------------------------

TEMAS = {"herramientas-pdf": "pdf", "herramientas-descargas": "descargas", "herramientas-transcribir": "transcribir",
         "herramientas-imagenes": "imagenes"}
CLAVE_DE = {v: k for k, v in TEMAS.items()}            # «pdf» → «herramientas-pdf»

# Las extensiones que acepta cada operación de Raphi (las de su ficha, verificadas el 2026-11-09).
EXT_PDF = (".pdf",)
EXT_DOCUMENTOS = (".doc", ".docx", ".dotx", ".odt", ".rtf", ".txt", ".xls", ".xlsx", ".ods", ".csv", ".ppt", ".pptx",
                  ".odp", ".html", ".htm", ".epub")
EXT_IMAGENES_PDF = (".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".avif", ".tif", ".tiff", ".bmp", ".gif")
EXT_IMAGENES = EXT_IMAGENES_PDF + (".svg",)
EXT_MEDIOS = (".mp3", ".m4a", ".aac", ".flac", ".opus", ".ogg", ".wav", ".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v")

MAX_TELEGRAM = 50 * 1024 * 1024        # lo que el Bot API deja subir
MAX_BAJADA_TELEGRAM = 20 * 1024 * 1024 # lo que el Bot API deja bajar (getFile): lo mira telegram.py al recibir
MAX_GUARDAR = 500 * 1024 * 1024        # una salida mayor no se guarda en el chat (el disco es limitado)
MAX_SALIDAS = 20
MAX_ENLACES = 5
MAX_LARGO_ENLACE = 2000
MAX_PALABRAS_RESPUESTA = 4            # una conversación más larga no contesta al menú
MAX_NOTAS = 6                          # líneas de lo que dice Raphi, por archivo
ESPERA_AVISO = 4                       # segundos antes del «⏳ Procesando…»
FIRMA = "Herramientas"
NO_DISPONIBLE = "Esta herramienta no está disponible aquí ahora (falta el motor de documentos)."
TARJETA = {"estilo": "mensaje", "firma": FIRMA}

LIMITES = ("Por Telegram, archivos de hasta 20 MB (desde Qillqa, hasta 50 MB). Un resultado de más de 50 MB no sube a "
           "Telegram: queda en el chat de Qillqa.")


@dataclass
class Opcion:
    clave: str                      # la palabra con que se pide y la del botón: «comprimir»
    texto: str                      # el botón: «Comprimir»
    hecho: str                      # lo que dice el resultado: «COMPRIMIDO»
    palabras: tuple[str, ...] = ()  # otras palabras que la piden (sin tildes)
    operacion: str = ""             # la de Raphi
    params: dict = field(default_factory=dict)
    lee: tuple[str, ...] = ()       # los datos que se leen del texto (`LECTORES`); el primero es el que se pregunta
    pregunta: str = ""              # si no corre sin su dato: la segunda pregunta («¿Qué páginas saco?»)
    valores: tuple[tuple[str, str], ...] = ()   # los botones de esa pregunta: (valor, etiqueta)
    ejemplo: str = ""               # cómo se escribe el dato («3-7»)
    secundaria: bool = False        # no va en el menú principal: sale con «Más…»
    consulta: bool = False          # no deja archivo: lo que Raphi dice es el resultado


CATALOGO: dict[str, dict[str, Opcion]] = {
    "pdf": {o.clave: o for o in (
        Opcion("comprimir", "Comprimir", "COMPRIMIDO", ("comprime", "comprimelo", "comprimido", "reducir", "reduce",
                                                         "optimizar", "achicar"),
               "comprimir", {"perfil": "ebook"}, lee=("compresion",), ejemplo="a 2 MB"),
        Opcion("ocr", "OCR", "CON TEXTO RECONOCIDO (OCR)", ("escaneado", "escanear", "reconocer", "buscable"), "ocr",
               {"idioma": "spa"}, lee=("idioma_ocr",), ejemplo="en inglés"),
        Opcion("word", "A Word", "PASADO A WORD", ("docx", "editable"), "pdf_a_word"),
        Opcion("texto", "A texto", "PASADO A TEXTO", ("txt",), "pdf_a_texto"),
        Opcion("separar", "Separar", "SEPARADO", ("dividir", "divide", "separa", "partir"), "dividir", lee=("partes",),
               pregunta="¿Cómo lo separo?", ejemplo="cada 5, o 1-3; 4-10",
               valores=(("cada_1", "Una por página"), ("cada_2", "Cada 2 páginas"), ("cada_5", "Cada 5 páginas"),
                        ("cada_10", "Cada 10 páginas"))),
        Opcion("imagenes", "A imágenes", "PASADO A IMÁGENES", ("imagen", "png", "jpg", "jpeg"), "pdf_a_imagen",
               lee=("paginas", "imagen_de_pagina"), ejemplo="1-5 en jpg"),
        Opcion("info", "Información", "INFORMACIÓN DEL PDF", ("informacion", "propiedades", "metadatos", "detalles",
                                                              "cuantas"),
               "info", consulta=True),
        Opcion("unir", "Unir", "UNIDO", ("une", "unelos", "juntar", "junta", "combinar", "fusionar"), "unir"),
        Opcion("pdf", "A PDF", "PASADO A PDF", ()),     # la operación depende de lo que llegó (documentos o imágenes)
        Opcion("extraer", "Extraer páginas", "PÁGINAS EXTRAÍDAS", ("extrae", "sacar", "saca", "seleccionar"), "extraer",
               lee=("paginas",), pregunta="¿Qué páginas saco?", ejemplo="3-7", secundaria=True,
               valores=(("1", "La primera"), ("z", "La última"), ("1-2", "Las dos primeras"))),
        Opcion("validar", "Revisar", "REVISADO", ("revisar", "revisa", "comprobar", "danado", "danados", "corrupto"),
               "validar", consulta=True, secundaria=True),
        Opcion("reparar", "Reparar", "REPARADO", ("repara", "arreglar", "arregla", "recuperar"), "reparar",
               secundaria=True),
        Opcion("pdfa", "PDF/A", "PASADO A PDF/A (ARCHIVO)", ("conservacion",), "pdfa", secundaria=True),
        Opcion("web", "Para la web", "OPTIMIZADO PARA LA WEB", ("linearizar", "linealizar"), "linearizar",
               secundaria=True),
    )},
    "descargas": {o.clave: o for o in (
        Opcion("video", "Video", "VIDEO DESCARGADO", ("mp4",), "descargar", {"modo": "video", "calidad": "1080"},
               lee=("calidad_video", "tramo"), ejemplo="720"),
        Opcion("audio", "Audio", "AUDIO DESCARGADO", ("mp3", "musica", "sonido", "m4a", "opus", "flac", "wav"),
               "descargar", {"modo": "audio", "formato_audio": "mp3"}, lee=("formato_audio", "tramo"), ejemplo="m4a"),
    )},
    "transcribir": {o.clave: o for o in (
        Opcion("transcribir", "Transcribir", "TRANSCRITO", ("transcribe", "transcripcion", "texto", "txt"), "transcribir",
               {"idioma": "es", "modelo": "small", "formato": "txt"}, lee=("idioma",), ejemplo="en inglés"),
        Opcion("subtitulos", "Subtítulos", "SUBTÍTULOS LISTOS", ("subtitulo", "srt", "vtt"), "transcribir",
               {"idioma": "es", "modelo": "small", "formato": "srt"}, lee=("idioma", "formato_subtitulos"), ejemplo="vtt"),
        Opcion("traducir", "Al inglés", "TRADUCIDO AL INGLÉS", ("traduce", "traduccion", "traducelo"), "transcribir",
               {"idioma": "es", "modelo": "small", "formato": "txt", "tarea": "translate"}, lee=("idioma",),
               ejemplo="del portugués"),
    )},
    "imagenes": {o.clave: o for o in (
        Opcion("comprimir", "Comprimir", "COMPRIMIDA", ("comprime", "comprimelo", "reducir", "reduce", "optimizar"),
               "comprimir_imagen", {"modo": "con_perdida", "calidad": 75}, lee=("calidad_imagen",), ejemplo="calidad 60"),
        Opcion("redes", "Redes (1080)", "A LA MEDIDA DE LAS REDES", ("1080", "instagram"),
               "redimensionar_imagen", {"ancho": 1080, "alto": 0}),
        Opcion("redimensionar", "Redimensionar", "REDIMENSIONADA", ("redimensiona", "medida", "medidas", "tamano",
                                                                    "dimensiones", "escalar", "achicar"),
               "redimensionar_imagen", lee=("medida",), pregunta="¿A qué medida? (sin deformar)",
               ejemplo="800x600, o 50 %",
               valores=(("1080x1080", "1080 × 1080"), ("1080x1350", "1080 × 1350"), ("1920x1080", "1920 × 1080"),
                        ("50pct", "A la mitad"))),
        Opcion("recortar", "Recortar", "RECORTADA", ("recorta", "recorte", "cortar", "cuadrado", "cuadrada", "historia",
                                                     "historias", "vertical", "horizontal"),
               "recortar_imagen", lee=("proporcion",), pregunta="¿A qué proporción? (recorte centrado)", ejemplo="4:5",
               valores=(("1x1", "1:1 cuadrada"), ("4x5", "4:5 retrato"), ("9x16", "9:16 historias"),
                        ("16x9", "16:9 horizontal"))),
        Opcion("png", "PNG", "PASADA A PNG", (), "convertir_imagen", {"formato": "png"}),
        Opcion("jpg", "JPG", "PASADA A JPG", ("jpeg",), "convertir_imagen", {"formato": "jpg"}),
        Opcion("webp", "WebP", "PASADA A WEBP", (), "convertir_imagen", {"formato": "webp"}),
    )},
}

# «Más…»: en el menú de un PDF, las opciones que no caben en el principal (2026-11-10: el menú, breve para el celular).
MAS = Opcion("mas", "Más…", "", ("mas",))

AYUDA = {
    "pdf": "🛠 Aquí van PDF (comprimir, ocr, word, texto, separar, imágenes, información y, con «más», extraer, revisar, "
           "reparar, PDF/A; varios: unir), documentos de Word, Excel o PowerPoint (a PDF) o imágenes (a PDF), de un solo "
           "tipo por mensaje. Con la palabra en el mensaje lo hago directo: «comprimir a 2 MB», «extraer 3-7». " + LIMITES,
    "descargas": "🛠 Aquí se pega el enlace (Facebook, YouTube, TikTok…) y vuelve el video (1080; «720» o «480» para menos); "
                 "con «audio», solo el audio (mp3; o «m4a», «opus», «flac», «wav»). Un resultado de más de 50 MB queda "
                 "solo en el chat de Qillqa.",
    "transcribir": "🛠 Aquí va un audio, una nota de voz o un video, y vuelve el texto; con «subtitulos», el SRT (o «vtt»); "
                   "con «traducir», en inglés; si no es en español, dígalo: «en inglés». " + LIMITES,
    "imagenes": "🛠 Aquí van imágenes: comprimir, redes (1080 de ancho), redimensionar («1080x1080»), recortar («4:5»), "
                "png, jpg o webp. " + LIMITES,
}

_ENLACE = re.compile(r"https?://[^\s<>\"'«»]+", re.IGNORECASE)


def tema_de(clave: str | None) -> str | None:
    """«herramientas-pdf» → «pdf»; None si la clave no es de un tema de Herramientas (puro)."""
    return TEMAS.get(clave or "")


def nombre_del_tema(tema: str) -> str:
    """El nombre de fábrica del tema («Tools · PDF»); si no se halla, la clave (puro)."""
    from rimay import chat

    clave = CLAVE_DE.get(tema, tema)
    return next((t["nombre"] for t in chat.FABRICA if t.get("clave") == clave), clave)


def normalizar(texto: str) -> str:
    """Minúsculas y sin tildes (puro): «Subtítulos» → «subtitulos»."""
    t = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    return t.lower()


def enlaces_de(texto: str) -> list[str]:
    """Los enlaces http(s) del texto, sin repetir y sin la puntuación final, hasta `MAX_ENLACES` (puro)."""
    salida: list[str] = []
    for m in _ENLACE.finditer(texto or ""):
        u = m.group(0).rstrip(".,;:!?)]}")
        if u not in salida:
            salida.append(u)
    return salida[:MAX_ENLACES]


_RED_COMPARTIDA = ipaddress.ip_network("100.64.0.0/10")   # la de Tailscale y los operadores (CGNAT)
_PARTE_NUMERICA = re.compile(r"0x[0-9a-f]*|\d+")
INTERNA = "es una dirección de la red interna"
ESPERA_DNS = 3                                            # segundos para saber adónde lleva el nombre de un enlace


def _interna(ip) -> bool:
    """¿La IP es de la red propia (loopback, privada, de enlace local, reservada, Tailscale)? Una IPv6 que lleva una IPv4
    dentro («::ffff:127.0.0.1») se juzga por esa IPv4 (puro)."""
    if ip.version == 6 and ip.ipv4_mapped is not None:
        return _interna(ip.ipv4_mapped)
    return bool(ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast
                or ip.is_unspecified or (ip.version == 4 and ip in _RED_COMPARTIDA))


def _es_numerico(host: str) -> bool:
    """¿El sitio es una IPv4 escrita a la antigua? «127.1», «0x7f.1», «127.000.000.001», «2130706433»: `ipaddress` no
    las acepta, pero el resolvedor del sistema (inet_aton) sí, y las lleva a una IP (puro)."""
    partes = host.split(".")
    return 1 <= len(partes) <= 4 and all(_PARTE_NUMERICA.fullmatch(x) for x in partes)


def ip_del_sitio(host: str):
    """La IP que es el sitio de un enlace, si el sitio es una IP (también en las formas abreviadas); None si es un nombre
    (puro). → ValueError si parece una IP y no lo es («999.1»)."""
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        if not _es_numerico(host):
            return None
    try:
        return ipaddress.IPv4Address(socket.inet_aton(host))
    except OSError as e:
        raise ValueError(host) from e


def enlace_rechazado(url: str) -> str:
    """Por qué no se baja un enlace, o "" si se puede intentar (puro). No se baja de la red propia (localhost, una IP
    privada o de Tailscale, también escrita abreviada: «127.1»): la descarga corre en la máquina del servidor. Adónde lleva
    un nombre lo mira `enlaces_seguros` (consulta el DNS)."""
    if len(url) > MAX_LARGO_ENLACE:
        return "es demasiado largo"
    try:
        p = urlparse(url)
        host = (p.hostname or "").lower().rstrip(".")
    except ValueError:
        return "no es un enlace válido"
    if p.scheme not in ("http", "https") or not host:
        return "no es un enlace válido"
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal", ".lan", ".home.arpa", ".ts.net")):
        return INTERNA
    try:
        ip = ip_del_sitio(host)
    except ValueError:
        return "no es un enlace válido"
    if ip is None:
        return "" if "." in host else "no tiene un sitio válido"
    return INTERNA if _interna(ip) else ""


async def _direcciones(host: str) -> list[str]:
    """Las IP a las que lleva un nombre, por el resolvedor del sistema y en segundo plano; [] si no resuelve a tiempo."""
    try:
        infos = await asyncio.wait_for(asyncio.get_running_loop().getaddrinfo(host, None, type=socket.SOCK_STREAM),
                                       ESPERA_DNS)
    except (OSError, UnicodeError, asyncio.TimeoutError):
        return []
    return [str(i[4][0]) for i in infos]


async def enlaces_seguros(texto: str) -> tuple[list[str], str]:
    """Los enlaces del texto que se pueden bajar: los válidos (`enlace_rechazado`) cuyo nombre, además, no lleva a la red
    interna (se consulta el DNS: «127.0.0.1.nip.io» no pasa). → (enlaces, por qué no el primero que no pasó). Un nombre
    que no resuelve se deja: Raphi dirá que no halló el sitio."""
    seguros: list[str] = []
    motivo = ""
    for u in enlaces_de(texto):
        razon = enlace_rechazado(u)
        host = "" if razon else (urlparse(u).hostname or "").lower().rstrip(".")
        if not razon and ip_del_sitio(host) is None:
            for d in await _direcciones(host):
                try:
                    ip = ipaddress.ip_address(d.split("%")[0])
                except ValueError:
                    continue
                if _interna(ip):
                    razon = "su sitio lleva a una dirección de la red interna"
                    break
        if razon:
            motivo = motivo or razon
        else:
            seguros.append(u)
    return seguros, motivo


def enlaces_validos(texto: str) -> list[str]:
    return [u for u in enlaces_de(texto) if not enlace_rechazado(u)]


def palabras_de(texto: str) -> list[str]:
    """Las palabras del texto, normalizadas y sin los enlaces (puro)."""
    return re.findall(r"[a-z0-9]+", normalizar(_ENLACE.sub(" ", texto or "")))


def elegida(texto: str, opciones: list[Opcion]) -> Opcion | None:
    """La opción que pide el texto: la primera palabra del texto que es la clave o un sinónimo de alguna (puro)."""
    for p in palabras_de(texto):
        for o in opciones:
            if p == o.clave or p in o.palabras:
                return o
    return None


# --- los datos de una opción, leídos del texto (sin IA: expresiones fijas) ------------------------------------------

_NUM_PAGINA = r"(?:\d+|z)"
_TOKEN_PAGINA = re.compile(r"(?<![\w.])(-\d+|\d+\s*-\s*" + _NUM_PAGINA + r"|\d+|z)(?![\w.:]|\s*(?:ppp|dpi|mb|kb|gb|px|%|megas?))")
IDIOMAS = {"espanol": "es", "castellano": "es", "ingles": "en", "portugues": "pt", "frances": "fr", "italiano": "it",
           "aleman": "de"}
PROPORCIONES = ("1:1", "4:5", "9:16", "16:9", "3:2", "2:3", "4:3")
CALIDADES_VIDEO = ("2160", "1440", "1080", "720", "480", "360")
FORMATOS_AUDIO = ("mp3", "m4a", "opus", "flac", "wav")


def _plano(texto: str) -> str:
    return " " + normalizar(_ENLACE.sub(" ", texto or "")) + " "


def _paginas(t: str) -> list[str]:
    """«3-7», «1, 4 y 6», «del 2 al 5», «la última», «las primeras 3» → ["3-7"], ["1", "4", "6"]… (puro)."""
    t = re.sub(r"\b(?:paginas?|pags?|hojas?)\b", " ", t)
    t = re.sub(r"\b(?:las\s+)?ultimas\s+(\d+)\b", r" -\1 ", t)
    t = re.sub(r"\b(?:las\s+)?primeras\s+(\d+)\b", r" 1-\1 ", t)
    t = re.sub(r"\b(?:la\s+)?ultima\b|\bfinal\b", " z ", t)
    t = re.sub(r"\b(?:la\s+)?primera\b", " 1 ", t)
    t = re.sub(r"\b(?:del?|desde(?:\s+la)?)\s+(\d+|z)\s+(?:al?|hasta(?:\s+la)?)\s+(\d+|z)\b", r" \1-\2 ", t)
    t = re.sub(r"\b(\d+)\s+(?:a|al|hasta)\s+(\d+|z)\b", r" \1-\2 ", t)
    return [re.sub(r"\s+", "", m) for m in _TOKEN_PAGINA.findall(t)]


def _lee_paginas(t: str) -> dict:
    trozos = _paginas(t)
    return {"paginas": ",".join(trozos)} if trozos else {}


def _lee_partes(t: str) -> dict:
    m = re.search(r"\bcada\s+(\d+)\b", t) or re.search(r"\b(?:partes|bloques|grupos)\s+de\s+(\d+)\b", t)
    if m and int(m.group(1)) > 0:
        return {"cada": int(m.group(1))}
    if re.search(r"\b(?:una\s+)?por\s+pagina\b|\bpagina\s+por\s+pagina\b|\bcada\s+pagina\b", t):
        return {"cada": 1}
    trozos = _paginas(t)
    return {"rangos": ";".join(trozos)} if trozos else {}


def _lee_compresion(t: str) -> dict:
    datos: dict = {}
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*(mb|megas?|megabytes?|kb|gb)\b", t)
    if m:
        n = float(m.group(1).replace(",", "."))
        n = n / 1024 if m.group(2) == "kb" else n * 1024 if m.group(2) == "gb" else n
        if n > 0:
            datos["hasta"] = round(n, 2)
    if re.search(r"\b(?:maxima|maximo|fuerte|al maximo)\b", t):
        datos["perfil"] = "screen"
    elif re.search(r"\b(?:imprimir|impresion|imprenta)\b", t):
        datos["perfil"] = "printer"
    return datos


def _lee_idioma_ocr(t: str) -> dict:
    ingles = re.search(r"\bingles\b", t)
    if re.search(r"\bbilingue\b", t) or (ingles and re.search(r"\b(?:espanol|castellano)\b", t)):
        return {"idioma": "spa+eng"}
    return {"idioma": "eng"} if ingles else {}


def _lee_imagen_de_pagina(t: str) -> dict:
    datos: dict = {}
    if re.search(r"\b(?:jpg|jpeg)\b", t):
        datos["formato"] = "jpg"
    elif re.search(r"\b(?:tiff?)\b", t):
        datos["formato"] = "tiff"
    m = re.search(r"\b(\d{2,4})\s*(?:ppp|dpi)\b", t)
    if m:
        datos["ppp"] = int(m.group(1))
    return datos


def _lee_calidad_video(t: str) -> dict:
    datos: dict = {}
    m = re.search(r"\b(" + "|".join(CALIDADES_VIDEO) + r")\s*p?\b", t)
    if m:
        datos["calidad"] = m.group(1)
    elif re.search(r"\b4k\b", t):
        datos["calidad"] = "2160"
    elif re.search(r"\b(?:maxima|mejor|best)\b", t):
        datos["calidad"] = "best"
    if re.search(r"\bsubtitulos?\b|\bsubs\b", t):
        datos["subtitulos"] = True
    return datos


def _lee_formato_audio(t: str) -> dict:
    m = re.search(r"\b(" + "|".join(FORMATOS_AUDIO) + r")\b", t)
    return {"formato_audio": m.group(1)} if m else {}


_HORA = r"\d{1,2}(?::\d{2}){1,2}"


def _lee_tramo(t: str) -> dict:
    m = re.search(rf"({_HORA})\s*(?:-|a|al|hasta)\s*({_HORA})", t)
    return {"tramo": f"{m.group(1)}-{m.group(2)}"} if m else {}


def _lee_idioma(t: str) -> dict:
    m = re.search(r"\b(?:en|idioma|del|desde el|hablado en)\s+(" + "|".join(IDIOMAS) + r")\b", t)
    if m:
        return {"idioma": IDIOMAS[m.group(1)]}
    m = re.search(r"\bidioma\s+([a-z]{2})\b", t)
    return {"idioma": m.group(1)} if m else {}


def _lee_formato_subtitulos(t: str) -> dict:
    return {"formato": "vtt"} if re.search(r"\bvtt\b", t) else {}


def _lee_proporcion(t: str) -> dict:
    m = re.search(r"\b(16|1|4|9|3|2)\s*[:x×/]\s*(16|9|5|1|2|3)\b", t)
    if m and f"{m.group(1)}:{m.group(2)}" in PROPORCIONES:
        return {"proporcion": f"{m.group(1)}:{m.group(2)}"}
    for patron, valor in ((r"\bcuadrad[ao]s?\b", "1:1"), (r"\b(?:historias?|stories|reels?|vertical)\b", "9:16"),
                          (r"\b(?:horizontal|panoramica)\b", "16:9"), (r"\bretrato\b", "4:5")):
        if re.search(patron, t):
            return {"proporcion": valor}
    return {}


def _lee_medida(t: str) -> dict:
    m = re.search(r"\b(\d{2,5})\s*[x×*]\s*(\d{2,5})\b", t)
    if m:
        return {"ancho": int(m.group(1)), "alto": int(m.group(2))}
    m = re.search(r"\b(\d{1,3})\s*(?:%|por ?ciento|pct)", t)
    if m and int(m.group(1)) > 0:
        return {"porcentaje": int(m.group(1))}
    m = re.search(r"\bancho\s+(?:de\s+)?(\d{2,5})\b", t) or re.search(r"\b(\d{2,5})\s*(?:px\s+)?de\s+ancho\b", t)
    if m:
        return {"ancho": int(m.group(1)), "alto": 0}
    m = re.search(r"\balto\s+(?:de\s+)?(\d{2,5})\b", t) or re.search(r"\b(\d{2,5})\s*(?:px\s+)?de\s+alto\b", t)
    if m:
        return {"ancho": 0, "alto": int(m.group(1))}
    m = re.search(r"\b(\d{2,5})\s*px\b", t)
    if m:
        return {"ancho": int(m.group(1)), "alto": 0}
    m = re.search(r"\b(\d{2,5})\s+(?:por\s+)?(\d{2,5})\b", t)            # «/imagen_redimensionar 1080 1350»
    return {"ancho": int(m.group(1)), "alto": int(m.group(2))} if m else {}


def _lee_calidad_imagen(t: str) -> dict:
    datos: dict = {}
    m = re.search(r"\bcalidad\s+(?:de\s+)?(\d{2,3})\b", t)
    if m and 10 <= int(m.group(1)) <= 100:
        datos["calidad"] = int(m.group(1))
    if re.search(r"\bsin\s+perdida\b", t):
        datos["modo"] = "sin_perdida"
    m = re.search(r"\b(\d{3,5})\s*(?:px|de ancho)\b", t)
    if m:
        datos["ancho"] = int(m.group(1))
    return datos


LECTORES = {
    "paginas": _lee_paginas, "partes": _lee_partes, "compresion": _lee_compresion, "idioma_ocr": _lee_idioma_ocr,
    "imagen_de_pagina": _lee_imagen_de_pagina, "calidad_video": _lee_calidad_video, "formato_audio": _lee_formato_audio,
    "tramo": _lee_tramo, "idioma": _lee_idioma, "formato_subtitulos": _lee_formato_subtitulos,
    "proporcion": _lee_proporcion, "medida": _lee_medida, "calidad_imagen": _lee_calidad_imagen,
}


def leer(nombre: str, texto: str) -> dict:
    """Los parámetros de Raphi que el lector `nombre` halla en el texto ({} si ninguno) (puro). Los enlaces no cuentan."""
    lector = LECTORES.get(nombre)
    return lector(_plano(texto)) if lector else {}


def _valor_como_texto(valor: str) -> str:
    """El valor de un botón de la segunda pregunta («cada_5», «4x5», «50pct») como se escribiría."""
    return (valor or "").replace("_", " ")


# Los lectores que toman números sueltos («3-7», «15»): en la leyenda del archivo, un número suele ser otra cosa («Oficio
# 2024», «Acta 15»), así que de ahí solo se toman si la leyenda nombra la opción («extraer 3-7»), es solo el dato («3-7»)
# o lo dice con palabras («páginas 3-7», «la última», «cada 5»).
SUELTOS = ("paginas", "partes")
_PAGINAS_DICHAS = re.compile(r"\b(?:paginas?|pags?|hojas?|ultimas?|primeras?|final)\b")


def _solo_numeros(texto: str) -> bool:
    palabras = palabras_de(texto)
    return bool(palabras) and all(re.fullmatch(r"[0-9x]+|z", p) for p in palabras)


def _dicho_con_palabras(nombre: str, texto: str, hallado: dict) -> bool:
    return "cada" in hallado or bool(_PAGINAS_DICHAS.search(_plano(texto)))


def dato_de(opcion: Opcion, nombre: str, texto: str = "", extra: str = "") -> dict:
    """Lo que el lector `nombre` halla para la opción (puro): primero en lo que se escribió al pedirla (`extra`: el dato de
    la orden o la respuesta a un menú) y, si ahí no está, en el texto del pedido (la leyenda del archivo). Lo de `extra`
    reemplaza a lo de la leyenda, no se le suma: «Oficio 2024» y luego «/pdf_extraer 3-7» son las páginas 3 a 7."""
    if (extra or "").strip():
        hallado = leer(nombre, extra)
        if hallado:
            return hallado
    hallado = leer(nombre, texto)
    if (hallado and nombre in SUELTOS and elegida(texto, [opcion]) is None and not _solo_numeros(texto)
            and not _dicho_con_palabras(nombre, texto, hallado)):
        return {}
    return hallado


def falta_dato(opcion: Opcion, texto: str, valor: str = "", extra: str = "") -> bool:
    """¿La opción necesita su dato y ni el texto, ni lo escrito al pedirla, ni el botón lo traen? (puro)."""
    return bool(opcion.pregunta and opcion.lee) and not valor and not dato_de(opcion, opcion.lee[0], texto, extra)


def es_dato_suelto(tema: str, texto: str) -> bool:
    """¿El texto es solo un dato («3-7», «4:5», «1080x1080», «cada 5») que contesta a una segunda pregunta? (puro)."""
    lectores = {"pdf": ("partes", "paginas"), "imagenes": ("proporcion", "medida")}.get(tema, ())
    return any(leer(n, texto) for n in lectores)


def _ext(nombre: str) -> str:
    return Path(nombre or "").suffix.lower()


def _tallo(nombre: str) -> str:
    return re.sub(r"[^\w.\-() ]+", "_", Path(nombre or "").stem)[:80] or "archivo"


def opciones_de(tema: str, nombres: list[str], texto: str = "") -> tuple[list[Opcion], str]:
    """Qué se puede hacer con lo que llegó (puro): → (opciones con su operación y sus parámetros, ayuda). Sin opciones y
    con ayuda: llegó algo que este tema no trabaja (o mezclado, o un enlace que no se baja). Sin opciones ni ayuda: no hay
    nada que hacer."""
    cat = CATALOGO.get(tema) or {}
    exts = [_ext(n) for n in nombres]
    if tema == "descargas":
        enlaces = enlaces_de(texto)
        if enlaces and not enlaces_validos(texto):
            return [], f"⚠️ Ese enlace no se puede bajar: {enlace_rechazado(enlaces[0])}."
        if enlaces:
            return list(cat.values()), ""
        return [], AYUDA[tema] if nombres else ""
    if not nombres:
        return [], ""
    if tema == "transcribir":
        return (list(cat.values()), "") if all(e in EXT_MEDIOS for e in exts) else ([], AYUDA[tema])
    if tema == "imagenes":
        if not all(e in EXT_IMAGENES for e in exts):
            return [], AYUDA[tema]
        iguales = {e.replace(".jpeg", ".jpg") for e in exts}
        # Pasar a png lo que ya es png no sirve: esa opción no se ofrece.
        return [o for o in cat.values() if not (o.operacion == "convertir_imagen" and iguales == {"." + o.clave})], ""
    if tema == "pdf":
        if all(e in EXT_PDF for e in exts):
            claves = ("comprimir", "ocr", "word", "texto", "separar", "imagenes", "info") + \
                (("unir",) if len(nombres) > 1 else ()) + ("extraer", "validar", "reparar", "pdfa", "web")
            opciones = [cat[c] for c in claves]
            return [replace(o, params={"nombre": _tallo(nombres[0]) + "_unido"}) if o.clave == "unir" else o for o in opciones], ""
        if all(e in EXT_DOCUMENTOS for e in exts):
            return [replace(cat["pdf"], operacion="a_pdf", params={})], ""
        if all(e in EXT_IMAGENES_PDF for e in exts):
            nombre = _tallo(nombres[0]) if len(nombres) == 1 else "imagenes"
            return [replace(cat["pdf"], operacion="imagenes_a_pdf", params={"nombre": nombre})], ""
        return [], AYUDA[tema]
    return [], ""


# Lo que llevan las opciones que no son de un menú: descargas sin palabra = video; transcribir = el texto.
POR_OMISION = {"descargas": "video", "transcribir": "transcribir"}


@dataclass
class Plan:
    tipo: str                                   # correr | menu | ayuda | palabra | nada
    opciones: list[Opcion] = field(default_factory=list)
    opcion: Opcion | None = None
    texto: str = ""                             # la ayuda


def _todas(tema: str) -> list[Opcion]:
    """Todas las opciones del tema, con «más» en el de PDF (para contestar a un menú con la palabra)."""
    return list((CATALOGO.get(tema) or {}).values()) + ([MAS] if tema == "pdf" else [])


def planear(tema: str, nombres: list[str], texto: str = "") -> Plan:
    """Qué hacer con un mensaje de un tema de Herramientas (puro). Con la palabra, eso; con una sola opción lógica, esa;
    con varias, el menú. Un texto suelto con una palabra o con un dato («3-7») (`palabra`) contesta al último menú."""
    opciones, ayuda = opciones_de(tema, nombres, texto)
    if not opciones:
        if ayuda:
            return Plan("ayuda", texto=ayuda)
        # Un texto corto con la palabra contesta al último menú (solo hay menús en PDF e Imágenes): «comprimir», «a word».
        if (not nombres and tema in ("pdf", "imagenes") and len(palabras_de(texto)) <= MAX_PALABRAS_RESPUESTA
                and (elegida(texto, _todas(tema)) is not None or es_dato_suelto(tema, texto))):
            return Plan("palabra")
        return Plan("nada")
    pedida = elegida(texto, opciones)
    if pedida is None and tema in POR_OMISION:
        pedida = next((o for o in opciones if o.clave == POR_OMISION[tema]), None)
    if pedida is None and len(opciones) == 1:
        pedida = opciones[0]
    if pedida is not None:
        return Plan("correr", opciones, pedida)
    return Plan("menu", opciones)


def params_de(opcion: Opcion, texto: str = "", valor: str = "", extra: str = "") -> dict:
    """Los parámetros de Raphi de una opción (puro): los fijos, los que se leen (`dato_de`: lo escrito al pedirla, `extra`,
    gana a la leyenda, `texto`) y el del botón de la segunda pregunta (`valor`); para descargar, los enlaces válidos (uno
    por línea). Solo claves que la operación declara: Raphi rechaza las demás."""
    params = dict(opcion.params)
    for nombre in opcion.lee:
        params.update(dato_de(opcion, nombre, texto, extra))
    if valor and opcion.lee:
        params.update(leer(opcion.lee[0], _valor_como_texto(valor)))
    if opcion.operacion == "descargar":
        params["url"] = "\n".join(enlaces_validos(f"{texto} {extra}"))
    if opcion.operacion == "redimensionar_imagen" and "ancho" not in params and ({"alto", "porcentaje"} & set(params)):
        params["ancho"] = 0                       # sin él, Raphi toma 1600 de ancho máximo
    return params


def resolver(opciones: list[Opcion], clave: str) -> tuple[Opcion | None, str]:
    """«recortar.4x5» → (la opción «recortar», «4x5»); «ocr» → (la opción, "") (puro)."""
    base, _, valor = (clave or "").partition(".")
    return next((o for o in opciones if o.clave == base), None), valor


def variantes_de(opcion: Opcion) -> list[Opcion]:
    """Los botones de la segunda pregunta: la misma opción con su valor en la clave (`recortar.4x5`) (puro)."""
    return [replace(opcion, clave=f"{opcion.clave}.{v}", texto=etiqueta, pregunta="", valores=())
            for v, etiqueta in opcion.valores]


def menu_principal(opciones: list[Opcion]) -> list[Opcion]:
    """Lo que el menú muestra: las principales y, si hay más, «Más…» al final (puro)."""
    principales = [o for o in opciones if not o.secundaria]
    return principales + ([MAS] if len(principales) < len(opciones) else [])


def _cuales(nombres: list[str]) -> str:
    if len(nombres) == 1:
        return f"*{nombres[0]}*"
    return f"los {len(nombres)} archivos" if nombres else "esto"


def texto_menu(nombres: list[str], opciones: list[Opcion]) -> str:
    """El menú (puro): qué se puede hacer y que también vale responder con la palabra."""
    claves = ["más" if o.clave == MAS.clave else o.clave for o in opciones]
    lista = ", ".join(claves[:-1]) + " o " + claves[-1] if len(claves) > 1 else claves[0]
    texto = f"🛠 ¿Qué hago con {_cuales(nombres)}?\nToque una opción o responda con la palabra: {lista}."
    if len(nombres) > 1 and any(o.clave == "unir" for o in opciones):   # el orden en que se unirían, antes de unir
        texto += "\nEn este orden: " + " · ".join(f"{i}. {n}" for i, n in enumerate(nombres[:MAX_SALIDAS], 1))
    return texto


def texto_mas(nombres: list[str], opciones: list[Opcion]) -> str:
    claves = [o.clave for o in opciones]
    lista = ", ".join(claves[:-1]) + " o " + claves[-1] if len(claves) > 1 else claves[0]
    return f"🛠 Más con {_cuales(nombres)}:\nToque una opción o responda con la palabra: {lista}."


def texto_pregunta(nombres: list[str], opcion: Opcion) -> str:
    """La segunda pregunta (puro): «¿Qué páginas saco? (de *a.pdf*)» y cómo se contesta escribiendo."""
    ejemplo = f" Por ejemplo: «{opcion.ejemplo}»." if opcion.ejemplo else ""
    p = opcion.pregunta or "¿Con qué dato?"
    p = p[0] + p[1:2].lower() + p[2:] if p.startswith("¿") else p[:1].lower() + p[1:]   # tras los dos puntos, minúscula
    return f"🛠 {opcion.texto}: {p} ({_cuales(nombres)})\nToque una opción o responda con el dato.{ejemplo}"


def accion_de(origen: list[int], opcion: Opcion) -> dict:
    """La acción del menú en la web (puro): `herramienta` con el mensaje de origen (el primero) y todos los del pedido."""
    return {"texto": opcion.texto, "accion": "herramienta", "mensaje_id": origen[0], "mensajes": list(origen),
            "herramienta": opcion.clave}


def _base(clave) -> str:
    return str(clave or "").partition(".")[0]


def quitar_opcion(acciones: list[dict], mensaje_id: int, clave: str) -> tuple[dict | None, list[dict]]:
    """(la acción `herramienta` pedida o None si ya se usó, las acciones que quedan) (puro).

    Una segunda pregunta se contesta una sola vez: al tocar uno de sus botones (`recortar.4x5`) o al escribir el dato
    (la clave sin valor, `recortar`), salen todos los botones de esa pregunta."""
    lista = list(acciones or [])
    propias = [a for a in lista if a.get("accion") == "herramienta" and a.get("mensaje_id") == mensaje_id]
    hallada = next((a for a in propias if a.get("herramienta") == clave), None)
    hermanas = [a for a in propias if "." in str(a.get("herramienta")) and _base(a.get("herramienta")) == _base(clave)]
    if hallada is None and "." not in (clave or "") and hermanas:
        hallada = {**hermanas[0], "herramienta": clave}
    if hallada is None:
        return None, lista
    fuera = hermanas if hermanas else [hallada]
    return hallada, [a for a in lista if not any(a is x for x in fuera) and a is not hallada]


def respuesta_a_menu(tema: str, texto: str, acciones: list[dict]) -> tuple[int, str] | None:
    """A qué opción de ESTE menú contesta un texto suelto (puro): → (mensaje de origen, clave) o None. La palabra
    («comprimir», «más», «extraer 3-7») o, si el menú es una segunda pregunta, el dato solo («3-7», «4:5»)."""
    propias = [a for a in acciones or [] if a.get("accion") == "herramienta"]
    if not propias:
        return None
    origen = propias[0].get("mensaje_id")
    claves = [str(a.get("herramienta")) for a in propias]
    o = elegida(texto, _todas(tema))
    if o is not None:
        if o.clave in claves or any(_base(c) == o.clave and "." in c for c in claves):
            return origen, o.clave
        return None
    bases = {_base(c) for c in claves if "." in c}
    if len(bases) == 1:
        base = next(iter(bases))
        op = (CATALOGO.get(tema) or {}).get(base)
        if op is not None and op.lee and leer(op.lee[0], texto):
            return origen, base
    return None


def teclado(acciones: list[dict]) -> dict:
    """Los botones del menú en Telegram (puro): `hz:<mensaje_id>:<clave>`, de a tres por fila."""
    botones = [{"text": a["texto"], "callback_data": f"hz:{a['mensaje_id']}:{a['herramienta']}"}
               for a in acciones or [] if a.get("accion") == "herramienta"]
    return {"inline_keyboard": [botones[i:i + 3] for i in range(0, len(botones), 3)]}


def leer_pulsacion(datos: str) -> tuple[int, str] | None:
    """«hz:12:comprimir» → (12, «comprimir»); None si no es de Herramientas (puro)."""
    partes = (datos or "").split(":")
    if len(partes) != 3 or partes[0] != "hz" or not partes[1].isdigit() or not partes[2]:
        return None
    return int(partes[1]), partes[2]


def tamano(n: int | None) -> str:
    """1536 → «1,5 KB»; 4404019 → «4,2 MB» (puro)."""
    n = int(n or 0)
    for unidad, base in (("GB", 1024 ** 3), ("MB", 1024 ** 2), ("KB", 1024)):
        if n >= base:
            return f"{n / base:.1f}".replace(".", ",") + f" {unidad}"
    return f"{n} B"


def linea_error(error: str) -> str:
    """Un error de Raphi en una línea, sin traza ni rutas temporales (puro)."""
    primera = (str(error or "").strip().splitlines() or ["falló"])[0]
    primera = re.sub(r"\S*/(?:rimay-herramienta-|raphi-)[^/\s]*/(?:entrada/|salida/)?", "", primera)
    return primera[:200]


def _limpia(texto) -> str:
    """Lo que dice Raphi, en una línea y sin los asteriscos que el chat leería como negrita."""
    return linea_error(str(texto or "")).replace("*", "").strip()


def notas_de(operacion: str, datos: dict | None, mensajes: list | None) -> list[str]:
    """Lo que Raphi dijo de un archivo (`datos` y `mensajes` de su informe), en líneas breves (puro)."""
    datos, mensajes = dict(datos or {}), [_limpia(m) for m in (mensajes or []) if str(m or "").strip()]
    if operacion == "info":
        notas = list(mensajes)
        paginas, con_texto = datos.get("paginas"), datos.get("con_texto")
        if isinstance(paginas, int) and isinstance(con_texto, int):
            nota = f"Con texto: {con_texto} de {paginas} páginas"
            notas.append(nota + (" (para buscar o copiar, pase por «ocr»)." if con_texto < paginas else "."))
        if datos.get("cifrado"):
            notas.append("Protegido con contraseña.")
        if datos.get("firmas"):
            n = len(datos["firmas"]) if isinstance(datos["firmas"], list) else datos["firmas"]
            notas.append(f"Firmas digitales: {n}.")
        if datos.get("pdfa"):
            notas.append(f"Declara PDF/A-{_limpia(datos['pdfa'])}.")
        if datos.get("formulario"):
            notas.append("Tiene un formulario para llenar.")
        meta = datos.get("metadatos") or {}
        for clave, etiqueta in (("Title", "Título"), ("Author", "Autor")):
            if str(meta.get(clave) or "").strip():
                notas.append(f"{etiqueta}: {_limpia(meta[clave])[:80]}")
        return notas[:MAX_NOTAS + 2]
    if operacion in ("comprimir", "comprimir_imagen"):
        return [m for m in mensajes if "→" not in m][:MAX_NOTAS]       # el antes y después ya va en la línea del archivo
    if operacion == "redimensionar_imagen" and isinstance(datos.get("tamano"), list) and len(datos["tamano"]) == 2:
        ancho, alto = datos["tamano"]
        return [f"Quedó de {ancho} × {alto} px, sin deformar (para una medida exacta, recorte antes)."] + mensajes[:MAX_NOTAS]
    if operacion == "validar" and datos.get("valido") is False and not mensajes:
        return ["Tiene problemas de estructura: pruebe «reparar»."]
    notas = mensajes[:MAX_NOTAS]
    if operacion == "validar" and datos.get("valido") is False:
        notas.append("Para arreglarlo, pruebe «reparar».")
    return notas


@dataclass
class Fila:
    """Lo que salió de una entrada (o del pedido entero, si la operación no es de lote)."""

    entrada: str = ""                       # su nombre; "" en una descarga
    antes: int | None = None                # sus bytes
    salidas: list[tuple[str, int]] = field(default_factory=list)   # (nombre, bytes)
    error: str = ""
    sin_cambio: bool = False
    notas: list[str] = field(default_factory=list)                 # lo que Raphi dijo de ella


def resumen(opcion: Opcion, filas: list[Fila], grandes: list[str] | None = None, extracto: str = "",
            cortados: int = 0) -> str:
    """El texto del resultado (puro): «✅ *COMPRIMIDO*» y, por entrada, su tamaño antes → después y lo que Raphi dijo de
    ella; una consulta (información, revisar), lo que dijo; lo que no se pudo, en una línea; lo que no sube a Telegram
    (más de 50 MB), dicho; lo que no cupo (más de 20 archivos), dicho; el texto de una transcripción, en su bloque."""
    hechas = [f for f in filas if not f.error and (f.salidas or f.sin_cambio or f.notas)]
    titulo = f"✅ *{opcion.hecho}*" if hechas else f"⚠️ *NO SE PUDO: {opcion.texto.upper()}*"
    lineas = [titulo]
    for f in filas:
        if f.error:
            lineas.append(f"❌ {f.entrada + ': ' if f.entrada else ''}{linea_error(f.error)}")
            continue
        if f.sin_cambio:
            explicacion = f.notas[0] if f.notas else "ya estaba en su mínimo; queda igual."
            lineas.append(f"➖ {f.entrada}: {explicacion}")
            continue
        if opcion.consulta and not f.salidas:
            if f.entrada:
                lineas.append(f"📄 {f.entrada}")
            lineas += [f"   {n}" for n in f.notas]
            continue
        total = sum(b for _, b in f.salidas)
        if f.entrada and f.antes and len(f.salidas) == 1:
            cambio = round((total - f.antes) * 100 / f.antes)
            ahorro = opcion.operacion in ("comprimir", "comprimir_imagen")
            pct = f" ({'+' if cambio > 0 else '−' if cambio < 0 else ''}{abs(cambio)} %)" if ahorro else ""
            lineas.append(f"📄 {f.salidas[0][0]}: {tamano(f.antes)} → {tamano(total)}{pct}")
        else:
            for nombre, b in f.salidas:
                lineas.append(f"📄 {nombre} ({tamano(b)})")
        lineas += [f"ℹ️ {n}" for n in f.notas]
    for nombre in grandes or []:
        lineas.append(f"📎 {nombre} pesa más de 50 MB: no sube a Telegram; está en el chat de Qillqa.")
    if cortados:
        consejo = ("Pida partes más grandes, por ejemplo «separar cada 10»." if opcion.operacion == "dividir"
                   else f"Pida menos páginas, por ejemplo «imagenes 1-{MAX_SALIDAS}».")
        lineas.append(f"✂️ Salieron {MAX_SALIDAS + cortados} archivos; aquí van los primeros {MAX_SALIDAS}. {consejo}")
    if extracto.strip():
        lineas += ["", "📝 TEXTO:", extracto.strip()]
    return "\n".join(lineas)


def extracto_de(texto: str, maximo: int = 2500) -> str:
    """El texto de una transcripción en un párrafo, recortado (puro)."""
    plano = re.sub(r"\s+", " ", texto or "").strip()
    return plano if len(plano) <= maximo else plano[:maximo].rsplit(" ", 1)[0] + " […]"


def clave_pedida(tema: str, clave: str | None, texto: str = "") -> str | None:
    """La opción que pide una orden (puro): la que la orden fija (`clave`, si es de este tema) o la que nombra su texto
    («/imagen webp»); sin palabra, la de siempre del tema (descargas: video; transcribir: el texto); si no, None."""
    cat = CATALOGO.get(tema) or {}
    if clave:
        return clave if _base(clave) in cat else None
    o = elegida(texto, list(cat.values()))
    return o.clave if o is not None else POR_OMISION.get(tema)


def objetivo_de(mensajes: list[dict], clave: str, usuario_id: int | None) -> tuple[str, int, list[int], list[str]] | None:
    """Sobre qué corre una orden de Herramientas (puro), mirando los mensajes recientes del tema, del más nuevo al más
    viejo (cada uno {id, autor_id, acciones, archivos: [nombres]}): el menú de un pedido de la persona que todavía ofrece
    esa opción → ("menu", origen, mensajes del pedido, nombres); si no, el último mensaje suyo con archivos →
    ("archivo", id, [id], nombres); None si no hay nada suyo."""
    por_id = {m["id"]: m for m in mensajes}
    for m in sorted(mensajes, key=lambda x: -x["id"]):
        acciones = [a for a in m.get("acciones") or [] if a.get("accion") == "herramienta"]
        if m.get("autor_id") is None and acciones:
            origen = acciones[0].get("mensaje_id")
            dueno = por_id.get(origen)
            if dueno is None or dueno.get("autor_id") != usuario_id:
                continue
            hallada, _ = quitar_opcion(acciones, origen, clave)
            if hallada is not None:
                ids = [int(i) for i in hallada.get("mensajes") or [origen]]
                nombres = [n for i in ids for n in (por_id.get(i) or {}).get("archivos", [])]
                return "menu", origen, ids, nombres
        elif m.get("autor_id") is not None and m.get("autor_id") == usuario_id and m.get("archivos"):
            return "archivo", m["id"], [m["id"]], list(m["archivos"])
    return None


# --- la bitácora de trabajos (en memoria: un reinicio la vacía) ------------------------------------------------------

ESTADOS_TRABAJO = {"en_curso": "⏳ en curso", "hecho": "✅ hecho", "con_errores": "⚠️ con errores", "fallido": "❌ no se pudo"}
MAX_TRABAJOS = 300


@dataclass
class Trabajo:
    """Una corrida de una herramienta: quién la pidió, qué, sobre qué y cómo terminó."""

    n: int
    canal_id: int
    tema: str
    clave: str
    titulo: str                                   # el de la opción: «Comprimir»
    entradas: list[str] = field(default_factory=list)
    origen: list[int] = field(default_factory=list)   # los mensajes del pedido
    usuario_id: int | None = None                 # quien lo pidió (la cuenta de Qillqa)
    extra: str = ""                               # lo que la orden o la respuesta añadió («3-7»)
    estado: str = "en_curso"
    inicio: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    fin: datetime | None = None
    resultado: str = ""                           # el resumen publicado
    archivos: list[dict] = field(default_factory=list)   # [{nombre, archivo, bytes}] guardados en el chat
    mensaje_id: int | None = None                 # el mensaje del resultado


TRABAJOS: list[Trabajo] = []


def abrir_trabajo(canal_id: int, tema: str, opcion: Opcion, clave: str, entradas: list[str], origen: list[int],
                  usuario_id: int | None, extra: str = "") -> Trabajo:
    n = (TRABAJOS[-1].n + 1) if TRABAJOS else 1
    t = Trabajo(n, canal_id, tema, clave, opcion.texto, list(entradas), list(origen), usuario_id, extra.strip())
    TRABAJOS.append(t)
    del TRABAJOS[:-MAX_TRABAJOS]
    return t


def cerrar_trabajo(t: Trabajo, filas: list[Fila], guardados: list[dict], texto: str, mensaje_id: int | None) -> None:
    errores = [f for f in filas if f.error]
    t.estado = "fallido" if len(errores) == len(filas) else "con_errores" if errores else "hecho"
    t.fin = datetime.now(timezone.utc)
    t.resultado = texto
    t.archivos = [{"nombre": a["nombre"], "archivo": a["archivo"], "bytes": a["bytes"]} for a in guardados]
    t.mensaje_id = mensaje_id


def trabajos_de(usuario_id: int | None = None, limite: int = 10) -> list[Trabajo]:
    """Los últimos trabajos (de una persona, o de todos con None), del más nuevo al más viejo."""
    return [t for t in reversed(TRABAJOS) if usuario_id is None or t.usuario_id == usuario_id][:limite]


def trabajo(n: int) -> Trabajo | None:
    return next((t for t in TRABAJOS if t.n == n), None)


def ya_hecho(origen: list[int], clave: str, extra: str = "") -> Trabajo | None:
    """El trabajo que ya corrió esa opción, con el mismo dato, sobre los mismos mensajes (para no repetirlo)."""
    return next((t for t in reversed(TRABAJOS) if origen and t.origen == list(origen) and t.clave == clave
                 and t.extra == (extra or "").strip() and t.estado in ("en_curso", "hecho")), None)


# --- lo que toca la base, Raphi y Telegram ----------------------------------------------------------------------

_PENDIENTES: set[asyncio.Task] = set()
_CANDADO_MENU = asyncio.Lock()
_PESADAS = asyncio.Semaphore(1)        # descargar y transcribir, de una en una (la máquina es la de producción)
_LIGERAS = asyncio.Semaphore(2)
_GRUPOS: dict[str, dict] = {}          # los álbumes de Telegram que van llegando (media_group_id)
ESPERA_GRUPO = 2.5
VENTANA_PEDIDO = timedelta(minutes=60)  # una orden busca el archivo de la persona entre lo de la última hora
RECIENTES = 40


def lanzar(corrutina) -> None:
    """Corre una herramienta sin hacer esperar a quien la pidió (y sin que un fallo lo toque)."""
    async def _seguro():
        try:
            await corrutina
        except Exception:  # noqa: BLE001
            log.exception("Herramientas: falló una tarea en segundo plano")
    tarea = asyncio.get_running_loop().create_task(_seguro())
    _PENDIENTES.add(tarea)
    tarea.add_done_callback(_PENDIENTES.discard)


def es_tema(canal) -> bool:
    return tema_de(getattr(canal, "clave", "")) is not None


def _motor():
    from tiqsi.modulo import opcional

    return opcional("pdf.v1")


async def _publicar(canal_id: int, texto: str, *, archivos: list[dict] | None = None, acciones: list[dict] | None = None):
    """Un mensaje del sistema firmado «Herramientas» en el tema. → (mensaje, canal)."""
    from rimay import chat as svc
    from rimay.db import SesionRimay
    from rimay.modelos import Canal

    async with SesionRimay() as sesion:
        canal = await sesion.get(Canal, canal_id)
        m = await svc.publicar(sesion, canal, autor=None, texto=texto, archivos=archivos or [], acciones=acciones or [],
                               tarjeta=dict(TARJETA))
        await sesion.commit()
        await sesion.refresh(m)
        if archivos:
            # Lo difundido al publicar no lleva el id de cada archivo (sin él, la web no lo abre): otra vez, con sus ids,
            # como hace la subida de archivos del chat.
            from tiqsi import en_vivo as difusor

            carga = svc.mensaje_dict(m, {}, (await svc.archivos_de(sesion, [m.id])).get(m.id))
            difusor.publicar(await svc.lectores_de(sesion, canal), {"tipo": "mensaje_editado", "canal_id": canal.id, "mensaje": carga})
        return m, canal


async def _a_telegram(canal, texto: str, mensaje_id: int, adjuntos: list[dict] | None = None) -> None:
    """El mismo mensaje, a su tema del grupo de Telegram (los archivos, como documentos: sin recomprimir las fotos)."""
    from rimay import telegram

    if await telegram._destino_de(canal) is not None:
        await telegram.difundir_sistema(canal, texto, "", [], dict(TARJETA), mensaje_id, adjuntos, como_documento=True)


async def avisar(canal, texto: str) -> None:
    """Un aviso corto del bot en el tema (la ayuda, «no está disponible»), aquí y en Telegram."""
    m, c = await _publicar(canal.id, texto)
    await _a_telegram(c, texto, m.id)


async def atender(canal, ids: list[int], texto: str, nombres: list[str]) -> None:
    """Lo que llegó a un tema de Herramientas (ya publicado en el chat, mensajes `ids`): se corre, se ofrece el menú, se
    dice la ayuda o se contesta al último menú con la palabra o con el dato."""
    tema = tema_de(getattr(canal, "clave", ""))
    if tema is None or not ids:
        return
    plan = planear(tema, nombres, texto)
    if plan.tipo == "correr":
        await correr(canal.id, ids, plan.opcion.clave, texto)
    elif plan.tipo == "menu":
        await ofrecer(canal, ids, nombres, menu_principal(plan.opciones))
    elif plan.tipo == "ayuda":
        await avisar(canal, plan.texto)
    elif plan.tipo == "palabra":
        menus = await _menus_del_pedido(canal.id)
        for menu in menus:
            elegido = respuesta_a_menu(tema, texto, menu.acciones)
            if elegido is not None:
                await elegir(elegido[0], elegido[1], canal.id, texto=texto)
                return


def agrupar(canal, grupo: str, mensaje_id: int, texto: str, nombres: list[str]) -> None:
    """Un álbum de Telegram llega como un mensaje por archivo, con el mismo `media_group_id`: se juntan y se atienden de
    una vez, `ESPERA_GRUPO` segundos después del último (así «unir» y «a PDF» ven todos los archivos)."""
    g = _GRUPOS.setdefault(grupo, {"canal": canal, "ids": [], "texto": "", "nombres": [], "tarea": None})
    g["ids"].append(mensaje_id)
    g["nombres"] += nombres
    g["texto"] = (g["texto"] + " " + (texto or "")).strip()
    if g["tarea"] is not None:
        g["tarea"].cancel()

    async def _luego():
        await asyncio.sleep(ESPERA_GRUPO)
        listo = _GRUPOS.pop(grupo, None)
        if listo:
            await atender(listo["canal"], listo["ids"], listo["texto"], listo["nombres"])

    g["tarea"] = asyncio.get_running_loop().create_task(_luego())
    _PENDIENTES.add(g["tarea"])
    g["tarea"].add_done_callback(_PENDIENTES.discard)


async def ofrecer(canal, ids: list[int], nombres: list[str], opciones: list[Opcion], texto: str | None = None) -> None:
    """Un menú (el principal, el de «más» o una segunda pregunta): en la web, las acciones `herramienta` del mensaje del
    sistema; en Telegram, sus botones."""
    from rimay import telegram

    texto = texto or texto_menu(nombres, opciones)
    acciones = [accion_de(ids, o) for o in opciones]
    m, c = await _publicar(canal.id, texto, acciones=acciones)
    destino = await telegram._destino_de(c)
    if destino is None:
        return
    chat, hilo = destino
    codigo, r = await telegram._enviar_detalle(telegram.cuerpo_aviso(c, texto, TARJETA, True), chat, html=True, tema=hilo,
                                               botones=teclado(acciones))
    if codigo == 200:
        await telegram.guardar_copia(m.id, {"chat": str(chat), "id": (r.get("result") or {}).get("message_id"), "hilo": hilo,
                                            "adjuntos": []})


async def _menus_recientes(canal_id: int) -> list:
    """Los menús del tema con opciones sin usar, del más nuevo al más viejo (entre los 30 mensajes del sistema últimos)."""
    from sqlalchemy import select

    from rimay.db import SesionRimay
    from rimay.modelos import Mensaje

    async with SesionRimay() as sesion:
        filas = (await sesion.execute(select(Mensaje).where(
            Mensaje.canal_id == canal_id, Mensaje.autor_id.is_(None), Mensaje.eliminado_en.is_(None))
            .order_by(Mensaje.id.desc()).limit(30))).scalars()
        return [m for m in filas if any(a.get("accion") == "herramienta" for a in m.acciones or [])]


async def _menus_del_pedido(canal_id: int) -> list:
    """Los menús vigentes del último pedido del tema (el principal, el de «más», la segunda pregunta), del más nuevo al
    más viejo: una palabra suelta contesta a ese pedido, no a uno viejo."""
    menus = await _menus_recientes(canal_id)
    if not menus:
        return []
    origen = next((a.get("mensaje_id") for a in menus[0].acciones or [] if a.get("accion") == "herramienta"), None)
    return [m for m in menus if any(a.get("accion") == "herramienta" and a.get("mensaje_id") == origen
                                    for a in m.acciones or [])]


async def _ultimo_menu(canal_id: int):
    """El menú más reciente del tema con opciones sin usar (para responderle con la palabra), o None."""
    menus = await _menus_recientes(canal_id)
    return menus[0] if menus else None


async def _menu_de(sesion, mensaje_id: int, clave: str | None = None):
    """El menú que el sistema ofreció para el mensaje `mensaje_id` y que todavía tiene la opción `clave` (el más nuevo);
    si ninguno la tiene, el más nuevo de ese pedido (para decir «Eso ya se hizo»); None si no hay."""
    from sqlalchemy import select

    from rimay.modelos import Mensaje

    menus = (await sesion.execute(select(Mensaje).where(
        Mensaje.autor_id.is_(None), Mensaje.eliminado_en.is_(None), Mensaje.id > mensaje_id,
        Mensaje.acciones.contains([{"accion": "herramienta", "mensaje_id": mensaje_id}])).order_by(Mensaje.id.desc())
        .limit(10))).scalars().all()
    if clave is not None:
        for m in menus:
            if quitar_opcion(list(m.acciones or []), mensaje_id, clave)[0] is not None:
                return m
    return menus[0] if menus else None


async def elegir(mensaje_id: int, clave: str, canal_id: int | None = None, *, texto: str | None = None,
                 quien: int | None = None) -> tuple[bool, str]:
    """Se eligió una opción de un menú (botón de Telegram, acción de la web, la palabra o una orden): sale del menú (aquí
    y en Telegram) y corre en segundo plano. Una opción ya usada no vuelve a correr. `texto`: lo que se escribió al
    elegir («extraer 3-7»: el dato); `quien`: la cuenta que la pidió, si se sabe. → (¿corre?, qué decir)."""
    from tiqsi import en_vivo as difusor

    from rimay import chat as svc
    from rimay import telegram
    from rimay.db import SesionRimay
    from rimay.modelos import Canal

    async with _CANDADO_MENU:
        async with SesionRimay() as sesion:
            menu = await _menu_de(sesion, mensaje_id, clave)
            if menu is None or (canal_id is not None and menu.canal_id != canal_id):
                return False, "Ese menú ya no está."
            accion, quedan = quitar_opcion(list(menu.acciones or []), mensaje_id, clave)
            if accion is None:
                return False, "Eso ya se hizo."
            menu.acciones = quedan
            await sesion.commit()
            canal = await sesion.get(Canal, menu.canal_id)
            difusor.publicar(await svc.lectores_de(sesion, canal), {"tipo": "mensaje_editado", "canal_id": canal.id,
                                                                    "mensaje": svc.mensaje_dict(menu, {})})
            copia = dict(menu.telegram or {})
    if copia.get("id") and str(copia.get("chat")) == str(telegram.config.telegram_chat):
        telegram.en_segundo_plano(telegram._mandar("editMessageReplyMarkup", {
            "chat_id": copia["chat"], "message_id": copia["id"], "reply_markup": json.dumps(teclado(quedan))}))
    lanzar(correr(canal.id, [int(i) for i in accion.get("mensajes") or [mensaje_id]], clave, extra=texto or "",
                  quien=quien))
    return True, "⏳ Procesando…"


async def al_pulsar(consulta: dict) -> None:
    """Un botón `hz:` del menú en Telegram: quien puede, elige; Telegram recibe la respuesta corta al toque."""
    from rimay import telegram

    pulsado = leer_pulsacion(consulta.get("data") or "")
    chat = str(((consulta.get("message") or {}).get("chat") or {}).get("id", ""))
    autorizado, _ = telegram.quien(str((consulta.get("from") or {}).get("id", "")),
                                   telegram.cuentas_autorizadas(telegram.config.telegram_cuentas))
    if pulsado is None or chat != str(telegram.config.telegram_chat):
        texto = "No entendí ese botón."
    elif not autorizado:
        texto = "Este número de Telegram no está habilitado para usar las herramientas."
    else:
        # Quién pulsó (2026-11-12): su cuenta de Qillqa, si está vinculada; el trabajo queda a su nombre.
        _, cuenta = telegram.quien(str((consulta.get("from") or {}).get("id", "")),
                                   telegram.cuentas_autorizadas(telegram.config.telegram_cuentas))
        try:
            autor = await telegram._autor(cuenta) if cuenta else None
        except Exception:  # noqa: BLE001 — sin saber quién, el trabajo corre igual (a nombre del autor del archivo)
            log.warning("Herramientas: no se supo la cuenta de quien pulsó (%s).", cuenta, exc_info=True)
            autor = None
        _, texto = await elegir(*pulsado, quien=getattr(autor, "id", None))
    await telegram._mandar("answerCallbackQuery", {"callback_query_id": consulta.get("id"), "text": texto, "show_alert": False})


async def _entradas(ids: list[int]) -> tuple[list[tuple[str, Path]], str, int | None, int | None]:
    """Los archivos de los mensajes del pedido ([(nombre, ruta)]), su texto, su canal y quién lo mandó (la cuenta del
    primer mensaje; None si lo publicó el sistema)."""
    if not ids:
        return [], "", None, None
    from sqlalchemy import select

    from rimay import chat as svc
    from rimay.db import SesionRimay
    from rimay.modelos import Mensaje, MensajeArchivo

    async with SesionRimay() as sesion:
        mensajes = (await sesion.execute(select(Mensaje).where(Mensaje.id.in_(ids)).order_by(Mensaje.id))).scalars().all()
        archivos = (await sesion.execute(select(MensajeArchivo).where(MensajeArchivo.mensaje_id.in_(ids))
                                         .order_by(MensajeArchivo.mensaje_id, MensajeArchivo.id))).scalars().all()
    entradas = [(a.nombre, ruta) for a in archivos if a.archivo and (ruta := svc.ruta_archivo(a.archivo)) is not None]
    texto = " ".join(m.texto or "" for m in mensajes if not m.eliminado_en)
    return entradas, texto, (mensajes[0].canal_id if mensajes else None), (mensajes[0].autor_id if mensajes else None)


async def _recientes(canal_id: int) -> list[dict]:
    """Los mensajes del tema de la última hora (hasta 40), como {id, autor_id, acciones, archivos: [nombres], texto}."""
    from sqlalchemy import select

    from rimay.db import SesionRimay
    from rimay.modelos import Mensaje, MensajeArchivo

    desde = datetime.now(timezone.utc) - VENTANA_PEDIDO
    async with SesionRimay() as sesion:
        mensajes = (await sesion.execute(select(Mensaje).where(
            Mensaje.canal_id == canal_id, Mensaje.eliminado_en.is_(None), Mensaje.creado_en >= desde)
            .order_by(Mensaje.id.desc()).limit(RECIENTES))).scalars().all()
        ids = [m.id for m in mensajes]
        archivos = (await sesion.execute(select(MensajeArchivo).where(MensajeArchivo.mensaje_id.in_(ids))
                                         .order_by(MensajeArchivo.id))).scalars().all() if ids else []
    nombres: dict[int, list[str]] = {}
    for a in archivos:
        if a.archivo:
            nombres.setdefault(a.mensaje_id, []).append(a.nombre)
    return [{"id": m.id, "autor_id": m.autor_id, "acciones": list(m.acciones or []), "archivos": nombres.get(m.id, []),
             "texto": m.texto or ""} for m in mensajes]


def _preparar(entradas: list[tuple[str, Path]], carpeta: Path) -> dict[str, tuple[str, int]]:
    """Cada entrada, enlazada en la carpeta temporal con su nombre de siempre (sin el prefijo del chat, para que las
    salidas se llamen como el original). → {ruta temporal: (nombre, bytes)}."""
    carpeta.mkdir(parents=True, exist_ok=True)
    mapa: dict[str, tuple[str, int]] = {}
    for nombre, ruta in entradas:
        base = re.sub(r"[^\w.\-() ]+", "_", Path(nombre).name)[:150] or "archivo" + ruta.suffix
        destino, n = carpeta / base, 2
        while destino.exists():
            destino = carpeta / f"{Path(base).stem}-{n}{Path(base).suffix}"
            n += 1
        destino.symlink_to(ruta)
        mapa[str(destino)] = (nombre, ruta.stat().st_size)
    return mapa


def _salidas_de(elemento: dict) -> list[Path]:
    salida: list[Path] = []
    for a in elemento.get("archivos") or []:
        p = Path(a)
        salida += sorted(x for x in p.rglob("*") if x.is_file()) if p.is_dir() else [p] if p.is_file() else []
    return salida


async def correr(canal_id: int, ids: list[int], clave: str, texto: str | None = None, *, extra: str = "",
                 quien: int | None = None) -> None:
    """Corre la opción `clave` sobre los mensajes `ids` y publica el resultado en el tema (aquí y en Telegram). `texto`:
    el del pedido (si no, el de los mensajes); `extra`: lo que se escribió después («3-7»); `quien`: la cuenta que lo
    pidió (si no, la del primer mensaje). «más» ofrece el resto de opciones; una opción sin su dato, la segunda pregunta."""
    from rimay import chat as svc
    from rimay.db import SesionRimay
    from rimay.modelos import Canal

    async with SesionRimay() as sesion:
        canal = await sesion.get(Canal, canal_id)
    tema = tema_de(getattr(canal, "clave", ""))
    if tema is None:
        return
    entradas, texto_db, _, autor = await _entradas(ids)
    texto = texto if texto is not None else texto_db            # el del pedido (la leyenda); `extra`, lo de después
    completo = f"{texto} {extra}".strip()
    nombres = [n for n, _ in entradas]
    opciones, _ = opciones_de(tema, nombres, completo)
    if clave == MAS.clave:
        secundarias = [o for o in opciones if o.secundaria]
        if secundarias:
            await ofrecer(canal, ids, nombres, secundarias, texto_mas(nombres, secundarias))
            return
    opcion, valor = resolver(opciones, clave)
    if opcion is None:
        await avisar(canal, f"⚠️ No puedo hacer «{_base(clave)}» con eso. " + AYUDA[tema])
        return
    if falta_dato(opcion, texto, valor, extra) and ids:
        await ofrecer(canal, ids, nombres, variantes_de(opcion), texto_pregunta(nombres, opcion))
        return
    motor = _motor()
    if motor is None:
        await avisar(canal, f"⚠️ {NO_DISPONIBLE}")
        return
    params = params_de(opcion, texto, valor, extra)
    if opcion.operacion == "descargar":
        seguros, motivo = await enlaces_seguros(completo)
        if not seguros:
            await avisar(canal, f"⚠️ Ese enlace no se puede bajar: {motivo or 'no hay un enlace válido'}.")
            return
        params["url"] = "\n".join(seguros)
    hecho = abrir_trabajo(canal.id, tema, opcion, clave, nombres or enlaces_validos(completo), ids,
                          quien if quien is not None else autor, extra)
    carpeta = Path(tempfile.mkdtemp(prefix="rimay-herramienta-"))
    aviso = None
    try:
        mapa = _preparar(entradas, carpeta / "entrada")
        trabajo_ = asyncio.ensure_future(_ejecutar(motor, opcion, list(mapa), params, carpeta / "salida"))
        try:
            informe = await asyncio.wait_for(asyncio.shield(trabajo_), ESPERA_AVISO)
        except asyncio.TimeoutError:
            aviso, _c = await _publicar(canal.id, f"⏳ Procesando {_cuales(nombres) if nombres else 'el enlace'} "
                                                  f"({opcion.clave}, trabajo n.º {hecho.n})…")
            await _a_telegram(_c, aviso.texto, aviso.id)
            informe = await trabajo_
        filas, guardados, grandes, extracto, cortados = _recoger(informe, mapa, opcion)
        texto_final = resumen(opcion, filas, grandes, extracto, cortados)
        m, c = await _publicar(canal.id, texto_final, archivos=guardados)
        cerrar_trabajo(hecho, filas, guardados, texto_final, m.id)
        await _a_telegram(c, texto_final, m.id, [{"nombre": a["nombre"], "ruta": str(svc.ruta_archivo(a["archivo"]))}
                                                for a in guardados if a["bytes"] <= MAX_TELEGRAM])
    finally:
        if hecho.estado == "en_curso":
            hecho.estado, hecho.fin = "fallido", datetime.now(timezone.utc)
            hecho.resultado = hecho.resultado or "Se interrumpió antes de terminar."
        shutil.rmtree(carpeta, ignore_errors=True)
        if aviso is not None:
            async with SesionRimay() as sesion:
                from rimay.modelos import Mensaje

                viejo = await sesion.get(Mensaje, aviso.id)
                if viejo is not None:
                    await svc.retirar(sesion, [viejo])


async def _ejecutar(motor, opcion: Opcion, rutas: list[str], params: dict, destino: Path) -> dict:
    """Raphi corre la operación (de a una pesada, de a dos ligeras). Un fallo suyo vuelve como informe con su error."""
    pesada = opcion.operacion in ("descargar", "transcribir")
    async with (_PESADAS if pesada else _LIGERAS):
        try:
            return await motor.ejecutar(opcion.operacion, rutas, params, destino=str(destino))
        except Exception as e:  # noqa: BLE001 — Raphi dice por qué (falta un programa, un parámetro): en una línea
            log.warning("Herramientas: %s falló: %s", opcion.operacion, linea_error(str(e)))
            return {"ok": False, "elementos": [{"entrada": "", "ok": False, "error": str(e) or type(e).__name__}]}


def _recoger(informe: dict, mapa: dict[str, tuple[str, int]], opcion: Opcion
             ) -> tuple[list[Fila], list[dict], list[str], str, int]:
    """Del informe de Raphi a (filas del resumen, archivos guardados en el chat, los de más de 50 MB, el texto, cuántas
    salidas no cupieron). Lo que Raphi dice de cada archivo (`datos`, `mensajes`) va en sus notas."""
    from rimay import chat as svc

    filas: list[Fila] = []
    guardados: list[dict] = []
    grandes: list[str] = []
    extracto = ""
    cortados = 0
    for e in informe.get("elementos") or []:
        nombre, antes = mapa.get(str(e.get("entrada") or ""), ("", None))
        if not nombre and len(mapa) > 1 and not e.get("error"):
            nombre, antes = f"{len(mapa)} archivos", sum(b for _, b in mapa.values())
        fila = Fila(entrada=nombre, antes=antes, error="" if e.get("ok") else (e.get("error") or "falló"),
                    sin_cambio=bool(e.get("sin_cambio")) and not e.get("archivos"),
                    notas=notas_de(opcion.operacion, e.get("datos"), e.get("mensajes")) if e.get("ok") else [])
        for p in _salidas_de(e):
            if len(guardados) >= MAX_SALIDAS:
                cortados += 1
                continue
            tam = p.stat().st_size
            if tam > MAX_GUARDAR:
                fila.salidas.append((p.name, tam))
                fila.error = f"{p.name} pesa {tamano(tam)}: es demasiado para guardarlo en el chat."
                continue
            if opcion.operacion == "transcribir" and p.suffix.lower() == ".txt" and not extracto:
                extracto = extracto_de(p.read_text(encoding="utf-8", errors="replace"))
            rel, sha, tam = svc.guardar_archivo(p, p.name)
            guardados.append({"nombre": p.name, "archivo": rel, "bytes": tam, "sha256": sha})
            fila.salidas.append((p.name, tam))
            if tam > MAX_TELEGRAM:
                grandes.append(p.name)
        if not fila.error and not fila.salidas and not fila.sin_cambio and not (opcion.consulta and fila.notas):
            fila.error = "no dejó ningún archivo."
        filas.append(fila)
    if not filas:
        filas.append(Fila(error="no devolvió nada."))
    return filas, guardados, grandes, extracto, cortados


# --- la entrada de las órdenes del asistente (`ordenes_extra/herramientas.py`) -------------------------------------------

def _que_mandar(tema: str) -> str:
    return {"pdf": "el PDF", "imagenes": "la imagen", "transcribir": "el audio o el video"}.get(tema, "el archivo")


async def pedir(canal_id: int | None, clave: str | None, texto: str = "", *, usuario_id: int | None = None) -> str:
    """Una orden del asistente en un tema de Herramientas (/pdf_comprimir a 2 MB, /imagen recortar 4:5, /descargar
    <enlace> 720): el mismo camino que el botón o la palabra. Corre sobre el último pedido de la persona en el tema (su
    menú, si lo hay; si no, su último mensaje con archivos de la última hora); en Descargas, sobre el enlace de la orden.
    No repite lo que ya se hizo. → lo que se le contesta (texto llano, breve)."""
    from rimay.db import SesionRimay
    from rimay.modelos import Canal

    canal = None
    if canal_id is not None:
        async with SesionRimay() as sesion:
            canal = await sesion.get(Canal, canal_id)
    tema = tema_de(getattr(canal, "clave", ""))
    if tema is None:
        return "Esto se hace en un tema de Tools (PDF, Descargas, Transcribir o Imágenes)."
    clave = clave_pedida(tema, clave, texto)
    if clave is None:
        return AYUDA[tema]
    opcion = (CATALOGO[tema]).get(_base(clave))
    nombre = opcion.texto if opcion else _base(clave)
    # Todo lo que se puede saber antes se dice aquí, sin lanzar nada: la respuesta a la orden no la contradice después
    # el tema («no está disponible», «no puedo hacer eso», la segunda pregunta).
    if _motor() is None:
        return NO_DISPONIBLE
    if tema == "descargas":
        seguros, motivo = await enlaces_seguros(texto)
        if not seguros:
            if enlaces_de(texto):
                return f"Ese enlace no se puede bajar: {motivo}."
            return "Pegue el enlace después de la orden, por ejemplo: /descargar https://… 720"
        lanzar(correr(canal.id, [], clave, texto, quien=usuario_id))
        cuantos = "el enlace" if len(seguros) == 1 else f"los {len(seguros)} enlaces"
        return f"⏳ {nombre}: {cuantos}, en marcha. El resultado sale en este tema; /trabajos dice cómo va."
    if usuario_id is None:
        return (f"No sé quién es usted en Qillqa (el administrador vincula su Telegram). Mientras, mande {_que_mandar(tema)} "
                f"a este tema con la palabra «{_base(clave)}» en el mensaje.")
    recientes = await _recientes(canal.id)
    objetivo = objetivo_de(recientes, clave, usuario_id)
    if objetivo is None:
        return (f"No veo {_que_mandar(tema)} suyo de la última hora en este tema. Mándelo aquí con la palabra "
                f"«{_base(clave)}» en el mensaje, o mándelo y después escriba la orden.")
    tipo, origen, ids, nombres = objetivo
    sobre = (f"«{nombres[0]}»" if len(nombres) == 1 else f"sus {len(nombres)} archivos") if nombres else "su pedido"
    aplicable, valor = resolver(opciones_de(tema, nombres)[0], clave)
    if aplicable is None and tipo == "archivo":     # un menú que todavía ofrece la opción ya dice que sirve
        return no_se_puede(tema, _base(clave), nombre, nombres, sobre)
    previo = ya_hecho(ids, clave, texto)
    if previo is not None:
        return (f"Eso ya se pidió: trabajo n.º {previo.n} ({ESTADOS_TRABAJO[previo.estado]}). "
                f"Para tener el resultado otra vez: /resultado {previo.n}")
    leyenda = " ".join(m.get("texto") or "" for m in recientes if m.get("id") in ids)
    if aplicable is not None and falta_dato(aplicable, leyenda, valor, texto):
        return (f"{nombre}, sobre {sobre}: falta el dato. {aplicable.pregunta} Repita la orden con él, por ejemplo: "
                f"«{aplicable.ejemplo}».")
    if tipo == "menu":
        ok, dicho = await elegir(origen, clave, canal.id, texto=texto, quien=usuario_id)
        if not ok:
            return dicho
    else:
        lanzar(correr(canal.id, ids, clave, extra=texto, quien=usuario_id))
    return f"⏳ {nombre}, sobre {sobre}: en marcha. El resultado sale en este tema."


def no_se_puede(tema: str, base: str, nombre: str, nombres: list[str], sobre: str) -> str:
    """Una orden que no sirve para el archivo de la persona: por qué y qué hacer (puro)."""
    if base == "unir" and len(nombres) < 2:
        como = ("Para unir, mande los PDF juntos, en un mismo mensaje (en Telegram, como álbum), y después escriba la "
                "orden o toque «Unir».")
    elif base == "pdf" and nombres and all(_ext(n) in EXT_PDF for n in nombres):
        como = "Ya es un PDF: «a PDF» es para un Word, un Excel, un PowerPoint o imágenes."
    elif tema == "pdf" and nombres and not all(_ext(n) in EXT_PDF for n in nombres):
        como = "Eso es para un PDF; con un Word, un Excel o imágenes se puede pasar a PDF (/a_pdf)."
    else:
        como = f"Eso no se hace con ese tipo de archivo; aquí se trabaja {_que_mandar(tema)}."
    return f"No puedo hacer «{nombre}» con {sobre}. {como}"
