"""El grupo de órdenes de la Agenda y las Tareas (2026-11-10, `rimay/ordenes_extra/agenda.py`): lecturas, cambios con
confirmación, fechas en es-PE y personas. Puras: los contratos «agenda.v1», «tareas.v1» e «identidad.v1» se simulan y
las operaciones van al almacén en memoria de `conftest.py`. Hoy, en todas: martes 10/11/2026."""
import asyncio
import importlib
import re
from datetime import date

import pytest
import tiqsi.modulo

from rimay import chat

HOY = date(2026, 11, 10)   # martes
EQUIPO = dict(cuenta="ana", usuario_id=7, rol="asesor")


def _llano(html):
    return re.sub(r"<[^>]+>", "", html)


class _Contrato:
    """Un contrato simulado: cada función async devuelve lo dado y anota la llamada (nombre, args, kwargs)."""

    def __init__(self, **respuestas):
        self.respuestas, self.llamadas = respuestas, []

    def __getattr__(self, nombre):
        if nombre.startswith("_") or nombre not in self.respuestas:
            raise AttributeError(nombre)

        async def fn(*a, **k):
            self.llamadas.append((nombre, a, k))
            r = self.respuestas[nombre]
            return r(*a, **k) if callable(r) else r
        return fn

    def de(self, nombre):
        return [(a, k) for n, a, k in self.llamadas if n == nombre]


def _no_existe(*_a, **_k):
    raise ValueError("La tarea no existe.")


CUENTAS = [
    {"id": 7, "usuario": "ana", "nombre": "Ana Torres", "nombre_completo": "Ana Torres", "nombres": "Ana", "activo": True, "rol": "asesor"},
    {"id": 9, "usuario": "rosa", "nombre": "Rosa Quispe", "nombre_completo": "Rosa Quispe", "nombres": "Rosa", "activo": True, "rol": "asesor"},
    {"id": 11, "usuario": "rosam", "nombre": "Rosa Mamani", "nombre_completo": "Rosa Mamani", "nombres": "Rosa", "activo": True, "rol": "asesor"},
    {"id": 12, "usuario": "luis", "nombre": "Luis Rojas", "nombre_completo": "Luis Rojas", "nombres": "Luis", "activo": False, "rol": "asesor"},
]


def _tarea(n=312, **extra):
    t = {"id": n, "titulo": "Llamar al gremio", "estado": "por_hacer", "prioridad": "normal", "responsable_id": 9,
         "responsable": "Rosa Quispe", "vence_en": "2026-11-12T23:59:00-05:00", "vence_fecha": "2026-11-12", "con_hora": False,
         "vencida": False, "automatica": False, "creado_por_nombre": "Ana Torres", "vinculos": [], "comentarios": []}
    t.update(extra)
    return t


def _evento(n=57, **extra):
    e = {"id": n, "titulo": "Reunión con la junta vecinal", "tipo": "externa", "tipo_nombre": "Reunión o evento externo",
         "estado": "propuesto", "estado_nombre": "Por confirmar", "inicio": "2026-11-16T10:00:00-05:00",
         "fin": "2026-11-16T11:00:00-05:00", "todo_el_dia": False, "lugar": "Local comunal", "modalidad": "presencial",
         "enlace": "", "recurrencia": None, "responsable": "", "participantes": [], "vinculos": [], "descripcion": "",
         "creado_por_nombre": "Ana Torres", "actualizado_por_nombre": ""}
    e.update(extra)
    return e


def _contratos(tareas=None, agenda=None, identidad=None):
    return {"tareas.v1": tareas, "agenda.v1": agenda, "identidad.v1": identidad}


def _grupo(monkeypatch, **contratos):
    """Monta los contratos falsos y recarga el grupo en el registro aislado de la prueba, con hoy fijo."""
    mapa = _contratos(**contratos)
    monkeypatch.setattr(tiqsi.modulo, "opcional", lambda nombre: mapa.get(nombre))
    modulo = importlib.reload(importlib.import_module("rimay.ordenes_extra.agenda"))
    monkeypatch.setattr(modulo, "hoy", lambda: HOY)
    return modulo


def _ctx(registro, **extra):
    return registro.Contexto(**{**EQUIPO, **extra})


def _atender(registro, texto, ctx=None):
    return asyncio.run(registro.atender(texto, ctx or _ctx(registro)))


def _si(r, ctx):
    from rimay import operaciones

    return asyncio.run(operaciones.resolver(r.operacion, "s", ctx))


# --- el registro --------------------------------------------------------------------------------------------------------

NUEVAS = ("programacion", "reuniones", "vencidas", "enespera", "plazos", "nueva_tarea", "completar", "reabrir_tarea", "avance", "asignar",
          "plazo_tarea", "solicitar_reunion", "confirmar_reunion", "rechazar_reunion", "reprogramar", "cancelar_actividad")
REEMPLAZADAS = ("dia", "semana", "porconfirmar", "evento", "mistareas", "tareas", "tarea")


