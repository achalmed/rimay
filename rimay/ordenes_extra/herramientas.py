"""Las órdenes de Herramientas (2026-11-10): PDF, descargas, transcripciones e imágenes desde el asistente, en Telegram y
en el chat de Qillqa. Fuente: `rimay/herramientas.py` (los cuatro temas de Tools) y, por él, el contrato «pdf.v1» de
Raphi (`ejecutar`, con los `datos` y `mensajes` de su informe).

Las órdenes no tienen lógica propia: llevan al MISMO camino que el botón del menú o la palabra en el mensaje
(`herramientas.pedir`). En su tema, una orden corre sobre el último pedido de quien la escribe (su menú, si lo hay; si
no, su último mensaje con archivos de la última hora): «/pdf_comprimir a 2 MB», «/imagen recortar 4:5», «/pdf_extraer
3-7»; en Descargas, sobre el enlace que la acompaña («/descargar https://… 720»). Fuera de su tema, dice dónde y cómo se
hace. El resultado sale en el tema, firmado «Herramientas», como siempre.

- `/herramientas [pdf|imagenes|descargas|transcribir]`: qué hace cada tema, la palabra de cada opción y su dato.
- `/pdf_comprimir`, `/pdf_unir`, `/pdf_separar`, `/pdf_extraer`, `/pdf_ocr`, `/pdf_texto`, `/pdf_word`, `/pdf_imagenes`,
  `/pdf_info`, `/pdf_revisar`, `/pdf_reparar`, `/pdf_pdfa`, `/pdf_web`, `/a_pdf`.
- `/imagen <qué>`, `/imagen_comprimir`, `/imagen_redes`, `/imagen_redimensionar`, `/imagen_recortar`, `/imagen_convertir`.
- `/descargar <enlace> [calidad|audio]` (`/descargar_video`), `/descargar_audio <enlace> [formato]`.
- `/transcribir [idioma]` (`/transcribir_audio`, `/transcribir_video`), `/subtitulos [vtt]`, `/traducir_audio`.
- `/trabajos [todos]`, `/trabajo <n>` (`/pdf_estado`, `/descargar_estado`, `/transcripcion_estado`…) y `/resultado <n>`
  (`/pdf_resultado`, `/descargar_resultado`, `/imagen_resultado`, `/transcripcion_texto`): quién pidió qué, cómo terminó y
  sus archivos otra vez, desde el último arranque de Qillqa (la bitácora vive en memoria).

Nada de esto cambia datos de Qillqa: no hay operaciones que confirmar. `/pdf` es de la Mesa de Partes (el documento de
un recibido); `/imagen_info`, `/transcripcion_doc`, `/transcripcion_acta` y consultar un enlace antes de bajarlo no se
hicieron: no tienen fuente (ver la nota de entrega del grupo).
"""

from __future__ import annotations

import mimetypes
import re

from rimay import herramientas as hz
from rimay import ordenes
from rimay import ordenes_formato as f
from rimay.ordenes import Adjunto, Boton, Contexto, ModuloAusente, Respuesta, contrato, modulo, orden

modulo("herramientas", "🛠", "Herramientas",
       "PDF, descargas, transcripciones e imágenes: se manda el archivo o el enlace a su tema de Tools y vuelve el "
       "resultado, en Telegram y en Qillqa.")

T_PDF, T_DESCARGAS, T_TRANSCRIBIR, T_IMAGENES = (hz.CLAVE_DE[t] for t in ("pdf", "descargas", "transcribir", "imagenes"))
TOOLS = (T_PDF, T_DESCARGAS, T_TRANSCRIBIR, T_IMAGENES)
CON_CONSULTAS = TOOLS + ("consultas",)
EMOJI = {"pdf": "📄", "descargas": "⬇️", "transcribir": "🎙️", "imagenes": "🖼️"}
TEMA_DICHO = {"pdf": "pdf", "pdfs": "pdf", "documentos": "pdf", "imagen": "imagenes", "imagenes": "imagenes",
              "fotos": "imagenes", "foto": "imagenes", "descargas": "descargas", "descargar": "descargas",
              "video": "descargas", "videos": "descargas", "audio": "descargas", "transcribir": "transcribir",
              "transcripcion": "transcribir", "transcripciones": "transcribir"}
