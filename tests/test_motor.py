"""El motor de órdenes (2026-11-10, `rimay/ordenes.py`): registro, permisos, errores, confirmación y órdenes comunes.
Puras: sin base ni red; las operaciones van a un almacén en memoria (`conftest.py`)."""
import asyncio
import logging
import re

import pytest

EQUIPO = dict(cuenta="ana", usuario_id=7, rol="asesor")


def _ctx(ordenes, **extra):
    return ordenes.Contexto(**{**EQUIPO, **extra})


def _llano(html):
    return re.sub(r"<[^>]+>", "", html)


def test_el_contexto_sabe_quien_escribe(registro):
    C = registro.Contexto
    assert C(usuario_id=7, rol="asesor").puede_escribir() and not C(usuario_id=7, rol="asesor").es_admin
    assert C(usuario_id=1, rol="administrador").es_admin
    assert not C(usuario_id=7, rol="invitado").puede_escribir()
    assert not C(usuario_id=None, rol="asesor").puede_escribir() and not C(usuario_id=7, rol="").puede_escribir()


def test_la_ultima_gana_y_conserva_su_lugar(registro):
    registro.modulo("prueba", "🧪", "Prueba", "Órdenes de prueba.")

    @registro.orden("p_uno", "prueba", "Primera", temas=("consultas",), frases=("uno",))
    async def _uno(_a, _c):
        return "uno viejo"

    @registro.orden("p_dos", "prueba", "Segunda")
    async def _dos(_a, _c):
        return "dos"

    lugar = [o.nombre for o in registro.REGISTRO].index("p_uno")

    @registro.orden("p_uno", "prueba", "Primera, mejorada")
    async def _uno_nuevo(_a, _c):
        return "uno nuevo"

    nombres = [o.nombre for o in registro.REGISTRO]
    assert nombres.count("p_uno") == 1 and nombres.index("p_uno") == lugar
    o = registro.buscar_orden("p_uno")
    assert o.descripcion == "Primera, mejorada" and o.temas == ("consultas",) and o.frases == ("uno",)   # lo no declarado se hereda
    assert asyncio.run(registro.responder("/p_uno", _ctx(registro))) == "uno nuevo"


def test_una_orden_que_escribe_necesita_aplicar_y_un_permiso_conocido(registro):
    with pytest.raises(ValueError):
        registro.orden("p_mal", "prueba", "Sin aplicar", escribe=True)
    with pytest.raises(ValueError):
        registro.orden("p_mal", "prueba", "Permiso raro", permiso="todos")


def test_conversacion_y_ordenes_desconocidas_no_son_para_el_bot(registro):
    ctx = _ctx(registro, tema="general")
    assert asyncio.run(registro.atender("hola equipo, ¿hay reunión hoy?", ctx)) is None
    assert asyncio.run(registro.atender("/no_existe_esta", ctx)) is None
    assert asyncio.run(registro.atender("   ", ctx)) is None
    assert not registro.es_para_el_motor("hoy hay pleno", ctx)
    assert registro.es_para_el_motor("/ayuda", ctx)


def test_respuesta_con_botones_y_adjuntos_dentro_de_sus_topes(registro):
    @registro.orden("p_botones", "prueba", "Con botones")
    async def _b(_a, _c):
        return registro.Respuesta("<b>Hola</b>", botones=[registro.Boton(f"B{i}", f"/recibido {i}") for i in range(12)]
                                  + [registro.Boton("", "/x")],
                                  adjuntos=[registro.Adjunto(f"a{i}.csv", contenido=b"x") for i in range(7)])

    r = asyncio.run(registro.atender("/p_botones", _ctx(registro)))
    assert len(r.botones) == registro.MAX_BOTONES and all(b.etiqueta for b in r.botones)
    assert len(r.adjuntos) == registro.MAX_ADJUNTOS and r.operacion is None
    # `responder` sigue dando solo el texto
    assert asyncio.run(registro.responder("/p_botones", _ctx(registro))) == "<b>Hola</b>"


