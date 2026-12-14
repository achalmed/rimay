"""tests/test_telegram.py — puente de Telegram (servicios/telegram.py), parte pura: qué va a
Recibidos y qué a la Fototeca según el adjunto, y que sin token el puente está apagado.
Uso: cd backend && .venv/bin/python -m pytest -q tests/test_telegram.py
"""
import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://x:y@127.0.0.1/z")
os.environ.setdefault("JWT_SECRET", "prueba")

from rimay import telegram as tg  # noqa: E402


def test_sin_token_apagado():
    assert not tg.activo()


def test_remitentes_autorizados():
    """2026-11-07: con TELEGRAM_CUENTAS solo los de la lista registran, a nombre de su cuenta; sin lista, el grupo."""
    mapa = tg.cuentas_autorizadas("123456789:ana, -100:grupo, x:y, 987654321:")
    assert mapa == {"123456789": "ana", "-100": "grupo"}
    assert tg.quien("123456789", mapa) == (True, "ana")
    assert tg.quien("555", mapa) == (False, None)
    assert tg.quien("555", {}) == (True, None)


def test_lo_que_entra_al_chat_lleva_el_nombre_de_telegram_cuando_no_es_una_cuenta():
    assert tg.texto_entrante("Ana Pérez", "hola", "ana", []) == "hola"
    assert tg.texto_entrante("Ana Pérez", "hola", None, []) == "Ana Pérez (Telegram): hola"
    assert tg.texto_entrante("Ana Pérez", "", "ana", ["informe.pdf", "foto.jpg"]) == "Envió informe.pdf, foto.jpg"
    assert tg.texto_entrante("Ana Pérez", "  ", None, ["informe.pdf"]) == "Ana Pérez (Telegram): Envió informe.pdf"


def test_reenviar_al_grupo_solo_en_canales_de_telegram_y_con_puente(monkeypatch):
    import asyncio
    from types import SimpleNamespace

    enviados = []

    async def falso_enviar(texto, chat=None, responder_a=None, html=False, tema=None, botones=None):
        enviados.append((texto, chat, html))
        return 200, {"result": {"message_id": 7}}

    monkeypatch.setattr(tg, "_enviar_detalle", falso_enviar)
    monkeypatch.setattr(tg.config, "telegram_token", "x")
    assert asyncio.run(tg.reenviar_al_grupo(SimpleNamespace(entidad="general"), "hola", "ana")) is False
    assert asyncio.run(tg.reenviar_al_grupo(SimpleNamespace(entidad="telegram:-100123"), "hola", "ana", [{"nombre": "a.pdf"}])) is True
    # 2026-11-09: firma con el USUARIO de Qillqa, en negrita, y lo que no sube, nombrado debajo.
    assert enviados == [("<b>ana</b>: hola\n<i>📎 En Qillqa: a.pdf</i>", "-100123", True)]
    monkeypatch.setattr(tg.config, "telegram_token", "")
    assert asyncio.run(tg.reenviar_al_grupo(SimpleNamespace(entidad="telegram:-100123"), "hola", "Ana")) is False


# --- 2026-11-09: antes de encender el bot ---------------------------------------------------------------------------
TOKEN = "123456:ABC-def_GHI"


def test_el_token_no_llega_al_registro(caplog):
    """httpx registra cada petición con su URL y el Bot API lleva el token en la ruta: el filtro lo tapa."""
    import logging

    tg.proteger_registro()
    with caplog.at_level(logging.INFO, logger="httpx"):
        logging.getLogger("httpx").info('HTTP Request: %s %s "%s"', "GET", f"https://api.telegram.org/bot{TOKEN}/getUpdates", "200 OK")
    assert TOKEN not in caplog.text and "bot<token>/getUpdates" in caplog.text
    assert tg.ocultar_token(f"x https://api.telegram.org/file/bot{TOKEN}/a.pdf") == "x https://api.telegram.org/file/bot<token>/a.pdf"


def test_sin_grupo_no_lee_ningun_chat(monkeypatch):
    """Sin TELEGRAM_CHAT, un mensaje (de un privado o de otro grupo) no entra; con él, solo el de su grupo."""
    import asyncio

    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    monkeypatch.setattr(tg.config, "telegram_chat", "")
    assert not tg.lee_el_grupo()
    assert asyncio.run(tg._procesar(None, {"chat": {"id": 42}, "text": "hola"}, None)) is None   # sin tocar la sesión
    monkeypatch.setattr(tg.config, "telegram_chat", "-100777")
    assert tg.lee_el_grupo()
    assert asyncio.run(tg._procesar(None, {"chat": {"id": 42}, "text": "hola"}, None)) is None


def _cliente_falso(respuestas: dict):
    """Un httpx.AsyncClient que responde por método del Bot API: {"getMe": (código, json)}."""
    import httpx

    vistos = []

    def manejar(peticion: httpx.Request) -> httpx.Response:
        metodo = peticion.url.path.rsplit("/", 1)[-1]
        vistos.append(metodo)
        codigo, cuerpo = respuestas.get(metodo, (404, {"ok": False, "description": "Not Found"}))
        return httpx.Response(codigo, json=cuerpo)

    clase = httpx.AsyncClient   # la de verdad, antes de que la prueba la sustituya

    return (lambda **_: clase(transport=httpx.MockTransport(manejar))), vistos


def test_el_bucle_no_martilla_cuando_telegram_responde_con_error(monkeypatch, caplog):
    """401 o 409: lo dice UNA vez y espera un minuto entre intentos (antes repetía sin pausa)."""
    import asyncio
    import logging
    from contextlib import asynccontextmanager

    from rimay import db

    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    monkeypatch.setattr(tg.config, "telegram_chat", "-100777")
    nuevo_cliente, vistos = _cliente_falso({"getUpdates": (409, {"ok": False, "description": "Conflict: can't use getUpdates method while webhook is active"})})
    monkeypatch.setattr(tg.httpx, "AsyncClient", nuevo_cliente)

    @asynccontextmanager
    async def sesion_falsa():
        yield None

    monkeypatch.setattr(db, "SesionRimay", sesion_falsa)

    async def offset(_s):
        return 0

    monkeypatch.setattr(tg, "_leer_offset", offset)

    async def sin_acceso(_s):
        return None

    monkeypatch.setattr(tg, "_leer_acceso", sin_acceso)   # sin Mini App ni mensaje anclado: el puente no llama a Telegram
    esperas = []

    async def dormir(segundos):
        esperas.append(segundos)
        if len(esperas) > 3:
            raise asyncio.CancelledError

    monkeypatch.setattr(tg.asyncio, "sleep", dormir)
    with caplog.at_level(logging.WARNING, logger="qillqa.telegram"):
        try:
            asyncio.run(tg.bucle())
        except asyncio.CancelledError:
            pass
    assert esperas == [15, tg.ESPERA_TRAS_ERROR, tg.ESPERA_TRAS_ERROR, tg.ESPERA_TRAS_ERROR]
    # el menú «/» al arrancar, el botón de menú (sin Mini App solo se mira), si el grupo tiene temas (para sus nombres),
    # luego la lectura
    assert vistos == ["setMyCommands", "setMyCommands", "getChatMenuButton", "getChat"] + ["getUpdates"] * 3
    assert caplog.text.count("respondió 409") == 1 and "webhook is active" in caplog.text and TOKEN not in caplog.text


def test_el_bucle_sin_grupo_no_arranca(monkeypatch, caplog):
    import asyncio
    import logging

    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    monkeypatch.setattr(tg.config, "telegram_chat", "")
    with caplog.at_level(logging.WARNING, logger="qillqa.telegram"):
        asyncio.run(tg.bucle())
    assert "falta TELEGRAM_CHAT" in caplog.text