COMO = {
    "pdf": "Mande el PDF (o varios, o un Word, Excel o PowerPoint, o imágenes) con la palabra en el mensaje; sin palabra, "
           "el bot pregunta con botones.",
    "descargas": "Pegue el enlace (solo, o con /descargar); sin palabra, baja el video.",
    "transcribir": "Mande el audio, la nota de voz o el video; sin palabra, vuelve el texto.",
    "imagenes": "Mande la imagen (o varias) con la palabra en el mensaje; sin palabra, el bot pregunta con botones.",
}
MAX_LINEAS_RESULTADO = 12
# Un archivo con la leyenda «/pdf_comprimir» entra al tema y la herramienta lee la leyenda (`telegram._comando`, desde
# el 2026-11-10): la orden puede ir en la leyenda o en un mensaje aparte, después del archivo.
EN_TELEGRAM = ""


def _llano(texto: str) -> str:
    return hz.normalizar(texto).strip()


def _que(tema: str) -> str:
    return {"pdf": "el PDF", "imagenes": "la imagen", "transcribir": "el audio o el video"}.get(tema, "el archivo")


def _en_su_tema(tema: str, ctx: Contexto) -> bool:
    return ctx.tema == hz.CLAVE_DE[tema] and ctx.canal_id is not None


def _fuera(tema: str, palabra: str) -> str:
    """Una orden de Herramientas escrita fuera de su tema: dónde y cómo se hace (no corre aquí: el resultado es del tema)."""
    nombre = hz.nombre_del_tema(tema)
    if tema == "descargas":
        como = "pegue ahí el enlace, solo o con /descargar" + (f", y la palabra «{palabra}»" if palabra else "")
    elif tema == "pdf" and palabra == "pdf":     # a PDF: un Word, un Excel o imágenes, y se convierte solo
        como = "mande ahí el Word, el Excel, el PowerPoint o las imágenes, y vuelve el PDF"
    else:
        como = (f"mande ahí {_que(tema)}" + (f" con la palabra «{palabra}» en el mensaje" if palabra else "")
                + ", o mándelo y después escriba la orden")
    return f.armar(f.encabezado("🛠", f"Herramientas · {nombre}"), f.e(f"Esto se hace en el tema «{nombre}»: {como}."),
                   f.pie(hz.LIMITES))


async def _pedir(tema: str, clave: str | None, args: str, ctx: Contexto):
    """El camino común de toda orden de Herramientas: en su tema, `herramientas.pedir`; fuera, cómo se hace."""
    if not _en_su_tema(tema, ctx):
        nombrada = hz.elegida(args, list(hz.CATALOGO[tema].values()))
        return _fuera(tema, hz._base(clave) if clave else (nombrada.clave if nombrada else ""))
    dicho = await hz.pedir(ctx.canal_id, clave, args, usuario_id=ctx.usuario_id)
    return Respuesta(f.e(dicho), botones=[Boton("📋 Mis trabajos", "/trabajos")])


def _registrar(nombre: str, tema: str, clave: str | None, descripcion: str, ejemplo: str = "", alias: tuple = (),
               menu: bool = False, frases: tuple = ()) -> None:
    @orden(nombre, "herramientas", descripcion, ejemplo, alias, menu, temas=(hz.CLAVE_DE[tema],), frases=frases)
    async def _manejar(args: str, ctx: Contexto):
        return await _pedir(tema, clave, args, ctx)


# --- la ayuda de los temas -----------------------------------------------------------------------------------------------

def _linea_opcion(o: hz.Opcion) -> str:
    texto = "A PDF (un Word, Excel, PowerPoint o imágenes)" if o.clave == "pdf" else o.texto
    dato = f"  <i>«{f.e(o.clave)} {f.e(o.ejemplo)}»</i>" if o.ejemplo else ""
    return f"• <b>{f.e(o.clave)}</b> · {f.e(texto)}{dato}"


