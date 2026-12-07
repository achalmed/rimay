"""«Atendidos · Agendados» se vuelve «Notificaciones · Plazos» (2026-11-23, Edison: los vencidos tapaban lo importante en
Recibidos; lo agendado, solo en «Agenda»): su nombre, una sola vez y solo si conserva el de fábrica, y fuera del flujo de los
recibidos (su resumen no reemplaza ningún aviso de llegada)."""
import asyncio
from types import SimpleNamespace as N

from rimay import chat


def test_el_tema_de_fabrica_ya_se_llama_notificaciones_plazos():
    tema = next(c for c in chat.FABRICA if c["clave"] == "atendidos-agendados")
    assert tema["nombre"] == "Notificaciones · Plazos" and "vencieron" in tema["descripcion"]
    assert "atendidos-agendados" not in chat.FLUJOS["recibidos"] and "atendidos-agendados" not in chat.FLUJO_DE


class _Res:
    def __init__(self, canal):
        self.canal = canal

    def scalar_one_or_none(self):
        return self.canal


class _Sesion:
    def __init__(self, canal):
        self.canal, self.ajustes, self.commits = canal, {}, 0

    async def get(self, _modelo, clave):
        return self.ajustes.get(clave)

    async def execute(self, _consulta):
        return _Res(self.canal)

    def add(self, fila):
        self.ajustes[fila.clave] = fila

    async def commit(self):
        self.commits += 1


def test_se_renombra_una_vez_si_conserva_el_nombre_de_fabrica():
    canal = N(clave="atendidos-agendados", nombre="Atendidos · Agendados", descripcion="Invitaciones…")
    s = _Sesion(canal)
    assert asyncio.run(chat.nombrar_notificaciones(s)) == {"atendidos-agendados": ["Atendidos · Agendados", "Invitaciones…"]}
    assert canal.nombre == "Notificaciones · Plazos" and "vencieron" in canal.descripcion
    canal.nombre = "Atendidos · Agendados"   # una segunda vez no hace nada (el ajuste quedó)
    assert asyncio.run(chat.nombrar_notificaciones(s)) == {} and canal.nombre == "Atendidos · Agendados"


def test_lo_renombrado_a_mano_se_respeta():
    canal = N(clave="atendidos-agendados", nombre="Agendados de la entidad", descripcion="")
    assert asyncio.run(chat.nombrar_notificaciones(_Sesion(canal))) == {} and canal.nombre == "Agendados de la entidad"
