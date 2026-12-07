"""Los grupos y temas del chat, en pausa (2026-11-23, Edison: «el chat de Qillqa no lo usamos en nada, solo los chats
personales; los grupales no: ponlos en pausa y deja activos solo los personales»). rimay/chat.py::en_pausa,
solo_activos y avisar; rimay/api.py::_canal. Sin base de datos."""
import asyncio
from types import SimpleNamespace as N

import pytest
from fastapi import HTTPException

from rimay import api, chat as svc


LISTA = [{"id": 1, "clase": "tema", "no_leidos": 4}, {"id": 2, "clase": "directo", "no_leidos": 1},
         {"id": 3, "clase": "grupo", "no_leidos": 2}, {"id": 4, "clase": "directo", "no_leidos": 0}]


def test_en_pausa_todo_lo_que_no_es_un_directo():
    assert svc.en_pausa("tema") and svc.en_pausa("grupo") and not svc.en_pausa("directo")
    assert [c["id"] for c in svc.solo_activos(LISTA)] == [2, 4]


def test_sin_la_pausa_vuelve_todo(monkeypatch):
    monkeypatch.setattr(svc.config, "chat_grupos_en_pausa", False)
    assert not svc.en_pausa("tema") and [c["id"] for c in svc.solo_activos(LISTA)] == [1, 2, 3, 4]


def test_el_contador_solo_suma_los_personales(monkeypatch):
    async def canales_de(_s, _u):
        return LISTA
    monkeypatch.setattr(svc, "canales_de", canales_de)
    assert asyncio.run(svc.total_no_leidos(None, N(id=1))) == 1


def _sesion(canal):
    async def get(_modelo, _cid):
        return canal
    return N(get=get)


@pytest.mark.parametrize("clase, pasa", [("tema", False), ("grupo", False), ("directo", True)])
def test_nadie_escribe_en_un_grupo_en_pausa(monkeypatch, clase, pasa):
    canal = N(id=9, clase=clase)

    async def miembro_de(_s, _c, _u):
        return N()
    monkeypatch.setattr(svc, "miembro_de", miembro_de)
    monkeypatch.setattr(svc, "puede_escribir", lambda *_: True)
    monkeypatch.setattr(svc, "puede_leer", lambda *_: True)
    usuario = N(id=1, rol="asesor")
    assert asyncio.run(api._canal(_sesion(canal), 9, usuario))[0] is canal   # leer, siempre
    if pasa:
        assert asyncio.run(api._canal(_sesion(canal), 9, usuario, escribir=True))[0] is canal
    else:
        with pytest.raises(HTTPException) as e:
            asyncio.run(api._canal(_sesion(canal), 9, usuario, escribir=True))
        assert e.value.status_code == 409 and "pausa" in e.value.detail