def _comprobar(monkeypatch, respuestas: dict, chat="-100777", cuentas="111:ana,mal"):
    import asyncio

    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    monkeypatch.setattr(tg.config, "telegram_chat", chat)
    monkeypatch.setattr(tg.config, "telegram_cuentas", cuentas)
    nuevo_cliente, vistos = _cliente_falso(respuestas)
    codigo, lineas = tg.informe(asyncio.run(tg.datos_comprobacion(nuevo_cliente())))
    texto = "\n".join(lineas)
    assert TOKEN not in texto
    return codigo, texto, vistos


YO = {"ok": True, "result": {"id": 99, "username": "despacho_bot", "first_name": "Bot", "can_read_all_group_messages": True}}
SIN_WEBHOOK = {"ok": True, "result": {"url": ""}}


def test_comprobar_sin_token_dice_apagado(monkeypatch):
    monkeypatch.setattr(tg.config, "telegram_token", "")
    assert tg.informe({"token": False})[0] == 3


def test_comprobar_token_que_no_vale(monkeypatch):
    codigo, texto, vistos = _comprobar(monkeypatch, {"getMe": (401, {"ok": False, "description": "Unauthorized"})})
    assert codigo == 2 and "no vale (401)" in texto and vistos == ["getMe"]


def test_comprobar_conectado(monkeypatch):
    codigo, texto, _ = _comprobar(monkeypatch, {
        "getMe": (200, YO), "getWebhookInfo": (200, SIN_WEBHOOK),
        "getChat": (200, {"ok": True, "result": {"title": "Equipo", "type": "supergroup"}}),
        "getChatMember": (200, {"ok": True, "result": {"status": "administrator"}})}, cuentas="111:ana")
    assert codigo == 1 and "QILLQA_URL_PUBLICA" in texto                   # sin enlace público: aviso del botón
    monkeypatch.setattr(tg.config, "qillqa_url_publica", "https://qillqa.ejemplo.test")
    codigo, texto, _ = _comprobar(monkeypatch, {
        "getMe": (200, YO), "getWebhookInfo": (200, SIN_WEBHOOK),
        "getChat": (200, {"ok": True, "result": {"title": "Equipo", "type": "supergroup", "is_forum": True}}),
        "getChatMember": (200, {"ok": True, "result": {"status": "administrator", "can_manage_topics": True}})}, cuentas="111:ana")
    assert codigo == 0 and "Temas: el bot crea" in texto and "@despacho_bot" in texto and "«Equipo» (supergroup): el bot es administrador" in texto
    assert texto.endswith("Conectado.")


def test_comprobar_avisa_si_el_bot_no_puede_crear_temas(monkeypatch):
    monkeypatch.setattr(tg.config, "qillqa_url_publica", "https://qillqa.ejemplo.test")
    codigo, texto, _ = _comprobar(monkeypatch, {
        "getMe": (200, YO), "getWebhookInfo": (200, SIN_WEBHOOK),
        "getChat": (200, {"ok": True, "result": {"title": "Equipo", "type": "supergroup", "is_forum": True}}),
        "getChatMember": (200, {"ok": True, "result": {"status": "administrator", "can_manage_topics": False}})}, cuentas="111:ana")
    assert codigo == 1 and "«Gestionar temas»" in texto


def test_comprobar_avisa_privacidad_y_cuentas_mal_escritas(monkeypatch):
    yo = {"ok": True, "result": {**YO["result"], "can_read_all_group_messages": False}}
    codigo, texto, _ = _comprobar(monkeypatch, {
        "getMe": (200, yo), "getWebhookInfo": (200, SIN_WEBHOOK),
        "getChat": (200, {"ok": True, "result": {"title": "Equipo", "type": "group"}}),
        "getChatMember": (200, {"ok": True, "result": {"status": "member"}})})
    assert codigo == 1 and "/setprivacy" in texto and "1 entrada(s) de TELEGRAM_CUENTAS" in texto


def test_comprobar_webhook_y_supergrupo_migrado(monkeypatch):
    codigo, texto, _ = _comprobar(monkeypatch, {
        "getMe": (200, YO), "getWebhookInfo": (200, {"ok": True, "result": {"url": "https://ejemplo.test/x"}}),
        "getChat": (400, {"ok": False, "description": "Bad Request: group chat was upgraded to a supergroup chat",
                          "parameters": {"migrate_to_chat_id": -100555}})})
    assert codigo == 2 and "webhook" in texto and "-100555" in texto


def test_comprobar_sin_grupo_lista_los_que_le_escribieron(monkeypatch):
    codigo, texto, vistos = _comprobar(monkeypatch, {
        "getMe": (200, YO), "getWebhookInfo": (200, SIN_WEBHOOK),
        "getUpdates": (200, {"ok": True, "result": [
            {"update_id": 1, "message": {"chat": {"id": -100321, "type": "supergroup", "title": "Equipo"}}},
            {"update_id": 2, "message": {"chat": {"id": 5, "type": "private"}}}]})}, chat="")
    assert codigo == 2 and "Falta TELEGRAM_CHAT" in texto and "-100321  Equipo" in texto and "  5  " not in texto
    assert "getChat" not in vistos


def test_que_adjuntos_suben_al_grupo_y_cuales_se_nombran(tmp_path):
    """2026-11-09: un archivo del chat sube (foto, video o documento según su tipo); una referencia o lo enorme, se nombra."""
    pdf, foto, video = tmp_path / "o.pdf", tmp_path / "f.jpg", tmp_path / "v.mp4"
    for f in (pdf, foto, video):
        f.write_bytes(b"x")
    rutas = {"chat/o.pdf": pdf, "chat/f.jpg": foto, "chat/v.mp4": video}
    subir, nombrar = tg.repartir([
        {"nombre": "oficio.pdf", "archivo": "chat/o.pdf"}, {"nombre": "foto.JPG", "archivo": "chat/f.jpg"},
        {"nombre": "visita.mp4", "archivo": "chat/v.mp4"}, {"nombre": "Recibido n.º 7", "referencia": "recibido:7"},
        {"nombre": "perdido.pdf", "archivo": "chat/no-existe.pdf"}], rutas.get)
    assert [(n, m) for _, n, m in subir] == [("oficio.pdf", "sendDocument"), ("foto.JPG", "sendPhoto"), ("visita.mp4", "sendVideo")]
    assert nombrar == ["Recibido n.º 7", "perdido.pdf"]


def test_reenviar_sube_los_archivos_al_grupo(monkeypatch, tmp_path):
    import asyncio
    from types import SimpleNamespace

    from rimay import chat as svc

    pdf = tmp_path / "o.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    monkeypatch.setattr(svc, "ruta_archivo", {"chat/o.pdf": pdf}.get)
    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    pedidos = []
    import httpx

    clase = httpx.AsyncClient

    def manejar(peticion):
        pedidos.append((peticion.url.path.rsplit("/", 1)[-1], peticion.content))
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 5, "document": {"file_id": "F1"}}})

    monkeypatch.setattr(tg.httpx, "AsyncClient", lambda **_: clase(transport=httpx.MockTransport(manejar)))
    ok = asyncio.run(tg.reenviar_al_grupo(SimpleNamespace(entidad="telegram:-100123"), "", "Ana",
                                          [{"nombre": "oficio.pdf", "archivo": "chat/o.pdf"}]))
    assert ok and [m for m, _ in pedidos] == ["sendDocument"]          # sin texto ni referencias: solo el archivo
    assert b'filename="oficio.pdf"' in pedidos[0][1] and "Ana: oficio.pdf".encode() in pedidos[0][1]