def test_las_ordenes_del_grupo_estan_bien_declaradas(registro, monkeypatch):
    _grupo(monkeypatch)
    nombres = [o.nombre for o in registro.REGISTRO]
    assert len(nombres) == len(set(nombres))
    propias = [registro.buscar_orden(n) for n in NUEVAS + REEMPLAZADAS]
    assert all(o is not None for o in propias)
    for o in propias:
        assert re.fullmatch(r"[a-z0-9_]{1,32}", o.nombre) and all(re.fullmatch(r"[a-z0-9_]{1,32}", a) for a in o.alias)
        assert o.modulo in registro.MODULOS and o.temas and set(o.temas) <= set(chat.ORDEN_TEMAS), o.nombre
        assert 3 <= len(o.descripcion) <= 256
        if o.escribe:
            assert o.aplicar is not None and o.permiso == "equipo"
    # En el menú «/», como mucho 8 del grupo; de las que escriben, solo /nueva_tarea.
    en_menu = [o.nombre for o in propias if o.menu]
    assert len(en_menu) <= 8 and [o.nombre for o in propias if o.menu and o.escribe] == ["nueva_tarea"]
    # Los nombres del catálogo, como alias de una sola orden.
    for alias, orden_ in (("agenda", "dia"), ("actividad", "evento"), ("reunion", "evento"), ("solicitudes", "porconfirmar"),
                          ("tarea_crear", "nueva_tarea"), ("tarea_completar", "completar"), ("tarea_avance", "avance"),
                          ("tarea_reabrir", "reabrir_tarea"),
                          ("tarea_asignar", "asignar"), ("plazo_reprogramar", "plazo_tarea"), ("plazos_vencidos", "vencidas"),
                          ("tareas_de", "tareas"), ("actividad_confirmar", "confirmar_reunion"),
                          ("solicitud_reunion_rechazar", "rechazar_reunion"), ("actividad_cancelar", "cancelar_actividad"),
                          ("programacion_semana", "semana")):
        assert registro.buscar_orden(alias).nombre == orden_, alias
    # Las reemplazadas siguen en su lugar y con lo que no se redeclaró (las frases de /tarea, por ejemplo).
    assert registro.buscar_orden("tarea").frases and registro.buscar_orden("hoy") is not None


def test_la_ayuda_del_tema_pone_primero_las_de_tareas(registro, monkeypatch):
    _grupo(monkeypatch)
    t = asyncio.run(registro.responder("/ayuda", _ctx(registro, tema="tareas")))
    propio = t
    assert "/nueva_tarea" in propio and "/completar 312" in propio and "✍️" not in propio
    assert propio.index("Gestionar (pide confirmación)") < propio.index("/nueva_tarea")   # los cambios, en su sección
    assert "Y en cualquier tema" not in t   # solo lo del tema (2026-11-10)


# --- fechas y horas -----------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("texto, titulo, dia, hora", [
    ("Llamar al gremio mañana", "Llamar al gremio", date(2026, 11, 11), None),
    ("Llamar al gremio pasado mañana 3 pm", "Llamar al gremio", date(2026, 11, 12), "15:00"),
    ("Preparar el informe para el lunes 15:30", "Preparar el informe", date(2026, 11, 16), "15:30"),
    ("Enviar antes del 12/11", "Enviar", date(2026, 11, 12), None),
    ("Revisar 2026-11-20 09:00", "Revisar", date(2026, 11, 20), "09:00"),
    ("Visita 12 de noviembre a las 10 de la mañana", "Visita", date(2026, 11, 12), "10:00"),
    ("Reunión el jueves 3 de la tarde", "Reunión", date(2026, 11, 12), "15:00"),
    ("Cierre el viernes a las 15h", "Cierre", date(2026, 11, 13), "15:00"),
])
def test_fechas_y_horas_claras(monkeypatch, registro, texto, titulo, dia, hora):
    a = _grupo(monkeypatch)
    crudos, p = a._tokens(texto)
    c = a._cuando_al_final(p, 0, futuro=True)
    assert c is not None and c.duda is None
    assert " ".join(crudos[:c.desde]) == titulo and c.dia == dia and c.hora == hora


@pytest.mark.parametrize("texto", ["Informe de mañana", "Llamar por la mañana", "Llamar 3 veces", "Ver el acta",
                                   "Revisar el informe de pasado mañana", "Ver la cita del pasado mañana"])
def test_lo_que_no_es_una_fecha_queda_en_el_titulo(monkeypatch, registro, texto):
    a = _grupo(monkeypatch)
    assert a._cuando_al_final(a._tokens(texto)[1], 0, futuro=True) is None


def test_lo_dudoso_se_pregunta(monkeypatch, registro):
    a = _grupo(monkeypatch)
    # «el martes» dicho un martes: hoy o el próximo.
    c = a._cuando_al_final(a._tokens("Revisar el oficio el martes")[1], 0, futuro=True)
    assert [x[1] for x in c.duda[2]] == ["10/11/2026", "17/11/2026"]
    # «a las 3»: de la mañana o de la tarde.
    c = a._cuando_al_final(a._tokens("Llamar mañana a las 3")[1], 0, futuro=True)
    assert [x[1] for x in c.duda[2]] == ["03:00", "15:00"]
    # «12/01» cuando ese día ya pasó este año: se ofrece el del año siguiente, no se asume.
    c = a._cuando_al_final(a._tokens("Pagar 12/01")[1], 0, futuro=True)
    assert c.dia is None and [x[1] for x in c.duda[2]] == ["12/01/2027"]
    # En una consulta no se duda: «martes» es hoy.
    assert a._dia_de_lectura("martes") == HOY and a._dia_de_lectura("12/01") == date(2026, 1, 12)


# --- Agenda: lecturas ---------------------------------------------------------------------------------------------------

def test_programacion_del_dia(registro, monkeypatch):
    agenda = _Contrato(programacion_del_dia={"fecha": "2026-11-11", "n": 2, "resumen": "", "ruta": "/agenda?vista=dia&fecha=2026-11-11",
                                             "actividades": [{"hora": "Todo el día", "titulo": "Feria <regional>", "lugar": ""},
                                                             {"hora": "09:00", "titulo": "Sesión", "lugar": "Sala 2"}]})
    _grupo(monkeypatch, agenda=agenda)
    r = _atender(registro, "/programacion mañana", _ctx(registro, base="https://q.example"))
    assert agenda.de("programacion_del_dia") == [(("2026-11-11",), {})]
    assert "PROGRAMACIÓN DEL DÍA" in r.texto and "Feria &lt;regional&gt;" in r.texto and "<code>  Día</code>" in r.texto
    assert 'href="https://q.example/agenda?vista=dia&amp;fecha=2026-11-11"' in r.texto
    assert [b.orden for b in r.botones] == ["/programacion 12/11/2026", "/dia 11/11/2026"]
    assert "Falta un dato" in _atender(registro, "/programacion el día de la fiesta").texto


