"""Las operaciones pedidas al asistente (2026-11-10, `rimay/operaciones.py`): confirmar una sola vez, solo quien la pidió
o un administrador, vence a los 10 minutos, el permiso se vuelve a mirar y todo desenlace queda anotado. Con el almacén
en memoria de `conftest.py`; la sentencia que toma la operación se compila contra PostgreSQL sin conectarse."""
import asyncio
from datetime import timedelta

import pytest


def _ctx(ordenes, **extra):
    return ordenes.Contexto(**{"cuenta": "ana", "usuario_id": 7, "rol": "asesor", "origen": "telegram", **extra})


@pytest.fixture
def asignar(registro):
    """Una orden que escribe, con su `aplicar` contado."""
    aplicadas = []
    comportamiento = {"aplicar": lambda datos: f"✅ Recibido <b>{datos['n']}</b> asignado."}

    async def aplicar(datos, _ctx2):
        aplicadas.append(dict(datos))
        await asyncio.sleep(0)
        return comportamiento["aplicar"](datos)

    @registro.orden("p_asignar", "prueba", "Asigna", escribe=True, aplicar=aplicar, menu=False)
    async def _manejar(args, _c):
        return registro.Confirmar(f"Asignar el {args}.", {"n": int(args)})

    return aplicadas, comportamiento


def _pedir(ordenes, texto="/p_asignar 128", **ctx):
    return asyncio.run(ordenes.atender(texto, _ctx(ordenes, **ctx))).operacion


def test_tomar_es_un_update_condicionado_con_returning():
    from sqlalchemy.dialects import postgresql

    from rimay import operaciones

    sql = str(operaciones._sql_tomar(5, {"estado": "hecha"}).compile(dialect=postgresql.dialect()))
    assert sql.startswith("UPDATE operaciones_chat SET estado=")
    assert "WHERE operaciones_chat.id = " in sql and "operaciones_chat.estado = " in sql and "RETURNING operaciones_chat.id" in sql


def test_confirmar_aplica_una_vez_y_anota_el_resultado(registro, almacen, asignar):
    from rimay import operaciones

    aplicadas, _ = asignar
    op = _pedir(registro)
    r = asyncio.run(operaciones.resolver(op, "s", _ctx(registro)))
    assert aplicadas == [{"n": 128}] and "asignado" in r.texto and r.cerradas == [op]
    fila = almacen.filas[op]
    assert fila["estado"] == "hecha" and fila["resultado"] == "✅ Recibido *128* asignado." and fila["resuelta_por"] == 7
    with pytest.raises(operaciones.NoProcede) as e:
        asyncio.run(operaciones.resolver(op, "s", _ctx(registro)))
    assert e.value.motivo == "ya_resuelta" and e.value.quitar_botones and aplicadas == [{"n": 128}]


def test_dos_pulsaciones_a_la_vez_aplican_una_sola_vez(registro, almacen, asignar):
    from rimay import operaciones

    aplicadas, _ = asignar
    op = _pedir(registro)

    async def dos():
        return await asyncio.gather(operaciones.resolver(op, "s", _ctx(registro)),
                                    operaciones.resolver(op, "s", _ctx(registro, rol="administrador", usuario_id=1)),
                                    return_exceptions=True)

    resultados = asyncio.run(dos())
    assert len(aplicadas) == 1
    assert sum(isinstance(x, operaciones.NoProcede) for x in resultados) == 1


def test_solo_quien_la_pidio_o_un_administrador(registro, almacen, asignar):
    from rimay import operaciones

    aplicadas, _ = asignar
    op = _pedir(registro)
    for ctx in (_ctx(registro, usuario_id=8, cuenta="luis"), _ctx(registro, rol="invitado"), _ctx(registro, usuario_id=None)):
        with pytest.raises(operaciones.NoProcede) as e:
            asyncio.run(operaciones.resolver(op, "s", ctx))
        assert e.value.motivo == "ajena" and e.value.mensaje == operaciones.AJENA and not e.value.quitar_botones
    assert almacen.filas[op]["estado"] == "pendiente" and aplicadas == []
    asyncio.run(operaciones.resolver(op, "s", _ctx(registro, usuario_id=1, cuenta="admin", rol="administrador")))
    assert almacen.filas[op]["estado"] == "hecha" and almacen.filas[op]["resuelta_por"] == 1


def test_cancelar_no_aplica(registro, almacen, asignar):
    from rimay import operaciones

    aplicadas, _ = asignar
    op = _pedir(registro)
    r = asyncio.run(operaciones.resolver(op, "n", _ctx(registro)))
    assert "cancelada" in r.texto and almacen.filas[op]["estado"] == "cancelada" and aplicadas == []
    with pytest.raises(ValueError):
        asyncio.run(operaciones.resolver(op, "x", _ctx(registro)))


