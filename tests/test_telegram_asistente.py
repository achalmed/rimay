"""El asistente en el grupo de Telegram (2026-11-10, `rimay/telegram.py`): qué atiende `_comando`, cómo se pintan sus
botones, qué hace cada botón al pulsarlo, y los dos arreglos del reinicio (B: poner al día los temas sin llamar a Telegram
si nada cambió; G: una actualización ya atendida no se atiende dos veces). Sin red: `_mandar` es un falso."""
import asyncio
from contextlib import asynccontextmanager
from types import SimpleNamespace as N

import pytest

from rimay import telegram as tg

TOKEN = "123456:ABCDEF-prueba"
GRUPO = "-100781"


@pytest.fixture
def grupo(monkeypatch):
    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    monkeypatch.setattr(tg.config, "telegram_chat", GRUPO)
    monkeypatch.setattr(tg.config, "telegram_cuentas", "111:ana, 222:luis")
    monkeypatch.setattr(tg.config, "qillqa_url_publica", "https://qillqa.ejemplo.test")
    dormir = asyncio.sleep
    monkeypatch.setattr(tg.asyncio, "sleep", lambda *_: dormir(0))
    cuentas = {"ana": N(id=7, rol="asesor", nombre_completo="Ana", nombre_usuario="ana"),
               "luis": N(id=8, rol="asesor", nombre_completo="Luis", nombre_usuario="luis")}

    async def autor(cuenta):
        return cuentas.get(cuenta)

    monkeypatch.setattr(tg, "_autor", autor)
    tg._DEL_ASISTENTE.clear()
    return cuentas


@pytest.fixture
def telegram(monkeypatch):
    """El Bot API falso: anota cada llamada; sendMessage devuelve un id nuevo cada vez."""
    llamadas = []

    async def mandar(metodo, datos, archivos=None, espera=15):
        llamadas.append((metodo, dict(datos)))
        if metodo == "sendMessage":
            return 200, {"ok": True, "result": {"message_id": 900 + len(llamadas)}}
        return 200, {"ok": True, "result": {}}

    monkeypatch.setattr(tg, "_mandar", mandar)
    return llamadas


def _metodos(llamadas):
    return [m for m, _ in llamadas]


# --- el teclado ------------------------------------------------------------------------------------------------------

def test_el_teclado_de_una_respuesta(registro):
    r = registro.Respuesta("x", operacion=12, botones=[registro.Boton("Ver el 128", "/recibido 128"),
                                                     registro.Boton("Hoy", "/hoy"), registro.Boton("Otra", "/semana"),
                                                     registro.Boton("Larga", "/buscar " + "ñ" * 40)])
    teclado = tg.teclado_de(r)["inline_keyboard"]
    assert teclado[0] == [{"text": "✅ Confirmar", "callback_data": "op:12:s"}, {"text": "✖ Cancelar", "callback_data": "op:12:n"}]
    assert [[b["callback_data"] for b in fila] for fila in teclado[1:]] == [["or:/recibido 128", "or:/hoy"], ["or:/semana"]]
    assert all(len(b["callback_data"].encode()) <= 64 for fila in teclado for b in fila)
    assert tg.teclado_de(registro.Respuesta("x")) is None


# --- qué atiende `_comando` ------------------------------------------------------------------------------------------

def test_la_conversacion_no_se_toca(registro, grupo, telegram):
    general = N(id=1, clase="tema", clave="general", categoria="Equipo", nombre="General")
    atendido = asyncio.run(tg._comando("qué hay hoy en la oficina", True, GRUPO, 5, "ana", canal=general, hilo=None,
                                       mensaje={"message_id": 5}))
    assert atendido is False and telegram == []
    # ni siquiera a quien no está autorizado: no es para el bot
    assert asyncio.run(tg._comando("hola", False, GRUPO, 5, None, canal=general, mensaje={"message_id": 5})) is False
    assert telegram == []


def test_una_orden_se_responde_en_el_hilo_y_no_entra_al_chat(registro, grupo, telegram):
    consultas = N(id=3, clase="tema", clave="consultas", categoria="Equipo", nombre="Consultas")
    marca = tg._HILO_ACTUAL.set(44)
    try:
        assert asyncio.run(tg._comando("/comandos", True, GRUPO, 5, "ana", canal=consultas, hilo=44, mensaje={"message_id": 5}))
        assert asyncio.run(tg._comando("qué hay hoy", True, GRUPO, 6, "ana", canal=consultas, hilo=44,
                                       mensaje={"message_id": 6}))   # en Consultas, una frase basta
    finally:
        tg._HILO_ACTUAL.reset(marca)
    envios = [d for m, d in telegram if m == "sendMessage"]
    assert envios and all(d["message_thread_id"] == 44 and d["parse_mode"] == "HTML" for d in envios)
    assert "reply_to_message_id" not in envios[0] and "Novedades y tutoriales" in envios[0]["text"]   # /comandos vive en su tema
    assert len(tg._DEL_ASISTENTE) == len(envios)