def test_dia_con_alias_agenda_y_filtro_de_estado(registro, monkeypatch):
    ocs = [{"id": 5, "titulo": "Pleno", "tipo": "pleno", "estado": "confirmado", "inicio": "2026-11-12T09:00:00-05:00"},
           {"id": 6, "titulo": "Visita", "tipo": "externa", "estado": "cancelado", "inicio": "2026-11-12T15:00:00-05:00"}]
    agenda = _Contrato(agenda_entre=ocs)
    _grupo(monkeypatch, agenda=agenda)
    r = _atender(registro, "/agenda 12/11 canceladas")
    assert agenda.de("agenda_entre") == [(("2026-11-12", "2026-11-12"), {})]
    assert "Visita" in r.texto and "Pleno" not in r.texto and "CANCELADAS" in r.texto
    assert [b.orden for b in r.botones] == ["/evento 6"]
    r = _atender(registro, "/dia")
    assert agenda.de("agenda_entre")[-1] == (("2026-11-10", "2026-11-10"), {}) and len(r.botones) == 2


def test_reuniones_solo_de_reunion(registro, monkeypatch):
    ocs = [{"id": 5, "titulo": "Pleno", "tipo": "pleno", "estado": "confirmado", "inicio": "2026-11-12T09:00:00-05:00"},
           {"id": 6, "titulo": "Con la junta", "tipo": "externa", "estado": "confirmado", "inicio": "2026-11-13T15:00:00-05:00"}]
    _grupo(monkeypatch, agenda=_Contrato(agenda_entre=ocs))
    r = _atender(registro, "/reuniones")
    assert "Con la junta" in r.texto and "Pleno" not in r.texto and [b.orden for b in r.botones] == ["/evento 6"]


def test_solicitudes_con_choques(registro, monkeypatch):
    lista = [_evento(57, choques=[{"titulo": "Sesión de comisión"}], pasado=False), _evento(58, titulo="Gremio", pasado=True)]
    _grupo(monkeypatch, agenda=_Contrato(solicitudes=lista))
    r = _atender(registro, "/solicitudes")
    assert "2 SOLICITUDES" in r.texto.upper() and "choca con Sesión de comisión" in r.texto and "ya pasó" in r.texto
    assert [b.orden for b in r.botones] == ["/evento 57", "/evento 58"] and "/confirmar_reunion 57" in r.texto


def test_ficha_de_una_solicitud_ofrece_confirmar_y_rechazar(registro, monkeypatch):
    agenda = _Contrato(detalle_evento=lambda n: _evento(n), ficha="/var/fichas/evento-57.png")
    _grupo(monkeypatch, agenda=agenda)
    r = _atender(registro, "/reunion 57", _ctx(registro, base="https://q.example"))
    assert "ACTIVIDAD N.º 57" in r.texto and "Por confirmar" in r.texto and "Local comunal" in r.texto
    assert 'href="https://q.example/agenda?evento=57"' in r.texto
    assert [b.orden for b in r.botones] == ["/confirmar_reunion 57", "/rechazar_reunion 57", "/evento 57 imagen"]
    r = _atender(registro, "/actividad 57 imagen")
    assert [(x.nombre, x.ruta, x.tipo) for x in r.adjuntos] == [("actividad-57.png", "/var/fichas/evento-57.png", "image/png")]


def test_actividad_que_no_existe(registro, monkeypatch):
    def no(_n):
        raise ValueError("El evento no existe.")
    _grupo(monkeypatch, agenda=_Contrato(detalle_evento=no))
    assert "El evento no existe." in _atender(registro, "/evento 99").texto


# --- Tareas: lecturas ---------------------------------------------------------------------------------------------------

def test_tareas_de_una_persona_en_un_estado(registro, monkeypatch):
    tareas = _Contrato(listar=[_tarea(312, estado="en_curso"), _tarea(313, vencida=True, vence_fecha="2026-11-08")])
    _grupo(monkeypatch, tareas=tareas, identidad=_Contrato(cuentas=CUENTAS))
    r = _atender(registro, "/tareas @rosa en curso")
    assert tareas.de("listar") == [((), {"estado": "en_curso", "responsable_id": 9})]
    assert "TAREAS DE ROSA QUISPE" in r.texto and "<code>313</code>" in r.texto and "Vencidas" in r.texto
    assert r.botones[0].orden == "/tarea 313"           # lo vencido, primero
    _atender(registro, "/tareas_de Rosa Quispe")
    assert tareas.de("listar")[-1] == ((), {"estado": None, "responsable_id": 9})
    _atender(registro, "/tareas sin responsable")
    assert tareas.de("listar")[-1] == ((), {"estado": None, "sin_responsable": True})


def test_una_persona_ambigua_se_pregunta_y_una_inactiva_no_existe(registro, monkeypatch):
    tareas = _Contrato(listar=[])
    _grupo(monkeypatch, tareas=tareas, identidad=_Contrato(cuentas=CUENTAS))
    r = _atender(registro, "/tareas rosa hechas")
    assert "¿Quién es «rosa»?" in _llano(r.texto) and tareas.de("listar") == []
    assert [b.orden for b in r.botones] == ["/tareas @rosa hechas", "/tareas @rosam hechas"]
    assert "No encuentro a «luis»" in _atender(registro, "/tareas luis").texto