def _telegram_de_mentira(monkeypatch, boton_actual: str, acepta: bool = True):
    """Un Bot API de mentira para el botón de menú → la lista de (método, datos) que recibió."""
    import json
    import urllib.parse

    import httpx

    pedidos = []
    clase = httpx.AsyncClient

    def manejar(peticion):
        metodo = peticion.url.path.rsplit("/", 1)[-1]
        datos = {k: v[0] for k, v in urllib.parse.parse_qs(peticion.content.decode()).items()}
        pedidos.append((metodo, json.loads(datos["menu_button"]) if "menu_button" in datos else datos))
        if metodo == "getMe":
            return httpx.Response(200, json={"ok": True, "result": {"username": "bot_de_prueba"}})
        if metodo == "getChatMenuButton":
            return httpx.Response(200, json={"ok": True, "result": {"type": boton_actual}})
        return httpx.Response(200 if acepta else 400, json={"ok": acepta, "description": "" if acepta else "Bad Request"})

    monkeypatch.setattr(tg.httpx, "AsyncClient", lambda **_: clase(transport=httpx.MockTransport(manejar)))
    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    monkeypatch.setattr(tg, "_NOMBRE_BOT", {})
    return pedidos


def _grupo_de_mentira(monkeypatch, guardado: int | None, respuestas: dict | None = None):
    """Un grupo de mentira para el mensaje anclado → (los pedidos que recibió Telegram, lo que quedó guardado).
    `respuestas`: {método: (código, descripción)} para lo que Telegram rechaza; lo demás lo acepta."""
    import urllib.parse
    from contextlib import asynccontextmanager

    import httpx

    from rimay import db

    pedidos, estado = [], {"mensaje": guardado}
    clase = httpx.AsyncClient

    def manejar(peticion):
        metodo = peticion.url.path.rsplit("/", 1)[-1]
        datos = {k: v[0] for k, v in urllib.parse.parse_qs(peticion.content.decode()).items()}
        if metodo == "getMe":
            return httpx.Response(200, json={"ok": True, "result": {"username": "bot_de_prueba"}})
        pedidos.append((metodo, datos))
        if metodo in (respuestas or {}):
            codigo, descripcion = respuestas[metodo]
            return httpx.Response(codigo, json={"ok": False, "description": descripcion})
        return httpx.Response(200, json={"ok": True, "result": {"message_id": 901} if metodo == "sendMessage" else True})

    @asynccontextmanager
    async def sesion_falsa():
        yield None

    async def leer(_s):
        return estado["mensaje"]

    async def guardar(_s, mensaje):
        estado["mensaje"] = mensaje

    monkeypatch.setattr(tg.httpx, "AsyncClient", lambda **_: clase(transport=httpx.MockTransport(manejar)))
    monkeypatch.setattr(db, "SesionRimay", sesion_falsa)
    monkeypatch.setattr(tg, "_leer_acceso", leer)
    monkeypatch.setattr(tg, "_guardar_acceso", guardar)
    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    monkeypatch.setattr(tg.config, "telegram_chat", "-100777")
    monkeypatch.setattr(tg.config, "telegram_mini_app", "qillqa")
    monkeypatch.setattr(tg, "_NOMBRE_BOT", {})
    return pedidos, estado


NO_CAMBIO = (400, "Bad Request: message is not modified: specified new message content and reply markup are exactly the same")
NO_ESTA = (400, "Bad Request: message to edit not found")


def test_el_mensaje_anclado_lleva_el_enlace_escrito_y_ningun_boton():
    """2026-12-09 (Edison: «Sí, ancla el mensaje»): en un grupo no hay botón de menú; la entrada fija es un mensaje con
    el enlace de la Mini App, el mismo del botón del chat privado."""
    texto = tg.texto_del_acceso(tg.enlace_de_la_mini_app("bot_de_prueba", "qillqa"))
    assert '<a href="https://t.me/bot_de_prueba/qillqa">Abrir Qillqa</a>' in texto and texto.startswith("<b>Qillqa")
    assert "—" not in texto and "–" not in texto
    assert tg.enlace_de_la_mini_app("bot_de_prueba", "") == "" and tg.enlace_de_la_mini_app("", "qillqa") == ""


def test_la_primera_vez_el_puente_publica_el_acceso_en_el_general_y_lo_ancla_sin_notificar(monkeypatch):
    import asyncio

    pedidos, estado = _grupo_de_mentira(monkeypatch, None)
    assert asyncio.run(tg.anclar_acceso())
    assert [m for m, _ in pedidos] == ["sendMessage", "pinChatMessage"]
    envio, anclado = pedidos[0][1], pedidos[1][1]
    assert envio["chat_id"] == "-100777" and "message_thread_id" not in envio and "reply_markup" not in envio
    assert envio["parse_mode"] == "HTML" and envio["disable_web_page_preview"] == "false"
    assert "https://t.me/bot_de_prueba/qillqa" in envio["text"]
    assert anclado == {"chat_id": "-100777", "message_id": "901", "disable_notification": "true"}
    assert estado["mensaje"] == 901


def test_en_cada_arranque_el_acceso_solo_se_revisa(monkeypatch):
    """Ni otro mensaje ni otro anclado: si alguien lo desancló, así se queda, y el grupo no recibe un «fijó un mensaje»
    a cada reinicio."""
    import asyncio

    pedidos, estado = _grupo_de_mentira(monkeypatch, 77, {"editMessageText": NO_CAMBIO})
    assert asyncio.run(tg.anclar_acceso())
    assert [m for m, _ in pedidos] == ["editMessageText"] and pedidos[0][1]["message_id"] == "77"
    assert estado["mensaje"] == 77


def test_si_el_texto_del_acceso_cambia_se_edita_el_mismo_mensaje(monkeypatch):
    import asyncio

    pedidos, estado = _grupo_de_mentira(monkeypatch, 77)
    assert asyncio.run(tg.anclar_acceso())
    assert [m for m, _ in pedidos] == ["editMessageText"] and estado["mensaje"] == 77


def test_si_borraron_el_acceso_el_puente_lo_publica_de_nuevo(monkeypatch):
    import asyncio

    pedidos, estado = _grupo_de_mentira(monkeypatch, 77, {"editMessageText": NO_ESTA})
    assert asyncio.run(tg.anclar_acceso())
    assert [m for m, _ in pedidos] == ["editMessageText", "sendMessage", "pinChatMessage"]
    assert estado["mensaje"] == 901


def test_si_telegram_no_deja_revisar_el_acceso_no_se_publica_otro_encima(monkeypatch):
    """Un permiso que falta o la red: no se sabe si el mensaje sigue, así que no se duplica."""
    import asyncio

    pedidos, estado = _grupo_de_mentira(monkeypatch, 77, {"editMessageText": (403, "Forbidden: bot was kicked")})
    assert asyncio.run(tg.anclar_acceso()) is False
    assert [m for m, _ in pedidos] == ["editMessageText"] and estado["mensaje"] == 77


def test_con_el_bot_callado_el_acceso_no_se_publica(monkeypatch, fijar_sincronizacion):
    """La pausa o la sincronización en «ninguno» del centro del bot: nada sale al grupo, tampoco esto."""
    import asyncio

    pedidos, estado = _grupo_de_mentira(monkeypatch, None)
    fijar_sincronizacion("ninguno")
    assert asyncio.run(tg.anclar_acceso()) is False
    assert pedidos == [] and estado["mensaje"] is None


def test_si_el_anclado_falla_el_mensaje_queda_anotado_y_no_se_repite(monkeypatch, caplog):
    """Sin el permiso de fijar mensajes: el acceso sale, se avisa en el registro, y el siguiente arranque no publica otro."""
    import asyncio
    import logging

    pedidos, estado = _grupo_de_mentira(monkeypatch, None, {"pinChatMessage": (400, "Bad Request: not enough rights to manage pinned messages in the chat")})
    with caplog.at_level(logging.WARNING, logger="qillqa.telegram"):
        assert asyncio.run(tg.anclar_acceso()) is False
    assert estado["mensaje"] == 901 and "no lo ancló" in caplog.text and TOKEN not in caplog.text