def ayuda_tema(tema: str) -> str:
    """Lo que hace un tema de Tools: cómo se pide, la palabra de cada opción con su dato, sus órdenes y los límites."""
    nombre = hz.nombre_del_tema(tema)
    opciones = list(hz.CATALOGO[tema].values())
    principales = [_linea_opcion(o) for o in opciones if not o.secundaria]
    mas = [_linea_opcion(o) for o in opciones if o.secundaria]
    propias = [f"/{o.nombre}" for o in ordenes.del_tema(hz.CLAVE_DE[tema]) if o.modulo == "herramientas"]
    return f.armar(
        f.encabezado(EMOJI[tema], nombre),
        f.e(COMO[tema] + ("" if tema == "descargas" or not EN_TELEGRAM else " " + EN_TELEGRAM)),
        f.seccion("Qué hace (la palabra y su dato)", principales),
        f.seccion("Con «más»", mas),
        f.seccion("Órdenes", ["  ".join(propias)] if propias else []),
        f.pie(hz.LIMITES + " /trabajos: los suyos y cómo van."),
    )


def ayuda_general() -> str:
    bloques = []
    for tema in ("pdf", "imagenes", "descargas", "transcribir"):
        claves = [o.clave for o in hz.CATALOGO[tema].values() if not o.secundaria and o.clave != "pdf"]
        bloques.append(f"{EMOJI[tema]} <b>{f.e(hz.nombre_del_tema(tema))}</b>\n{f.e(', '.join(claves))}")
    return f.armar(f.encabezado("🛠", "Herramientas"),
                   f.e("Se manda el archivo (o el enlace) a su tema y vuelve el resultado en el mismo tema, aquí y en "
                       "Qillqa. En cada tema, /herramientas explica la palabra de cada opción y su dato."),
                   *bloques, f.pie(hz.LIMITES))


@orden("herramientas", "herramientas", "Qué hace cada tema de Tools",
       "pdf", alias=("tools",), temas=CON_CONSULTAS, frases=("herramientas", "que herramientas hay"))
async def _herramientas(args: str, ctx: Contexto) -> str:
    pedido = _llano(args)
    if pedido:
        tema = TEMA_DICHO.get(pedido) or hz.tema_de(pedido)
        if tema is None:
            return f.armar(f.nada(f"No conozco el tema «{args.strip()}»."),
                           "Puede pedir: <code>pdf</code>, <code>imagenes</code>, <code>descargas</code> o "
                           "<code>transcribir</code>.")
        return ayuda_tema(tema)
    tema = hz.tema_de(ctx.tema)
    return ayuda_tema(tema) if tema else ayuda_general()


# --- PDF ----------------------------------------------------------------------------------------------------------------

_registrar("pdf_comprimir", "pdf", "comprimir", "Comprimir un PDF", "a 2 MB",
           ("comprimir_pdf",), menu=True, frases=("comprimir pdf",))
_registrar("pdf_unir", "pdf", "unir", "Unir PDF", "",
           ("unir_pdf",), frases=("unir pdf",))
_registrar("pdf_separar", "pdf", "separar", "Separar un PDF", "cada 5",
           ("pdf_dividir",), frases=("separar pdf", "dividir pdf"))
_registrar("pdf_extraer", "pdf", "extraer", "Extraer páginas de un PDF", "3-7", ("pdf_paginas",),
           frases=("extraer paginas",))
_registrar("pdf_ocr", "pdf", "ocr", "Reconocer texto (OCR)", "en inglés",
           frases=("ocr pdf",))
_registrar("pdf_texto", "pdf", "texto", "PDF a texto", frases=("pdf a texto",))
_registrar("pdf_word", "pdf", "word", "PDF a Word", "", ("pdf_a_word",),
           frases=("pdf a word",))
_registrar("pdf_imagenes", "pdf", "imagenes", "PDF a imágenes", "1-5 en jpg",
           frases=("pdf a imagenes",))