def test_los_rechazos_del_modulo_se_leen_y_lo_demas_es_un_error_generico(registro, almacen, caplog):
    @registro.orden("p_valor", "prueba", "ValueError")
    async def _v(_a, _c):
        raise ValueError("Ese recibido ya está archivado.")

    @registro.orden("p_permiso", "prueba", "PermissionError")
    async def _p(_a, _c):
        raise PermissionError("No puede ver ese documento.")

    @registro.orden("p_ausente", "prueba", "Módulo apagado")
    async def _m(_a, _c):
        raise registro.ModuloAusente("Mesa de Partes")

    @registro.orden("p_roto", "prueba", "Se rompe")
    async def _r(_a, _c):
        raise KeyError("dato-secreto")

    ctx = _ctx(registro)
    assert "Ese recibido ya está archivado." in asyncio.run(registro.responder("/p_valor", ctx))
    assert "No puede ver ese documento." in asyncio.run(registro.responder("/p_permiso", ctx))
    assert "Mesa de Partes no está disponible" in asyncio.run(registro.responder("/p_ausente", ctx))
    with caplog.at_level(logging.ERROR, logger="qillqa.telegram"):
        texto = asyncio.run(registro.responder("/p_roto 123", ctx))
    assert texto == registro.f.error(registro.GENERICO) and "Traceback" in caplog.text
    assert "dato-secreto" not in texto


def test_los_permisos_se_miran_antes_de_manejar(registro, almacen):
    corridas = []

    @registro.orden("p_admin", "prueba", "Solo administración", permiso="administrador")
    async def _a(_a, _c):
        corridas.append("admin")
        return "hecho"

    @registro.orden("p_lectura", "prueba", "Lectura")
    async def _l(_a, _c):
        corridas.append("lectura")
        return "leído"

    assert "Sin permiso" in asyncio.run(registro.responder("/p_admin", _ctx(registro)))
    assert "Sin permiso" in asyncio.run(registro.responder("/p_lectura", _ctx(registro, rol="invitado")))
    assert corridas == []
    assert asyncio.run(registro.responder("/p_admin", _ctx(registro, rol="administrador"))) == "hecho"
    # el intento sin permiso de una orden de administración queda en la auditoría
    assert [(f["orden"], f["estado"]) for f in almacen.filas.values()] == [("p_admin", "rechazada")]


def test_una_orden_que_escribe_pide_confirmacion_y_no_escribe(registro, almacen):
    aplicadas = []

    async def aplicar(datos, ctx):
        aplicadas.append(datos)
        return "✅ Asignado."

    @registro.orden("p_asignar", "prueba", "Asigna un recibido", escribe=True, aplicar=aplicar, menu=False)
    async def _asignar(args, _ctx):
        if not args:
            return registro.f.uso("/p_asignar", "128 ana", "Diga el número y la persona.")
        n, _, persona = args.partition(" ")
        return registro.Confirmar(f"Asignar el recibido <b>{n}</b> a {persona}.", {"numero": int(n), "persona": persona})

    ctx = _ctx(registro, origen="web", canal_id=4, tema="recibidos")
    r = asyncio.run(registro.atender("/p_asignar 128 luis", ctx))
    assert r.operacion == 1 and "Confirme el cambio" in r.texto and "128" in r.texto and aplicadas == []
    fila = almacen.filas[1]
    assert fila["estado"] == "pendiente" and fila["datos"] == {"numero": 128, "persona": "luis"}
    assert (fila["usuario_id"], fila["cuenta"], fila["origen"], fila["canal_id"], fila["tema"]) == (7, "ana", "web", 4, "recibidos")
    assert fila["argumentos"] == "128 luis"
    # sin datos: dice cómo se usa, sin operación
    assert asyncio.run(registro.atender("/p_asignar", ctx)).operacion is None
    # sin cuenta resuelta no se prepara ningún cambio, pero queda la constancia
    r = asyncio.run(registro.atender("/p_asignar 5 luis", _ctx(registro, usuario_id=None)))
    assert r.operacion is None and "Sin permiso" in r.texto and almacen.filas[2]["estado"] == "rechazada"


def test_una_lectura_que_devuelve_confirmar_es_un_error(registro, almacen):
    @registro.orden("p_trampa", "prueba", "Lectura que pide confirmar")
    async def _t(_a, _c):
        return registro.Confirmar("nada", {})

    assert asyncio.run(registro.atender("/p_trampa", _ctx(registro))).operacion is None
    assert almacen.filas == {}


def test_ayuda_del_tema_pone_primero_lo_de_casa(registro):
    @registro.orden("p_casa", "prueba", "Lo de este tema", temas=("tema-de-prueba",))
    async def _c(_a, _c2):
        return ""

    texto = asyncio.run(registro.responder("/ayuda", _ctx(registro, tema="tema-de-prueba")))
    # 2026-11-10 (Edison): solo lo del tema; lo de los demás temas está en la ayuda de cada uno.
    assert "En este tema puede" in texto and "/p_casa" in texto and "Y en cualquier tema" not in texto and "/pendientes" not in texto
    # fuera de un tema con órdenes propias, la bienvenida de siempre
    assert asyncio.run(registro.responder("/ayuda", _ctx(registro))) == registro.bienvenida()
    # la de un módulo, como antes
    assert "MESA DE PARTES" in asyncio.run(registro.responder("/ayuda mesa", _ctx(registro)))