def test_sin_mini_app_y_sin_mensaje_el_puente_no_llama_a_telegram(monkeypatch):
    """Producción hoy: ni una llamada."""
    import asyncio

    pedidos, _ = _grupo_de_mentira(monkeypatch, None)
    monkeypatch.setattr(tg.config, "telegram_mini_app", "")
    assert asyncio.run(tg.anclar_acceso())
    assert pedidos == []


def test_al_retirar_la_mini_app_el_acceso_se_desancla_y_se_borra(monkeypatch):
    """Lo automático se puede apagar: quitar la variable quita el mensaje, que ya no abriría nada."""
    import asyncio

    pedidos, estado = _grupo_de_mentira(monkeypatch, 77)
    monkeypatch.setattr(tg.config, "telegram_mini_app", "")
    assert asyncio.run(tg.anclar_acceso())
    assert [m for m, _ in pedidos] == ["unpinChatMessage", "deleteMessage"] and estado["mensaje"] is None


def test_si_el_acceso_ya_no_se_puede_borrar_queda_en_una_linea_que_no_promete_nada(monkeypatch):
    """Pasadas 48 horas Telegram puede negar el borrado: el mensaje queda desanclado y sin enlace."""
    import asyncio

    pedidos, estado = _grupo_de_mentira(monkeypatch, 77, {"deleteMessage": (400, "Bad Request: message can't be deleted")})
    monkeypatch.setattr(tg.config, "telegram_mini_app", "")
    assert asyncio.run(tg.anclar_acceso())
    assert [m for m, _ in pedidos] == ["unpinChatMessage", "deleteMessage", "editMessageText"]
    assert pedidos[-1][1]["text"] == tg.ACCESO_RETIRADO and "t.me" not in pedidos[-1][1]["text"] and estado["mensaje"] is None


def test_el_boton_de_menu_abre_la_mini_app_por_su_enlace():
    """2026-12-09 (Edison, al probar la Mini App): «el botón debe estar aquí, el botón de inicio». Es el botón del chat,
    no uno de mensaje, y abre el mismo enlace que «Abrir en Qillqa»."""
    assert tg.boton_de_menu("bot_de_prueba", "qillqa") == {
        "type": "web_app", "text": "Qillqa", "web_app": {"url": "https://t.me/bot_de_prueba/qillqa"}}
    assert tg.boton_de_menu("bot_de_prueba", "") is None and tg.boton_de_menu("", "qillqa") is None


def test_con_la_mini_app_declarada_el_puente_pone_el_boton(monkeypatch):
    import asyncio

    pedidos = _telegram_de_mentira(monkeypatch, "commands")
    monkeypatch.setattr(tg.config, "telegram_mini_app", " qillqa ")
    assert asyncio.run(tg.poner_boton_de_menu())
    assert [m for m, _ in pedidos if m != "getMe"] == ["setChatMenuButton"]
    assert pedidos[-1][1]["web_app"] == {"url": "https://t.me/bot_de_prueba/qillqa"}


def test_sin_mini_app_el_puente_no_toca_el_menu_de_ordenes(monkeypatch):
    """Producción hoy: sin `TELEGRAM_MINI_APP` el puente mira y no escribe nada."""
    import asyncio

    pedidos = _telegram_de_mentira(monkeypatch, "commands")
    monkeypatch.setattr(tg.config, "telegram_mini_app", "")
    assert asyncio.run(tg.poner_boton_de_menu())
    assert [m for m, _ in pedidos] == ["getChatMenuButton"]


def test_al_retirar_la_mini_app_el_boton_vuelve_al_menu_de_ordenes(monkeypatch):
    """Lo automático se puede apagar: quitar la variable quita el botón, sin ir a @BotFather."""
    import asyncio

    pedidos = _telegram_de_mentira(monkeypatch, "web_app")
    monkeypatch.setattr(tg.config, "telegram_mini_app", "")
    assert asyncio.run(tg.poner_boton_de_menu())
    assert pedidos == [("getChatMenuButton", {}), ("setChatMenuButton", {})]


def test_si_telegram_no_acepta_el_boton_el_arranque_sigue(monkeypatch):
    import asyncio

    _telegram_de_mentira(monkeypatch, "commands", acepta=False)
    monkeypatch.setattr(tg.config, "telegram_mini_app", "qillqa")
    assert asyncio.run(tg.poner_boton_de_menu()) is False


def test_el_menu_de_ordenes_sale_del_registro(monkeypatch):
    """2026-11-09 (Edison): el menú «/» en español, con las órdenes de cada módulo y la ayuda al final."""
    import asyncio
    import json
    import urllib.parse

    import httpx

    from rimay import ordenes

    pedidos = []
    clase = httpx.AsyncClient

    def manejar(peticion):
        pedidos.append((peticion.url.path.rsplit("/", 1)[-1], urllib.parse.parse_qs(peticion.content.decode())))
        return httpx.Response(200, json={"ok": True})

    monkeypatch.setattr(tg.httpx, "AsyncClient", lambda **_: clase(transport=httpx.MockTransport(manejar)))
    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    assert asyncio.run(tg.registrar_ordenes())
    (metodo, datos), (metodo_grupo, datos_grupo) = pedidos
    nombres = [c["command"] for c in json.loads(datos["commands"][0])]
    assert metodo == "setMyCommands" and nombres[0] == "pendientes" and nombres[-1] == "ayuda" and len(nombres) <= 100
    assert nombres == [c["command"] for c in ordenes.menu()]   # el recorte por tamaño lo prueba test_registro
    assert "scope" not in datos   # el completo, para el chat privado con el bot (alcance por defecto)
    # 2026-11-10 (Edison, «menú corto»): en el grupo, solo lo que sirve en todos los temas, con alcance de ese chat.
    assert metodo_grupo == "setMyCommands"
    assert json.loads(datos_grupo["scope"][0]) == {"type": "chat", "chat_id": tg.config.telegram_chat}
    assert [c["command"] for c in json.loads(datos_grupo["commands"][0])] == list(ordenes.MENU_GRUPO)


def test_un_grupo_que_no_es_el_del_env_se_anota_una_vez(monkeypatch, caplog):
    import asyncio
    import logging

    monkeypatch.setattr(tg.config, "telegram_chat", "-100777")
    tg._OTROS_AVISADOS.clear()
    with caplog.at_level(logging.INFO, logger="qillqa.telegram"):
        for _ in range(3):
            asyncio.run(tg._procesar(None, {"chat": {"id": -100555, "type": "supergroup", "title": "Despacho"}, "text": "hola"}, None))
        asyncio.run(tg._procesar(None, {"chat": {"id": 42, "type": "private"}, "text": "hola"}, None))
    assert caplog.text.count("que no es TELEGRAM_CHAT") == 1 and "«Despacho» (-100555)" in caplog.text



# --- 2026-11-09: los temas del chat en Telegram ----------------------------------------------------------------------


def test_solo_los_temas_abiertos_salen_al_grupo():
    from types import SimpleNamespace as N

    assert tg.es_tema_publico(N(clase="tema", visibilidad="equipo", archivado=False, entidad=""))
    assert not tg.es_tema_publico(N(clase="tema", visibilidad="privado", archivado=False, entidad=""))
    assert not tg.es_tema_publico(N(clase="directo", visibilidad="equipo", archivado=False, entidad=""))
    assert not tg.es_tema_publico(N(clase="grupo", visibilidad="equipo", archivado=False, entidad=""))
    assert not tg.es_tema_publico(N(clase="tema", visibilidad="equipo", archivado=True, entidad=""))
    assert not tg.es_tema_publico(N(clase="tema", visibilidad="equipo", archivado=False, entidad="telegram:-100"))