_registrar("pdf_info", "pdf", "info", "Datos de un PDF", "",
           ("pdf_metadatos",), frases=("informacion del pdf",))
_registrar("pdf_revisar", "pdf", "validar", "Revisar si un PDF está dañado", "", ("pdf_validar",),
           frases=("pdf danado",))
_registrar("pdf_reparar", "pdf", "reparar", "Reparar un PDF", frases=("reparar pdf",))
_registrar("pdf_pdfa", "pdf", "pdfa", "PDF a PDF/A")
_registrar("pdf_web", "pdf", "web", "Optimizar un PDF para la web", "", ("pdf_linearizar",))
_registrar("a_pdf", "pdf", "pdf", "Convertir a PDF", "", ("pdf_convertir",),
           frases=("convertir a pdf",))


# --- Imágenes -----------------------------------------------------------------------------------------------------------

@orden("imagen", "herramientas", "Editar una imagen",
       "recortar 4:5", menu=True, temas=(T_IMAGENES,))
async def _imagen(args: str, ctx: Contexto):
    if not args.strip():
        return ayuda_tema("imagenes")
    return await _pedir("imagenes", None, args, ctx)


_registrar("imagen_comprimir", "imagenes", "comprimir", "Comprimir una imagen", "calidad 60",
           frases=("comprimir imagen", "comprimir foto"))
_registrar("imagen_redes", "imagenes", "redes", "Imagen a medida para redes")
_registrar("imagen_redimensionar", "imagenes", "redimensionar", "Cambiar la medida de una imagen",
           "1080x1080", frases=("redimensionar imagen", "redimensionar foto"))
_registrar("imagen_recortar", "imagenes", "recortar", "Recortar una imagen", "4:5",
           frases=("recortar imagen", "recortar foto"))

_FORMATOS_IMAGEN = ("png", "jpg", "webp")


@orden("imagen_convertir", "herramientas", "Cambiar el formato de una imagen", "webp", menu=False,
       temas=(T_IMAGENES,), frases=("convertir imagen", "convertir foto"))
async def _imagen_convertir(args: str, ctx: Contexto):
    formato = next((x for x in hz.palabras_de(args) if x in _FORMATOS_IMAGEN or x == "jpeg"), None)
    if formato is None:
        if not _en_su_tema("imagenes", ctx):
            return _fuera("imagenes", "png, jpg o webp")
        return Respuesta(f.uso("/imagen_convertir", "webp", "Diga a qué formato: png, jpg o webp."),
                         botones=[Boton(x.upper(), f"/imagen_convertir {x}") for x in _FORMATOS_IMAGEN])
    return await _pedir("imagenes", "jpg" if formato == "jpeg" else formato, args, ctx)


# --- Descargas ----------------------------------------------------------------------------------------------------------

_registrar("descargar", "descargas", None, "Descargar un video", "https://… 720",
           ("descargar_video",), menu=True, frases=("descargar video", "bajar video"))
_registrar("descargar_audio", "descargas", "audio", "Descargar el audio",
           "https://… m4a", frases=("descargar audio", "bajar audio"))


# --- Transcribir --------------------------------------------------------------------------------------------------------

_registrar("transcribir", "transcribir", None, "Transcribir audio o video", "en inglés",
           ("transcribir_audio", "transcribir_video"), menu=True, frases=("transcribir audio", "transcribir video"))
_registrar("subtitulos", "transcribir", "subtitulos", "Subtítulos de un audio o video", "vtt",
           ("transcribir_srt",), frases=("sacar subtitulos",))
_registrar("traducir_audio", "transcribir", "traducir", "Traducir al inglés un audio o video", "del portugués",
           frases=("traducir audio", "traducir video"))


# --- los trabajos: quién pidió qué y cómo terminó ------------------------------------------------------------------------

def _sobre(t: hz.Trabajo) -> str:
    if not t.entradas:
        return "sin archivo"
    return t.entradas[0] if len(t.entradas) == 1 else f"{len(t.entradas)} archivos"


