"""tests/test_herramientas.py — los cuatro temas de Herramientas (rimay/herramientas.py, 2026-11-09): qué opciones ofrece
cada tema según los archivos o los enlaces, qué palabra elige, cuándo corre directo y cuándo ofrece el menú; el botón
`hz:` de Telegram; que en un tema de Herramientas lo que llega no se registra en la Mesa de Partes; y la corrida entera con
un «pdf.v1» falso (sin base, sin Raphi, sin Telegram).
Uso: .venv/bin/python -m pytest -q tests/test_herramientas.py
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
from rimay import telegram as tg  # noqa: E402

TOKEN = "123456:ABC-def_GHI"


@pytest.fixture(autouse=True)
def dns_falso(monkeypatch):
    """Sin red: todo nombre lleva a una IP pública inventada."""
    async def direcciones(_host):
        return ["151.101.1.1"]

    monkeypatch.setattr(hz, "_direcciones", direcciones)


def _claves(opciones):
    return [o.clave for o in opciones]


# --- lo puro ------------------------------------------------------------------------------------------------------

def test_cada_clave_es_su_tema():
    assert hz.tema_de("herramientas-pdf") == "pdf" and hz.tema_de("herramientas-descargas") == "descargas"
    assert hz.tema_de("herramientas-transcribir") == "transcribir" and hz.tema_de("herramientas-imagenes") == "imagenes"
    assert hz.tema_de("consultas") is None and hz.tema_de("") is None
    assert hz.es_tema(N(clave="herramientas-imagenes")) and not hz.es_tema(N(clave="general"))


def test_opciones_del_tema_pdf_segun_lo_que_llega():
    opciones, ayuda = hz.opciones_de("pdf", ["informe.pdf"])
    assert _claves(opciones) == ["comprimir", "ocr", "word", "texto", "separar", "imagenes", "info",
                                 "extraer", "validar", "reparar", "pdfa", "web"] and not ayuda
    assert [o.operacion for o in opciones] == ["comprimir", "ocr", "pdf_a_word", "pdf_a_texto", "dividir", "pdf_a_imagen",
                                               "info", "extraer", "validar", "reparar", "pdfa", "linearizar"]
    assert opciones[0].params == {"perfil": "ebook"} and opciones[1].params == {"idioma": "spa"}
    # El menú, breve: las principales y «Más…» con el resto (2026-11-10).
    assert _claves(hz.menu_principal(opciones)) == ["comprimir", "ocr", "word", "texto", "separar", "imagenes", "info", "mas"]
    varios, _ = hz.opciones_de("pdf", ["a.pdf", "B.PDF"])
    unir = next(o for o in varios if o.clave == "unir")
    assert unir.operacion == "unir" and unir.params == {"nombre": "a_unido"} and not unir.secundaria
    (word,), _ = hz.opciones_de("pdf", ["oficio.docx", "cuadro.xlsx"])
    assert (word.clave, word.operacion, word.params) == ("pdf", "a_pdf", {})
    (fotos,), _ = hz.opciones_de("pdf", ["hoja 1.jpg"])
    assert (fotos.operacion, fotos.params) == ("imagenes_a_pdf", {"nombre": "hoja 1"})
    assert hz.opciones_de("pdf", ["a.pdf", "b.jpg"]) == ([], hz.AYUDA["pdf"])      # mezclado: la ayuda
    assert hz.opciones_de("pdf", ["video.mp4"]) == ([], hz.AYUDA["pdf"])
    assert hz.opciones_de("pdf", []) == ([], "")


def test_opciones_de_imagenes_transcribir_y_descargas():
    opciones, _ = hz.opciones_de("imagenes", ["foto.jpg", "otra.JPEG"])
    assert _claves(opciones) == ["comprimir", "redes", "redimensionar", "recortar", "png", "webp"]   # ya es jpg: sin «jpg»
    redes = next(o for o in opciones if o.clave == "redes")
    assert (redes.operacion, redes.params) == ("redimensionar_imagen", {"ancho": 1080, "alto": 0})
    assert _claves(hz.opciones_de("imagenes", ["a.png", "b.jpg"])[0]) == ["comprimir", "redes", "redimensionar", "recortar",
                                                                         "png", "jpg", "webp"]
    assert hz.opciones_de("imagenes", ["a.pdf"]) == ([], hz.AYUDA["imagenes"])
    assert _claves(hz.opciones_de("transcribir", ["nota-de-voz-telegram-5.ogg"])[0]) == ["transcribir", "subtitulos", "traducir"]
    assert hz.opciones_de("transcribir", ["acta.pdf"]) == ([], hz.AYUDA["transcribir"])
    assert _claves(hz.opciones_de("descargas", [], "mire https://youtu.be/x")[0]) == ["video", "audio"]
    assert hz.opciones_de("descargas", [], "hola") == ([], "")
    assert hz.opciones_de("descargas", ["a.mp4"], "") == ([], hz.AYUDA["descargas"])


def test_los_enlaces_y_la_palabra():
    texto = "Bajen esto: https://www.facebook.com/watch?v=1, y https://youtu.be/abc). Otra vez https://youtu.be/abc"
    assert hz.enlaces_de(texto) == ["https://www.facebook.com/watch?v=1", "https://youtu.be/abc"]
    assert hz.palabras_de("¡Subtítulos, por favor! https://x.y/audio") == ["subtitulos", "por", "favor"]   # el enlace no cuenta
    opciones, _ = hz.opciones_de("pdf", ["a.pdf"])
    assert hz.elegida("Pásalo a Word, porfa", opciones).clave == "word"
    assert hz.elegida("está escaneado", opciones).clave == "ocr"
    assert hz.elegida("COMPRIMIR", opciones).clave == "comprimir"
    assert hz.elegida("el informe de ayer", opciones) is None
    assert hz.elegida("primero texto y luego ocr", opciones).clave == "texto"   # la primera que aparece


def test_cuando_corre_directo_y_cuando_ofrece_el_menu():
    assert hz.planear("pdf", ["a.pdf"], "").tipo == "menu"
    plan = hz.planear("pdf", ["a.pdf"], "comprimir")
    assert plan.tipo == "correr" and plan.opcion.clave == "comprimir"
    assert hz.planear("pdf", ["oficio.docx"], "").opcion.operacion == "a_pdf"           # una sola opción: directo
    assert hz.planear("transcribir", ["entrevista.mp3"], "").opcion.clave == "transcribir"
    assert hz.planear("transcribir", ["entrevista.mp3"], "con srt").opcion.clave == "subtitulos"
    plan = hz.planear("descargas", [], "https://youtu.be/abc")
    assert plan.tipo == "correr" and plan.opcion.clave == "video"                      # sin palabra: el video
    assert hz.planear("descargas", [], "solo el audio https://youtu.be/abc").opcion.clave == "audio"
    assert hz.params_de(plan.opcion, "https://youtu.be/abc y https://fb.watch/z") == {
        "modo": "video", "calidad": "1080", "url": "https://youtu.be/abc\nhttps://fb.watch/z"}
    assert hz.planear("imagenes", ["a.png"], "").tipo == "menu"
    assert hz.planear("pdf", ["a.pdf", "b.png"], "").tipo == "ayuda"
    assert hz.planear("pdf", [], "word").tipo == "palabra"                               # contesta al último menú
    assert hz.planear("pdf", [], "les mando el texto del acta corregido mañana").tipo == "nada"   # conversación
    assert hz.planear("descargas", [], "audio").tipo == "nada"                           # sin menús allí
    assert hz.planear("pdf", [], "hola").tipo == "nada"


def test_el_menu_en_la_web_y_en_telegram():
    opciones = hz.opciones_de("pdf", ["a.pdf"])[0][:4]
    acciones = [hz.accion_de([12, 13], o) for o in opciones]
    assert acciones[0] == {"texto": "Comprimir", "accion": "herramienta", "mensaje_id": 12, "mensajes": [12, 13],
                           "herramienta": "comprimir"}
    filas = hz.teclado(acciones + [{"texto": "Abrir", "entidad": "doc:1"}])["inline_keyboard"]
    assert [len(f) for f in filas] == [3, 1] and filas[0][0] == {"text": "Comprimir", "callback_data": "hz:12:comprimir"}
    assert all(len(b["callback_data"].encode()) <= 64 for f in filas for b in f)
    assert hz.texto_menu(["a.pdf"], opciones) == ("🛠 ¿Qué hago con *a.pdf*?\nToque una opción o responda con la palabra: "
                                                  "comprimir, ocr, word o texto.")
    principal = hz.menu_principal(hz.opciones_de("pdf", ["a.pdf"])[0])
    assert hz.texto_menu(["a.pdf"], principal).endswith("separar, imagenes, info o más.")
    usada, quedan = hz.quitar_opcion(acciones, 12, "ocr")
    assert usada["herramienta"] == "ocr" and _claves_de(quedan) == ["comprimir", "word", "texto"]
    assert hz.quitar_opcion(quedan, 12, "ocr") == (None, quedan)                       # dos veces, no
    assert hz.leer_pulsacion("hz:12:ocr") == (12, "ocr")
    assert hz.leer_pulsacion("copiar:3") is None and hz.leer_pulsacion("hz:x:ocr") is None


def _claves_de(acciones):
    return [a["herramienta"] for a in acciones]


def test_el_resumen_del_resultado():
    comprimir = hz.CATALOGO["pdf"]["comprimir"]
    texto = hz.resumen(comprimir, [hz.Fila("informe.pdf", 4_404_019, [("informe_comprimir.pdf", 1_153_434)]),
                                   hz.Fila("roto.pdf", 10, error="Traceback (most recent call last):\n  File …"),
                                   hz.Fila("chico.pdf", 900, sin_cambio=True)])
    assert texto.splitlines() == ["✅ *COMPRIMIDO*", "📄 informe_comprimir.pdf: 4,2 MB → 1,1 MB (−74 %)",
                                  "❌ roto.pdf: Traceback (most recent call last):", "➖ chico.pdf: ya estaba en su mínimo; queda igual."]
    video = hz.CATALOGO["descargas"]["video"]
    texto = hz.resumen(video, [hz.Fila("", None, [("charla.mp4", 80 * 1024 * 1024)])], ["charla.mp4"])
    assert "📄 charla.mp4 (80,0 MB)" in texto and "charla.mp4 pesa más de 50 MB: no sube a Telegram" in texto
    fallo = hz.resumen(video, [hz.Fila(error="«Descargar video o audio» necesita yt-dlp, que no está instalado.")])
    assert fallo.splitlines()[0] == "⚠️ *NO SE PUDO: VIDEO*"
    assert hz.linea_error("No existe: /tmp/rimay-herramienta-ab12/entrada/a.pdf") == "No existe: a.pdf"
    assert hz.tamano(1536) == "1,5 KB" and hz.tamano(12) == "12 B"
    t = hz.resumen(hz.CATALOGO["transcribir"]["transcribir"], [hz.Fila("a.mp3", 9, [("a.txt", 5)])], extracto="Hola a todos.")
    assert t.endswith("\n\n📝 TEXTO:\nHola a todos.")
    assert "<blockquote>Hola a todos.</blockquote>" in tg.formato_aviso(t)              # en Telegram, en su bloque
    assert hz.extracto_de("uno\n\ndos  tres", 8) == "uno dos […]"


def test_los_audios_de_telegram_llegan_al_chat():
    """2026-11-09: audio, nota de voz y video redondo (para transcribirlos); con el tamaño que declaran."""
    m = {"message_id": 7, "voice": {"file_id": "V", "file_size": 3000}, "audio": {"file_id": "A", "mime_type": "audio/mp4"},
         "video_note": {"file_id": "R", "file_size": 21 * 1024 * 1024}}
    assert tg.adjuntos_de(m) == [("A", "audio-7.m4a", None, 0), ("V", "nota-de-voz-telegram-7.ogg", None, 3000),
                                 ("R", "video-redondo-7.mp4", None, 21 * 1024 * 1024)]
    assert tg.adjuntos_de({"message_id": 1, "document": {"file_id": "D", "file_name": "a.pdf", "file_size": 5}}) == [("D", "a.pdf", False, 5)]


def test_los_resultados_suben_como_documento(tmp_path):
    foto = tmp_path / "f.jpg"
    foto.write_bytes(b"x")
    assert tg.adjuntables([{"nombre": "f.jpg", "ruta": str(foto)}])[0][2] == "sendPhoto"
    assert tg.adjuntables([{"nombre": "f.jpg", "ruta": str(foto)}], como_documento=True)[0][2] == "sendDocument"


# --- Telegram: el botón hz: y lo que llega a un tema de Herramientas -----------------------------------------------

def _telegram_falso(monkeypatch, respuestas=None):
    llamadas = []

    async def mandar(metodo, datos, archivos=None, espera=15):
        llamadas.append((metodo, dict(datos)))
        cola = (respuestas or {}).get(metodo) or [(200, {"ok": True, "result": {}})]
        return cola.pop(0) if len(cola) > 1 else cola[0]

    monkeypatch.setattr(tg, "_mandar", mandar)
    return llamadas


def test_el_bucle_despacha_los_botones_hz_a_la_herramienta(monkeypatch):
    import httpx

    from rimay import db

    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    monkeypatch.setattr(tg.config, "telegram_chat", "-100777")
    actualizaciones = [{"update_id": 1, "callback_query": {"id": "c1", "data": "hz:12:ocr"}},
                       {"update_id": 2, "callback_query": {"id": "c2", "data": "copiar:3"}}]
    lecturas = []
    clase = httpx.AsyncClient

    def manejar(peticion):
        metodo = peticion.url.path.rsplit("/", 1)[-1]
        if metodo == "getUpdates":
            lecturas.append(1)
            if len(lecturas) > 1:   # la segunda lectura falla: el bucle espera y la prueba lo corta ahí
                return httpx.Response(409, json={"ok": False, "description": "Conflict"})
            return httpx.Response(200, json={"ok": True, "result": actualizaciones})
        return httpx.Response(200, json={"ok": True, "result": {}})

    monkeypatch.setattr(tg.httpx, "AsyncClient", lambda **_: clase(transport=httpx.MockTransport(manejar)))

    @asynccontextmanager
    async def sesion_falsa():
        yield None

    monkeypatch.setattr(db, "SesionRimay", sesion_falsa)

    async def cero(_s):
        return 0

    async def nada(*_a, **_k):
        return 0

    monkeypatch.setattr(tg, "_leer_offset", cero)
    monkeypatch.setattr(tg, "_guardar_offset", nada)
    monkeypatch.setattr(tg, "sincronizar_temas", nada)
    monkeypatch.setattr(tg, "registrar_ordenes", nada)
    monkeypatch.setattr(tg, "poner_boton_de_menu", nada)
    monkeypatch.setattr(tg, "anclar_acceso", nada)
    pulsados, copiados = [], []

    async def al_pulsar(c):
        pulsados.append(c["data"])

    async def copiar(c):
        copiados.append(c["data"])

    monkeypatch.setattr(hz, "al_pulsar", al_pulsar)
    monkeypatch.setattr(tg, "_copiar", copiar)
    dormir = asyncio.sleep

    async def sin_espera(s):
        if len(lecturas) >= 2:
            raise asyncio.CancelledError
        await dormir(0)

    monkeypatch.setattr(tg.asyncio, "sleep", sin_espera)
    try:
        asyncio.run(tg.bucle(espera=0))
    except asyncio.CancelledError:
        pass
    assert pulsados == ["hz:12:ocr"] and copiados == ["copiar:3"]


def test_el_boton_responde_al_toque_y_solo_a_quien_puede(monkeypatch):
    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    monkeypatch.setattr(tg.config, "telegram_chat", "-100777")
    monkeypatch.setattr(tg.config, "telegram_cuentas", "111:ana")
    llamadas = _telegram_falso(monkeypatch)
    elegidas = []

    quienes = []

    async def elegir(mid, clave, canal_id=None, quien=None):
        elegidas.append((mid, clave))
        quienes.append(quien)
        return True, "⏳ Procesando…"

    async def autor(cuenta):
        return N(id=7) if cuenta == "ana" else None

    monkeypatch.setattr(hz, "elegir", elegir)
    monkeypatch.setattr(tg, "_autor", autor)
    base = {"id": "c1", "data": "hz:12:ocr", "message": {"chat": {"id": -100777}}}
    asyncio.run(hz.al_pulsar({**base, "from": {"id": 111}}))
    asyncio.run(hz.al_pulsar({**base, "from": {"id": 999}}))
    asyncio.run(hz.al_pulsar({**base, "from": {"id": 111}, "message": {"chat": {"id": -100555}}}))
    assert elegidas == [(12, "ocr")] and quienes == [7]   # a nombre de quien pulsó (2026-11-12)
    assert [d["text"] for _, d in llamadas] == ["⏳ Procesando…", "Este número de Telegram no está habilitado para usar las herramientas.",
                                                "No entendí ese botón."]
    assert all(m == "answerCallbackQuery" for m, _ in llamadas)


def test_una_opcion_corre_una_sola_vez_y_sale_del_menu(monkeypatch):
    from rimay import chat as svc
    from rimay import db

    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    monkeypatch.setattr(tg.config, "telegram_chat", "-100777")
    opciones = hz.opciones_de("pdf", ["a.pdf"])[0][:4]
    menu = N(id=20, canal_id=3, acciones=[hz.accion_de([12], o) for o in opciones], telegram={"chat": "-100777", "id": 900})
    canal = N(id=3, clave="herramientas-pdf")

    class Sesion:
        async def get(self, _modelo, _id):
            return canal

        async def commit(self):
            pass

    @asynccontextmanager
    async def sesion_falsa():
        yield Sesion()

    async def menu_de(_s, mid, clave=None):
        return menu if mid == 12 else None

    async def lectores(_s, _c):
        return set()

    monkeypatch.setattr(db, "SesionRimay", sesion_falsa)
    monkeypatch.setattr(hz, "_menu_de", menu_de)
    monkeypatch.setattr(svc, "lectores_de", lectores)
    monkeypatch.setattr(svc, "mensaje_dict", lambda m, *_: {"id": m.id})
    lanzadas, editados = [], []

    def lanzar(corrutina):
        lanzadas.append(corrutina.cr_frame.f_locals.get("clave"))
        corrutina.close()

    def en_segundo_plano(corrutina):
        editados.append(corrutina.cr_frame.f_locals.get("datos"))
        corrutina.close()

    monkeypatch.setattr(hz, "lanzar", lanzar)
    monkeypatch.setattr(tg, "en_segundo_plano", en_segundo_plano)

    async def dos_veces():
        return await hz.elegir(12, "ocr"), await hz.elegir(12, "ocr"), await hz.elegir(99, "ocr")

    primera, segunda, otra = asyncio.run(dos_veces())
    assert primera == (True, "⏳ Procesando…") and segunda == (False, "Eso ya se hizo.") and otra == (False, "Ese menú ya no está.")
    assert lanzadas == ["ocr"] and _claves_de(menu.acciones) == ["comprimir", "word", "texto"]
    assert editados[0]["message_id"] == 900 and "hz:12:ocr" not in editados[0]["reply_markup"]   # el botón sale en Telegram


def _procesar_en_tema(monkeypatch, tmp_path, clave: str, mensaje: dict):
    """Corre `_procesar_en` con todo falso: el tema de Qillqa del hilo, la bajada, el chat y la Mesa de Partes."""
    from rimay import chat as svc

    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    monkeypatch.setattr(tg.config, "telegram_chat", "-100777")
    monkeypatch.setattr(tg.config, "telegram_cuentas", "")
    canal = N(id=3, clave=clave, nombre=clave, clase="tema", visibilidad="equipo", archivado=False, entidad="")

    async def canal_de_hilo(_s, _h):
        return canal

    async def descargar(_c, _fid, nombre):
        ruta = tmp_path / nombre
        ruta.write_bytes(b"%PDF-1.4")
        return ruta

    async def publicar(_s, _c, **datos):
        return N(id=50, texto=datos.get("texto", ""), telegram={})

    async def autor(_c):
        return N(id=7, nombre_completo="Ana Pérez", rol="asesor", nombre_usuario="ana")

    hechos = []

    class Registro:
        def reconocer_mensaje(self, *a):
            hechos.append("reconocer")
            return None

        async def archivo(self, *a):
            hechos.append("archivo")
            return {"texto": "registrado", "entidad": "entrada:1"}

    class Sesion:
        async def commit(self):
            pass

    atendidos = []

    async def atender(c, ids, texto, nombres):
        atendidos.append((c.clave, ids, texto, nombres))

    monkeypatch.setattr(tg, "_canal_de_hilo", canal_de_hilo)
    monkeypatch.setattr(tg, "_descargar", descargar)
    monkeypatch.setattr(tg, "_autor", autor)
    monkeypatch.setattr(tg, "_registro", lambda: Registro())
    monkeypatch.setattr(tg, "clasificar", lambda nombre, foto: "recibido")
    monkeypatch.setattr(svc, "publicar", publicar)
    monkeypatch.setattr(svc, "guardar_archivo", lambda ruta, nombre: (f"chat/{nombre}", "sha", 8))
    monkeypatch.setattr(svc, "ruta_archivo", lambda rel: tmp_path / Path(rel).name)
    monkeypatch.setattr(hz, "atender", atender)
    monkeypatch.setattr(hz, "lanzar", lambda c: asyncio.get_running_loop().create_task(c))
    enviados = _telegram_falso(monkeypatch)

    async def correr():
        await tg._procesar_en(Sesion(), mensaje, None, "-100777", 44)
        await asyncio.sleep(0)

    asyncio.run(correr())
    return hechos, atendidos, enviados


def test_en_un_tema_de_herramientas_el_archivo_va_a_la_herramienta_y_no_a_la_mesa_de_partes(monkeypatch, tmp_path):
    mensaje = {"message_id": 8, "from": {"id": 111, "first_name": "Ana"}, "caption": "comprimir",
               "document": {"file_id": "D", "file_name": "informe.pdf", "file_size": 8}}
    hechos, atendidos, _ = _procesar_en_tema(monkeypatch, tmp_path, "herramientas-pdf", mensaje)
    assert hechos == [] and atendidos == [("herramientas-pdf", [50], "comprimir", ["informe.pdf"])]
    # En otro tema, el documento se queda en el chat (2026-11-10): a la Mesa de Partes solo con /registrar.
    hechos, atendidos, _ = _procesar_en_tema(monkeypatch, tmp_path, "recibidos", mensaje)
    assert hechos == ["reconocer"] and atendidos == []
    hechos, atendidos, _ = _procesar_en_tema(monkeypatch, tmp_path, "recibidos", {**mensaje, "caption": "/registrar"})
    assert hechos == ["reconocer", "archivo"] and atendidos == []


def test_lo_que_pasa_de_20_mb_se_dice_claro(monkeypatch, tmp_path):
    mensaje = {"message_id": 9, "from": {"id": 111, "first_name": "Ana"},
               "video": {"file_id": "V", "file_name": "sesion.mp4", "file_size": 30 * 1024 * 1024}}
    hechos, atendidos, enviados = _procesar_en_tema(monkeypatch, tmp_path, "herramientas-transcribir", mensaje)
    assert hechos == [] and atendidos == []
    (metodo, datos), = enviados
    assert metodo == "sendMessage" and "solo puede bajar archivos de hasta 20 MB" in datos["text"]
    assert "reply_to_message_id" not in datos   # 2026-11-10: el bot no cita lo que contesta


# --- la corrida entera, con un «pdf.v1» falso ----------------------------------------------------------------------

def _corrida(monkeypatch, tmp_path, motor, entradas, clave="comprimir", tema="herramientas-pdf", texto=""):
    from rimay import chat as svc
    from rimay import db

    canal = N(id=3, clave=tema, nombre="Herramientas · PDF")

    class Sesion:
        async def get(self, _m, _id):
            return canal

    @asynccontextmanager
    async def sesion_falsa():
        yield Sesion()

    async def leer_entradas(ids):
        return entradas, texto, 3, 7

    publicados, a_telegram = [], []

    async def publicar(cid, t, *, archivos=None, acciones=None):
        publicados.append((t, archivos or []))
        return N(id=60 + len(publicados), texto=t), canal

    async def telegram(c, t, mid, adjuntos=None):
        a_telegram.append((t, adjuntos or []))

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
    monkeypatch.setattr(hz, "_motor", lambda: motor)
    monkeypatch.setattr(svc, "guardar_archivo", guardar)
    monkeypatch.setattr(svc, "ruta_archivo", lambda rel: guardados / Path(rel).name)
    asyncio.run(hz.correr(3, [12], clave))
    return publicados, a_telegram


def test_comprimir_con_un_motor_falso(monkeypatch, tmp_path):
    original = tmp_path / "1a2b3c4d_informe.pdf"
    original.write_bytes(b"x" * 4000)
    pedidos = []

    class Motor:
        async def ejecutar(self, operacion, rutas, params, destino=None):
            pedidos.append((operacion, [Path(r).name for r in rutas], params))
            salida = Path(destino) / "informe_comprimir.pdf"
            salida.parent.mkdir(parents=True, exist_ok=True)
            salida.write_bytes(b"x" * 1000)
            return {"ok": True, "elementos": [{"entrada": rutas[0], "ok": True, "archivos": [str(salida)]}]}

    publicados, a_telegram = _corrida(monkeypatch, tmp_path, Motor(), [("informe.pdf", original)])
    # Raphi recibe el archivo con su nombre de siempre (sin el prefijo del chat) y los parámetros de la opción.
    assert pedidos == [("comprimir", ["informe.pdf"], {"perfil": "ebook"})]
    (texto, archivos), = publicados
    assert texto == "✅ *COMPRIMIDO*\n📄 informe_comprimir.pdf: 3,9 KB → 1000 B (−75 %)"
    assert archivos == [{"nombre": "informe_comprimir.pdf", "archivo": "chat/informe_comprimir.pdf", "bytes": 1000, "sha256": "sha"}]
    assert a_telegram[0][1] == [{"nombre": "informe_comprimir.pdf", "ruta": str(tmp_path / "chat" / "informe_comprimir.pdf")}]
    assert original.exists()                                       # el original no se toca


def test_sin_raphi_o_con_un_error_de_raphi_se_dice_en_una_linea(monkeypatch, tmp_path):
    original = tmp_path / "a.pdf"
    original.write_bytes(b"%PDF")
    publicados, _ = _corrida(monkeypatch, tmp_path, None, [("a.pdf", original)])
    assert publicados[0][0] == "⚠️ Esta herramienta no está disponible aquí ahora (falta el motor de documentos)."

    class Roto:
        async def ejecutar(self, *a, **k):
            raise RuntimeError("«OCR» necesita ocrmypdf, que no está instalado.\nTraceback…")

    publicados, _ = _corrida(monkeypatch, tmp_path, Roto(), [("a.pdf", original)], clave="ocr")
    assert publicados[0][0] == "⚠️ *NO SE PUDO: OCR*\n❌ «OCR» necesita ocrmypdf, que no está instalado."


def test_descargar_lleva_los_enlaces_y_ningun_archivo(monkeypatch, tmp_path):
    pedidos = []

    class Motor:
        async def ejecutar(self, operacion, rutas, params, destino=None):
            pedidos.append((operacion, rutas, params))
            salida = Path(destino) / "charla.mp3"
            salida.parent.mkdir(parents=True, exist_ok=True)
            salida.write_bytes(b"x" * 2048)
            return {"ok": True, "elementos": [{"entrada": "0 archivos", "ok": True, "archivos": [str(salida)]}]}

    publicados, _ = _corrida(monkeypatch, tmp_path, Motor(), [], clave="audio", tema="herramientas-descargas",
                             texto="audio de https://youtu.be/abc")
    assert pedidos == [("descargar", [], {"modo": "audio", "formato_audio": "mp3", "url": "https://youtu.be/abc"})]
    assert publicados[0][0] == "✅ *AUDIO DESCARGADO*\n📄 charla.mp3 (2,0 KB)"