def test_mistareas_y_sin_cuenta(registro, monkeypatch):
    tareas = _Contrato(listar=[])
    _grupo(monkeypatch, tareas=tareas)
    assert "No tiene tareas abiertas" in _atender(registro, "/mistareas").texto
    assert tareas.de("listar") == [((), {"responsable_id": 7, "estado": None})]
    _atender(registro, "/mistareas hechas")
    assert tareas.de("listar")[-1] == ((), {"responsable_id": 7, "estado": "hecha"})
    sin_cuenta = registro.Contexto(cuenta=None, usuario_id=None, rol="")
    assert "vinculado" in _atender(registro, "/mistareas", sin_cuenta).texto


def test_vencidas_en_espera_y_plazos(registro, monkeypatch):
    tareas = _Contrato(listar=[_tarea()])
    _grupo(monkeypatch, tareas=tareas, identidad=_Contrato(cuentas=CUENTAS))
    _atender(registro, "/plazos_vencidos @rosa")
    _atender(registro, "/enespera")
    _atender(registro, "/plazos 3")
    _atender(registro, "/plazos")
    assert [k for _a, k in tareas.de("listar")] == [{"vencidas": True, "responsable_id": 9}, {"estado": "en_espera"},
                                                     {"por_vencer_dias": 3}, {"por_vencer_dias": 7}]
    assert "Los días van de 0" in _atender(registro, "/plazos 400").texto


def test_ficha_de_tarea_con_avances_y_boton_de_hecha(registro, monkeypatch):
    t = _tarea(comentarios=[{"texto": "Estado: Por hacer → En curso", "sistema": True, "usuario": "", "creado_en": "2026-11-08T10:00:00-05:00"},
                            {"texto": "Se llamó, no contestan", "sistema": False, "usuario": "Rosa Quispe", "creado_en": "2026-11-09T10:00:00-05:00"}])
    tareas = _Contrato(detalle_tarea=lambda n, usuario_id=None: t)
    _grupo(monkeypatch, tareas=tareas)
    r = _atender(registro, "/tarea 312", _ctx(registro, base="https://q.example"))
    assert tareas.de("detalle_tarea") == [((312,), {"usuario_id": 7})]
    assert "Avances (1)" in r.texto and "Se llamó, no contestan" in r.texto and "Historial" in r.texto
    assert "vence en 2 días" in r.texto and 'href="https://q.example/tareas?tarea=312"' in r.texto
    assert [b.orden for b in r.botones] == ["/completar 312"]


def test_buscador_de_tareas(registro, monkeypatch):
    tareas = _Contrato(listar=[_tarea(312)])
    _grupo(monkeypatch, tareas=tareas)
    r = asyncio.run(registro.buscar_en_todo("gremio", _ctx(registro)))
    assert "N.º 312 · Llamar al gremio" in r.texto and any(b.orden == "/tarea 312" for b in r.botones)
    assert ((), {"q": "gremio", "limite": 5}) in tareas.de("listar")


# --- Tareas: cambios con confirmación -----------------------------------------------------------------------------------

def test_nueva_tarea_pide_confirmacion_y_crea(registro, almacen, monkeypatch):
    tareas = _Contrato(crear_tarea=lambda titulo, usuario_id, responsable_id=None, vence=None: _tarea(
        400, titulo=titulo, responsable_id=responsable_id, responsable="Rosa Quispe", vence_en="2026-11-11T15:00:00-05:00",
        con_hora=True))
    _grupo(monkeypatch, tareas=tareas, identidad=_Contrato(cuentas=CUENTAS))
    ctx = _ctx(registro, tema="tareas")
    r = _atender(registro, "/nueva_tarea Llamar al gremio de transportistas @rosa mañana 3 pm", ctx)
    assert r.operacion and tareas.de("crear_tarea") == []                    # nada se escribe sin el «sí»
    llano = _llano(r.texto)
    assert "Llamar al gremio de transportistas" in llano and "Rosa Quispe" in llano and "Mié 11/11/2026, 15:00 h" in llano
    r = _si(r, ctx)
    assert tareas.de("crear_tarea") == [(("Llamar al gremio de transportistas",),
                                         {"usuario_id": 7, "responsable_id": 9, "vence": "2026-11-11 15:00"})]
    assert "N.º 400" in r.texto and "creada" in r.texto


def test_nueva_tarea_sin_responsable_es_de_quien_la_pide_y_sin_plazo(registro, almacen, monkeypatch):
    tareas = _Contrato(crear_tarea=lambda titulo, usuario_id, responsable_id=None, vence=None: _tarea(401, titulo=titulo, vence_en=None))
    _grupo(monkeypatch, tareas=tareas)
    ctx = _ctx(registro)
    r = _atender(registro, "/tarea_crear Revisar el acta", ctx)
    assert "usted" in _llano(r.texto) and "sin plazo" in _llano(r.texto)
    _si(r, ctx)
    assert tareas.de("crear_tarea") == [(("Revisar el acta",), {"usuario_id": 7, "responsable_id": 7, "vence": None})]


def test_nueva_tarea_dudosa_pregunta_sin_operacion(registro, almacen, monkeypatch):
    _grupo(monkeypatch, tareas=_Contrato(crear_tarea=_no_existe), identidad=_Contrato(cuentas=CUENTAS))
    r = _atender(registro, "/nueva_tarea Llamar mañana a las 3")
    assert r.operacion is None and "¿De la mañana o de la tarde?" in r.texto
    assert [b.orden for b in r.botones] == ["/nueva_tarea Llamar mañana 03:00", "/nueva_tarea Llamar mañana 15:00"]
    r = _atender(registro, "/nueva_tarea Llamar el martes @ro")
    assert r.operacion is None and "¿Quién es «@ro»?" in _llano(r.texto)
    r = _atender(registro, "/nueva_tarea Pagar 2026-11-01")
    assert r.operacion is None and "Esa fecha ya pasó" in r.texto
    assert not almacen.filas


