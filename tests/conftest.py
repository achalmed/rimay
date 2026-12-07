"""Lo compartido por las pruebas del asistente (2026-11-10): un registro de órdenes aislado y un almacén de operaciones
en memoria, para probar el motor sin base ni red."""
import asyncio
import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://x:y@127.0.0.1/z")
os.environ.setdefault("JWT_SECRET", "prueba")

import pytest  # noqa: E402


@pytest.fixture(autouse=True)
def sincronizacion_completa(monkeypatch):
    """Las pruebas de siempre corren con el puente como estaba antes del 2026-11-21 (los dos sentidos, con archivos) y
    sin base para lo que el bot subió; las del interruptor fijan la suya con `fijar_sincronizacion`."""
    import time

    from rimay import control_bot, telegram

    # Y borrando en el grupo lo que se borra en Qillqa, como antes del 2026-11-23 (las del interruptor fijan la suya).
    monkeypatch.setitem(control_bot._COPIA, "valor", {"sincronizacion": {"sentido": "ambos", "archivos": True, "borrar": True}})
    monkeypatch.setitem(control_bot._COPIA, "leido", time.monotonic() + 3600)
    monkeypatch.setattr(telegram, "_PROPIOS", {})
    monkeypatch.setitem(telegram._PROPIOS_LEIDOS, "hecho", True)

    async def _sin_base(_vigentes):
        return None

    monkeypatch.setattr(telegram, "_guardar_propios", _sin_base)


@pytest.fixture
def fijar_sincronizacion(monkeypatch):
    """Fija la sincronización vigente de la prueba: `fijar_sincronizacion("salida", False)`; sin argumentos, la de fábrica."""
    import time

    from rimay import control_bot

    def fijar(sentido=None, archivos=None, borrar=None):
        valor = {} if sentido is None else {"sincronizacion": {"sentido": sentido, "archivos": bool(archivos)}}
        if borrar is not None:
            valor.setdefault("sincronizacion", {})["borrar"] = bool(borrar)
        monkeypatch.setitem(control_bot._COPIA, "valor", valor)
        monkeypatch.setitem(control_bot._COPIA, "leido", time.monotonic() + 3600)

    return fijar


@pytest.fixture
def registro(monkeypatch):
    """Un registro de órdenes propio de la prueba: lo que ella registre no queda para las demás. Trae ya cargadas las
    órdenes de siempre (las de cada módulo y las comunes del motor)."""
    from rimay import ordenes, ordenes_extra

    ordenes_extra.cargar()
    monkeypatch.setattr(ordenes, "REGISTRO", list(ordenes.REGISTRO))
    monkeypatch.setattr(ordenes, "MODULOS", dict(ordenes.MODULOS))
    monkeypatch.setattr(ordenes, "BUSCADORES", list(ordenes.BUSCADORES))
    monkeypatch.setattr(ordenes, "REEMPLAZOS", list(ordenes.REEMPLAZOS))
    monkeypatch.setattr(ordenes, "_FORMULARIOS", {})
    monkeypatch.setattr(ordenes, "_MENSAJES_DE_FORMULARIO", {})
    return ordenes


class Almacen:
    """La tabla `operaciones_chat` en memoria. `_tomar` cede el turno antes de mirar (como dos pulsaciones a la vez) y
    después mira y cambia sin ceder, igual que el UPDATE … WHERE estado = 'pendiente' de la base."""

    def __init__(self):
        self.filas: dict[int, dict] = {}

    async def crear(self, valores: dict) -> int:
        from rimay import operaciones

        n = len(self.filas) + 1
        fila = {c: None for c in operaciones._CAMPOS}
        fila.update({"resultado": "", "error": "", "mensaje": {}}, **valores, id=n)
        self.filas[n] = fila
        return n

    async def leer(self, n: int):
        fila = self.filas.get(n)
        return None if fila is None else dict(fila)

    async def tomar(self, n: int, valores: dict) -> bool:
        await asyncio.sleep(0)
        fila = self.filas.get(n)
        if fila is None or fila["estado"] != "pendiente":
            return False
        fila.update(valores)
        return True

    async def cerrar(self, n: int, valores: dict) -> None:
        self.filas[n].update(valores)

    async def listar(self, limite: int, usuario_id=None, estado=None) -> list[dict]:
        filas = [dict(f) for f in sorted(self.filas.values(), key=lambda f: -f["id"])
                 if (usuario_id is None or f["usuario_id"] == usuario_id) and (estado is None or f["estado"] == estado)]
        return filas[:limite]

    async def vencer(self, antes_de) -> list[int]:
        ids = []
        for f in self.filas.values():
            if f["estado"] == "pendiente" and f["creada_en"] < antes_de:
                f.update(estado="vencida", error="Venció sin confirmarse.")
                ids.append(f["id"])
        return ids


@pytest.fixture
def almacen(monkeypatch):
    from rimay import operaciones

    a = Almacen()
    for nombre in ("crear", "leer", "tomar", "cerrar", "listar", "vencer"):
        monkeypatch.setattr(operaciones, f"_{nombre}", getattr(a, nombre))
    return a
