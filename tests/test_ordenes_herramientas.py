"""Las órdenes de Herramientas del asistente (2026-11-10, `rimay/ordenes_extra/herramientas.py`): puras, sin base ni red.
`herramientas.pedir` (el camino del botón y de la palabra) se sustituye por uno que anota; la bitácora de trabajos se
llena a mano; los contratos se simulan sustituyendo `tiqsi.modulo.opcional`. Los datos son inventados."""
import asyncio
import re

import pytest
import tiqsi.modulo

from rimay import herramientas as hz


@pytest.fixture(autouse=True)
def bitacora_limpia(monkeypatch):
    monkeypatch.setattr(hz, "TRABAJOS", [])


@pytest.fixture
def pedidos(monkeypatch):
    anotados = []

    async def pedir(canal_id, clave, texto="", *, usuario_id=None):
        anotados.append((canal_id, clave, texto, usuario_id))
        return "⏳ Comprimir, sobre «a.pdf»: en marcha. El resultado sale en este tema."

    monkeypatch.setattr(hz, "pedir", pedir)
    return anotados


def _ctx(registro, **k):
    datos = {"cuenta": "ana", "usuario_id": 7, "rol": "asesor", "canal_id": 5}
    datos.update(k)
    return registro.Contexto(**datos)


def _corre(registro, texto, ctx):
    return asyncio.run(registro.atender(texto, ctx))


def _llano(html):
    return re.sub(r"<[^>]+>", "", html)


# --- el registro --------------------------------------------------------------------------------------------------------

def test_nombres_validos_y_pocas_en_el_menu(registro):
    propias = [o for o in registro.REGISTRO if o.modulo == "herramientas"]
    assert "herramientas" in registro.MODULOS and len(propias) >= 25
    for o in propias:
        assert re.fullmatch(r"[a-z0-9_]{1,32}", o.nombre) and all(re.fullmatch(r"[a-z0-9_]{1,32}", a) for a in o.alias)
        assert o.temas and all(t in hz.TEMAS or t == "consultas" for t in o.temas), o.nombre
        assert not o.escribe                                       # no cambian datos de Qillqa: nada que confirmar
    assert sorted(o.nombre for o in propias if o.menu) == ["descargar", "herramientas", "imagen", "pdf_comprimir",
                                                           "trabajos", "transcribir"]
    assert len(registro.menu()) <= 100
    # Los nombres del catálogo del autor que son la misma capacidad, como otro nombre de la orden.
    for alias, nombre in (("pdf_estado", "trabajo"), ("transcripcion_texto", "resultado"), ("descargar_video", "descargar"),
                          ("pdf_a_word", "pdf_word"), ("pdf_dividir", "pdf_separar"), ("transcribir_audio", "transcribir")):
        assert registro.buscar_orden(alias).nombre == nombre
    # `/pdf` es de la Mesa de Partes (el documento de un recibido): no se pisa.
    assert registro.buscar_orden("pdf").modulo == "mesa"


# --- en su tema y fuera de él -------------------------------------------------------------------------------------------

def test_fuera_de_su_tema_dice_donde_y_no_corre(registro, pedidos):
    r = _corre(registro, "/pdf_comprimir a 2 MB", _ctx(registro, tema="general"))
    texto = _llano(r.texto)
    assert "Tools · PDF" in texto and "«comprimir»" in texto and "20 MB" in texto and pedidos == []
    texto = _llano(_corre(registro, "/descargar_audio https://youtu.be/x", _ctx(registro, tema="consultas")).texto)
    assert "Tools · Descargar video y audio" in texto and "«audio»" in texto and pedidos == []
    texto = _llano(_corre(registro, "/a_pdf", _ctx(registro, tema="consultas")).texto)
    assert "el Word, el Excel, el PowerPoint o las imágenes" in texto


