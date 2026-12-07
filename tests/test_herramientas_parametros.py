"""tests/test_herramientas_parametros.py: lo nuevo de los temas de Herramientas (rimay/herramientas.py, 2026-11-10): los
datos que se leen del texto sin IA («3-7», «4:5», «a 2 MB», «720», «en inglés»), la segunda pregunta con botones, «más»,
lo que Raphi dice (`datos` y `mensajes`) en el resumen, los enlaces que no se bajan, la bitácora de trabajos y `pedir`,
la entrada de las órdenes del asistente. Sin base, sin Raphi, sin Telegram: todo falso y los datos, inventados.
Uso: .venv/bin/python -m pytest -q tests/test_herramientas_parametros.py
"""
import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace as N

import pytest

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://x:y@127.0.0.1/z")
os.environ.setdefault("JWT_SECRET", "prueba")

from rimay import herramientas as hz  # noqa: E402


@pytest.fixture(autouse=True)
def bitacora_limpia(monkeypatch):
    monkeypatch.setattr(hz, "TRABAJOS", [])


DNS = {}   # nombre → IP que da el DNS falso (sin red); lo que no está, una IP pública inventada


@pytest.fixture(autouse=True)
def dns_falso(monkeypatch):
    DNS.clear()

    async def direcciones(host):
        return [DNS.get(host, "151.101.1.1")] if DNS.get(host, "") is not None else []

    monkeypatch.setattr(hz, "_direcciones", direcciones)


def _op(tema, clave):
    return hz.CATALOGO[tema][clave]


# --- los datos, leídos del texto ----------------------------------------------------------------------------------------

def test_las_paginas():
    assert hz.leer("paginas", "extraer 3-7") == {"paginas": "3-7"}
    assert hz.leer("paginas", "Páginas 1, 4 y 6") == {"paginas": "1,4,6"}
    assert hz.leer("paginas", "del 2 al 5") == {"paginas": "2-5"}
    assert hz.leer("paginas", "la última") == {"paginas": "z"}
    assert hz.leer("paginas", "las primeras 3") == {"paginas": "1-3"}
    assert hz.leer("paginas", "las últimas 2") == {"paginas": "-2"}
    assert hz.leer("paginas", "imagenes 1-5 a 300 ppp") == {"paginas": "1-5"}       # la resolución no es una página
    assert hz.leer("imagen_de_pagina", "imagenes 1-5 en JPG a 300 ppp") == {"formato": "jpg", "ppp": 300}
    assert hz.leer("paginas", "comprimir a 2 MB") == {}
    assert hz.leer("paginas", "https://ejemplo.org/7") == {}                       # los enlaces no cuentan


def test_separar_comprimir_y_ocr():
    assert hz.leer("partes", "cada 5") == {"cada": 5}
    assert hz.leer("partes", "una por página") == {"cada": 1}
    assert hz.leer("partes", "1-3; 4-10") == {"rangos": "1-3;4-10"}
    assert hz.leer("compresion", "a 2 MB") == {"hasta": 2.0}
    assert hz.leer("compresion", "que pese menos de 800 kb") == {"hasta": 0.78}
    assert hz.leer("compresion", "al máximo") == {"perfil": "screen"}
    assert hz.leer("compresion", "comprimir") == {}
    assert hz.leer("idioma_ocr", "en inglés") == {"idioma": "eng"}
    assert hz.leer("idioma_ocr", "español e inglés") == {"idioma": "spa+eng"}


def test_descargas_y_transcribir():
    assert hz.leer("calidad_video", "en 720p") == {"calidad": "720"}
    assert hz.leer("calidad_video", "en 4K") == {"calidad": "2160"}
    assert hz.leer("calidad_video", "máxima calidad, con subtítulos") == {"calidad": "best", "subtitulos": True}
    assert hz.leer("calidad_video", "https://youtu.be/720") == {}
    assert hz.leer("formato_audio", "en m4a") == {"formato_audio": "m4a"}
    assert hz.leer("tramo", "tramo 1:02:00-1:05:30") == {"tramo": "1:02:00-1:05:30"}
    assert hz.leer("idioma", "está en inglés") == {"idioma": "en"}
    assert hz.leer("idioma", "idioma pt") == {"idioma": "pt"}
    assert hz.leer("idioma", "traducir al inglés") == {}                            # el inglés es el destino
    assert hz.leer("formato_subtitulos", "en vtt") == {"formato": "vtt"}


def test_imagenes():
    for texto, proporcion in (("4:5", "4:5"), ("recortar 4x5", "4:5"), ("16:9", "16:9"), ("cuadrada", "1:1"),
                              ("para historias", "9:16")):
        assert hz.leer("proporcion", texto) == {"proporcion": proporcion}, texto
    assert hz.leer("proporcion", "1080x1080") == {} and hz.leer("proporcion", "7:5") == {}
    assert hz.leer("medida", "1080x1350") == {"ancho": 1080, "alto": 1350}
    assert hz.leer("medida", "al 50 %") == {"porcentaje": 50} and hz.leer("medida", "50pct") == {"porcentaje": 50}
    assert hz.leer("medida", "ancho 800") == {"ancho": 800, "alto": 0}
    assert hz.leer("medida", "600 de alto") == {"ancho": 0, "alto": 600}
    assert hz.leer("medida", "1080 1350") == {"ancho": 1080, "alto": 1350} == hz.leer("medida", "1080 por 1350")
    assert hz.leer("calidad_imagen", "calidad 60, sin pérdida") == {"calidad": 60, "modo": "sin_perdida"}