def test_las_negritas_del_sistema_y_nada_que_rompa_el_html():
    assert tg.formato_html("📌 *NUEVO DOCUMENTO RECIBIDO*\n📄 *Oficio 12-2026* de A&B <SAC>") == \
        "📌 <b>NUEVO DOCUMENTO RECIBIDO</b>\n📄 <b>Oficio 12-2026</b> de A&amp;B &lt;SAC&gt;"
    assert tg.formato_html("2 * 3 = 6") == "2 * 3 = 6"


def test_el_boton_abrir_en_qillqa(monkeypatch):
    monkeypatch.setattr(tg, "BOTONES_EN_AVISOS", True)   # el mecanismo sigue; en el grupo, apagado (2026-11-10)
    base = "https://qillqa.ejemplo.test"
    assert tg.boton_abrir([{"texto": "Abrir", "entidad": "entrada:12"}], base=base) == \
        {"inline_keyboard": [[{"text": "Abrir", "url": "https://qillqa.ejemplo.test/ir?a=entrada:12"}]]}
    assert tg.boton_abrir([{"texto": "Abrir", "ruta": "/tareas?vista=agenda"}], base=base + "/")["inline_keyboard"][0][0]["url"] == \
        "https://qillqa.ejemplo.test/tareas?vista=agenda"
    assert tg.boton_abrir([], "doc:7", base=base)["inline_keyboard"][0][0]["url"].endswith("/ir?a=doc:7")
    assert tg.boton_abrir([{"entidad": "doc:7"}], base="") is None          # sin enlace público, sin botón
    assert tg.boton_abrir([], "", base=base) is None


def _telegram_falso(monkeypatch, respuestas: dict):
    """Sustituye _mandar: registra cada llamada y responde por método ({"metodo": [(código, cuerpo), …]})."""
    llamadas = []

    async def mandar(metodo, datos, archivos=None, espera=15):
        llamadas.append((metodo, dict(datos)))
        cola = respuestas.get(metodo) or [(200, {"ok": True, "result": {}})]
        return cola.pop(0) if len(cola) > 1 else cola[0]

    monkeypatch.setattr(tg, "_mandar", mandar)
    return llamadas


def _mapa_en_memoria(monkeypatch, inicial=None, crear=True):
    from contextlib import asynccontextmanager

    from rimay import db

    mapa = dict(inicial or {})

    @asynccontextmanager
    async def sesion_falsa():
        yield None

    async def leer(_s):
        return dict(mapa)

    async def guardar(_s, temas):
        mapa.clear()
        mapa.update(temas)

    monkeypatch.setattr(db, "SesionRimay", sesion_falsa)
    monkeypatch.setattr(tg, "_leer_temas", leer)
    monkeypatch.setattr(tg, "_guardar_temas", guardar)

    async def puede(_s):
        return crear

    monkeypatch.setattr(tg, "puede_crear_temas", puede)
    return mapa


def _tema(id=5, nombre="Mesa de Partes"):
    from types import SimpleNamespace as N

    return N(id=id, nombre=nombre, clase="tema", visibilidad="equipo", archivado=False, entidad="")


def test_un_aviso_del_sistema_va_a_su_tema_que_nace_la_primera_vez(monkeypatch):
    monkeypatch.setattr(tg, "BOTONES_EN_AVISOS", True)   # el mecanismo sigue; en el grupo, apagado (2026-11-10)
    import asyncio

    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    monkeypatch.setattr(tg.config, "telegram_chat", "-100777")
    monkeypatch.setattr(tg.config, "qillqa_url_publica", "https://qillqa.ejemplo.test")
    dormir = asyncio.sleep
    monkeypatch.setattr(tg.asyncio, "sleep", lambda *_: dormir(0))
    tg._ICONOS.clear(); tg._ICONOS["x"] = "y"   # los íconos ya pedidos: el orden de llamadas no cambia
    tg._FORO.clear()
    mapa = _mapa_en_memoria(monkeypatch)
    llamadas = _telegram_falso(monkeypatch, {"getChat": [(200, {"result": {"is_forum": True}})],
                                             "createForumTopic": [(200, {"result": {"message_thread_id": 44}})]})
    for _ in range(2):
        assert asyncio.run(tg.difundir_sistema(_tema(), "📌 *NUEVO DOCUMENTO RECIBIDO*", "entrada:12", [{"entidad": "entrada:12"}]))
    assert [m for m, _ in llamadas] == ["getChat", "createForumTopic", "sendMessage", "sendMessage"]   # el tema, una vez
    assert mapa == {"5": 44} and llamadas[1][1]["name"] == "Mesa de Partes"
    envio = llamadas[2][1]
    assert envio["message_thread_id"] == 44 and envio["parse_mode"] == "HTML" and envio["text"] == "📌 <b>NUEVO DOCUMENTO RECIBIDO</b>"
    assert "ir?a=entrada:12" in envio["reply_markup"]


def test_sin_temas_en_el_grupo_el_aviso_lleva_el_nombre_de_su_tema(monkeypatch):
    monkeypatch.setattr(tg, "BOTONES_EN_AVISOS", True)   # el mecanismo sigue; en el grupo, apagado (2026-11-10)
    import asyncio

    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    monkeypatch.setattr(tg.config, "telegram_chat", "-100778")
    monkeypatch.setattr(tg.config, "qillqa_url_publica", "")
    dormir = asyncio.sleep
    monkeypatch.setattr(tg.asyncio, "sleep", lambda *_: dormir(0))
    tg._FORO.clear()
    _mapa_en_memoria(monkeypatch)
    llamadas = _telegram_falso(monkeypatch, {"getChat": [(200, {"result": {"is_forum": False}})]})
    assert asyncio.run(tg.difundir_sistema(_tema(nombre="Agenda"), "🗓️ *AGENDA*"))
    assert [m for m, _ in llamadas] == ["getChat", "sendMessage"]
    assert llamadas[1][1]["text"] == "<b>Agenda</b>\n🗓️ <b>AGENDA</b>" and "message_thread_id" not in llamadas[1][1]
    assert '"Abrir"' not in llamadas[1][1]["reply_markup"] and '"Copiar"' in llamadas[1][1]["reply_markup"]   # sin enlace: solo Copiar


def test_la_noticia_sale_con_la_vista_previa_de_su_enlace_y_lo_demas_sin_ella(monkeypatch):
    """2026-11-14 (prompt 30): la tarjeta de la noticia pide la vista previa; los demás avisos siguen sin ella."""
    import asyncio

    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    monkeypatch.setattr(tg.config, "telegram_chat", "-100780")
    dormir = asyncio.sleep
    monkeypatch.setattr(tg.asyncio, "sleep", lambda *_: dormir(0))
    tg._ICONOS.clear(); tg._ICONOS["x"] = "y"
    tg._FORO.clear()
    _mapa_en_memoria(monkeypatch, {"5": 44})
    llamadas = _telegram_falso(monkeypatch, {"getChat": [(200, {"result": {"is_forum": True}})]})
    noticia = "📰 *NOTICIA · REGIONAL*\n\n🔗 https://diario.ejemplo.test/nota"
    assert asyncio.run(tg.difundir_sistema(_tema(nombre="Noticias · Locales y regionales"), noticia, "pegado:9", [],
                                           {"firma": "Noticias", "vista_previa": True}))
    assert asyncio.run(tg.difundir_sistema(_tema(), "📌 *NUEVO DOCUMENTO RECIBIDO*", "entrada:12", [], {"firma": "Mesa de Partes"}))
    envios = [d for m, d in llamadas if m == "sendMessage"]
    assert envios[0]["disable_web_page_preview"] is False and envios[1]["disable_web_page_preview"] is True