def test_en_su_tema_va_al_camino_de_siempre(registro, pedidos):
    ctx = _ctx(registro, tema="herramientas-pdf")
    r = _corre(registro, "/pdf_comprimir a 2 MB", ctx)
    assert pedidos == [(5, "comprimir", "a 2 MB", 7)]
    assert r.texto.startswith("⏳ Comprimir, sobre «a.pdf»") and r.botones[0].orden == "/trabajos"
    _corre(registro, "/pdf_extraer 3-7", ctx)
    _corre(registro, "/pdf_revisar", ctx)
    _corre(registro, "/pdf_a_word", ctx)
    assert [p[1:3] for p in pedidos[1:]] == [("extraer", "3-7"), ("validar", ""), ("word", "")]
    img = _ctx(registro, tema="herramientas-imagenes")
    _corre(registro, "/imagen recortar 4:5", img)
    _corre(registro, "/imagen_redimensionar 1080x1080", img)
    _corre(registro, "/imagen_convertir a webp", img)
    _corre(registro, "/descargar https://youtu.be/abc 720", _ctx(registro, tema="herramientas-descargas"))
    _corre(registro, "/transcribir en inglés", _ctx(registro, tema="herramientas-transcribir"))
    assert [p[1:3] for p in pedidos[4:]] == [(None, "recortar 4:5"), ("redimensionar", "1080x1080"), ("webp", "a webp"),
                                            (None, "https://youtu.be/abc 720"), (None, "en inglés")]


def test_imagen_sin_dato_explica_o_pregunta(registro, pedidos):
    img = _ctx(registro, tema="herramientas-imagenes")
    assert "recortar" in _llano(_corre(registro, "/imagen", img).texto) and pedidos == []
    r = _corre(registro, "/imagen_convertir", img)
    assert "Falta un dato" in r.texto and [b.orden for b in r.botones] == ["/imagen_convertir png", "/imagen_convertir jpg",
                                                                            "/imagen_convertir webp"]
    assert pedidos == []


def test_un_invitado_no_las_usa(registro, pedidos):
    r = _corre(registro, "/pdf_comprimir", _ctx(registro, tema="herramientas-pdf", rol="invitado"))
    assert "Sin permiso" in r.texto and pedidos == []


# --- la ayuda de los temas ----------------------------------------------------------------------------------------------

def test_la_ayuda_de_cada_tema(registro):
    texto = _llano(_corre(registro, "/herramientas", _ctx(registro, tema="herramientas-pdf")).texto)
    for esperado in ("TOOLS · PDF", "comprimir · Comprimir  «comprimir a 2 MB»", "Con «más»", "extraer · Extraer páginas",
                     "/pdf_comprimir", "/pdf_extraer", "20 MB", "50 MB"):
        assert esperado in texto, esperado
    assert "recortar · Recortar  «recortar 4:5»" in _llano(_corre(registro, "/herramientas imágenes", _ctx(registro)).texto)
    general = _llano(_corre(registro, "/herramientas", _ctx(registro, tema="general")).texto)
    assert all(n in general for n in ("Tools · PDF", "Tools · Imágenes", "Tools · Descargar video y audio",
                                      "Tools · Transcribir"))
    assert "No conozco el tema" in _corre(registro, "/herramientas cocina", _ctx(registro)).texto


# --- los trabajos -------------------------------------------------------------------------------------------------------

def _trabajos():
    comprimir = hz.CATALOGO["pdf"]["comprimir"]
    a = hz.abrir_trabajo(5, "pdf", comprimir, "comprimir", ["informe.pdf"], [20], 7)
    hz.cerrar_trabajo(a, [hz.Fila("informe.pdf", 900, [("informe_comprimido.pdf", 300)])],
                      [{"nombre": "informe_comprimido.pdf", "archivo": "chat/2026-11/ab_informe_comprimido.pdf",
                        "bytes": 300, "sha256": "s"}], "✅ *COMPRIMIDO*\n📄 informe_comprimido.pdf: 900 B → 300 B (−67 %)", 61)
    b = hz.abrir_trabajo(5, "descargas", hz.CATALOGO["descargas"]["video"], "video", ["https://youtu.be/abc"], [], 9)
    return a, b


def test_mis_trabajos_y_los_de_todos(registro, monkeypatch):
    _trabajos()
    r = _corre(registro, "/trabajos", _ctx(registro, tema="herramientas-pdf"))
    texto = _llano(r.texto)
    assert "Comprimir · informe.pdf" in texto and "✅ hecho" in texto and "youtu.be" not in texto
    assert [b.orden for b in r.botones] == ["/trabajo 1"]
    # «todos» solo para el administrador, con el nombre de cada cuenta si «identidad.v1» está.

    class Identidad:
        async def cuenta(self, i):
            return {7: {"nombre": "Ana Prueba"}, 9: {"nombre": "Luis Ejemplo"}}.get(i)

    monkeypatch.setattr(tiqsi.modulo, "opcional", lambda nombre: Identidad() if nombre == "identidad.v1" else None)
    admin = _llano(_corre(registro, "/trabajos todos", _ctx(registro, rol="administrador", usuario_id=1)).texto)
    assert "Luis Ejemplo" in admin and "Ana Prueba" in admin and "⏳ en curso" in admin
    asesor = _llano(_corre(registro, "/trabajos todos", _ctx(registro)).texto)
    assert "Luis" not in asesor
    assert "No sé quién es usted" in _corre(registro, "/mis_trabajos", _ctx(registro, usuario_id=None)).texto
    assert "No hay trabajos" in _llano(_corre(registro, "/trabajos", _ctx(registro, usuario_id=3)).texto)