def test_los_parametros_que_van_a_raphi():
    assert hz.params_de(_op("pdf", "comprimir"), "comprimir a 2 MB") == {"perfil": "ebook", "hasta": 2.0}
    assert hz.params_de(_op("pdf", "extraer"), "extraer 3-7") == {"paginas": "3-7"}
    assert hz.params_de(_op("pdf", "separar"), "", "cada_5") == {"cada": 5}           # el botón de la segunda pregunta
    assert hz.params_de(_op("imagenes", "recortar"), "", "4x5") == {"proporcion": "4:5"}
    assert hz.params_de(_op("imagenes", "redimensionar"), "alto 600") == {"ancho": 0, "alto": 600}
    assert hz.params_de(_op("imagenes", "redimensionar"), "", "50pct") == {"porcentaje": 50, "ancho": 0}
    assert hz.params_de(_op("descargas", "video"), "en 720 https://youtu.be/abc") == {
        "modo": "video", "calidad": "720", "url": "https://youtu.be/abc"}
    assert hz.params_de(_op("descargas", "audio"), "audio m4a https://youtu.be/abc") == {
        "modo": "audio", "formato_audio": "m4a", "url": "https://youtu.be/abc"}
    assert hz.params_de(_op("transcribir", "traducir"), "del portugués") == {
        "idioma": "pt", "modelo": "small", "formato": "txt", "tarea": "translate"}


def test_lo_escrito_con_la_orden_gana_a_la_leyenda():
    extraer, separar, imagenes, comprimir = (_op("pdf", c) for c in ("extraer", "separar", "imagenes", "comprimir"))
    # Los números de la leyenda no se suman a los de la orden: los reemplaza lo que se escribió al pedir.
    assert hz.params_de(extraer, "Oficio 2024", extra="3-7") == {"paginas": "3-7"}
    assert hz.params_de(separar, "Informe 123", extra="1-3; 4-10") == {"rangos": "1-3;4-10"}
    assert hz.params_de(imagenes, "Acta 15", extra="1-5 en jpg") == {"paginas": "1-5", "formato": "jpg"}
    assert hz.params_de(comprimir, "a 5 MB", extra="a 2 MB") == {"perfil": "ebook", "hasta": 2.0}
    # Sin nada escrito después, la leyenda vale si nombra la opción o es solo el dato; un número suelto, no.
    assert hz.params_de(imagenes, "Acta 15") == {} and hz.falta_dato(extraer, "Oficio 2024")
    assert hz.params_de(extraer, "extraer 3-7") == {"paginas": "3-7"} == hz.params_de(extraer, "3-7")
    assert hz.params_de(separar, "Informe 123") == {} and hz.params_de(separar, "Informe, cada 5") == {"cada": 5}
    assert hz.params_de(comprimir, "a 5 MB") == {"perfil": "ebook", "hasta": 5.0}
    assert hz.params_de(imagenes, "Acta, páginas 2 y 3") == {"paginas": "2,3"}              # dicho con palabras: vale
    assert hz.params_de(imagenes, "solo la última") == {"paginas": "z"}
    # Lo escrito que no trae ese dato no borra el de la leyenda («extraer» a secas, como respuesta al menú).
    assert hz.params_de(extraer, "extraer 3-7", extra="extraer") == {"paginas": "3-7"}
    assert not hz.falta_dato(extraer, "Oficio 2024", extra="la última")


def test_cuando_falta_el_dato_hay_segunda_pregunta():
    extraer, recortar = _op("pdf", "extraer"), _op("imagenes", "recortar")
    assert hz.falta_dato(extraer, "") and not hz.falta_dato(extraer, "extraer 3-7") and not hz.falta_dato(extraer, "", "z")
    assert hz.falta_dato(recortar, "recortar") and not hz.falta_dato(recortar, "recortar cuadrada")
    assert not hz.falta_dato(_op("pdf", "comprimir"), "") and not hz.falta_dato(_op("pdf", "imagenes"), "")
    variantes = hz.variantes_de(recortar)
    assert [v.clave for v in variantes] == ["recortar.1x1", "recortar.4x5", "recortar.9x16", "recortar.16x9"]
    assert hz.texto_pregunta(["foto.jpg"], recortar) == (
        "🛠 Recortar: ¿a qué proporción? (recorte centrado) (*foto.jpg*)\nToque una opción o responda con el dato. "
        "Por ejemplo: «4:5».")
    assert hz.resolver(hz.opciones_de("imagenes", ["foto.jpg"])[0], "recortar.4x5")[1] == "4x5"


