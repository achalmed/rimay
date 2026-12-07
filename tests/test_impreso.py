"""«¿Se recibió impreso?» (2026-11-11, `rimay/impreso.py`): se pregunta solo si la Mesa de Partes ve un escaneo; contesta
quien registró o un administrador, una vez; con una Punku sin el contrato nuevo no se pregunta ni falla. Sin base: el
almacenamiento y el Bot API son falsos. Datos inventados y neutros."""
import asyncio
from types import SimpleNamespace as N

import pytest
import tiqsi.modulo

from rimay import impreso
from rimay import telegram as tg

GRUPO = "-100781"


class _Mesa:
    """«recibidos.v1» con lo nuevo del 2026-11-11."""

    def __init__(self, escaneos=(128,)):
        self.escaneos = set(escaneos)
        self.confirmados = []

    async def parece_escaneo(self, entrada_id):
        return entrada_id in self.escaneos

    async def confirmar_impreso(self, entrada_id, impreso_, usuario_id):
        self.confirmados.append((entrada_id, impreso_, usuario_id))
        return {"id": entrada_id, "recibido_impreso": impreso_}


class _MesaVieja:
    async def listar(self, filtros=None, limite=50, orden="recientes"):
        return {"total": 0, "items": []}


@pytest.fixture
def almacen(monkeypatch):
    datos: dict = {}

    async def leer():
        return {k: dict(v) for k, v in datos.items()}

    async def guardar(abiertas):
        datos.clear()
        datos.update(abiertas)

    monkeypatch.setattr(impreso, "_leer", leer)
    monkeypatch.setattr(impreso, "_guardar", guardar)
    return datos


def _montar(monkeypatch, mesa):
    monkeypatch.setattr(tiqsi.modulo, "opcional", lambda nombre: mesa if nombre == "recibidos.v1" else None)


def test_se_pregunta_solo_por_un_recibido_que_parece_escaneo(monkeypatch, almacen):
    _montar(monkeypatch, _Mesa())
    assert impreso.entrada_de("entrada:128") == 128 and impreso.entrada_de("foto:3") is None
    assert asyncio.run(impreso.preguntar("entrada:128", 7)) == 128
    assert almacen == {"128": {"usuario_id": 7}}
    assert asyncio.run(impreso.preguntar("entrada:129", 7)) is None      # no parece escaneo
    assert asyncio.run(impreso.preguntar("foto:5", 7)) is None           # no es un recibido
    assert asyncio.run(impreso.preguntar("entrada:128", None)) is None   # sin cuenta, no


def test_con_una_punku_vieja_no_se_pregunta_ni_falla(monkeypatch, almacen):
    _montar(monkeypatch, _MesaVieja())
    assert asyncio.run(impreso.preguntar("entrada:128", 7)) is None and almacen == {}
    with pytest.raises(impreso.NoProcede):
        asyncio.run(impreso.responder(128, True, 7))
    _montar(monkeypatch, None)
    assert asyncio.run(impreso.preguntar("entrada:128", 7)) is None


def test_contesta_quien_registro_o_un_administrador_y_una_vez(monkeypatch, almacen):
    mesa = _Mesa()
    _montar(monkeypatch, mesa)
    asyncio.run(impreso.preguntar("entrada:128", 7))
    with pytest.raises(impreso.NoProcede, match="quien registró"):
        asyncio.run(impreso.responder(128, True, 8))
    texto, _ = asyncio.run(impreso.responder(128, True, 7))
    assert mesa.confirmados == [(128, True, 7)] and "En físico" in texto and almacen == {}
    with pytest.raises(impreso.NoProcede, match="ya se contestó"):
        asyncio.run(impreso.responder(128, False, 7))
    # Un administrador contesta la de otro; «No» también se anota en la Mesa de Partes.
    asyncio.run(impreso.preguntar("entrada:128", 7))
    texto, _ = asyncio.run(impreso.responder(128, False, 9, es_admin=True))
    assert mesa.confirmados[-1] == (128, False, 9) and "no llegó impreso" in texto