def test_comandos_lista_todo_y_marca_lo_que_escribe(registro):
    registro.modulo("prueba", "🧪", "Prueba", "Órdenes de prueba.")

    async def aplicar(_d, _c):
        return "ok"

    @registro.orden("p_cambia", "prueba", "Cambia algo", escribe=True, aplicar=aplicar)
    async def _c(_a, _c2):
        return registro.Confirmar("x", {})

    texto = asyncio.run(registro.responder("/comandos", _ctx(registro)))
    # 2026-11-10 (Edison): sin la marca ✍️; las que hacen un cambio van bajo «Gestionar (pide confirmación)».
    assert "Gestionar (pide confirmación)</i>\n/p_cambia · Cambia algo" in texto and "✍️" not in texto
    assert "/recibido" in texto and "/hoy" in texto


def test_buscar_reparte_a_los_buscadores_y_agrupa(registro, monkeypatch):
    registro.BUSCADORES.clear()
    monkeypatch.setattr(registro, "ESPERA_BUSCADOR", 0.05)

    @registro.buscador("Recibidos", "mesa")
    async def _r(q, _c):
        return [(f"N.º 128 · {q}", "/recibido 128"), ("N.º 130", "/recibido 130")]

    @registro.buscador("Lento", "agenda")
    async def _lento(_q, _c):
        await asyncio.sleep(1)
        return [("nunca", "")]

    @registro.buscador("Roto", "documentos")
    async def _roto(_q, _c):
        raise RuntimeError("se cayó")

    @registro.buscador("Apagado", "legislativo")
    async def _apagado(_q, _c):
        raise registro.ModuloAusente("Legislativo")

    r = asyncio.run(registro.buscar_en_todo("agua", _ctx(registro)))
    texto = _llano(r.texto)
    assert "2 resultados" in texto and "Recibidos" in texto and "N.º 128 · agua" in texto
    assert "Lento" not in texto and "Roto" not in texto
    assert [b.orden for b in r.botones] == ["/recibido 128", "/recibido 130"]
    assert "Escriba qué busca" in _llano(asyncio.run(registro.buscar_en_todo("a", _ctx(registro))).texto)

    registro.BUSCADORES.clear()
    assert "Nada con ese texto" in _llano(asyncio.run(registro.buscar_en_todo("agua", _ctx(registro))).texto)


def test_buscar_es_una_orden_y_el_chat_un_buscador_mas(registro):
    assert registro.buscar_orden("buscar") is not None
    assert "Chat" in [b[0] for b in registro.BUSCADORES]


def test_cancelar_y_operaciones(registro, almacen):
    async def aplicar(_d, _c):
        return "ok"

    @registro.orden("p_algo", "prueba", "Algo", escribe=True, aplicar=aplicar)
    async def _a(_a2, _c):
        return registro.Confirmar("Hacer algo.", {"x": 1})

    ctx = _ctx(registro)
    assert "No tiene nada pendiente" in asyncio.run(registro.responder("/cancelar", ctx))
    asyncio.run(registro.atender("/p_algo", ctx))
    r = asyncio.run(registro.atender("/cancelar", ctx))
    assert r.cerradas == [1] and almacen.filas[1]["estado"] == "cancelada"
    # /operaciones: solo administración, con lo hecho y quién
    assert "Sin permiso" in asyncio.run(registro.responder("/operaciones", ctx))
    texto = _llano(asyncio.run(registro.responder("/operaciones", _ctx(registro, rol="administrador"))))
    assert "/p_algo · cancelada · ana" in texto


def test_las_respuestas_no_llevan_sangria_salvo_las_tablas():
    """2026-11-10 (Edison): cada renglón alineado a la izquierda; las tablas de <pre> quedan como están."""
    from rimay import ordenes, ordenes_formato as f

    r = ordenes.Respuesta("1. <b>Uno</b>\n    <i>detalle</i>\n      📍 lugar\n" + f.tabla([("📚", "Series", 13914)]))
    assert "\n<i>detalle</i>\n📍 lugar\n" in r.texto and "<pre>" in r.texto and "📚 Series" in r.texto