def test_el_detalle_de_un_trabajo(registro):
    _trabajos()
    r = _corre(registro, "/pdf_estado 1", _ctx(registro))
    texto = _llano(r.texto)
    assert "TRABAJO N.º 1 · COMPRIMIR" in texto and "Estado: ✅ hecho" in texto and "Sobre: informe.pdf" in texto
    assert "📄 informe_comprimido.pdf: 900 B → 300 B (−67 %)" in texto and "*" not in texto
    assert [b.orden for b in r.botones] == ["/resultado 1", "/trabajos"]
    assert "lo pidió otra persona" in _corre(registro, "/trabajo 2", _ctx(registro)).texto
    assert "No hay un trabajo n.º 8" in _corre(registro, "/trabajo 8", _ctx(registro)).texto
    assert "Falta un dato" in _corre(registro, "/trabajo", _ctx(registro)).texto


def test_el_resultado_otra_vez(registro, monkeypatch, tmp_path):
    from rimay import chat as svc

    a, _ = _trabajos()
    archivo = tmp_path / "ab_informe_comprimido.pdf"
    archivo.write_bytes(b"%PDF")
    monkeypatch.setattr(svc, "ruta_archivo", lambda rel: archivo if rel.endswith("informe_comprimido.pdf") else None)
    r = _corre(registro, "/pdf_resultado 1", _ctx(registro))
    (adjunto,) = r.adjuntos
    assert (adjunto.nombre, adjunto.ruta, adjunto.tipo) == ("informe_comprimido.pdf", str(archivo), "application/pdf")
    a.archivos.append({"nombre": "grande.mp4", "archivo": "chat/2026-11/grande.mp4", "bytes": 80 * 1024 * 1024})
    a.archivos.append({"nombre": "viejo.pdf", "archivo": "chat/2026-10/viejo.pdf", "bytes": 10})
    monkeypatch.setattr(svc, "ruta_archivo", lambda rel: archivo)
    r = _corre(registro, "/resultado 1", _ctx(registro))
    assert len(r.adjuntos) == 2 and "grande.mp4 pesa más de 50 MB" in _llano(r.texto)
    assert "Todavía está en curso" in _corre(registro, "/resultado 2", _ctx(registro, usuario_id=9)).texto


# --- Consultas: toda frase es para el asistente --------------------------------------------------------------------------

def test_en_consultas_toda_frase_pasa_por_las_intenciones(registro, pedidos):
    ctx = _ctx(registro, tema="consultas")
    for frase in ("comprimir un pdf", "quiero descargar un audio", "mis trabajos", "qué herramientas hay",
                  "redimensionar una imagen", "pasar el pdf a word", "una frase cualquiera sin orden"):
        assert registro.es_para_el_motor(frase, ctx), frase
        assert _corre(registro, frase, ctx) is not None, frase
    assert "Tools · PDF" in _llano(_corre(registro, "comprimir un pdf", ctx).texto)
    assert "Tools · Descargar" in _llano(_corre(registro, "quiero descargar un audio", ctx).texto)
    assert "Mis trabajos" in _llano(_corre(registro, "mis trabajos", ctx).texto) or "No hay trabajos" in _llano(
        _corre(registro, "mis trabajos", ctx).texto)
    assert "No entendí" in _corre(registro, "una frase cualquiera sin orden", ctx).texto
    assert pedidos == []
    # En un tema de Tools, una frase sin «/» es de la herramienta, no del asistente.
    assert _corre(registro, "comprimir", _ctx(registro, tema="herramientas-pdf")) is None


def test_lo_que_la_mesa_puede_delegar_de_pdf(registro, pedidos):
    from rimay.ordenes_extra import herramientas as grupo

    ctx = _ctx(registro, tema="herramientas-pdf")
    asyncio.run(grupo.pdf_en_tools("comprimir", ctx))
    assert pedidos == [(5, None, "comprimir", 7)]
    assert "TOOLS · PDF" in _llano(asyncio.run(grupo.pdf_en_tools("", ctx)))