def test_sin_autorizacion_una_orden_se_niega(registro, grupo, telegram):
    assert asyncio.run(tg._comando("/hoy", False, GRUPO, 5, None, mensaje={"message_id": 5}))
    assert "no está habilitado" in telegram[-1][1]["text"]


def test_en_un_tema_de_herramientas_la_frase_es_para_la_herramienta(registro, grupo, telegram):
    pdf = N(id=5, clase="tema", clave="herramientas-pdf", categoria="Tools", nombre="PDF")
    assert asyncio.run(tg._comando("bot, une estos", True, GRUPO, 5, "ana", canal=pdf, hilo=9, mensaje={"message_id": 5})) is False
    assert telegram == []


def test_un_archivo_con_la_orden_en_la_leyenda_es_de_la_herramienta(registro, grupo, telegram):
    """En un tema de Tools, «/pdf_comprimir» en la leyenda de un PDF: el archivo entra al tema (la herramienta lee la
    leyenda); sin el archivo, la orden la atiende el asistente como siempre."""
    pdf = N(id=5, clase="tema", clave="herramientas-pdf", categoria="Tools", nombre="PDF")
    con_archivo = {"message_id": 5, "document": {"file_id": "abc123", "file_name": "acta.pdf", "file_size": 10}}
    assert asyncio.run(tg._comando("/pdf_comprimir a 2 MB", True, GRUPO, 5, "ana", canal=pdf, hilo=9, mensaje=con_archivo)) is False
    assert telegram == []
    assert asyncio.run(tg._comando("/herramientas", True, GRUPO, 6, "ana", canal=pdf, hilo=9, mensaje={"message_id": 6}))


def test_contestar_a_una_respuesta_del_bot_es_hablarle(registro, grupo):
    tg._DEL_ASISTENTE.append(950)
    contesta = {"message_thread_id": 44, "reply_to_message": {"message_id": 950, "from": {"is_bot": True}}}
    assert tg.contesta_al_asistente(contesta)
    assert not tg.contesta_al_asistente({"reply_to_message": {"message_id": 951, "from": {"is_bot": True}}})   # un aviso
    assert not tg.contesta_al_asistente({"message_thread_id": 950, "reply_to_message": {"message_id": 950, "from": {"is_bot": True}}})


# --- los botones -------------------------------------------------------------------------------------------------------

def _consulta(dato, de=111, mensaje_id=50, hilo=44):
    return {"id": "c1", "data": dato, "from": {"id": de},
            "message": {"message_id": mensaje_id, "chat": {"id": int(GRUPO)}, "message_thread_id": hilo, "is_topic_message": True}}


@pytest.fixture
def operacion(registro, almacen):
    aplicadas = []

    async def aplicar(datos, _ctx):
        aplicadas.append(datos)
        return f"✅ Recibido <b>{datos['n']}</b> asignado."

    @registro.orden("p_asignar", "prueba", "Asigna", escribe=True, aplicar=aplicar, menu=False)
    async def _m(args, _c):
        return registro.Confirmar(f"Asignar el {args}.", {"n": int(args)})

    ctx = registro.Contexto(cuenta="ana", usuario_id=7, rol="asesor", canal_id=3, tema="recibidos")
    op = asyncio.run(registro.atender("/p_asignar 128", ctx)).operacion
    return op, aplicadas


def test_confirmar_desde_telegram(registro, grupo, telegram, almacen, operacion):
    op, aplicadas = operacion
    asyncio.run(tg._pulsado(_consulta(f"op:{op}:s")))
    assert aplicadas == [{"n": 128}] and almacen.filas[op]["estado"] == "hecha"
    assert _metodos(telegram) == ["answerCallbackQuery", "editMessageReplyMarkup", "sendMessage"]
    quitar, resultado = telegram[1][1], telegram[2][1]
    assert quitar["message_id"] == 50 and quitar["reply_markup"] == '{"inline_keyboard": []}'
    assert resultado["message_thread_id"] == 44 and "asignado" in resultado["text"]
    # otra pulsación del mismo botón: ya se aplicó, no corre de nuevo
    telegram.clear()
    asyncio.run(tg._pulsado(_consulta(f"op:{op}:s")))
    assert aplicadas == [{"n": 128}] and telegram[0][0] == "answerCallbackQuery" and telegram[0][1]["show_alert"]


