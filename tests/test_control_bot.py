"""El centro de control del bot (rimay/control_bot.py, 2026-11-14): la pausa, los permisos ajustados y lo último que pasó."""
import asyncio

import pytest

from rimay import control_bot as cb
from rimay import ordenes


def test_el_ajuste_se_limpia():
    v = cb.limpio({"pausado": 1, "ordenes": {"x": {"nivel": "raro", "permitidos": [" ana ", "ana"], "negados": ["ana", "luis"]},
                                             "y": {}}, "otra": 3})
    assert v["pausado"] is True
    assert v["ordenes"] == {"x": {"nivel": "", "permitidos": ["ana"], "negados": ["luis"]}}
    assert "otra" not in v


def test_pausa_puesta_y_quitada():
    v = cb.con_pausa({}, True, "edison")
    assert v["pausado"] and v["pausado_por"] == "edison" and v["pausado_en"]
    assert cb.con_pausa(v, False, "edison") == {"pausado": False, "pausado_por": "", "pausado_en": "",
                                                 "sincronizacion": dict(cb.SINCRONIZACION_DE_FABRICA), "ordenes": {}}


def test_la_pausa_solo_corta_lo_que_escribe():
    assert cb.escribe("sendMessage") and cb.escribe("editMessageText") and cb.escribe("createForumTopic")
    assert not cb.escribe("deleteMessage") and not cb.escribe("getMe") and not cb.escribe("answerCallbackQuery")


def test_el_nivel_de_fabrica_es_un_piso():
    with pytest.raises(ValueError):
        cb.con_orden({}, "operaciones", "equipo", [], [], "administrador")
    v = cb.con_orden({}, "buscar", "administrador", ["ana"], ["luis"], "equipo")
    assert cb.nivel_de("buscar", "equipo", v) == "administrador"
    # Un ajuste viejo que dijera «equipo» para una de administración no la abre.
    assert cb.nivel_de("operaciones", "administrador", {"ordenes": {"operaciones": {"nivel": "equipo"}}}) == "administrador"


def test_las_intocables_no_se_apagan():
    with pytest.raises(ValueError):
        cb.con_orden({}, "ayuda", "apagada", [], [], "equipo")
    with pytest.raises(ValueError):
        cb.con_orden({}, "menu", "", [], ["ana"], "equipo")


def test_motivo_por_cuenta():
    v = cb.con_orden({}, "buscar", "administrador", ["ana"], ["luis"], "equipo")
    assert cb.motivo("buscar", "equipo", "ana", False, v) == ""          # permitida aunque se subió
    assert "administrador" in cb.motivo("buscar", "equipo", "rosa", False, v)
    assert "no le dio permiso" in cb.motivo("buscar", "equipo", "luis", False, v)
    assert cb.motivo("buscar", "equipo", "luis", True, v) == ""          # a quien administra no se le niega
    apagada = cb.con_orden({}, "buscar", "apagada", [], [], "equipo")
    assert "apagada" in cb.motivo("buscar", "equipo", "rosa", False, apagada)
    # `permitidos` nunca abre una de administración de fábrica.
    adm = cb.con_orden({}, "operaciones", "administrador", ["ana"], [], "administrador")
    assert cb.motivo("operaciones", "administrador", "ana", False, adm)
    # Sin ajuste, decide el motor como siempre.
    assert cb.motivo("buscar", "equipo", "rosa", False, {}) == ""


def test_el_motor_respeta_el_ajuste(monkeypatch):
    o = ordenes.Orden("prueba_cb", "ayuda", "Prueba")
    ctx = ordenes.Contexto(cuenta="luis", usuario_id=4, rol="asesor")
    monkeypatch.setitem(cb._COPIA, "valor", cb.con_orden({}, "prueba_cb", "", [], ["luis"], "equipo"))
    assert "no le dio permiso" in ordenes.sin_permiso(o, ctx)
    assert ordenes.se_muestra(o, ctx)
    monkeypatch.setitem(cb._COPIA, "valor", cb.con_orden({}, "prueba_cb", "apagada", [], [], "equipo"))
    assert not ordenes.se_muestra(o, ctx)
    monkeypatch.setitem(cb._COPIA, "valor", {})
    assert ordenes.sin_permiso(o, ctx) == ""


def test_lo_ultimo_que_paso():
    cb.anotar("getMe", 500, "x")                      # leer no cuenta
    cb.anotar("sendMessage", 200)
    cb.anotar("sendPhoto", 400, "Bad Request: foto")
    assert cb.ultimo()["metodo"] == "sendMessage"
    assert cb.errores()[0]["codigo"] == 400 and cb.errores()[0]["metodo"] == "sendPhoto"
    assert all(e["metodo"] != "getMe" for e in cb.errores())


def test_con_pausa_no_sale_nada(monkeypatch):
    from rimay import telegram as tg

    llamadas = []

    async def sin_pausa(*a, **k):
        llamadas.append(a[0])
        return 200, {}

    async def leer(forzar=False):
        return cb.actual()

    monkeypatch.setattr(tg, "_mandar_sin_pausa", sin_pausa)
    monkeypatch.setattr(cb, "leer", leer)
    monkeypatch.setitem(cb._COPIA, "valor", {"pausado": True})
    assert asyncio.run(tg._mandar("sendMessage", {}))[0] == 0
    assert asyncio.run(tg._mandar("deleteMessage", {}))[0] == 200
    assert llamadas == ["deleteMessage"]
    monkeypatch.setitem(cb._COPIA, "valor", {})
    assert asyncio.run(tg._mandar("sendMessage", {}))[0] == 200