def test_cada_clave_cabe_en_telegram_y_en_la_web():
    for cat in hz.CATALOGO.values():
        for o in list(cat.values()) + [v for x in cat.values() for v in hz.variantes_de(x)]:
            assert len(o.clave) <= 30, o.clave                                   # la web limita la clave a 30
            assert len(f"hz:{10 ** 9}:{o.clave}".encode()) <= 64, o.clave        # el callback_data de Telegram
            assert ":" not in o.clave and len(o.texto) <= 24, o.clave
            assert all(len(e) <= 24 for _, e in o.valores)


def test_planear_un_dato_suelto_contesta_al_menu():
    assert hz.planear("pdf", [], "3-7").tipo == "palabra"
    assert hz.planear("pdf", [], "más").tipo == "palabra"
    assert hz.planear("imagenes", [], "4:5").tipo == "palabra"
    assert hz.planear("imagenes", [], "hola").tipo == "nada"
    assert hz.planear("pdf", ["a.pdf"], "extraer 3-7").opcion.clave == "extraer"   # con la palabra, directo
    assert hz.planear("pdf", ["a.pdf"], "pasar a imágenes 1-5").opcion.clave == "imagenes"
    assert hz.planear("imagenes", ["a.png"], "redimensionar 1080x1080").opcion.clave == "redimensionar"
    assert hz.planear("transcribir", ["a.mp3"], "traducir").opcion.clave == "traducir"
    assert hz.planear("transcribir", ["a.mp3"], "está en inglés").opcion.clave == "transcribir"


def test_contestar_a_un_menu_y_a_la_segunda_pregunta():
    opciones = hz.menu_principal(hz.opciones_de("pdf", ["a.pdf"])[0])
    menu = [hz.accion_de([12], o) for o in opciones]
    assert hz.respuesta_a_menu("pdf", "comprimir", menu) == (12, "comprimir")
    assert hz.respuesta_a_menu("pdf", "más", menu) == (12, "mas")
    assert hz.respuesta_a_menu("pdf", "reparar", menu) is None                    # no está en este menú
    pregunta = [hz.accion_de([12], v) for v in hz.variantes_de(_op("pdf", "extraer"))]
    assert hz.respuesta_a_menu("pdf", "3-7", pregunta) == (12, "extraer")
    assert hz.respuesta_a_menu("pdf", "extraer 3-7", pregunta) == (12, "extraer")
    assert hz.respuesta_a_menu("pdf", "gracias", pregunta) is None
    recorte = [hz.accion_de([30], v) for v in hz.variantes_de(_op("imagenes", "recortar"))]
    assert hz.respuesta_a_menu("imagenes", "4:5", recorte) == (30, "recortar")


def test_unir_muestra_el_orden_antes():
    opciones = hz.menu_principal(hz.opciones_de("pdf", ["oficio.pdf", "anexo.pdf"])[0])
    assert hz.texto_menu(["oficio.pdf", "anexo.pdf"], opciones).endswith("\nEn este orden: 1. oficio.pdf · 2. anexo.pdf")
    assert "En este orden" not in hz.texto_menu(["a.pdf"], hz.menu_principal(hz.opciones_de("pdf", ["a.pdf"])[0]))


def test_la_segunda_pregunta_se_contesta_una_vez():
    pregunta = [hz.accion_de([12], v) for v in hz.variantes_de(_op("pdf", "extraer"))] + [{"texto": "Abrir", "ruta": "/x"}]
    usada, quedan = hz.quitar_opcion(pregunta, 12, "extraer.z")
    assert usada["herramienta"] == "extraer.z" and quedan == [{"texto": "Abrir", "ruta": "/x"}]
    usada, quedan = hz.quitar_opcion(pregunta, 12, "extraer")                       # escrito: «3-7»
    assert usada["herramienta"] == "extraer" and usada["mensajes"] == [12] and quedan == [{"texto": "Abrir", "ruta": "/x"}]
    assert hz.quitar_opcion(quedan, 12, "extraer") == (None, quedan)
    menu = [hz.accion_de([12], o) for o in hz.opciones_de("pdf", ["a.pdf"])[0][:3]]
    usada, quedan = hz.quitar_opcion(menu, 12, "ocr")
    assert usada["herramienta"] == "ocr" and [a["herramienta"] for a in quedan] == ["comprimir", "word"]


def test_los_enlaces_que_no_se_bajan():
    for url in ("http://localhost:8000/x", "http://127.0.0.1/a", "https://192.168.1.5/v", "http://10.0.0.2/",
                "https://100.101.1.2/v", "http://[::1]/v", "https://intranet.local/v", "http://servidor/v"):
        assert hz.enlace_rechazado(url), url
    assert hz.enlace_rechazado("https://www.youtube.com/watch?v=abc") == ""
    assert hz.enlace_rechazado("https://ejemplo.org/" + "a" * 2100) == "es demasiado largo"
    assert hz.opciones_de("descargas", [], "baja http://localhost/x") == (
        [], "⚠️ Ese enlace no se puede bajar: es una dirección de la red interna.")
    assert hz.planear("descargas", [], "http://127.0.0.1/x").tipo == "ayuda"
    assert hz.enlaces_validos("http://127.0.0.1/x y https://youtu.be/abc") == ["https://youtu.be/abc"]


