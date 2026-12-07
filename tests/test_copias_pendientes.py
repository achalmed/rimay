"""tests/test_copias_pendientes.py — las copias a Telegram que publican un mensaje nuevo sobreviven al reinicio
(2026-11-12, hueco I de Qillqa): qué hace el arranque con cada pendiente y cómo se cierra una copia. Sin base ni red."""
import asyncio
import os
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://x:y@127.0.0.1/z")
os.environ.setdefault("JWT_SECRET", "prueba")

import pytest  # noqa: E402

from rimay import telegram  # noqa: E402

AHORA = datetime(2026, 11, 12, 20, 0, tzinfo=timezone.utc)


def _p(horas=1, intentos=0):
    return NS(creado_en=AHORA - timedelta(hours=horas), intentos=intentos)


def test_que_hace_el_arranque_con_cada_pendiente():
    q = telegram.que_hacer_con
    vivo, canal = NS(eliminado_en=None, telegram={}), NS(archivado=False)
    assert q(_p(), vivo, canal, AHORA) == "reintentar"
    assert q(_p(), NS(eliminado_en=None, telegram={"chat": "-1", "id": 55}), canal, AHORA) == "enviada"   # no se repite
    assert q(_p(), None, canal, AHORA) == "sin_mensaje"
    assert q(_p(), NS(eliminado_en=AHORA, telegram={}), canal, AHORA) == "sin_mensaje"
    assert q(_p(horas=telegram.VIGENCIA_H + 1), vivo, canal, AHORA) == "vencida"
    assert q(_p(intentos=telegram.MAX_INTENTOS_COPIA), vivo, canal, AHORA) == "vencida"
    assert q(_p(), vivo, None, AHORA) == "sin_canal" and q(_p(), vivo, NS(archivado=True), AHORA) == "sin_canal"
    sin_zona = NS(creado_en=(AHORA - timedelta(hours=2)).replace(tzinfo=None), intentos=0)
    assert q(sin_zona, vivo, canal, AHORA) == "reintentar"


def test_una_copia_sale_de_la_cola_solo_si_salio(monkeypatch):
    cerradas = []

    async def cerrar(pid, salio):
        cerradas.append((pid, salio))

    monkeypatch.setattr(telegram, "_cerrar_pendiente", cerrar)

    async def reenviar(canal, texto, usuario, archivos, mid):
        assert (texto, usuario, archivos, mid) == ("hola", "ana", [], 9)
        return True

    async def difundir(canal, texto, entidad, acciones, tarjeta, mid, adjuntos):
        return False   # Telegram la rechazó: queda con un intento más

    monkeypatch.setattr(telegram, "reenviar_al_grupo", reenviar)
    monkeypatch.setattr(telegram, "difundir_sistema", difundir)
    assert asyncio.run(telegram._copia_al_grupo(1, "persona", NS(id=3), 9, {"texto": "hola", "usuario": "ana"})) is True
    assert asyncio.run(telegram._copia_al_grupo(2, "sistema", NS(id=3), 9, {"texto": "aviso"})) is False
    assert asyncio.run(telegram._copia_al_grupo(None, "persona", NS(id=3), 9, {"texto": "hola", "usuario": "ana"})) is True
    assert cerradas == [(1, True), (2, False)]

    async def caida(*_a):
        raise RuntimeError("red")

    monkeypatch.setattr(telegram, "reenviar_al_grupo", caida)
    with pytest.raises(RuntimeError):
        asyncio.run(telegram._copia_al_grupo(4, "persona", NS(id=3), 9, {}))
    assert cerradas[-1] == (4, False)


def test_operacion_desconocida_y_tabla():
    from sqlalchemy.dialects import postgresql
    from sqlalchemy.schema import CreateTable

    from rimay.modelos import CopiaPendiente

    with pytest.raises(ValueError):
        asyncio.run(telegram.encolar("borrar", NS(id=1), 1, {}))
    sql = str(CreateTable(CopiaPendiente.__table__).compile(dialect=postgresql.dialect()))
    assert "rimay_telegram_pendientes" in sql and "datos JSONB" in sql