def test_solo_confirma_quien_la_pidio(registro, grupo, telegram, almacen, operacion):
    op, aplicadas = operacion
    asyncio.run(tg._pulsado(_consulta(f"op:{op}:s", de=222)))       # Luis
    assert aplicadas == [] and almacen.filas[op]["estado"] == "pendiente"
    assert telegram == [("answerCallbackQuery", {"callback_query_id": "c1", "text": "Solo puede confirmarla quien la pidió.",
                                                 "show_alert": True})]
    telegram.clear()
    asyncio.run(tg._pulsado(_consulta(f"op:{op}:s", de=333)))       # un número que no es del equipo
    assert aplicadas == [] and telegram[0][1]["text"] == "Solo puede confirmarla quien la pidió."


def test_cancelar_desde_telegram(registro, grupo, telegram, almacen, operacion):
    op, aplicadas = operacion
    asyncio.run(tg._pulsado(_consulta(f"op:{op}:n")))
    assert aplicadas == [] and almacen.filas[op]["estado"] == "cancelada"
    assert telegram[0] == ("answerCallbackQuery", {"callback_query_id": "c1", "text": "Cancelado.", "show_alert": False})
    assert _metodos(telegram) == ["answerCallbackQuery", "editMessageReplyMarkup", "sendMessage"]


def test_un_atajo_corre_la_orden_como_quien_pulso(registro, grupo, telegram, monkeypatch):
    vistos = []

    @registro.orden("p_quien", "prueba", "Quién")
    async def _q(args, ctx):
        vistos.append((args, ctx.cuenta, ctx.usuario_id, ctx.tema))
        return "listo"

    async def lugar(_hilo):
        return N(id=3, clase="tema", clave="recibidos", categoria="Mesa de Partes", nombre="Recibidos")

    monkeypatch.setattr(tg, "_canal_del_lugar", lugar)
    asyncio.run(tg._pulsado(_consulta("or:/p_quien 9", de=222)))
    assert vistos == [("9", "luis", 8, "recibidos")]
    assert _metodos(telegram) == ["answerCallbackQuery", "sendMessage"] and telegram[1][1]["text"] == "listo"
    # un botón de otro grupo o con un dato raro no corre nada
    telegram.clear()
    otro = _consulta("or:/p_quien 9")
    otro["message"]["chat"]["id"] = -100999
    asyncio.run(tg._pulsado(otro))
    asyncio.run(tg._pulsado(_consulta("op:x:s")))
    assert len(vistos) == 1 and _metodos(telegram) == ["answerCallbackQuery", "answerCallbackQuery"]


def test_una_respuesta_con_archivo_lo_sube_al_hilo(registro, grupo, telegram, monkeypatch, tmp_path):
    subidos = []

    async def enviar_archivo(ruta, nombre, metodo, chat, leyenda="", tema=None, responder_a=None):
        subidos.append((nombre, metodo, tema, ruta.read_bytes()))
        return 77

    monkeypatch.setattr(tg, "enviar_archivo", enviar_archivo)
    pdf = tmp_path / "oficio.pdf"
    pdf.write_bytes(b"%PDF")
    r = registro.Respuesta("Aquí está.", adjuntos=[registro.Adjunto("lista.csv", contenido=b"a;b\n", tipo="text/csv"),
                                                    registro.Adjunto("oficio.pdf", ruta=str(pdf)),
                                                    registro.Adjunto("no-esta.pdf", ruta=str(tmp_path / "no-esta.pdf"))])
    marca = tg._HILO_ACTUAL.set(44)
    try:
        asyncio.run(tg._pintar(r, GRUPO, 5))
    finally:
        tg._HILO_ACTUAL.reset(marca)
    assert subidos == [("lista.csv", "sendDocument", 44, b"a;b\n"), ("oficio.pdf", "sendDocument", 44, b"%PDF")]
    assert pdf.exists() and "No se pudo adjuntar: no-esta.pdf." in telegram[-1][1]["text"]


# --- B: poner al día los temas sin llamar a Telegram si nada cambió ----------------------------------------------------

