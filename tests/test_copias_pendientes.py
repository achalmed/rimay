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


# --- el retiro de la copia de un aviso retirado (2026-12-16) ------------------------------------------------------------
# Un reinicio justo después de reemplazar un aviso dejaba la copia vieja en el grupo (el OM-0020 y el OF-0309, con el PDF
# anterior): el retiro era solo una tarea de asyncio. Ahora entra en la cola con el `eliminado_en` y el arranque lo termina.

def _r(horas=1, intentos=0):
    return NS(operacion="retiro", creado_en=AHORA - timedelta(hours=horas), intentos=intentos)


def test_que_hace_el_arranque_con_un_retiro():
    q = telegram.que_hacer_con
    copia = {"chat": "-1", "id": 55}
    retirado = NS(eliminado_en=AHORA, telegram=copia)
    assert q(_r(), retirado, None, AHORA) == "reintentar"   # sin canal: el retiro no lo necesita
    assert q(_r(), NS(eliminado_en=AHORA, telegram={**copia, "quitado_en": "x"}), None, AHORA) == "hecha"
    assert q(_r(), NS(eliminado_en=None, telegram=copia), None, AHORA) == "restaurado"
    assert q(_r(), None, None, AHORA) == "sin_mensaje"
    assert q(_r(horas=telegram.VIGENCIA_H + 1), retirado, None, AHORA) == "vencida"
    assert q(_r(intentos=telegram.MAX_INTENTOS_COPIA), retirado, None, AHORA) == "vencida"


def test_el_retiro_se_anota_en_la_sesion_de_quien_retira(monkeypatch):
    monkeypatch.setattr(telegram.config, "telegram_chat", "-100")

    class Sesion:
        def __init__(self):
            self.filas = []

        def add(self, p):
            self.filas.append(p)

        async def flush(self):
            for i, p in enumerate(self.filas, start=40):
                p.id = i

    s = Sesion()
    mensajes = [NS(id=7, canal_id=3, telegram={"chat": "-100", "id": 55, "adjuntos": [54]}),
                NS(id=8, canal_id=3, telegram={"chat": "-200", "id": 9}),   # de otro grupo: no se toca
                NS(id=9, canal_id=3, telegram={})]
    retiros = asyncio.run(telegram.anotar_retiros(s, mensajes, "Enviados"))
    assert [(p.operacion, p.mensaje_id) for p in s.filas] == [("retiro", 7)]
    assert retiros == [(40, 7, {"copia": {"chat": "-100", "id": 55, "adjuntos": [54]}, "destino": "Enviados"})]
    assert "retiro" in telegram.DURABLES


def test_un_retiro_sale_de_la_cola_solo_si_la_copia_salio(monkeypatch):
    monkeypatch.setattr(telegram.config, "telegram_chat", "-100")
    cerradas, sacadas = [], []

    async def cerrar(pid, salio):
        cerradas.append((pid, salio))

    respuestas = iter([(True, False, ""), (False, False, "Forbidden")])

    async def sacar(copia, linea):
        sacadas.append((copia["id"], linea))
        return next(respuestas)

    async def dormir(_s):
        return None

    marcadas = []

    class SesionFalsa:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *a):
            return False

        async def execute(self, q):
            marcadas.append(q)

        async def commit(self):
            return None

    import rimay.db
    monkeypatch.setattr(rimay.db, "SesionRimay", SesionFalsa)
    monkeypatch.setattr(telegram, "_cerrar_pendiente", cerrar)
    monkeypatch.setattr(telegram, "_sacar_del_grupo", sacar)
    monkeypatch.setattr(telegram.asyncio, "sleep", dormir)
    copia = {"chat": "-100", "id": 55}
    hechos = asyncio.run(telegram.retirar_anotados([(1, 7, {"copia": copia, "destino": "Enviados"}),
                                                     (2, 8, {"copia": {**copia, "id": 56}, "destino": ""})]))
    assert hechos == 1
    assert sacadas == [(55, "↪️ Pasó a «Enviados»."), (56, "↪️ Ya no está vigente.")]
    assert cerradas == [(1, True), (2, False)]   # el rechazado queda con un intento más, para el próximo arranque
    assert len(marcadas) == 1                     # solo la que salió queda con `quitado_en`
    # Una copia de otro grupo no tiene nada que quitar: sale de la cola sin llamar a Telegram.
    assert asyncio.run(telegram._copia_al_grupo(3, "retiro", None, 9, {"copia": {"chat": "-200", "id": 1}})) is True
    assert cerradas[-1] == (3, True) and len(sacadas) == 2