def _duracion(t: hz.Trabajo) -> str:
    if t.fin is None:
        return ""
    s = int((t.fin - t.inicio).total_seconds())
    return f"{s} s" if s < 90 else f"{s // 60} min {s % 60:02d} s"


async def _nombres(ids) -> dict:
    """Los nombres de las cuentas (por «identidad.v1»); sin el contrato, ninguno (se muestra el número de la cuenta)."""
    try:
        c = contrato("identidad.v1", "Cuentas")
    except ModuloAusente:
        return {}
    salida = {}
    for i in {x for x in ids if x is not None}:
        try:
            ficha = await c.cuenta(i)
        except Exception:  # noqa: BLE001: sin el nombre, el número basta
            ficha = None
        if ficha:
            salida[i] = ficha.get("nombre") or ficha.get("usuario") or ""
    return salida


def _suyo(t: hz.Trabajo, ctx: Contexto) -> bool:
    return ctx.es_admin or (ctx.usuario_id is not None and t.usuario_id == ctx.usuario_id)


def _buscar_trabajo(args: str, ctx: Contexto, orden_: str):
    """(trabajo, None) o (None, la respuesta que corresponde: falta el número, no existe)."""
    m = re.search(r"\d+", args or "")
    if m is None:
        return None, f.uso(f"/{orden_}", "3", "Escriba el número del trabajo (lo dice /trabajos).")
    t = hz.trabajo(int(m.group(0)))
    if t is None:
        return None, f.nada(f"No hay un trabajo n.º {m.group(0)} desde el último arranque de Qillqa.")
    if not _suyo(t, ctx):
        raise PermissionError("Ese trabajo lo pidió otra persona.")
    return t, None


@orden("trabajos", "herramientas", "Mis trabajos de Tools", "todos", ("mis_trabajos",),
       menu=True, temas=CON_CONSULTAS, frases=("mis trabajos", "estado de mis trabajos"))
async def _trabajos(args: str, ctx: Contexto):
    todos = _llano(args) in ("todos", "todas") and ctx.es_admin
    if ctx.usuario_id is None and not todos:
        return f.nada("No sé quién es usted en Qillqa (el administrador vincula su Telegram): no puedo separar sus "
                      "trabajos de los demás.")
    lista = hz.trabajos_de(None if todos else ctx.usuario_id, limite=10)
    titulo = "Trabajos de Tools" if todos else "Mis trabajos de Tools"
    pie = "Desde el último arranque de Qillqa. /trabajo <n>: el detalle; /resultado <n>: sus archivos."
    if not lista:
        return f.armar(f.encabezado("🛠", titulo), f.nada("No hay trabajos desde el último arranque de Qillqa."), f.pie(pie))
    nombres = await _nombres([t.usuario_id for t in lista]) if todos else {}
    ancho = f.ancho_de(t.n for t in lista)
    filas = []
    for t in lista:
        detalle = [hz.ESTADOS_TRABAJO.get(t.estado, t.estado), f.hora(t.inicio), hz.nombre_del_tema(t.tema)]
        if todos:
            detalle.append(nombres.get(t.usuario_id) or (f"cuenta n.º {t.usuario_id}" if t.usuario_id else "sin cuenta"))
        filas.append(f.fila(t.n, f"{t.titulo} · {f.corto(_sobre(t), 50)}", " · ".join(x for x in detalle if x), ancho))
    plural = "el último" if len(lista) == 1 else f"los últimos {len(lista)}"
    return Respuesta(f.armar(f.encabezado("🛠", titulo, plural), "\n".join(filas), f.pie(pie)),
                     botones=[Boton(f"Trabajo {t.n}", f"/trabajo {t.n}") for t in lista[:4]])


@orden("trabajo", "herramientas", "Detalle de un trabajo de Tools", "3",
       ("pdf_estado", "descargar_estado", "transcripcion_estado", "imagen_estado"), menu=False, temas=CON_CONSULTAS)