def test_un_tema_borrado_en_telegram_se_vuelve_a_crear(monkeypatch):
    import asyncio

    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    monkeypatch.setattr(tg.config, "telegram_chat", "-100779")
    dormir = asyncio.sleep
    monkeypatch.setattr(tg.asyncio, "sleep", lambda *_: dormir(0))
    tg._ICONOS.clear(); tg._ICONOS["x"] = "y"   # los íconos ya pedidos: el orden de llamadas no cambia
    tg._FORO.clear()
    mapa = _mapa_en_memoria(monkeypatch, {"5": 44})
    llamadas = _telegram_falso(monkeypatch, {
        "getChat": [(200, {"result": {"is_forum": True}})],
        "sendMessage": [(400, {"description": "Bad Request: message thread not found"}), (200, {"ok": True})],
        "createForumTopic": [(200, {"result": {"message_thread_id": 45}})]})
    assert asyncio.run(tg.difundir_sistema(_tema(), "hola"))
    assert [m for m, _ in llamadas] == ["getChat", "sendMessage", "createForumTopic", "sendMessage"]
    assert mapa == {"5": 45} and llamadas[3][1]["message_thread_id"] == 45


def test_un_tema_privado_no_sale(monkeypatch):
    import asyncio
    from types import SimpleNamespace as N

    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    monkeypatch.setattr(tg.config, "telegram_chat", "-100777")
    llamadas = _telegram_falso(monkeypatch, {})
    privado = N(id=9, nombre="Administración", clase="tema", visibilidad="privado", archivado=False, entidad="")
    assert not asyncio.run(tg.difundir_sistema(privado, "secreto"))
    assert not asyncio.run(tg.reenviar_al_grupo(privado, "secreto", "Ana"))
    assert llamadas == []


def test_lo_escrito_en_un_tema_de_qillqa_va_a_su_tema_de_telegram(monkeypatch):
    import asyncio

    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    monkeypatch.setattr(tg.config, "telegram_chat", "-100780")
    tg._FORO.clear()
    _mapa_en_memoria(monkeypatch, {"5": 44})
    llamadas = _telegram_falso(monkeypatch, {"getChat": [(200, {"result": {"is_forum": True}})]})
    assert asyncio.run(tg.reenviar_al_grupo(_tema(), "¿quién lo atiende?", "Ana"))
    assert llamadas[-1][0] == "sendMessage" and llamadas[-1][1]["message_thread_id"] == 44
    assert llamadas[-1][1]["text"] == "<b>Ana</b>: ¿quién lo atiende?" and llamadas[-1][1]["parse_mode"] == "HTML"


def test_las_respuestas_del_bot_caen_en_el_tema_del_mensaje(monkeypatch):
    import asyncio

    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    llamadas = _telegram_falso(monkeypatch, {})

    async def en_un_tema():
        marca = tg._HILO_ACTUAL.set(44)
        try:
            await tg.enviar("hola", "-100777", responder_a=3)
            await tg.enviar("al principal", "-100777", tema=None)
        finally:
            tg._HILO_ACTUAL.reset(marca)

    asyncio.run(en_un_tema())
    assert llamadas[0][1]["message_thread_id"] == 44 and "message_thread_id" not in llamadas[1][1]



def test_la_tarjeta_lleva_abrir_y_copiar_como_en_la_web(monkeypatch):
    """2026-11-09 (Edison): «su botón de Copiar como el original y Abrir con el enlace a Qillqa; el botón solo Abrir»."""
    monkeypatch.setattr(tg, "BOTONES_EN_AVISOS", True)   # el mecanismo sigue; en el grupo, apagado (2026-11-10)
    base = "https://qillqa.ejemplo.test"
    corto = "✅ *RECIBIDO RESPONDIDO*\n📄 *CARTA*"
    fila = tg.botones_tarjeta([{"texto": "Abrir", "entidad": "entrada:9"}], "entrada:9", corto, 77, base)["inline_keyboard"][0]
    assert fila[0] == {"text": "Abrir", "url": base + "/ir?a=entrada:9"}
    # Solo el texto, sin asteriscos (2026-11-09, Edison: «solo debe copiar el texto del mensaje»).
    assert fila[1] == {"text": "Copiar", "copy_text": {"text": "✅ RECIBIDO RESPONDIDO\n📄 CARTA"}}
    largo = "x" * 300
    fila = tg.botones_tarjeta([{"texto": "Abrir", "entidad": "entrada:9"}], "entrada:9", largo, 77, base)["inline_keyboard"][0]
    assert fila == [{"text": "Abrir", "url": base + "/ir?a=entrada:9"}]           # más de 256: Telegram lo copia al presionarlo
    assert tg.botones_tarjeta([], "", "hola", None, "")["inline_keyboard"][0] == [{"text": "Copiar", "copy_text": {"text": "hola"}}]


def test_el_aviso_lleva_arriba_quien_lo_firma(monkeypatch):
    monkeypatch.setattr(tg, "BOTONES_EN_AVISOS", True)   # el mecanismo sigue; en el grupo, apagado (2026-11-10)
    import asyncio

    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    monkeypatch.setattr(tg.config, "telegram_chat", "-100781")
    monkeypatch.setattr(tg.config, "qillqa_url_publica", "https://qillqa.ejemplo.test")
    dormir = asyncio.sleep
    monkeypatch.setattr(tg.asyncio, "sleep", lambda *_: dormir(0))
    tg._FORO.clear()
    _mapa_en_memoria(monkeypatch, {"5": 44})
    llamadas = _telegram_falso(monkeypatch, {"getChat": [(200, {"result": {"is_forum": True}})]})
    texto = "✅ *RECIBIDO RESPONDIDO*\n\n📄 *CARTA*\n🏛️ Remitente: Junta «BAE»"
    assert asyncio.run(tg.difundir_sistema(_tema(), texto, "entrada:9", [{"texto": "Abrir", "entidad": "entrada:9"}],
                                           {"estilo": "mensaje", "firma": "Mesa de Partes"}, 77))
    envio = llamadas[-1][1]
    assert envio["text"] == "<b>Mesa de Partes</b>\n✅ <b>RECIBIDO RESPONDIDO</b>\n\n📄 <b>CARTA</b>\n🏛️ Remitente: Junta «BAE»"
    assert '"Abrir"' in envio["reply_markup"] and '"copy_text"' in envio["reply_markup"]


def test_copiar_de_un_aviso_viejo_solo_dice_como(monkeypatch):
    """Los avisos largos de antes llevaban «Copiar» por el bot (un bloque con asteriscos): ahora solo dice cómo copiarlo."""
    import asyncio

    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    llamadas = _telegram_falso(monkeypatch, {})
    asyncio.run(tg._copiar({"id": "q1", "data": "copiar:77", "message": {"chat": {"id": -100777}, "message_id": 9}}))
    assert [m for m, _ in llamadas] == ["answerCallbackQuery"] and "Copiar texto" in llamadas[0][1]["text"]


def test_la_firma_qillqa_no_se_repite():
    """Telegram ya muestra el nombre del bot («Qillqa»): esa firma arriba sobra (2026-11-09, Edison)."""
    assert tg.cuerpo_aviso(_tema(), "📌 *X*", {"firma": "Qillqa"}, True) == "📌 <b>X</b>"
    assert tg.cuerpo_aviso(_tema(), "📌 *X*", {"firma": "Mesa de Partes"}, True).startswith("<b>Mesa de Partes</b>\n")


def test_lo_que_se_copia_con_un_toque():
    """2026-11-10, Edison: «desactivar esa función de copiar y solo poner en negrita»: el número va en negrita, sin <code>."""
    t = tg.formato_aviso("📄 *Oficio N° 011-CGGP.1969/ID*\n🔖 *Registro STD:* N.° 2430252\n↩️ *Responde a:* *OF-0061-2026*\n"
                         "📄 *ESTADO DEL DOCUMENTO*\n📅 *Fecha del documento:* 21/08/2026")
    assert "📄 <b>Oficio N° 011-CGGP.1969/ID</b>" in t and "<code>" not in t
    assert "🔖 <b>Registro STD:</b> N.° <b>2430252</b>" in t
    assert "↩️ <b>Responde a:</b> <b>OF-0061-2026</b>" in t
    assert "📄 <b>ESTADO DEL DOCUMENTO</b>" in t and "<code>21/08/2026</code>" not in t   # sin número o no copiable: igual