def test_completar_y_lo_que_no_procede_antes_de_confirmar(registro, almacen, monkeypatch):
    estado = {"t": _tarea()}
    tareas = _Contrato(detalle_tarea=lambda n, usuario_id=None: estado["t"] if n == 312 else _no_existe(),
                       completar=lambda n, usuario_id: _tarea(n, estado="hecha"))
    _grupo(monkeypatch, tareas=tareas)
    ctx = _ctx(registro)
    r = _atender(registro, "/completar 312", ctx)
    assert r.operacion and "hecha" in r.texto and tareas.de("completar") == []
    assert "quedó como <b>hecha</b>" in _si(r, ctx).texto and tareas.de("completar") == [((312,), {"usuario_id": 7})]
    estado["t"] = _tarea(automatica=True)
    r = _atender(registro, "/completar 312", ctx)
    assert r.operacion is None and "automática" in r.texto
    estado["t"] = _tarea(estado="hecha")
    assert "ya está hecha" in _atender(registro, "/tarea_completar 312", ctx).texto
    assert "La tarea no existe." in _atender(registro, "/completar 5", ctx).texto


def test_reabrir_pide_confirmacion_y_vuelve_a_por_hacer(registro, almacen, monkeypatch):
    estado = {"t": _tarea(estado="hecha")}
    tareas = _Contrato(detalle_tarea=lambda n, usuario_id=None: estado["t"] if n == 312 else _no_existe(),
                       reabrir=lambda n, usuario_id: _tarea(n, estado="por_hacer"))
    _grupo(monkeypatch, tareas=tareas)
    ctx = _ctx(registro)
    r = _atender(registro, "/reabrir_tarea 312", ctx)
    assert r.operacion and "Reabrir" in r.texto and "Hecha" in _llano(r.texto) and tareas.de("reabrir") == []
    assert "volvió a <b>por hacer</b>" in _si(r, ctx).texto and tareas.de("reabrir") == [((312,), {"usuario_id": 7})]
    estado["t"] = _tarea(estado="cancelada")
    assert _atender(registro, "/tarea_reabrir 312", ctx).operacion
    r = _atender(registro, "bot, reabre la tarea 312", ctx)
    assert r.operacion and "Reabrir" in r.texto


def test_reabrir_lo_que_no_procede_no_prepara_nada(registro, almacen, monkeypatch):
    estado = {"t": _tarea(estado="en_curso")}
    tareas = _Contrato(detalle_tarea=lambda n, usuario_id=None: estado["t"] if n == 312 else _no_existe(), reabrir=_no_existe)
    _grupo(monkeypatch, tareas=tareas)
    ctx = _ctx(registro)
    r = _atender(registro, "/reabrir_tarea 312", ctx)
    assert r.operacion is None and "no está cerrada: sigue «En curso»" in r.texto
    estado["t"] = _tarea(estado="hecha", automatica=True)
    assert "automática" in _atender(registro, "/reabrir_tarea 312", ctx).texto
    assert "La tarea no existe." in _atender(registro, "/reabrir_tarea 5", ctx).texto
    assert "Falta un dato" in _atender(registro, "/reabrir_tarea", ctx).texto
    assert not almacen.filas and tareas.de("reabrir") == []


def test_lo_cerrado_dice_como_reabrirlo_segun_el_minka_instalado(registro, almacen, monkeypatch):
    hecha = _tarea(estado="hecha")
    tareas = _Contrato(detalle_tarea=lambda n, usuario_id=None: hecha, asignar=_no_existe, cambiar_plazo=_no_existe,
                       reabrir=lambda n, usuario_id: _tarea(n))
    _grupo(monkeypatch, tareas=tareas, identidad=_Contrato(cuentas=CUENTAS))
    ctx = _ctx(registro)
    assert "ya está hecha: se reabre con /reabrir_tarea 312 antes de asignarla" in _atender(registro, "/asignar 312 @rosa", ctx).texto
    assert [b.orden for b in _atender(registro, "/tarea 312", ctx).botones] == ["/reabrir_tarea 312"]
    # Un Minka sin `reabrir`: lo de siempre, sin botón ni operación.
    del tareas.respuestas["reabrir"]
    assert "ya está hecha: se reabre desde Tareas antes de asignarla" in _atender(registro, "/asignar 312 @rosa", ctx).texto
    assert _atender(registro, "/tarea 312", ctx).botones == []
    r = _atender(registro, "/reabrir_tarea 312", _ctx(registro, base="https://q.example"))
    assert r.operacion is None and "se reabre desde Tareas" in r.texto and "tareas?tarea=312" in r.texto
    assert not almacen.filas


def test_avance_en_palabras_no_en_porcentaje(registro, almacen, monkeypatch):
    tareas = _Contrato(detalle_tarea=lambda n, usuario_id=None: _tarea(n),
                       comentar=lambda n, texto, usuario_id: _tarea(n, comentarios=[{"texto": texto, "sistema": False}]))
    _grupo(monkeypatch, tareas=tareas)
    ctx = _ctx(registro)
    assert "porcentaje" in _atender(registro, "/tarea_avance 312 50%", ctx).texto
    r = _atender(registro, "/avance 312 Se envió el correo", ctx)
    assert r.operacion and "Se envió el correo" in r.texto
    assert "Avance registrado" in _si(r, ctx).texto
    assert tareas.de("comentar") == [((312, "Se envió el correo"), {"usuario_id": 7})]