def test_comandos_solo_en_novedades_y_tutoriales(registro):
    fuera = asyncio.run(registro.responder("/comandos", _ctx(registro, tema="agenda")))
    assert "Novedades y tutoriales" in fuera and "TODAS LAS ÓRDENES" not in fuera
    assert "TODAS LAS ÓRDENES" in asyncio.run(registro.responder("/comandos", _ctx(registro, tema="qillqa-novedades")))
    assert "TODAS LAS ÓRDENES" in asyncio.run(registro.responder("/comandos", _ctx(registro)))   # chat privado


def test_cancelar_dice_que_cancela_todo():
    """`/cancelar` dice que cancela TODO lo pendiente de la persona, en cualquier tema (2026-11-12)."""
    from rimay import ordenes as o

    assert o.texto_de_cancelar(0, 0, 0) == "No tiene nada pendiente de confirmar en ningún tema."
    assert o.texto_de_cancelar(1, 0, 0) == ("Se canceló todo lo suyo pendiente de confirmar, en todos los temas: 1 operación."
                                            " No se hizo ningún cambio.")
    t = o.texto_de_cancelar(3, 2, 1)
    assert "3 operaciones y 1 formulario a medio llenar" in t and "2 operaciones ya habían vencido" in t
    assert o.texto_de_cancelar(0, 1, 0).startswith("No quedaba nada por cancelar. 1 operación ya había vencido.")


def test_una_orden_desconocida_tiene_respuesta(registro):
    """«/firmr» no existe: se dice, con las parecidas (2026-11-12)."""
    @registro.orden("p_firmar", "prueba", "Firmar de prueba")
    async def _f(_a, _c):
        return "ok"

    assert registro.orden_desconocida("/p_firmr 32") == "p_firmr"
    assert registro.orden_desconocida("/p_firmar 32") is None
    assert registro.orden_desconocida("/home/ana/x.pdf") is None and registro.orden_desconocida("/") is None
    texto = registro.respuesta_a_desconocida("p_firmr")
    assert texto.startswith("No conozco la orden /p_firmr.") and "/p_firmar" in texto and texto.endswith("/ayuda.")


def test_los_botones_de_buscar_y_de_grafico_se_leen():
    """«/recibido 32» → «Recibido N.º 32»; dos indicadores con el mismo nombre se distinguen (2026-11-12)."""
    from rimay import ordenes as o
    from rimay.ordenes_extra import datos

    assert o.etiqueta_de_abrir("/recibido 32") == "Recibido N.º 32"
    assert o.etiqueta_de_abrir("/documento #32") == "Documento N.º 32"
    assert o.etiqueta_de_abrir("/ficha_persona ana") == "Ficha persona ana"
    assert len(o.etiqueta_de_abrir("/documento " + "x" * 60)) <= o.MAX_ETIQUETA
    items = [{"clave": "pbi_c", "nombre": "PBI a precios constantes", "tema_titulo": "Cuentas nacionales"},
             {"clave": "pbi_c2", "nombre": "PBI a precios constantes", "tema_titulo": "Producción regional"},
             {"clave": "pob", "nombre": "Población"}]
    a, b, c = datos.etiquetas_distintas(items)
    assert a != b and c == "Población" and all(len(x) <= 24 for x in (a, b))
    assert "Cuentas" in a and "Producción" in b
    # Sin tema que los distinga, la clave.
    a, b = datos.etiquetas_distintas([{"clave": "k1", "nombre": "Igual"}, {"clave": "k2", "nombre": "Igual"}])
    assert a == "Igual · k1" and b == "Igual · k2"


def test_una_confirmacion_vencida_pierde_sus_botones(monkeypatch):
    """Al vencer, «Confirmar» y «Cancelar» salen del mensaje (2026-11-12)."""
    from rimay import operaciones

    quitados = []

    async def vencer(_antes):
        return [4, 9]

    async def quitar(i):
        quitados.append(i)

    monkeypatch.setattr(operaciones, "_vencer", vencer)
    monkeypatch.setattr(operaciones, "quitar_botones", quitar)
    assert asyncio.run(operaciones.vencer_y_limpiar()) == [4, 9] and quitados == [4, 9]


def test_una_etapa_nueva_del_modulo_se_entiende():
    """Las etapas que da Inteligencia Legislativa también valen escritas tal cual (2026-11-12)."""
    from rimay.ordenes_extra import legislativo as lg

    assert lg._etapa_y_texto("en comision agua") == ("En comisión", "agua")
    assert lg._etapa_y_texto("observado por el ejecutivo agua", ("Presentado", "Observado por el Ejecutivo")) == \
        ("Observado por el Ejecutivo", "agua")
    assert lg._etapa_y_texto("observado por el ejecutivo agua") == ("", "observado por el ejecutivo agua")