def test_las_ip_abreviadas_tampoco_se_bajan():
    # El resolvedor del sistema (inet_aton) lleva estas formas a una IP interna; `ipaddress` no las acepta.
    for url in ("http://127.1:8000/api/health", "http://0.0:8000/", "http://127.000.000.001:8000/", "http://10.1/",
                "http://192.168.1/", "http://100.64.1/", "http://0x7f.1/", "http://2130706433/", "http://[::ffff:127.0.0.1]/",
                "http://[fd7a:115c:a1e0::1]/"):
        assert hz.enlace_rechazado(url) == "es una dirección de la red interna", url
    assert hz.enlace_rechazado("http://999.1/") == "no es un enlace válido"
    assert hz.enlace_rechazado("http://8.8.8.8/v") == "" and hz.enlace_rechazado("https://123.ejemplo.org/v") == ""


def test_un_nombre_que_lleva_a_la_red_interna_no_se_baja():
    DNS.update({"127.0.0.1.nip.io": "127.0.0.1", "interno.ejemplo.org": "10.0.0.5", "no-existe.ejemplo.org": None})
    seguros, motivo = asyncio.run(hz.enlaces_seguros("http://127.0.0.1.nip.io/x y https://youtu.be/abc"))
    assert seguros == ["https://youtu.be/abc"] and motivo == "su sitio lleva a una dirección de la red interna"
    assert asyncio.run(hz.enlaces_seguros("https://interno.ejemplo.org/v")) == (
        [], "su sitio lleva a una dirección de la red interna")
    assert asyncio.run(hz.enlaces_seguros("http://127.1/x")) == ([], "es una dirección de la red interna")
    # Lo que no resuelve se deja: Raphi dirá que no halló el sitio.
    assert asyncio.run(hz.enlaces_seguros("https://no-existe.ejemplo.org/v")) == (["https://no-existe.ejemplo.org/v"], "")


# --- lo que Raphi dice, en el resumen -----------------------------------------------------------------------------------

def test_las_notas_de_raphi():
    datos = {"paginas": 3, "con_texto": 1, "cifrado": False, "firmas": [{"firmante": "X"}], "pdfa": "2B",
             "metadatos": {"Title": "Informe *anual*", "Author": "Área de prueba"}}
    notas = hz.notas_de("info", datos, ["3 páginas · 1,2 MB · PDF 1.7", "A4: 3"])
    assert notas == ["3 páginas · 1,2 MB · PDF 1.7", "A4: 3", "Con texto: 1 de 3 páginas (para buscar o copiar, pase por «ocr»).",
                     "Firmas digitales: 1.", "Declara PDF/A-2B.", "Título: Informe anual", "Autor: Área de prueba"]
    assert hz.notas_de("comprimir", {}, ["4,2 MB → 1,1 MB (−74 %, ebook)", "No bajó de 1 MB: es lo más que se pudo."]) == [
        "No bajó de 1 MB: es lo más que se pudo."]
    assert hz.notas_de("validar", {"valido": False, "problemas": ["xref"]}, ["1 problema(s)", "xref"])[-1] == \
        "Para arreglarlo, pruebe «reparar»."
    assert hz.notas_de("redimensionar_imagen", {"tamano": [1080, 810]}, [])[0].startswith("Quedó de 1080 × 810 px")
    assert hz.notas_de("pdf_a_word", {}, ["Conversión básica: revise el diseño."]) == ["Conversión básica: revise el diseño."]


def test_el_resumen_de_una_consulta_y_de_lo_que_no_cupo():
    info = _op("pdf", "info")
    texto = hz.resumen(info, [hz.Fila("a.pdf", 9, notas=["3 páginas · 9 B · PDF 1.7", "A4: 3"])])
    assert texto == "✅ *INFORMACIÓN DEL PDF*\n📄 a.pdf\n   3 páginas · 9 B · PDF 1.7\n   A4: 3"
    imagenes = _op("pdf", "imagenes")
    texto = hz.resumen(imagenes, [hz.Fila("a.pdf", 9, [("a-01.png", 10)], notas=[])], cortados=5)
    assert "✂️ Salieron 25 archivos; aquí van los primeros 20." in texto
    word = _op("pdf", "word")
    texto = hz.resumen(word, [hz.Fila("a.pdf", 9, [("a.docx", 20)], notas=["Conversión básica: revise el diseño."])])
    assert texto.endswith("\nℹ️ Conversión básica: revise el diseño.") and "%" not in texto
    imagen = hz.CATALOGO["imagenes"]["comprimir"]
    assert "(−50 %)" in hz.resumen(imagen, [hz.Fila("f.jpg", 200, [("f_comprimida.jpg", 100)])])   # el ahorro, también aquí
    sin = hz.resumen(_op("pdf", "comprimir"), [hz.Fila("c.pdf", 9, sin_cambio=True,
                                                       notas=["Sin ganancia suficiente (2.0 %): se conserva el original."])])
    assert sin.splitlines()[1] == "➖ c.pdf: Sin ganancia suficiente (2.0 %): se conserva el original."