async def _trabajo(args: str, ctx: Contexto):
    t, respuesta = _buscar_trabajo(args, ctx, "trabajo")
    if t is None:
        return respuesta
    resultado = [f.e(x) for x in t.resultado.replace("*", "").splitlines() if x.strip()]
    if len(resultado) > MAX_LINEAS_RESULTADO:
        resultado = resultado[:MAX_LINEAS_RESULTADO] + [f"<i>… y {len(resultado) - MAX_LINEAS_RESULTADO} líneas más, en el tema</i>"]
    texto = f.armar(
        f.encabezado("🛠", f"Trabajo n.º {t.n} · {t.titulo}", hz.nombre_del_tema(t.tema)),
        "\n".join(x for x in (
            f.campo("Estado", hz.ESTADOS_TRABAJO.get(t.estado, t.estado)),
            f.campo("Sobre", f.corto(", ".join(t.entradas), 160)),
            f.campo("Con", t.extra),
            f.campo("Pedido", f.fecha(t.inicio, con_hora=True)),
            f.campo("Tardó", _duracion(t)),
            f.campo("Archivos", len(t.archivos) or ""),
        ) if x),
        f.seccion("Resultado", resultado),
    )
    botones = [Boton("📎 Los archivos", f"/resultado {t.n}")] if t.archivos else []
    return Respuesta(texto, botones=botones + [Boton("📋 Mis trabajos", "/trabajos")])


@orden("resultado", "herramientas", "Archivos de un trabajo de Tools", "3",
       ("pdf_resultado", "descargar_resultado", "imagen_resultado", "transcripcion_texto"), menu=False,
       temas=CON_CONSULTAS)
async def _resultado(args: str, ctx: Contexto):
    t, respuesta = _buscar_trabajo(args, ctx, "resultado")
    if t is None:
        return respuesta
    cabeza = f.encabezado("📎", f"Trabajo n.º {t.n} · {t.titulo}", f.corto(_sobre(t), 60))
    if not t.archivos:
        motivo = "Todavía está en curso." if t.estado == "en_curso" else "Ese trabajo no dejó archivos."
        return f.armar(cabeza, f.nada(motivo), f.pie("/trabajo " + str(t.n) + ": lo que dijo."))
    from rimay import chat as svc

    adjuntos, avisos = [], []
    nombre_tema = hz.nombre_del_tema(t.tema)
    for a in t.archivos:
        ruta = svc.ruta_archivo(a.get("archivo") or "")
        if ruta is None:
            avisos.append(f"{a['nombre']}: ya no está en el chat.")
        elif int(a.get("bytes") or 0) > hz.MAX_TELEGRAM:
            avisos.append(f"{a['nombre']} pesa más de 50 MB: está en el chat de Qillqa, en «{nombre_tema}».")
        elif len(adjuntos) >= ordenes.MAX_ADJUNTOS:
            avisos.append(f"{a['nombre']}: en el tema «{nombre_tema}» (aquí van {ordenes.MAX_ADJUNTOS} como mucho).")
        else:
            adjuntos.append(Adjunto(a["nombre"], ruta=str(ruta),
                                    tipo=mimetypes.guess_type(a["nombre"])[0] or "application/octet-stream"))
    lineas = [f.e(x) for x in avisos]
    if not adjuntos:
        return f.armar(cabeza, f.nada("No hay archivos que mandar aquí."), "\n".join(lineas))
    total = f"{len(adjuntos)}" + (f" de {len(t.archivos)}" if len(adjuntos) < len(t.archivos) else "")
    return Respuesta(f.armar(cabeza, f.campo("Archivos", total, "📂"), "\n".join(lineas)), adjuntos=adjuntos)


async def pdf_en_tools(args: str, ctx: Contexto):
    """«/pdf comprimir» en «Tools · PDF»: lo que la Mesa de Partes (dueña de `/pdf <n>`) puede delegar aquí cuando no le
    llega un número y el tema es de Tools; sin argumentos, la ayuda del tema."""
    return ayuda_tema("pdf") if not args.strip() else await _pedir("pdf", None, args, ctx)