def test_vence_a_los_diez_minutos(registro, almacen, asignar):
    from rimay import operaciones

    aplicadas, _ = asignar
    op = _pedir(registro)
    almacen.filas[op]["creada_en"] -= timedelta(minutes=11)
    with pytest.raises(operaciones.NoProcede) as e:
        asyncio.run(operaciones.resolver(op, "s", _ctx(registro)))
    assert e.value.motivo == "vencida" and almacen.filas[op]["estado"] == "vencida" and aplicadas == []
    # /operaciones pone al día las que vencieron sin que nadie las tocara
    otra = _pedir(registro)
    almacen.filas[otra]["creada_en"] -= timedelta(minutes=20)
    filas = asyncio.run(operaciones.ultimas(10))
    assert [f["estado"] for f in filas] == ["vencida", "vencida"]


def test_el_permiso_se_vuelve_a_mirar_antes_de_aplicar(registro, almacen, asignar):
    from rimay import operaciones

    aplicadas, _ = asignar
    op = _pedir(registro)
    r = asyncio.run(operaciones.resolver(op, "s", _ctx(registro, rol="")))   # la cuenta perdió su rol entretanto
    assert "Sin permiso" in r.texto and almacen.filas[op]["estado"] == "rechazada" and aplicadas == []


def test_un_rechazo_o_un_fallo_del_modulo_quedan_anotados(registro, almacen, asignar):
    from rimay import operaciones

    aplicadas, comportamiento = asignar

    def rechaza(_d):
        raise ValueError("Ese recibido ya está archivado.")

    comportamiento["aplicar"] = rechaza
    op = _pedir(registro)
    r = asyncio.run(operaciones.resolver(op, "s", _ctx(registro)))
    assert "ya está archivado" in r.texto
    assert almacen.filas[op]["estado"] == "rechazada" and almacen.filas[op]["error"] == "Ese recibido ya está archivado."

    def rompe(_d):
        raise KeyError("dato-interno")

    comportamiento["aplicar"] = rompe
    op = _pedir(registro)
    r = asyncio.run(operaciones.resolver(op, "s", _ctx(registro)))
    assert "No se pudo aplicar" in r.texto and "dato-interno" not in r.texto
    assert almacen.filas[op]["estado"] == "fallida" and almacen.filas[op]["error"] == "KeyError"


def test_una_orden_que_ya_no_existe_no_se_aplica(registro, almacen, asignar):
    from rimay import operaciones

    op = _pedir(registro)
    registro.REGISTRO[:] = [o for o in registro.REGISTRO if o.nombre != "p_asignar"]
    r = asyncio.run(operaciones.resolver(op, "s", _ctx(registro)))
    assert "ya no está disponible" in r.texto and almacen.filas[op]["estado"] == "fallida"


def test_confirmar_tras_un_reinicio_carga_las_ordenes_antes_de_buscar(registro, almacen, monkeypatch):
    """La API se reinició y nadie ha escrito aún: el registro no tiene las órdenes de `ordenes_extra`. Confirmar la
    operación las carga antes de buscar la suya, y se aplica."""
    from rimay import operaciones, ordenes_extra

    aplicadas = []

    async def aplicar(datos, _c):
        aplicadas.append(datos)
        return "✅ Archivado."

    async def _m(_a, _c):
        return registro.Confirmar("x", {})

    def cargar():   # lo que haría un proceso recién arrancado: registrar el grupo
        if registro.buscar_orden("p_tardia") is None:
            registro.orden("p_tardia", "prueba", "De un grupo", escribe=True, aplicar=aplicar, menu=False)(_m)

    monkeypatch.setattr(ordenes_extra, "cargar", cargar)
    op = asyncio.run(almacen.crear({"orden": "p_tardia", "datos": {"n": 128}, "resumen": "x", "estado": "pendiente",
                                    "usuario_id": 7, "creada_en": operaciones._ahora()}))
    r = asyncio.run(operaciones.resolver(op, "s", _ctx(registro)))
    assert aplicadas == [{"n": 128}] and almacen.filas[op]["estado"] == "hecha" and "Archivado" in r.texto


def test_resolver_toma_el_lugar_de_la_peticion(registro, almacen):
    from rimay import operaciones

    lugares = []

    async def aplicar(_d, ctx):
        lugares.append((ctx.canal_id, ctx.tema))
        return "ok"

    @registro.orden("p_lugar", "prueba", "Dónde", escribe=True, aplicar=aplicar)
    async def _m(_a, _c):
        return registro.Confirmar("x", {})

    op = _pedir(registro, "/p_lugar", canal_id=4, tema="recibidos")
    asyncio.run(operaciones.resolver(op, "s", _ctx(registro)))   # el botón no trae el lugar
    assert lugares == [(4, "recibidos")]


def test_lo_que_no_cabe_en_json_no_se_registra(registro, almacen):
    from rimay import operaciones

    with pytest.raises(TypeError):
        asyncio.run(operaciones.pendiente("x", {"fecha": object()}, "r", _ctx(registro)))
    assert almacen.filas == {}


def test_registrar_rechazo_nunca_lanza(registro, monkeypatch):
    from rimay import operaciones

    async def roto(_v):
        raise RuntimeError("sin base")

    monkeypatch.setattr(operaciones, "_crear", roto)
    asyncio.run(operaciones.registrar_rechazo("x", "", "sin permiso", _ctx(registro)))