# --- la corrida, con un «pdf.v1» falso -----------------------------------------------------------------------------------

def _corrida(monkeypatch, tmp_path, motor, entradas, clave, tema="herramientas-pdf", texto="", extra="", quien=None):
    from rimay import chat as svc
    from rimay import db

    canal = N(id=3, clave=tema, nombre="Tools")

    class Sesion:
        async def get(self, _m, _id):
            return canal

    @asynccontextmanager
    async def sesion_falsa():
        yield Sesion()

    async def leer_entradas(ids):
        return entradas, texto, 3, 7

    publicados, menus = [], []

    async def publicar(cid, t, *, archivos=None, acciones=None):
        publicados.append((t, archivos or []))
        return N(id=60 + len(publicados), texto=t), canal

    async def telegram(c, t, mid, adjuntos=None):
        pass

    async def ofrecer(c, ids, nombres, opciones, texto=None):
        menus.append((ids, [o.clave for o in opciones], texto))

    guardados = tmp_path / "chat"
    guardados.mkdir(exist_ok=True)

    def guardar(origen, nombre):
        destino = guardados / nombre
        Path(origen).replace(destino)
        return f"chat/{nombre}", "sha", destino.stat().st_size

    monkeypatch.setattr(db, "SesionRimay", sesion_falsa)
    monkeypatch.setattr(hz, "_entradas", leer_entradas)
    monkeypatch.setattr(hz, "_publicar", publicar)
    monkeypatch.setattr(hz, "_a_telegram", telegram)
    monkeypatch.setattr(hz, "ofrecer", ofrecer)
    monkeypatch.setattr(hz, "_motor", lambda: motor)
    monkeypatch.setattr(svc, "guardar_archivo", guardar)
    monkeypatch.setattr(svc, "ruta_archivo", lambda rel: guardados / Path(rel).name)
    asyncio.run(hz.correr(3, [12], clave, extra=extra, quien=quien))
    return publicados, menus


class _Motor:
    """Un «pdf.v1» falso: guarda lo pedido y devuelve lo que se le dé (salidas en la carpeta de destino)."""

    def __init__(self, salidas=(), datos=None, mensajes=None, carpeta=False):
        self.pedidos, self.salidas, self.datos, self.mensajes, self.carpeta = [], list(salidas), datos, mensajes, carpeta

    async def ejecutar(self, operacion, rutas, params, destino=None):
        self.pedidos.append((operacion, [Path(r).name for r in rutas], params))
        base = Path(destino) / ("imagenes" if self.carpeta else "")
        base.mkdir(parents=True, exist_ok=True)
        for nombre in self.salidas:
            (base / nombre).write_bytes(b"x" * 10)
        archivos = [str(base)] if self.carpeta else [str(base / n) for n in self.salidas]
        return {"ok": True, "elementos": [{"entrada": rutas[0] if rutas else "", "ok": True, "archivos": archivos,
                                           "datos": self.datos or {}, "mensajes": self.mensajes or []}]}


def test_informacion_sin_archivo_es_un_resultado(monkeypatch, tmp_path):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF")
    motor = _Motor(datos={"paginas": 2, "con_texto": 2}, mensajes=["2 páginas · 4 B · PDF 1.7"])
    publicados, _ = _corrida(monkeypatch, tmp_path, motor, [("a.pdf", pdf)], "info")
    assert motor.pedidos == [("info", ["a.pdf"], {})]
    (texto, archivos), = publicados
    assert texto == "✅ *INFORMACIÓN DEL PDF*\n📄 a.pdf\n   2 páginas · 4 B · PDF 1.7\n   Con texto: 2 de 2 páginas."
    assert archivos == [] and "no dejó ningún archivo" not in texto
    (t,) = hz.TRABAJOS
    assert (t.n, t.clave, t.estado, t.usuario_id, t.entradas) == (1, "info", "hecho", 7, ["a.pdf"])   # quien mandó el PDF


def test_sin_su_dato_pregunta_y_no_corre(monkeypatch, tmp_path):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF")
    motor = _Motor(["a_extracto.pdf"])
    publicados, menus = _corrida(monkeypatch, tmp_path, motor, [("a.pdf", pdf)], "extraer")
    assert motor.pedidos == [] and publicados == [] and hz.TRABAJOS == []
    (ids, claves, texto), = menus
    assert ids == [12] and claves == ["extraer.1", "extraer.z", "extraer.1-2"] and "¿qué páginas saco?" in texto
    # El botón «La última» lleva el dato en su clave; escrito («3-7»), llega como `extra`.
    _corrida(monkeypatch, tmp_path, motor, [("a.pdf", pdf)], "extraer.z")
    _corrida(monkeypatch, tmp_path, motor, [("a.pdf", pdf)], "extraer", extra="3-7", quien=9)
    assert [p for _, _, p in motor.pedidos] == [{"paginas": "z"}, {"paginas": "3-7"}]
    assert [(t.clave, t.extra, t.usuario_id) for t in hz.TRABAJOS] == [("extraer.z", "", 7), ("extraer", "3-7", 9)]


