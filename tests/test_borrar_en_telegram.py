"""«Borrar también en Telegram» (2026-11-23, Edison: «borrar en Qillqa no debe borrar en Telegram»), apagado de fábrica: lo
que una PERSONA borra, vacía o archiva en Qillqa no toca el grupo; la limpieza del sistema sobre sus propios avisos
(reemplazo, cambio de tema, salir del tablero, cambiar sus archivos) sigue igual."""
import asyncio

from rimay import control_bot as cb
from rimay import telegram as tg
from tests.test_sincronia import _canal
from tests.test_telegram import _config_grupo, _telegram_falso


def test_de_fabrica_no_se_borra_en_telegram_y_se_conserva_al_cambiar_lo_demas():
    assert cb.borra_en_telegram({}) is False
    v = cb.con_sincronizacion({}, "salida", False, "edison", borrar=True)
    assert cb.borra_en_telegram(v)
    assert cb.borra_en_telegram(cb.con_sincronizacion(v, "ambos", True, "edison"))   # sin darlo, se conserva
    assert not cb.borra_en_telegram(cb.con_sincronizacion(v, "salida", False, "edison", borrar=False))


def test_sin_la_opcion_la_copia_de_una_persona_se_queda(monkeypatch, fijar_sincronizacion):
    fijar_sincronizacion("salida", False, borrar=False)
    _config_grupo(monkeypatch)
    llamadas = _telegram_falso(monkeypatch, {})
    assert asyncio.run(tg.borrar_copia_persona({"chat": "-100781", "id": 20, "adjuntos": [21]})) == 0
    assert llamadas == []


def test_la_limpieza_del_sistema_sobre_sus_avisos_sigue(monkeypatch, fijar_sincronizacion):
    fijar_sincronizacion("salida", False, borrar=False)
    _config_grupo(monkeypatch)
    llamadas = _telegram_falso(monkeypatch, {"deleteMessage": [(200, {"ok": True})] * 3})
    copia = {"chat": tg.config.telegram_chat, "id": 30, "adjuntos": [31]}
    assert asyncio.run(tg.retirar_copias([copia], "Enviados")) == 1
    assert [m for m, _ in llamadas] == ["deleteMessage", "deleteMessage"]


def test_sin_la_opcion_un_tema_archivado_se_cierra_no_se_borra(monkeypatch, fijar_sincronizacion):
    from contextlib import asynccontextmanager

    from rimay import db

    fijar_sincronizacion("salida", False, borrar=False)
    _config_grupo(monkeypatch)
    tg._FORO.clear()
    canales = {4: _canal(id=4, clave="x", nombre="X", archivado=True)}

    class Sesion:
        async def get(self, _m, cid):
            return canales.get(int(cid))

    @asynccontextmanager
    async def sesion_falsa():
        yield Sesion()

    async def leer(_s):
        return {"4": 801}

    async def leer_extra(_s):
        return {"adoptados": [], "alias": {}}

    async def guardar(_s, t):
        return None

    monkeypatch.setattr(db, "SesionRimay", sesion_falsa)
    monkeypatch.setattr(tg, "_leer_temas", leer)
    monkeypatch.setattr(tg, "_leer_extra", leer_extra)
    monkeypatch.setattr(tg, "_guardar_temas", guardar)
    llamadas = _telegram_falso(monkeypatch, {"getChat": [(200, {"result": {"is_forum": True}})]})
    asyncio.run(tg.sincronizar_temas())
    hechos = [(m, d.get("message_thread_id")) for m, d in llamadas if m in ("closeForumTopic", "deleteForumTopic")]
    assert hechos == [("closeForumTopic", 801)]   # el que creó el bot, cerrado: sus mensajes quedan
