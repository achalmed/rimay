"""Vaciar un tema con vuelta atrás (2026-11-23, Edison): el lote, su plazo y que solo el administrador lo hace."""
import asyncio
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as N

import pytest
from fastapi import HTTPException

from rimay import vaciar

AHORA = datetime(2026, 11, 23, 5, 0, tzinfo=timezone.utc)


def test_el_lote_guarda_que_oculto_y_hasta_cuando():
    lote = vaciar.lote_nuevo(7, "Coordinación", [3, 1, 2], 2, "edison", AHORA)
    assert lote["ids"] == [1, 2, 3] and lote["archivos"] == 2 and lote["canal"] == "Coordinación"
    assert datetime.fromisoformat(lote["vence"]) - AHORA == timedelta(days=vaciar.PLAZO_DIAS)
    assert vaciar.resumen(lote)["mensajes"] == 3 and "ids" not in vaciar.resumen(lote)


def test_solo_los_lotes_en_plazo_se_restauran():
    viejo = vaciar.lote_nuevo(1, "A", [1], 0, "x", AHORA - timedelta(days=31))
    nuevo = vaciar.lote_nuevo(2, "B", [2], 0, "x", AHORA - timedelta(days=1))
    otro = vaciar.lote_nuevo(3, "C", [3], 0, "x", AHORA)
    assert [x["canal"] for x in vaciar.vigentes([viejo, nuevo, otro, {"vence": "no"}], AHORA)] == ["C", "B"]


class _Res:
    def __init__(self, filas):
        self.filas = filas

    def scalars(self):
        return iter(self.filas)

    def scalar_one(self):
        return 1


class _Sesion:
    def __init__(self, mensajes):
        self.mensajes, self.ajuste, self.commits = mensajes, None, 0

    async def execute(self, consulta):
        texto = str(consulta)
        if "count" in texto.lower():
            return _Res([])
        if "eliminado_en =" in texto:   # restaurar: los del lote con la marca del vaciado
            return _Res([m for m in self.mensajes if m.eliminado_en is not None])
        return _Res([m for m in self.mensajes if m.eliminado_en is None])

    async def get(self, _modelo, _clave):
        return self.ajuste

    def add(self, fila):
        self.ajuste = fila

    async def commit(self):
        self.commits += 1


def test_vaciar_y_restaurar_vuelven_a_dejar_todo_igual():
    mensajes = [N(id=i, eliminado_en=None, autor_id=5, telegram={}) for i in (10, 11)]
    s = _Sesion(mensajes)
    lote, ocultos = asyncio.run(vaciar.vaciar(s, N(id=7, nombre="Coordinación"), "edison"))
    assert lote["mensajes"] == 2 and [m.id for m in ocultos] == [10, 11] and all(m.eliminado_en for m in mensajes)
    assert [x["id"] for x in asyncio.run(vaciar.lotes_vigentes(s))] == [lote["id"]]
    hecho = asyncio.run(vaciar.restaurar(s, lote["id"]))
    assert hecho == {"canal_id": 7, "mensajes": 2} and all(m.eliminado_en is None for m in mensajes)
    assert asyncio.run(vaciar.lotes_vigentes(s)) == []
    with pytest.raises(LookupError):
        asyncio.run(vaciar.restaurar(s, lote["id"]))
    with pytest.raises(ValueError):   # un tema sin nada
        asyncio.run(vaciar.vaciar(_Sesion([]), N(id=8, nombre="Vacío"), "edison"))


def test_solo_el_administrador_vacia():
    from rimay import api

    with pytest.raises(HTTPException) as e:
        asyncio.run(api.vaciar_canal(7, N(rol="asesor", id=2), None))
    assert e.value.status_code == 403
    with pytest.raises(HTTPException):
        asyncio.run(api.restaurar_vaciado("x", N(rol="secretaria", id=2), None))


def test_huerfanos_solo_en_las_carpetas_de_cada_mes_y_sin_nombrar():
    disco = {"chat/2026-11/a_uno.pdf": 10, "chat/2026-11/b_dos.png": 20, "chat/perfiles/7.png": 5, "oficios/x.pdf": 1,
             "chat/suelto.txt": 1}
    assert vaciar.huerfanos(disco, {"chat/2026-11/a_uno.pdf"}) == [{"ruta": "chat/2026-11/b_dos.png", "bytes": 20}]


def test_quitar_y_devolver_un_adjunto_deja_el_mensaje(monkeypatch):
    from contextlib import asynccontextmanager

    from rimay import db

    a = N(id=3, archivo="chat/2026-09/x_informe.pdf", referencia="")

    class S:
        async def execute(self, consulta):
            texto = str(consulta)
            quiere = "LIKE" in texto.upper() and "NOT" not in texto.upper()
            return _Res([a] if (a.referencia.startswith("eliminado:")) == quiere else [])

        async def commit(self):
            pass

    @asynccontextmanager
    async def sesion():
        yield S()

    monkeypatch.setattr(db, "SesionRimay", sesion)
    assert asyncio.run(vaciar.quitar_adjuntos([3], "20261123-080000-abcdef")) == 1
    assert a.referencia == "eliminado:20261123-080000-abcdef" and a.archivo   # la ruta se conserva para devolverlo
    assert asyncio.run(vaciar.devolver_adjuntos([3])) == 1 and a.referencia == ""