def test_mas_ofrece_el_resto(monkeypatch, tmp_path):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF")
    _, menus = _corrida(monkeypatch, tmp_path, _Motor(), [("a.pdf", pdf)], "mas")
    (_, claves, texto), = menus
    assert claves == ["extraer", "validar", "reparar", "pdfa", "web"] and texto.startswith("🛠 Más con *a.pdf*:")


def test_lo_que_no_cabe_se_dice(monkeypatch, tmp_path):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF")
    motor = _Motor([f"a-{i:02d}.png" for i in range(1, 24)], carpeta=True)
    publicados, _ = _corrida(monkeypatch, tmp_path, motor, [("a.pdf", pdf)], "imagenes", extra="1-23")
    (texto, archivos), = publicados
    assert motor.pedidos[0][2] == {"paginas": "1-23"} and len(archivos) == hz.MAX_SALIDAS
    assert "✂️ Salieron 23 archivos; aquí van los primeros 20." in texto


def test_la_corrida_lee_el_dato_de_la_orden_y_no_el_de_la_leyenda(monkeypatch, tmp_path):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF")
    motor = _Motor(["a_extracto.pdf"])
    _corrida(monkeypatch, tmp_path, motor, [("a.pdf", pdf)], "extraer", texto="Oficio 2024", extra="3-7")
    assert motor.pedidos == [("extraer", ["a.pdf"], {"paginas": "3-7"})]
    _, menus = _corrida(monkeypatch, tmp_path, _Motor(), [("a.pdf", pdf)], "extraer", texto="Oficio 2024")
    assert menus and menus[0][1][0] == "extraer.1"                                  # pregunta, no corre con 2024


def test_descargar_no_baja_un_nombre_que_lleva_a_la_red_interna(monkeypatch, tmp_path):
    DNS["127.0.0.1.nip.io"] = "127.0.0.1"
    motor = _Motor(["v.mp4"])
    publicados, _ = _corrida(monkeypatch, tmp_path, motor, [], "video", tema="herramientas-descargas",
                             texto="http://127.0.0.1.nip.io/x")
    assert motor.pedidos == [] and hz.TRABAJOS == []
    assert publicados == [("⚠️ Ese enlace no se puede bajar: su sitio lleva a una dirección de la red interna.", [])]


def test_un_corte_deja_el_trabajo_como_fallido(monkeypatch, tmp_path):
    pdf = tmp_path / "a.pdf"
    pdf.write_bytes(b"%PDF")

    class Roto(_Motor):
        async def ejecutar(self, *a, **k):
            raise asyncio.CancelledError

    with pytest.raises(asyncio.CancelledError):
        _corrida(monkeypatch, tmp_path, Roto(), [("a.pdf", pdf)], "ocr")
    (t,) = hz.TRABAJOS
    assert t.estado == "fallido" and t.resultado == "Se interrumpió antes de terminar."


# --- la bitácora y la entrada de las órdenes ---------------------------------------------------------------------------

def test_la_bitacora_de_trabajos():
    o = _op("pdf", "comprimir")
    a = hz.abrir_trabajo(3, "pdf", o, "comprimir", ["a.pdf"], [12], 7)
    b = hz.abrir_trabajo(3, "pdf", o, "comprimir", ["b.pdf"], [20], 9, extra="a 2 MB")
    hz.cerrar_trabajo(a, [hz.Fila("a.pdf", 9, [("a_c.pdf", 5)])], [{"nombre": "a_c.pdf", "archivo": "chat/a", "bytes": 5,
                                                                    "sha256": "s"}], "✅ *COMPRIMIDO*", 61)
    hz.cerrar_trabajo(b, [hz.Fila("b.pdf", error="no abre")], [], "⚠️", 62)
    assert (a.n, a.estado, a.archivos, a.mensaje_id) == (1, "hecho", [{"nombre": "a_c.pdf", "archivo": "chat/a", "bytes": 5}], 61)
    assert b.estado == "fallido" and hz.trabajos_de(7) == [a] and hz.trabajos_de() == [b, a] and hz.trabajo(2) is b
    assert hz.ya_hecho([12], "comprimir") is a and hz.ya_hecho([12], "comprimir", "a 2 MB") is None
    assert hz.ya_hecho([20], "comprimir", "a 2 MB") is None                          # el fallido se puede repetir


def test_la_clave_que_pide_una_orden():
    assert hz.clave_pedida("imagenes", None, "pásala a webp") == "webp"
    assert hz.clave_pedida("descargas", None, "solo el audio https://youtu.be/x") == "audio"
    assert hz.clave_pedida("descargas", None, "https://youtu.be/x") == "video"
    assert hz.clave_pedida("transcribir", None, "") == "transcribir"
    assert hz.clave_pedida("imagenes", None, "hola") is None
    assert hz.clave_pedida("pdf", "comprimir", "a 2 MB") == "comprimir"
    assert hz.clave_pedida("imagenes", "ocr", "") is None