def _config_grupo(monkeypatch):
    import asyncio

    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    monkeypatch.setattr(tg.config, "telegram_chat", "-100781")
    monkeypatch.setattr(tg.config, "qillqa_url_publica", "https://qillqa.ejemplo.test")
    dormir = asyncio.sleep
    monkeypatch.setattr(tg.asyncio, "sleep", lambda *_: dormir(0))


def test_el_aviso_anota_su_copia(monkeypatch):
    import asyncio

    _config_grupo(monkeypatch)
    tg._FORO.clear()
    _mapa_en_memoria(monkeypatch, {"5": 44})
    _telegram_falso(monkeypatch, {"getChat": [(200, {"result": {"is_forum": True}})],
                                  "sendMessage": [(200, {"ok": True, "result": {"message_id": 901}})]})
    anotadas = []

    async def guardar(mid, copia):
        anotadas.append((mid, copia))

    monkeypatch.setattr(tg, "guardar_copia", guardar)
    assert asyncio.run(tg.difundir_sistema(_tema(), "👀 *EN REVISIÓN*", "doc:3", [], {"firma": "Documentos"}, 77))
    assert anotadas == [(77, {"chat": "-100781", "id": 901, "hilo": 44, "adjuntos": [], "fuente": []})]


def test_retirar_la_copia_o_dejar_una_linea(monkeypatch):
    import asyncio

    _config_grupo(monkeypatch)
    llamadas = _telegram_falso(monkeypatch, {"deleteMessage": [(200, {"ok": True}), (400, {"ok": False, "description": "message can't be deleted"})]})
    copias = [{"chat": "-100781", "id": 10, "hilo": 4}, {"chat": "-100781", "id": 11, "hilo": 4}, {"chat": "-100999", "id": 12}]
    assert asyncio.run(tg.retirar_copias(copias, "Enviados")) == 1
    assert [(m, d.get("message_id")) for m, d in llamadas] == [("deleteMessage", 10), ("deleteMessage", 11), ("editMessageText", 11)]
    assert llamadas[-1][1]["text"] == "↪️ Pasó a «Enviados»." and llamadas[-1][1]["reply_markup"] == '{"inline_keyboard": []}'


def test_editar_la_copia_con_el_aviso(monkeypatch):
    monkeypatch.setattr(tg, "BOTONES_EN_AVISOS", True)   # el mecanismo sigue; en el grupo, apagado (2026-11-10)
    import asyncio

    _config_grupo(monkeypatch)
    llamadas = _telegram_falso(monkeypatch, {})
    ok = asyncio.run(tg.editar_copia(_tema(), "📤 *ENVIADO*", "doc:3", [{"texto": "Abrir", "entidad": "doc:3"}], {"firma": "Documentos"}, 77,
                                     {"chat": "-100781", "id": 10, "hilo": 4}))
    assert ok and llamadas[0][0] == "editMessageText"
    datos = llamadas[0][1]
    assert datos["text"] == "<b>Documentos</b>\n📤 <b>ENVIADO</b>" and datos["message_id"] == 10
    assert '"Abrir"' in datos["reply_markup"] and '"copy_text"' in datos["reply_markup"]


def test_el_general_de_qillqa_es_el_general_del_grupo_y_lo_archivado_se_borra(monkeypatch):
    """2026-11-09: un solo General; el tema de un tema archivado se borra; cada tema con el ícono de su sección."""
    import asyncio
    from types import SimpleNamespace as N

    _config_grupo(monkeypatch)
    tg._FORO.clear()
    tg._ICONOS.clear()
    general = N(id=1, clave="general", nombre="General", clase="tema", visibilidad="equipo", archivado=False, entidad="", categoria="Equipo")
    assert asyncio.run(tg.tema_de(general)) is None
    llamadas = _telegram_falso(monkeypatch, {"getChat": [(200, {"result": {"is_forum": True}})]})
    assert asyncio.run(tg.difundir_sistema(general, "💡 *Hoy*", "", [], {}, None))
    envio = llamadas[-1][1]
    assert "message_thread_id" not in envio and envio["text"] == "💡 <b>Hoy</b>"     # al General, sin el nombre delante

    from rimay import db
    from contextlib import asynccontextmanager

    canales = {1: general, 3: N(id=3, clave="documentos", nombre="Documentos", archivado=True, categoria="Documentos"),
               9: N(id=9, clave="documentos-listos", nombre="Por firmar y enviar", archivado=False, categoria="Documentos")}
    guardado = {}

    class Sesion:
        async def get(self, _m, cid):
            return canales.get(int(cid))

    @asynccontextmanager
    async def sesion_falsa():
        yield Sesion()

    async def leer(_s):
        return {"1": 52, "3": 55, "9": 58}

    async def guardar(_s, temas):
        guardado.update(temas=temas)

    monkeypatch.setattr(db, "SesionRimay", sesion_falsa)
    monkeypatch.setattr(tg, "_leer_temas", leer)
    monkeypatch.setattr(tg, "_guardar_temas", guardar)

    async def sin_extra(_s):
        return {"adoptados": [], "alias": {}}
    monkeypatch.setattr(tg, "_leer_extra", sin_extra)
    llamadas = _telegram_falso(monkeypatch, {"getChat": [(200, {"result": {"is_forum": True}})],
                                             "getForumTopicIconStickers": [(200, {"result": [{"emoji": "📝", "custom_emoji_id": "777"}]})]})
    assert asyncio.run(tg.sincronizar_temas()) == 3
    hechos = {(m, d.get("message_thread_id")) for m, d in llamadas}
    assert ("deleteForumTopic", 52) in hechos and ("deleteForumTopic", 55) in hechos
    edit = next(d for m, d in llamadas if m == "editForumTopic")
    assert edit["message_thread_id"] == 58 and edit["icon_custom_emoji_id"] == "777" and edit["name"] == "Por firmar y enviar"
    assert guardado["temas"] == {"9": 58}


def test_en_un_grupo_en_adopcion_no_se_crea_ningun_tema_ni_se_tira_al_general(monkeypatch):
    """2026-11-10 (Edison: pasar al grupo de la entidad «sin perder ni eliminar información»): mientras el grupo nuevo está
    en adopción, un aviso de un tema sin vincular no crea un tema duplicado ni cae en el General: queda en Qillqa."""
    import asyncio

    from rimay.modelos import Canal

    monkeypatch.setattr(tg.config, "telegram_token", TOKEN)
    monkeypatch.setattr(tg.config, "telegram_chat", "-100780")
    dormir = asyncio.sleep
    monkeypatch.setattr(tg.asyncio, "sleep", lambda *_: dormir(0))
    tg._FORO.clear()
    _mapa_en_memoria(monkeypatch, crear=False)
    llamadas = _telegram_falso(monkeypatch, {"getChat": [(200, {"result": {"is_forum": True}})]})
    canal = Canal(id=5, clase="tema", nombre="Agenda", clave="agenda", visibilidad="equipo")
    assert asyncio.run(tg.difundir_sistema(canal, "Aviso de prueba")) is False
    assert [m for m, _ in llamadas] == ["getChat"]   # ni createForumTopic ni sendMessage


def test_la_presentacion_de_un_tema_es_breve_y_lleva_su_ayuda():
    from rimay.modelos import Canal

    t = tg.presentacion(Canal(id=5, clase="tema", nombre="Plazos por vencer", clave="plazos", visibilidad="equipo",
                              descripcion="Lo que vence en los próximos días."))
    assert t.startswith("🧭 <b>PLAZOS POR VENCER</b>") and "Lo que vence" in t and "/ayuda" in t
    assert t.count("\n/") <= 6 and "admin" not in t