def _temas_falsos(monkeypatch, canales, mapa, sincronizado):
    from rimay import db

    class Sesion:
        async def get(self, _modelo, cid):
            return canales.get(int(cid))

    @asynccontextmanager
    async def sesion_falsa():
        yield Sesion()

    async def leer(_s):
        return dict(mapa)

    async def extra(_s):
        return {"adoptados": [], "alias": {}, "sincronizado": dict(sincronizado)}

    guardadas = {}

    async def huellas(_s, nuevas):
        guardadas.update(nuevas)

    monkeypatch.setattr(db, "SesionRimay", sesion_falsa)
    monkeypatch.setattr(tg, "_leer_temas", leer)
    monkeypatch.setattr(tg, "_leer_extra", extra)
    monkeypatch.setattr(tg, "_guardar_huellas", huellas)
    return guardadas


def test_un_arranque_sin_cambios_no_llama_a_telegram(grupo, telegram, monkeypatch):
    tg._FORO[GRUPO] = True   # ya se supo en este proceso
    tg._SINCRONIZADO.clear()
    canales = {9: N(id=9, clave="documentos-listos", nombre="Por firmar", archivado=False, categoria="Documentos", en_telegram=True),
               10: N(id=10, clave="recibidos", nombre="Recibidos", archivado=False, categoria="Mesa de Partes", en_telegram=True)}
    mapa = {"9": 58, "10": 60}
    huellas = {"9": tg._huella_de_tema(canales[9], 58), "10": tg._huella_de_tema(canales[10], 60)}
    _temas_falsos(monkeypatch, canales, mapa, huellas)
    assert asyncio.run(tg.sincronizar_temas()) == 0 and telegram == []

    # se renombra uno: solo ese se edita, y su huella nueva se recuerda
    canales[10].nombre = "Recibidos del día"
    guardadas = _temas_falsos(monkeypatch, canales, mapa, huellas)
    assert asyncio.run(tg.sincronizar_temas()) == 1
    assert [(m, d.get("message_thread_id")) for m, d in telegram if m.endswith("ForumTopic")] == [("editForumTopic", 60)]
    assert set(guardadas) == {"10"}

    # el cambio de un canal (PATCH) mira solo ese tema
    telegram.clear()
    canales[9].nombre = "Listos"
    canales[10].nombre = "Otra vez"
    _temas_falsos(monkeypatch, canales, mapa, huellas)
    asyncio.run(tg.sincronizar_temas(solo=9))
    assert [d.get("message_thread_id") for m, d in telegram if m == "editForumTopic"] == [58]
    tg._FORO.clear()
    tg._SINCRONIZADO.clear()


# --- G: lo ya atendido no se atiende dos veces --------------------------------------------------------------------

def test_una_actualizacion_se_atiende_una_sola_vez(monkeypatch):
    atendidas = []

    async def atender(_s, u, _c):
        atendidas.append(u["update_id"])

    async def ya_entro(_s, mensaje):
        return mensaje.get("message_id") == 2

    monkeypatch.setattr(tg, "_atender", atender)
    monkeypatch.setattr(tg, "_ya_entro", ya_entro)
    tg._VISTAS.clear()
    asyncio.run(tg._una(None, {"update_id": 501, "message": {"message_id": 1}}, None, True))
    asyncio.run(tg._una(None, {"update_id": 501, "message": {"message_id": 1}}, None, False))   # repetida tras un corte
    asyncio.run(tg._una(None, {"update_id": 502, "message": {"message_id": 2}}, None, True))    # ya estaba en el chat
    assert atendidas == [501]


def test_una_actualizacion_rota_se_reintenta_y_a_la_tercera_se_deja(monkeypatch):
    intentos = []

    async def atender(_s, u, _c):
        intentos.append(u["update_id"])
        raise RuntimeError("falla")

    class Sesion:
        async def rollback(self):
            pass

    monkeypatch.setattr(tg, "_atender", atender)
    tg._VISTAS.clear()
    tg._FALLOS.clear()
    u = {"update_id": 601, "callback_query": {}}
    for _ in range(2):
        with pytest.raises(RuntimeError):
            asyncio.run(tg._una(Sesion(), u, None, False))
    asyncio.run(tg._una(Sesion(), u, None, False))   # la tercera no lanza: el puente sigue
    asyncio.run(tg._una(Sesion(), u, None, False))   # y ya no se intenta más
    assert intentos == [601, 601, 601]