def test_asignar_resuelve_la_persona(registro, almacen, monkeypatch):
    tareas = _Contrato(detalle_tarea=lambda n, usuario_id=None: _tarea(n, responsable_id=7, responsable="Ana Torres"),
                       asignar=lambda n, rid, usuario_id: _tarea(n, responsable_id=rid, responsable="Rosa Quispe"))
    _grupo(monkeypatch, tareas=tareas, identidad=_Contrato(cuentas=CUENTAS))
    ctx = _ctx(registro)
    r = _atender(registro, "/asignar 312 Rosa Quispe", ctx)
    assert r.operacion and "Rosa Quispe" in r.texto and "Ana Torres" in r.texto
    assert "ahora es de" in _si(r, ctx).texto and tareas.de("asignar") == [((312, 9), {"usuario_id": 7})]
    assert "ya es la responsable" in _atender(registro, "/asignar 312 @ana", ctx).texto
    r = _atender(registro, "/tarea_asignar 312 rosa", ctx)
    assert r.operacion is None and [b.orden for b in r.botones] == ["/asignar 312 @rosa", "/asignar 312 @rosam"]


def test_plazo_de_tarea_cambiar_y_quitar(registro, almacen, monkeypatch):
    tareas = _Contrato(detalle_tarea=lambda n, usuario_id=None: _tarea(n),
                       cambiar_plazo=lambda n, fecha, usuario_id: _tarea(n, vence_en=None if fecha is None else "2026-11-13T23:59:00-05:00"))
    _grupo(monkeypatch, tareas=tareas)
    ctx = _ctx(registro)
    r = _atender(registro, "/plazo_tarea 312 viernes", ctx)
    assert r.operacion and "Vie 13/11/2026" in _llano(r.texto) and "12/11/2026" in _llano(r.texto)
    _si(r, ctx)
    r = _atender(registro, "/plazo_reprogramar 312 quitar", ctx)
    assert r.operacion and "Quitar el plazo" in r.texto
    _si(r, ctx)
    assert tareas.de("cambiar_plazo") == [((312, "2026-11-13"), {"usuario_id": 7}), ((312, None), {"usuario_id": 7})]
    r = _atender(registro, "/plazo_tarea 312 martes", ctx)
    assert r.operacion is None and [b.orden for b in r.botones] == ["/plazo_tarea 312 10/11/2026", "/plazo_tarea 312 17/11/2026"]
    assert "No entendí la fecha" in _atender(registro, "/plazo_tarea 312 cuando se pueda", ctx).texto


def test_un_rechazo_del_modulo_al_aplicar_se_muestra(registro, almacen, monkeypatch):
    def rechaza(n, usuario_id):
        raise ValueError("La tarea ya estaba hecha.")
    _grupo(monkeypatch, tareas=_Contrato(detalle_tarea=lambda n, usuario_id=None: _tarea(n), completar=rechaza))
    ctx = _ctx(registro)
    r = _si(_atender(registro, "/completar 312", ctx), ctx)
    assert "La tarea ya estaba hecha." in r.texto and almacen.filas[1]["estado"] == "rechazada"


def test_invitado_y_cuenta_sin_resolver_no_escriben(registro, almacen, monkeypatch):
    tareas = _Contrato(detalle_tarea=lambda n, usuario_id=None: _tarea(n))
    _grupo(monkeypatch, tareas=tareas)
    assert "Sin permiso" in _atender(registro, "/completar 312", _ctx(registro, rol="invitado")).texto
    assert "Sin permiso" in _atender(registro, "/completar 312", registro.Contexto(cuenta="x", usuario_id=None, rol="asesor")).texto
    assert tareas.de("detalle_tarea") == []


# --- Agenda: cambios con confirmación -----------------------------------------------------------------------------------

def test_solicitar_reunion(registro, almacen, monkeypatch):
    agenda = _Contrato(solicitar=lambda titulo, inicio, usuario_id: _evento(70, titulo=titulo))
    _grupo(monkeypatch, agenda=agenda)
    ctx = _ctx(registro, tema="solicitudes-reunion")
    r = _atender(registro, "/solicitar_reunion lunes 10:00 Reunión con la junta vecinal", ctx)
    assert r.operacion and "por confirmar" in r.texto and "Lun 16/11/2026, 10:00 h" in _llano(r.texto)
    assert "registrada" in _si(r, ctx).texto
    assert agenda.de("solicitar") == [(("Reunión con la junta vecinal", "2026-11-16 10:00"), {"usuario_id": 7})]
    r = _atender(registro, "/solicitar_reunion 20/11 todo el día Feria", ctx)
    assert r.operacion and "todo el día" in r.texto
    assert "Después de la fecha va la hora" in _atender(registro, "/solicitar_reunion lunes Reunión", ctx).texto
    r = _atender(registro, "/solicitar_reunion lunes a las 4 Reunión", ctx)
    assert r.operacion is None and [b.orden for b in r.botones] == ["/solicitar_reunion lunes 04:00 Reunión",
                                                                    "/solicitar_reunion lunes 16:00 Reunión"]


def test_confirmar_reunion_avisa_los_choques(registro, almacen, monkeypatch):
    agenda = _Contrato(detalle_evento=lambda n: _evento(n), solicitudes=[_evento(57, choques=[{"titulo": "Pleno"}])],
                       confirmar=lambda n, usuario_id: _evento(n, estado="confirmado"))
    _grupo(monkeypatch, agenda=agenda)
    ctx = _ctx(registro)
    r = _atender(registro, "/solicitud_reunion_aprobar 57", ctx)
    assert r.operacion and "Choca con:" in r.texto and "Pleno" in r.texto
    assert "confirmada" in _si(r, ctx).texto and agenda.de("confirmar") == [((57,), {"usuario_id": 7})]