def test_sobre_que_corre_una_orden():
    recientes = [
        {"id": 40, "autor_id": None, "acciones": [hz.accion_de([31], _op("pdf", "comprimir"))], "archivos": []},
        {"id": 31, "autor_id": 9, "acciones": [], "archivos": ["de-otro.pdf"]},
        {"id": 30, "autor_id": None, "acciones": [hz.accion_de([20, 21], o) for o in hz.opciones_de("pdf", ["a.pdf", "b.pdf"])[0][:3]],
         "archivos": []},
        {"id": 21, "autor_id": 7, "acciones": [], "archivos": ["b.pdf"]},
        {"id": 20, "autor_id": 7, "acciones": [], "archivos": ["a.pdf"]},
    ]
    assert hz.objetivo_de(recientes, "ocr", 7) == ("menu", 20, [20, 21], ["a.pdf", "b.pdf"])   # el menú del otro, no
    assert hz.objetivo_de(recientes, "reparar", 7) == ("archivo", 21, [21], ["b.pdf"])          # sin menú: su archivo
    assert hz.objetivo_de(recientes, "ocr", 9) == ("archivo", 31, [31], ["de-otro.pdf"])
    assert hz.objetivo_de(recientes, "ocr", 5) is None


def _pedir(monkeypatch, clave_canal, clave, texto, usuario_id=7, recientes=(), motor=True):
    from rimay import db

    canal = N(id=3, clave=clave_canal)

    class Sesion:
        async def get(self, _m, _id):
            return canal

    @asynccontextmanager
    async def sesion_falsa():
        yield Sesion()

    lanzadas, elegidas = [], []

    def lanzar(corrutina):
        lanzadas.append({k: corrutina.cr_frame.f_locals.get(k) for k in ("ids", "clave", "texto", "extra", "quien")})
        corrutina.close()

    async def elegir(mid, c, canal_id=None, *, texto=None, quien=None):
        elegidas.append((mid, c, canal_id, texto, quien))
        return True, "⏳ Procesando…"

    async def leer_recientes(_cid):
        return list(recientes)

    monkeypatch.setattr(db, "SesionRimay", sesion_falsa)
    monkeypatch.setattr(hz, "lanzar", lanzar)
    monkeypatch.setattr(hz, "elegir", elegir)
    monkeypatch.setattr(hz, "_recientes", leer_recientes)
    monkeypatch.setattr(hz, "_motor", lambda: _Motor() if motor else None)
    return asyncio.run(hz.pedir(3, clave, texto, usuario_id=usuario_id)), lanzadas, elegidas


def test_pedir_en_descargas(monkeypatch):
    dicho, lanzadas, _ = _pedir(monkeypatch, "herramientas-descargas", None, "https://youtu.be/abc 720")
    assert dicho.startswith("⏳ Video: el enlace, en marcha.")
    assert lanzadas == [{"ids": [], "clave": "video", "texto": "https://youtu.be/abc 720", "extra": "", "quien": 7}]
    dicho, lanzadas, _ = _pedir(monkeypatch, "herramientas-descargas", "audio", "http://192.168.0.9/x")
    assert dicho == "Ese enlace no se puede bajar: es una dirección de la red interna." and lanzadas == []
    dicho, _, _ = _pedir(monkeypatch, "herramientas-descargas", None, "")
    assert dicho.startswith("Pegue el enlace después de la orden")


def test_pedir_sobre_el_menu_o_el_archivo_de_quien_pide(monkeypatch):
    menu = [hz.accion_de([20], o) for o in hz.menu_principal(hz.opciones_de("pdf", ["a.pdf"])[0])]
    recientes = [{"id": 30, "autor_id": None, "acciones": menu, "archivos": []},
                 {"id": 20, "autor_id": 7, "acciones": [], "archivos": ["a.pdf"]}]
    dicho, lanzadas, elegidas = _pedir(monkeypatch, "herramientas-pdf", "comprimir", "a 2 MB", recientes=recientes)
    assert elegidas == [(20, "comprimir", 3, "a 2 MB", 7)] and lanzadas == []
    assert dicho == "⏳ Comprimir, sobre «a.pdf»: en marcha. El resultado sale en este tema."
    dicho, lanzadas, elegidas = _pedir(monkeypatch, "herramientas-pdf", "reparar", "", recientes=recientes)
    assert elegidas == [] and lanzadas == [{"ids": [20], "clave": "reparar", "texto": None, "extra": "", "quien": 7}]
    dicho, _, _ = _pedir(monkeypatch, "herramientas-pdf", "comprimir", "", usuario_id=9, recientes=recientes)
    assert dicho.startswith("No veo el PDF suyo de la última hora en este tema.")
    dicho, _, _ = _pedir(monkeypatch, "herramientas-pdf", "comprimir", "", usuario_id=None)
    assert dicho.startswith("No sé quién es usted en Qillqa")
    dicho, _, _ = _pedir(monkeypatch, "general", "comprimir", "")
    assert dicho.startswith("Esto se hace en un tema de Tools")