def test_la_mediateca_solo_a_pedido():
    """2026-11-10 (Edison): las fotos y videos del grupo no van solos a la Mediateca; solo con /mediateca."""
    assert tg.pide_mediateca("/mediateca") and tg.pide_mediateca("Foto del evento /mediateca")
    assert tg.pide_mediateca("/mediateca@qillqa_bot") and tg.pide_mediateca("/MEDIATECA guárdala")
    assert not tg.pide_mediateca("la foto para la mediateca") and not tg.pide_mediateca("/mediatecas") and not tg.pide_mediateca("")


def test_mediateca_respondiendo_a_algo_sin_foto_explica_como(monkeypatch):
    import asyncio

    dichos = []

    async def enviar(texto, *a, **k):
        dichos.append(texto)
        return True

    monkeypatch.setattr(tg, "enviar", enviar)
    monkeypatch.setattr(tg, "clasificar", lambda nombre, foto: "foto" if foto else "recibido")
    asyncio.run(tg._archivo_de_la_respuesta({"message_id": 7, "reply_to_message": {"text": "hola"}}, None, True, "ana", "foto"))
    assert dichos and "responda con /mediateca a la foto" in dichos[0].lower()


def test_un_documento_entra_a_la_mesa_de_partes_solo_con_registrar():
    """2026-11-10 (Edison): un PDF o un Word del grupo se queda en el chat; a la Mesa de Partes solo con /registrar."""
    assert tg.pedido_de_archivo("/registrar") == "recibido" and tg.pedido_de_archivo("Oficio 12 /registrar") == "recibido"
    assert tg.pedido_de_archivo("/mediateca") == "foto" and tg.pedido_de_archivo("") == ""
    assert tg.pedido_de_archivo("hay que registrar esto") == "" and tg.pedido_de_archivo("/registrar_recibido 5") == ""


def test_los_avisos_van_sin_botones():
    """2026-11-10, Edison: «los botones de Abrir y Copiar también hay que desactivar»."""
    assert tg.botones_tarjeta([{"entidad": "entrada:12", "texto": "Abrir"}], "entrada:12", "Un aviso", 5, base="https://q.test") is None


def test_cita_a_quien_atiende_el_tema():
    from rimay import telegram as t
    citar, cuentas = "borradores:ana|Ana, documentos-listos:luis|Luis, borradores:nadie", "111:ana,222:luis"
    assert t.linea_de_citas("borradores", citar, cuentas) == '👤 <a href="tg://user?id=111">Ana</a>'
    assert t.linea_de_citas("documentos-listos", citar, cuentas) == '👤 <a href="tg://user?id=222">Luis</a>'
    assert t.linea_de_citas("documentos-enviados", citar, cuentas) == ""
    assert t.linea_de_citas("borradores", "", cuentas) == ""


def test_imagen_y_pdf_no_se_mezclan_en_un_album(monkeypatch):
    import asyncio
    from pathlib import Path
    from rimay import telegram as t
    llamadas = []

    async def subir(archivos, cuerpo, hilo):
        llamadas.append(([m for _, _, m in archivos], cuerpo))
        return (len(llamadas) * 10, [])
    monkeypatch.setattr(t, "_subir_archivos", subir)
    archivos = [(Path("/a.png"), "a.png", "sendPhoto"), (Path("/b.pdf"), "b.pdf", "sendDocument")]
    assert asyncio.run(t._aviso_con_archivos(archivos, "aviso", 5)) == (20, [10])
    assert llamadas == [(["sendDocument"], ""), (["sendPhoto"], "aviso")]


def test_aprobar_con_una_reaccion_solo_quien_revisa(monkeypatch):
    from rimay import telegram as t
    monkeypatch.setattr(t.config, "telegram_citar", "borradores:ana|Ana, documentos-listos:luis|Luis")
    pulgar, corazon = [{"type": "emoji", "emoji": "👍"}], [{"type": "emoji", "emoji": "❤"}]
    assert t.aprueba(pulgar, []) and not t.aprueba(corazon, []) and not t.aprueba(pulgar, pulgar)
    assert t.puede_aprobar("borradores", "ana")
    assert not t.puede_aprobar("borradores", "luis") and not t.puede_aprobar("documentos-listos", "luis")
    assert not t.puede_aprobar("borradores", None)


def test_un_aviso_que_nunca_estuvo_en_el_grupo_no_se_publica_al_moverlo(monkeypatch):
    import asyncio
    from rimay import telegram as t
    monkeypatch.setattr(t.config, "telegram_chat", "-100")
    llamadas = []

    async def difundir(*a, **k):
        llamadas.append(a)
        return True

    async def retirar(*a, **k):
        return 1
    monkeypatch.setattr(t, "difundir_sistema", difundir)
    monkeypatch.setattr(t, "retirar_copias", retirar)
    monkeypatch.setattr(t, "es_tema_publico", lambda c: True)
    canal = object()
    assert asyncio.run(t.mover_copia({}, canal, "x", "entrada:1", [], {}, 1)) is False
    assert asyncio.run(t.mover_copia({"chat": "-200", "id": 5}, canal, "x", "entrada:1", [], {}, 1)) is False
    assert asyncio.run(t.mover_copia({"chat": "-100", "id": 5, "fuente": [{"ruta": "/v"}]}, canal, "x", "entrada:1", [], {}, 1,
                                     [{"nombre": "R.pdf", "ruta": "/r"}]))
    assert llamadas[-1][-1] == [{"nombre": "R.pdf", "ruta": "/r"}]


def test_cursiva_en_el_html_y_fuera_del_texto_plano():
    """La _cursiva_ (2026-11-14, el título de la fuente en APA): <i> en Telegram; sin guiones al copiar; los nombres con
    guion bajo y las direcciones no la abren."""
    from rimay.telegram import formato_html, texto_plano
    s = "BCRP. (2026). _Tasa de referencia_ (Serie X). https://x.pe/a_b_c qillqa_prueba"
    assert formato_html(s) == "BCRP. (2026). <i>Tasa de referencia</i> (Serie X). https://x.pe/a_b_c qillqa_prueba"
    assert texto_plano(s) == "BCRP. (2026). Tasa de referencia (Serie X). https://x.pe/a_b_c qillqa_prueba"
    assert formato_html("*Fuente* _ nada _") == "<b>Fuente</b> _ nada _"


def test_citar_la_copia_del_grupo(monkeypatch):
    """2026-11-15: «Volver a enviar a Telegram» responde a la copia del aviso citado, solo si es de este grupo."""
    from types import SimpleNamespace as NS

    monkeypatch.setattr(tg.config, "telegram_chat", "-1001")
    assert tg.copia_citable(NS(telegram={"chat": "-1001", "id": 812})) == 812
    assert tg.copia_citable(NS(telegram={"chat": "-999", "id": 812})) is None
    assert tg.copia_citable(NS(telegram={})) is None
    assert tg.copia_citable(None) is None


def test_enviar_detalle_cita_solo_si_se_pide(monkeypatch):
    import asyncio
    import json

    enviados = []

    async def mandar(metodo, datos):
        enviados.append(datos)
        return 200, {"result": {"message_id": 1}}

    monkeypatch.setattr(tg, "activo", lambda: True)
    monkeypatch.setattr(tg, "_mandar", mandar)
    asyncio.run(tg._enviar_detalle("hola", chat="-1001", responder_a=5, tema=None))
    asyncio.run(tg._enviar_detalle("hola", chat="-1001", tema=None, citar=812))
    assert "reply_parameters" not in enviados[0]
    assert json.loads(enviados[1]["reply_parameters"]) == {"message_id": 812, "allow_sending_without_reply": True}