def test_confirmar_lo_ya_confirmado_no_procede(registro, almacen, monkeypatch):
    _grupo(monkeypatch, agenda=_Contrato(detalle_evento=lambda n: _evento(n, estado="confirmado", estado_nombre="Confirmado"),
                                         confirmar=_no_existe))
    r = _atender(registro, "/confirmar_reunion 57")
    assert r.operacion is None and "ya está en el calendario (confirmado)" in r.texto


def test_rechazar_con_motivo_que_la_agenda_no_guarda(registro, almacen, monkeypatch):
    agenda = _Contrato(detalle_evento=lambda n: _evento(n), rechazar=lambda n, usuario_id, motivo="": _evento(n, estado="descartado"))
    _grupo(monkeypatch, agenda=agenda)
    ctx = _ctx(registro)
    r = _atender(registro, "/rechazar_reunion 57 cruce con la sesión", ctx)
    assert r.operacion and "no guarda el motivo" in r.texto
    assert "descartada" in _si(r, ctx).texto
    assert agenda.de("rechazar") == [((57,), {"usuario_id": 7, "motivo": "cruce con la sesión"})]


def test_rechazar_lo_confirmado_ofrece_cancelar(registro, almacen, monkeypatch):
    _grupo(monkeypatch, agenda=_Contrato(detalle_evento=lambda n: _evento(n, estado="confirmado"), rechazar=_no_existe))
    r = _atender(registro, "/rechazar_reunion 57")
    assert r.operacion is None and [b.orden for b in r.botones] == ["/cancelar_actividad 57"]


def test_reprogramar_conserva_la_hora_y_no_toca_series(registro, almacen, monkeypatch):
    estado = {"e": _evento(estado="confirmado")}
    agenda = _Contrato(detalle_evento=lambda n: estado["e"],
                       reprogramar=lambda n, inicio, fin, usuario_id: _evento(n, estado="confirmado", inicio="2026-11-12T10:00:00-05:00"))
    _grupo(monkeypatch, agenda=agenda)
    ctx = _ctx(registro)
    r = _atender(registro, "/reprogramar 57 jueves", ctx)
    assert r.operacion and "Jue 12/11/2026, 10:00 h (la misma hora)" in _llano(r.texto)
    assert "reprogramada" in _si(r, ctx).texto
    r = _atender(registro, "/reprogramar 57 jueves 3 pm", ctx)
    _si(r, ctx)
    assert agenda.de("reprogramar") == [((57, "2026-11-12", None), {"usuario_id": 7}), ((57, "2026-11-12 15:00", None), {"usuario_id": 7})]
    estado["e"] = _evento(estado="confirmado", recurrencia="FREQ=WEEKLY")
    assert "Es una serie" in _atender(registro, "/reprogramar 57 jueves", ctx).texto
    estado["e"] = _evento(estado="cancelado", estado_nombre="Cancelado")
    assert "no se reprograma" in _atender(registro, "/reprogramar 57 jueves", ctx).texto


def test_cancelar_actividad(registro, almacen, monkeypatch):
    estado = {"e": _evento(estado="confirmado")}
    agenda = _Contrato(detalle_evento=lambda n: estado["e"], cancelar=lambda n, usuario_id: _evento(n, estado="cancelado"))
    _grupo(monkeypatch, agenda=agenda)
    ctx = _ctx(registro)
    r = _atender(registro, "/actividad_cancelar 57", ctx)
    assert r.operacion and "Cancelar la actividad" in r.texto
    assert "cancelada" in _si(r, ctx).texto and agenda.de("cancelar") == [((57,), {"usuario_id": 7})]
    estado["e"] = _evento(estado="propuesto")
    r = _atender(registro, "/cancelar_actividad 57", ctx)
    assert r.operacion is None and "se rechaza" in r.texto and [b.orden for b in r.botones] == ["/rechazar_reunion 57"]


# --- módulo apagado y frases --------------------------------------------------------------------------------------------

def test_con_minka_apagado(registro, almacen, monkeypatch):
    _grupo(monkeypatch)
    for texto in ("/programacion", "/tareas", "/completar 312", "/solicitar_reunion lunes 10:00 Reunión", "/evento 57"):
        assert "no está disponible" in _atender(registro, texto).texto, texto
    # El motor anota el intento de cambio como rechazado; ninguna operación queda pendiente de confirmar.
    assert [x["estado"] for x in almacen.filas.values()] == ["rechazada", "rechazada"]


def test_frases_sin_barra(registro, almacen, monkeypatch):
    tareas = _Contrato(listar=[], detalle_tarea=lambda n, usuario_id=None: _tarea(n), completar=_no_existe,
                       crear_tarea=_no_existe)
    agenda = _Contrato(solicitudes=[])
    _grupo(monkeypatch, tareas=tareas, agenda=agenda)
    consultas = _ctx(registro, tema="consultas")
    _atender(registro, "tareas vencidas", consultas)
    assert tareas.de("listar") == [((), {"vencidas": True})]
    assert "POR CONFIRMAR" in _atender(registro, "bot, solicitudes de reunión", _ctx(registro)).texto
    r = _atender(registro, "bot, completa la tarea 312", _ctx(registro))
    assert r.operacion and "Marcar como <b>hecha</b>" in r.texto
    r = _atender(registro, "nueva tarea: Revisar el oficio mañana", consultas)
    assert r.operacion and "Revisar el oficio" in _llano(r.texto) and "Mié 11/11/2026" in _llano(r.texto)
    agenda.respuestas["programacion_del_dia"] = {"fecha": "2026-11-11", "n": 0, "actividades": [], "ruta": ""}
    _atender(registro, "bot, programación de mañana", _ctx(registro))
    _atender(registro, "programacion del viernes", consultas)
    assert [a for a, _k in agenda.de("programacion_del_dia")] == [("2026-11-11",), ("2026-11-13",)]
    # En un tema cualquiera, sin llamar al bot, es conversación.
    assert _atender(registro, "tareas vencidas", _ctx(registro, tema="general")) is None


