"""Un aviso retirado no se edita y el que lo reemplaza en su mismo tema no dice «Pasó a» (2026-11-24)."""
from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from types import SimpleNamespace as NS

from rimay import contrato


class _Sesion:
    def __init__(self, filas):
        self.filas = filas

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_):
        return False

    async def execute(self, _q):
        return NS(scalars=lambda: self.filas)

    async def commit(self):
        pass

    async def get(self, _m, _i):
        return None


def test_lo_retirado_no_se_edita(monkeypatch):
    vivo = NS(id=1, texto="viejo", tarjeta={}, eliminado_en=None, canal_id=4, telegram={}, entidad="evento:9", acciones=[])
    retirado = NS(id=2, texto="viejo", tarjeta={}, eliminado_en=datetime.now(timezone.utc), canal_id=4, telegram={"id": 7}, entidad="evento:9", acciones=[])
    monkeypatch.setattr(contrato, "SesionRimay", lambda: _Sesion([vivo, retirado]))
    n = asyncio.run(contrato.actualizar([{"id": 1, "texto": "nuevo", "tarjeta": {}}, {"id": 2, "texto": "nuevo", "tarjeta": {}, "adjuntos": []}], difundir=False))
    assert n == 1 and vivo.texto == "nuevo" and retirado.texto == "viejo"


def test_avisos_de_flujo_se_leen():
    """Un paréntesis de más hacía fallar toda retirada por «conversaciones.retirar» (2026-11-24): aquí se ejecuta."""
    from rimay import chat

    viejos = [NS(id=3)]
    assert asyncio.run(chat.avisos_de_flujo(_Sesion(viejos), "evento:9", "agenda")) == viejos
    assert asyncio.run(chat.avisos_de_flujo(_Sesion(viejos), "evento:9", "no-existe")) == []