def test_pedir_no_repite_lo_ya_hecho(monkeypatch):
    t = hz.abrir_trabajo(3, "pdf", _op("pdf", "ocr"), "ocr", ["a.pdf"], [20], 7)
    hz.cerrar_trabajo(t, [hz.Fila("a.pdf", 9, [("a_ocr.pdf", 9)])], [], "✅", 61)
    recientes = [{"id": 20, "autor_id": 7, "acciones": [], "archivos": ["a.pdf"]}]
    dicho, lanzadas, _ = _pedir(monkeypatch, "herramientas-pdf", "ocr", "", recientes=recientes)
    assert lanzadas == [] and dicho == "Eso ya se pidió: trabajo n.º 1 (✅ hecho). Para tener el resultado otra vez: /resultado 1"


def test_una_palabra_suelta_contesta_al_pedido_vigente(monkeypatch):
    pregunta = N(acciones=[hz.accion_de([12], v) for v in hz.variantes_de(_op("pdf", "extraer"))])
    elegidas = []

    async def menus(_cid):
        return [pregunta]

    async def elegir(mid, clave, canal_id=None, *, texto=None, quien=None):
        elegidas.append((mid, clave, canal_id, texto))
        return True, "⏳ Procesando…"

    monkeypatch.setattr(hz, "_menus_del_pedido", menus)
    monkeypatch.setattr(hz, "elegir", elegir)
    asyncio.run(hz.atender(N(id=3, clave="herramientas-pdf"), [50], "3-7", []))
    asyncio.run(hz.atender(N(id=3, clave="herramientas-pdf"), [51], "muchas gracias", []))
    assert elegidas == [(12, "extraer", 3, "3-7")]


def test_pedir_dice_antes_lo_que_no_va_a_correr(monkeypatch):
    # Sin sustituir `pedir`: lo que no corre se dice en la respuesta a la orden y no se lanza nada.
    un_pdf = [{"id": 20, "autor_id": 7, "acciones": [], "archivos": ["a.pdf"], "texto": "Oficio 2024"}]
    dicho, lanzadas, elegidas = _pedir(monkeypatch, "herramientas-pdf", "unir", "", recientes=un_pdf)
    assert lanzadas == elegidas == [] and dicho.startswith("No puedo hacer «Unir» con «a.pdf». Para unir, mande los PDF")
    dicho, lanzadas, _ = _pedir(monkeypatch, "herramientas-pdf", "pdf", "", recientes=un_pdf)
    assert lanzadas == [] and dicho == ("No puedo hacer «A PDF» con «a.pdf». Ya es un PDF: «a PDF» es para un Word, "
                                        "un Excel, un PowerPoint o imágenes.")
    dicho, lanzadas, _ = _pedir(monkeypatch, "herramientas-pdf", "extraer", "", recientes=un_pdf)
    assert lanzadas == [] and dicho == ("Extraer páginas, sobre «a.pdf»: falta el dato. ¿Qué páginas saco? Repita la "
                                        "orden con él, por ejemplo: «3-7».")
    dicho, lanzadas, _ = _pedir(monkeypatch, "herramientas-pdf", "extraer", "3-7", recientes=un_pdf)
    assert lanzadas == [{"ids": [20], "clave": "extraer", "texto": None, "extra": "3-7", "quien": 7}]
    assert dicho == "⏳ Extraer páginas, sobre «a.pdf»: en marcha. El resultado sale en este tema."
    # La leyenda que nombra la opción y trae el dato basta.
    con_dato = [dict(un_pdf[0], texto="extraer 3-7")]
    _, lanzadas, _ = _pedir(monkeypatch, "herramientas-pdf", "extraer", "", recientes=con_dato)
    assert [x["clave"] for x in lanzadas] == ["extraer"]
    # Un Word en el tema PDF: /pdf_comprimir no sirve.
    word = [{"id": 21, "autor_id": 7, "acciones": [], "archivos": ["b.docx"], "texto": ""}]
    dicho, lanzadas, _ = _pedir(monkeypatch, "herramientas-pdf", "comprimir", "", recientes=word)
    assert lanzadas == [] and dicho.startswith("No puedo hacer «Comprimir» con «b.docx». Eso es para un PDF")
    # Sin Raphi, nada dice «en marcha».
    for tema, recientes, texto in (("herramientas-pdf", un_pdf, ""), ("herramientas-descargas", [], "https://youtu.be/abc")):
        dicho, lanzadas, elegidas = _pedir(monkeypatch, tema, None if texto else "ocr", texto, recientes=recientes,
                                           motor=False)
        assert lanzadas == elegidas == [] and dicho == hz.NO_DISPONIBLE
    # Un nombre que lleva a la red interna, tampoco.
    DNS["127.0.0.1.nip.io"] = "127.0.0.1"
    dicho, lanzadas, _ = _pedir(monkeypatch, "herramientas-descargas", None, "http://127.0.0.1.nip.io/x")
    assert lanzadas == [] and dicho == "Ese enlace no se puede bajar: su sitio lleva a una dirección de la red interna."