def test_un_reintento_no_vuelve_a_meter_al_chat_un_mensaje_ya_guardado(monkeypatch):
    """El mensaje se guardó y lo que vino después (reconocerlo, registrarlo) falló: el reintento no lo publica de nuevo,
    aunque ya no sea el primer lote tras arrancar."""
    guardados, intentos = set(), []

    async def atender(_s, u, _c):
        intentos.append(u["update_id"])
        guardados.add(u["message"]["message_id"])   # el commit del mensaje
        raise RuntimeError("falló al registrarlo")

    async def ya_entro(_s, mensaje):
        return mensaje.get("message_id") in guardados

    class Sesion:
        async def rollback(self):
            pass

    monkeypatch.setattr(tg, "_atender", atender)
    monkeypatch.setattr(tg, "_ya_entro", ya_entro)
    tg._VISTAS.clear()
    tg._FALLOS.clear()
    u = {"update_id": 701, "message": {"message_id": 9, "chat": {"id": -100}}}
    with pytest.raises(RuntimeError):
        asyncio.run(tg._una(Sesion(), u, None, False))
    asyncio.run(tg._una(Sesion(), u, None, False))   # 30 s después, en el mismo proceso
    assert intentos == [701] and 701 not in tg._FALLOS and 701 in tg._VISTAS
    tg._VISTAS.clear()


def test_el_desplazamiento_se_guarda_por_actualizacion(monkeypatch):
    """Un corte a mitad del lote: lo atendido antes del corte ya quedó guardado."""
    from rimay import db

    guardados = []

    @asynccontextmanager
    async def sesion_falsa():
        yield None

    async def leer(_s):
        return 0

    async def guardar(_s, offset):
        guardados.append(offset)

    async def atender(_s, u, _c):
        if u["update_id"] == 12:
            raise asyncio.CancelledError   # el proceso se apaga aquí

    class Respuesta:
        status_code = 200

        def json(self):
            return {"result": [{"update_id": 10, "message": {}}, {"update_id": 11, "message": {}}, {"update_id": 12, "message": {}}]}

    class Cliente:
        def __init__(self, **_):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def get(self, *_a, **_k):
            return Respuesta()

    async def nada(*_a, **_k):
        return 0

    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    monkeypatch.setattr(tg.config, "telegram_chat", GRUPO)
    monkeypatch.setattr(db, "SesionRimay", sesion_falsa)
    monkeypatch.setattr(tg, "_leer_offset", leer)
    monkeypatch.setattr(tg, "_guardar_offset", guardar)
    monkeypatch.setattr(tg, "_atender", atender)
    monkeypatch.setattr(tg, "registrar_ordenes", nada)
    monkeypatch.setattr(tg, "sincronizar_temas", nada)
    monkeypatch.setattr(tg, "poner_boton_de_menu", nada)
    monkeypatch.setattr(tg, "anclar_acceso", nada)
    monkeypatch.setattr(tg.httpx, "AsyncClient", Cliente)
    monkeypatch.setattr(tg.asyncio, "sleep", nada)
    tg._VISTAS.clear()
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(tg.bucle())
    assert guardados == [11, 12]


# --- el formulario guiado (2026-11-10) -----------------------------------------------------------------------------

def test_contestar_al_formulario_completa_la_orden(registro, grupo, telegram, almacen):
    """«/p_crear» solo: el bot pide el dato; quien la pidió le contesta y sale la confirmación, con sus botones. Aunque la
    respuesta no parezca un pedido (en el General, contestando al bot), no entra al chat."""
    from rimay import ordenes_formato as f

    async def aplicar(datos, _ctx):
        return "✅ Hecho."

    @registro.orden("p_crear", "prueba", "Crea una tarea", ejemplo="Revisar", escribe=True, aplicar=aplicar, menu=False)
    async def _crear(args, _c):
        return registro.Confirmar(f"Crear «{f.e(args)}».", {"t": args}) if args else f.uso("/p_crear", "Revisar", "Diga qué.")

    general = N(id=1, clase="tema", clave="general", categoria="Equipo", nombre="General")
    assert asyncio.run(tg._comando("/p_crear", True, GRUPO, 5, "ana", canal=general, hilo=44, mensaje={"message_id": 5}))
    pide = telegram[-1]
    assert pide[0] == "sendMessage" and "Responda a este mensaje" in pide[1]["text"]
    del_bot = 900 + len(telegram)

    def contesta(texto, quien, mid):
        mensaje = {"message_id": mid, "message_thread_id": 44,
                   "reply_to_message": {"message_id": del_bot, "from": {"is_bot": True}}}
        return asyncio.run(tg._comando(texto, True, GRUPO, mid, quien, canal=general, hilo=44, mensaje=mensaje))

    assert contesta("Gracias, lo veo luego", "luis", 6) is False          # otra persona: conversación
    assert contesta("Llamar al gremio de transportistas", "ana", 7)
    confirma = telegram[-1][1]
    assert "Crear «Llamar al gremio de transportistas»" in confirma["text"] and "op:1:s" in confirma["reply_markup"]
    assert contesta("Y otra cosa más", "ana", 8) is False                 # el formulario se usa una vez