def test_los_botones_caben_en_telegram_y_la_web_usa_la_orden():
    teclado = impreso.teclado_telegram(123456789)["inline_keyboard"][0]
    assert [b["callback_data"] for b in teclado] == ["imp:123456789:s", "imp:123456789:n"]
    assert all(len(b["callback_data"].encode()) <= 64 for b in teclado)
    assert [a["texto"] for a in impreso.acciones_web(5)] == ["/impreso 5 si", "/impreso 5 no"]


# --- en Telegram ------------------------------------------------------------------------------------------------------

@pytest.fixture
def grupo(monkeypatch):
    monkeypatch.setattr(tg.config, "telegram_token", "123456:ABCDEF-prueba")
    monkeypatch.setattr(tg.config, "telegram_chat", GRUPO)
    monkeypatch.setattr(tg.config, "telegram_cuentas", "111:ana, 222:luis, 333:jefa")
    cuentas = {"ana": N(id=7, rol="asesor", nombre_completo="Ana"), "luis": N(id=8, rol="asesor", nombre_completo="Luis"),
               "jefa": N(id=9, rol="administrador", nombre_completo="Jefa")}

    async def autor(cuenta):
        return cuentas.get(cuenta)

    monkeypatch.setattr(tg, "_autor", autor)
    llamadas = []

    async def mandar(metodo, datos, archivos=None, espera=15):
        llamadas.append((metodo, dict(datos)))
        return 200, {"ok": True, "result": {"message_id": 900 + len(llamadas)}}

    monkeypatch.setattr(tg, "_mandar", mandar)
    return llamadas


def _consulta(dato, de=111):
    return {"id": "c1", "data": dato, "from": {"id": de}, "message": {"message_id": 50, "chat": {"id": int(GRUPO)}}}


def test_telegram_pregunta_tras_registrar_y_atiende_el_boton(monkeypatch, almacen, grupo):
    mesa = _Mesa()
    _montar(monkeypatch, mesa)
    asyncio.run(tg._preguntar_impreso(["entrada:128", "entrada:129", "entrada:128", ""], 7))
    preguntas = [d for m, d in grupo if m == "sendMessage"]
    assert len(preguntas) == 1 and "¿Se recibió impreso?" in preguntas[0]["text"] and "imp:128:s" in preguntas[0]["reply_markup"]
    grupo.clear()
    asyncio.run(tg._pulsado(_consulta("imp:128:s", de=222)))     # Luis no lo registró
    assert grupo[0][0] == "answerCallbackQuery" and grupo[0][1]["show_alert"] and mesa.confirmados == []
    grupo.clear()
    asyncio.run(tg._pulsado(_consulta("imp:128:s")))             # Ana, que lo registró
    assert mesa.confirmados == [(128, True, 7)]
    assert [m for m, _ in grupo] == ["answerCallbackQuery", "editMessageText"]
    assert "llegó impreso" in grupo[1][1]["text"] and grupo[1][1]["reply_markup"] == '{"inline_keyboard": []}'
    grupo.clear()
    asyncio.run(tg._pulsado(_consulta("imp:128:n", de=333)))     # otra vez, aunque sea la administradora: ya se contestó
    assert mesa.confirmados == [(128, True, 7)] and grupo[0][1]["show_alert"]
    assert grupo[-1][0] == "editMessageReplyMarkup"


def test_un_boton_de_impreso_mal_formado_no_hace_nada(monkeypatch, almacen, grupo):
    _montar(monkeypatch, _Mesa())
    asyncio.run(tg._pulsado(_consulta("imp:x:s")))
    assert grupo == [("answerCallbackQuery", {"callback_query_id": "c1", "text": "No entendí ese botón.", "show_alert": False})]