def test_pasado_manana_sin_de_es_el_plazo(monkeypatch, registro):
    a = _grupo(monkeypatch)
    crudos, p = a._tokens("Revisar el informe pasado mañana")
    c = a._cuando_al_final(p, 0, futuro=True)
    assert " ".join(crudos[:c.desde]) == "Revisar el informe" and c.dia == date(2026, 11, 12)


def test_nueva_tarea_de_pasado_manana_conserva_el_titulo(registro, almacen, monkeypatch):
    _grupo(monkeypatch, tareas=_Contrato(crear_tarea=_no_existe), identidad=_Contrato(cuentas=CUENTAS))
    r = _atender(registro, "/nueva_tarea Revisar el informe de pasado mañana")
    assert r.operacion and "Revisar el informe de pasado mañana" in _llano(r.texto) and "sin plazo" in _llano(r.texto)


# --- un Minka sin actualizar (sin las funciones nuevas del contrato) ------------------------------------------------------

class _MinkaDeAntes:
    """El contrato de producción de antes del 2026-11-10: solo las funciones de entonces; lo demás, AttributeError."""

    def __init__(self, **respuestas):
        self.respuestas = respuestas

    def __getattr__(self, nombre):
        if nombre.startswith("_") or nombre not in self.respuestas:
            raise AttributeError(f"«{nombre}» no es parte del contrato")

        async def fn(*_a, **_k):
            r = self.respuestas[nombre]
            return r(*_a, **_k) if callable(r) else r
        return fn


def test_con_un_minka_de_antes_las_reemplazadas_siguen_como_estaban(registro, almacen, monkeypatch):
    tareas = _MinkaDeAntes(tareas_de=[_tarea(3, titulo="Responder al ministerio", vence_en="2026-11-01T05:00:00+00:00",
                                             vencida=True)],
                           tarea=lambda n: _tarea(n), crear=None)
    agenda = _MinkaDeAntes(por_confirmar=[], evento=lambda n: _evento(n, estado="confirmado"), agenda_entre=[], ficha=None)
    _grupo(monkeypatch, tareas=tareas, agenda=agenda, identidad=_Contrato(cuentas=CUENTAS))
    assert "Responder al ministerio" in _atender(registro, "/mistareas").texto
    assert "Responder al ministerio" in _atender(registro, "/tareas").texto
    assert "Llamar al gremio" in _atender(registro, "/tarea 312").texto
    assert "Reunión con la junta vecinal" in _atender(registro, "/evento 57").texto
    assert "No hay nada esperando confirmación" in _atender(registro, "/porconfirmar").texto
    # Un filtro que la versión de antes no sabe hacer se explica; no se muestra otra lista ni sale el error genérico.
    assert "aún no filtra" in _atender(registro, "/tareas @rosa").texto
    # Las nuevas y los cambios: «no está disponible», sin traza y sin dejar operaciones por confirmar.
    for texto in ("/programacion", "/vencidas", "/plazos", "/completar 312", "/nueva_tarea Llamar mañana",
                  "/confirmar_reunion 57", "/reprogramar 57 jueves 15:00", "/cancelar_actividad 57"):
        t = _atender(registro, texto).texto
        assert "no está disponible" in t and "No se pudo completar" not in t, texto
    assert all(x["estado"] == "rechazada" for x in almacen.filas.values())
    assert asyncio.run(registro.buscar_en_todo("gremio", _ctx(registro))) is not None


def test_las_frases_no_se_llevan_la_solicitud_ciudadana_ni_pierden_el_dia(registro, almacen, monkeypatch):
    from rimay import intenciones

    agenda = _Contrato(agenda_entre=[])
    _grupo(monkeypatch, agenda=agenda)
    consultas = _ctx(registro, tema="consultas")
    # «reuniones de hoy» trae las de hoy, no las de 7 días; «reuniones del viernes», las del viernes.
    _atender(registro, "reuniones de hoy", consultas)
    _atender(registro, "bot, reuniones del viernes", _ctx(registro))
    assert [a for a, _k in agenda.de("agenda_entre")] == [("2026-11-10", "2026-11-10"), ("2026-11-13", "2026-11-13")]
    assert intenciones.a_orden("bot, reuniones de la semana", consultas) == "/reuniones"
    # «solicitud N» suelta no es de la Agenda (la usa Atención ciudadana); «solicitud de reunión N» sí.
    for frase in ("bot, solicitud 7", "bot, rechaza la solicitud 7", "bot, confirma la solicitud 7"):
        r = intenciones.a_orden(frase, _ctx(registro, tema="atencion"))
        assert not any(x.startswith(("/evento", "/rechazar_reunion", "/confirmar_reunion")) for x in
                       ([r] if isinstance(r, str) else r or [])), (frase, r)
    assert intenciones.a_orden("bot, solicitud de reunión 7", consultas) == "/evento 7"
    assert intenciones.a_orden("bot, rechaza la solicitud de reunión 7", consultas) == "/rechazar_reunion 7"
    assert intenciones.a_orden("bot, confirma la solicitud de reunión 7", consultas) == "/confirmar_reunion 7"
