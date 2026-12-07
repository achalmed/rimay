"""El registro completo de órdenes, con los once grupos de `ordenes_extra` cargados (2026-11-10): sus invariantes, lo
que pasa con un módulo apagado o de antes de la última actualización, la ayuda según quién pregunta y el formulario
guiado. Puras: sin base ni red; los contratos se simulan."""
import asyncio
import collections
import logging
import re

import pytest

EQUIPO = dict(cuenta="ana", usuario_id=7, rol="asesor")
NOMBRE_TELEGRAM = re.compile(r"[a-z0-9_]{1,32}")
# Un alias no va al menú «/»: además de lo que Telegram admite, puede llevar «ñ» («/mañana»), que se escribe a mano.
ALIAS_VALIDO = re.compile(r"[a-zñ0-9_]{1,32}")
# Las órdenes de administración se reconocen por su nombre o su descripción, además de su permiso.
ADMINISTRACION = ("operaciones",)
# Las que no se pueden barrer sin base: leen el chat o los temas guardados de Rimay.
CON_BASE = {"admin_topics", "buscar"}


def _ctx(ordenes, **extra):
    return ordenes.Contexto(**{**EQUIPO, **extra})


@pytest.fixture
def completo(registro):
    """El registro de producción, entero: el que arma `ordenes_extra.cargar()`."""
    return registro


def _origen_de_grupo(origen: str) -> bool:
    return origen.startswith("rimay.ordenes_extra.")


# --- invariantes del registro ------------------------------------------------------------------------------------------

def test_cada_nombre_y_alias_tiene_un_solo_dueno(completo):
    """Dos órdenes con el mismo nombre o alias: una gana en silencio (`buscar_orden` toma la primera)."""
    duenos = collections.defaultdict(list)
    for o in completo.REGISTRO:
        for n in (o.nombre, *o.alias):
            duenos[n].append(o.nombre)
    choques = {n: d for n, d in duenos.items() if len(d) > 1}
    assert not choques, f"nombres con más de un dueño: {choques}"


def test_ningun_grupo_reemplaza_a_otro_grupo(completo):
    """«La última gana» es para mejorar una orden de `ordenes_modulos`; que un grupo pise la orden de otro grupo (o una
    común del motor) es un choque: el primero pierde la suya sin enterarse."""
    pisadas = [(n, viejo, nuevo) for n, viejo, nuevo in completo.REEMPLAZOS if viejo != "rimay.ordenes_modulos"]
    assert not pisadas, f"órdenes reemplazadas por otro grupo: {pisadas}"


def test_las_ordenes_propias_de_telegram_no_se_pisan(completo):
    from rimay import telegram

    propias = {n.lstrip("/") for n in telegram.ORDENES_DE_TEMAS}
    usadas = {n for o in completo.REGISTRO for n in (o.nombre, *o.alias)}
    assert not propias & usadas, propias & usadas


def test_los_nombres_valen_para_telegram(completo):
    malos = [o.nombre for o in completo.REGISTRO if not NOMBRE_TELEGRAM.fullmatch(o.nombre)]
    assert not malos, malos
    malos = [(o.nombre, a) for o in completo.REGISTRO for a in o.alias if not ALIAS_VALIDO.fullmatch(a)]
    assert not malos, malos


def test_el_menu_de_telegram_cabe_entero(completo):
    """Telegram admite 100 órdenes en el menú «/»; `menu()` recortaría en silencio las que sobren."""
    visibles = [o for o in completo.REGISTRO if o.menu]
    assert len(visibles) <= 100, len(visibles)
    menu = completo.menu()
    assert all(3 <= len(x["description"]) <= 256 for x in menu)
    assert menu[-1]["command"] == "ayuda"


def test_el_menu_cabe_en_lo_que_telegram_acepta_y_reparte_entre_modulos(completo):
    """El 2026-11-10 Telegram rechazó con BOT_COMMANDS_TOO_MUCH un menú de 88 órdenes y 6 089 caracteres."""
    menu = completo.menu()
    assert sum(len(x["command"]) + len(x["description"]) for x in menu) <= completo.MENU_TOPE
    assert len(menu) <= 100
    nombres = {x["command"] for x in menu}
    con_menu = {o.modulo for o in completo.REGISTRO if o.menu}
    presentes = {o.modulo for o in completo.REGISTRO if o.nombre in nombres}
    assert con_menu == presentes, con_menu - presentes   # ningún módulo se queda sin órdenes en el menú
    assert {"ayuda", "comandos", "cancelar"} <= nombres


def test_toda_orden_que_escribe_tiene_su_aplicar(completo):
    for o in completo.REGISTRO:
        assert (o.escribe and callable(o.aplicar)) or (not o.escribe and o.aplicar is None), o.nombre
        assert o.permiso in completo.PERMISOS and o.modulo in completo.MODULOS and callable(o.manejar), o.nombre


def test_las_de_administracion_piden_administrador_y_no_van_al_menu(completo):
    for o in completo.REGISTRO:
        es_de_administracion = (o.nombre in ADMINISTRACION or o.descripcion.startswith("(Administración)")
                                or any(n.startswith("admin") for n in (o.nombre, *o.alias)))
        if es_de_administracion:
            assert o.permiso == "administrador", o.nombre
        if o.permiso == "administrador":
            assert not o.menu, f"/{o.nombre} es de administración: el menú «/» lo ve todo el grupo"


def test_los_temas_declarados_existen(completo):
    from rimay import chat

    desconocidos = [(o.nombre, t) for o in completo.REGISTRO for t in o.temas if t not in chat.ORDEN_TEMAS]
    assert not desconocidos, desconocidos


def test_las_frases_se_dejan_leer(completo):
    from rimay import intenciones

    for o in completo.REGISTRO:
        for frase in o.frases:
            if intenciones._es_expresion(frase):
                intenciones._expresion(frase)   # una expresión mal escrita no tumba la interpretación de las demás


# --- un módulo apagado o de antes: nunca una traza -------------------------------------------------------------------

class _Viejo:
    """Un contrato montado que no trae ninguna función: el de un módulo de antes de la última actualización."""

    def __getattr__(self, nombre):
        raise AttributeError(nombre)


def _barrer(registro, monkeypatch, opcional, ctx):
    import tiqsi.modulo

    monkeypatch.setattr(tiqsi.modulo, "opcional", opcional)
    malas = []
    for o in list(registro.REGISTRO):
        if o.nombre in CON_BASE:
            continue
        for args in dict.fromkeys(("", o.ejemplo)):
            texto = f"/{o.nombre} {args}".strip()
            r = asyncio.run(registro.atender(texto, ctx))
            if r is None or registro.GENERICO in r.texto or "('" in r.texto:
                malas.append((texto, None if r is None else r.texto[:120]))
    return malas


@pytest.mark.parametrize("rol", ["asesor", "administrador"])
def test_con_los_modulos_apagados_toda_orden_lo_dice(registro, almacen, monkeypatch, rol, caplog):
    """Ni una traza ni el error genérico; y el nombre del módulo es un texto (no una tupla de temas)."""
    with caplog.at_level(logging.CRITICAL):
        malas = _barrer(registro, monkeypatch, lambda _n: None, _ctx(registro, rol=rol))
    assert not malas, malas


def test_con_los_modulos_de_antes_toda_orden_responde(registro, almacen, monkeypatch, caplog):
    """Un contrato sin las funciones nuevas: la orden vuelve a su camino anterior o dice que llega con la próxima
    actualización; nunca el error genérico."""
    with caplog.at_level(logging.CRITICAL):
        malas = _barrer(registro, monkeypatch, lambda _n: _Viejo(), _ctx(registro, rol="administrador"))
    assert not malas, malas


def test_una_funcion_que_el_modulo_aun_no_trae(registro, almacen, monkeypatch):
    import tiqsi.modulo

    class _Antes:
        async def de_siempre(self):
            return "lo de siempre"

        def __getattr__(self, nombre):
            raise AttributeError(nombre)

    monkeypatch.setattr(tiqsi.modulo, "opcional", lambda n: _Antes() if n == "x.v1" else None)
    registro.modulo("prueba", "🧪", "Prueba", "Órdenes de prueba.")

    @registro.orden("p_directa", "prueba", "Llama a una función nueva sin mirar")
    async def _directa(_a, _c):
        return await registro.contrato("x.v1", "El módulo X").nueva()

    @registro.orden("p_mira", "prueba", "Mira si la tiene y si no, vuelve a lo de antes")
    async def _mira(_a, _c):
        c = registro.contrato("x.v1", "El módulo X")
        return await (c.nueva() if registro.tiene(c, "nueva") or hasattr(c, "nueva") else c.de_siempre())

    @registro.orden("p_nombra", "prueba", "Nombra lo que falta con más precisión")
    async def _nombra(_a, _c):
        return await registro.capacidad(registro.contrato("x.v1", "El módulo X"), "nueva", "La lista nueva de X")()

    ctx = _ctx(registro)
    t = asyncio.run(registro.responder("/p_directa", ctx))
    assert "El módulo X no está disponible todavía" in t and "próxima actualización" in t and "No se pudo" not in t
    assert asyncio.run(registro.responder("/p_mira", ctx)) == "lo de siempre"
    assert "La lista nueva de X no está disponible todavía" in asyncio.run(registro.responder("/p_nombra", ctx))
    # El contrato se ve igual que el original (sus funciones, su lista).
    c = registro.contrato("x.v1", "El módulo X")
    assert "de_siempre" in dir(c) and not hasattr(c, "nueva") and getattr(c, "nueva", None) is None
    with pytest.raises(AttributeError):
        c.nueva


def test_una_escritura_que_al_aplicar_no_encuentra_la_funcion(registro, almacen, monkeypatch):
    """Si entre la confirmación y el «sí» el módulo es otro (un reinicio con el de antes), la operación queda fallida
    con el aviso claro, no con una traza."""
    import tiqsi.modulo

    from rimay import operaciones

    monkeypatch.setattr(tiqsi.modulo, "opcional", lambda n: _Viejo() if n == "x.v1" else None)
    registro.modulo("prueba", "🧪", "Prueba", "Órdenes de prueba.")

    async def aplicar(_datos, _ctx):
        return await registro.contrato("x.v1", "El módulo X").crear()

    @registro.orden("p_crea", "prueba", "Crea algo", escribe=True, aplicar=aplicar, menu=False)
    async def _crea(args, _c):
        return registro.Confirmar(f"Crear {args}.", {"t": args})

    ctx = _ctx(registro)
    r = asyncio.run(registro.atender("/p_crea algo", ctx))
    r = asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert "próxima actualización" in r.texto and "No se hizo ningún cambio" in r.texto
    assert almacen.filas[1]["estado"] == "fallida"


def test_la_regla_vale_para_las_ordenes_de_antes(registro, monkeypatch):
    """Las de `ordenes_modulos` que se nombraban con una tupla de temas (`_MESA`, `_AGENDA`) dicen bien su módulo."""
    import tiqsi.modulo

    monkeypatch.setattr(tiqsi.modulo, "opcional", lambda _n: None)
    from rimay import ordenes_modulos

    assert isinstance(ordenes_modulos._MESA, str) and isinstance(ordenes_modulos._AGENDA, str)
    assert "La Mesa de Partes no está disponible" in asyncio.run(registro.responder("/vencimientos", _ctx(registro)))


# --- la ayuda según quién pregunta -------------------------------------------------------------------------------------

def test_la_ayuda_no_muestra_la_administracion_a_quien_no_administra(completo):
    asesor, admin = _ctx(completo), _ctx(completo, rol="administrador")
    for texto in ("/comandos", "/ayuda inicio", "/ayuda", "/ayuda ayuda"):
        t = asyncio.run(completo.responder(texto, asesor))
        assert "/admin_" not in t and "/operaciones" not in t and "/aviso " not in t, texto
    assert "/admin_usuarios" in asyncio.run(completo.responder("/comandos", admin))
    assert "/operaciones" in asyncio.run(completo.responder("/ayuda ayuda", admin))
    assert "/admin_" not in completo.bienvenida() and "/admin_" not in completo.no_entendi(asesor)
    # la cuenta de /comandos es la de lo que se le muestra
    total = int(re.search(r"(\d+) en total", asyncio.run(completo.responder("/comandos", asesor))).group(1))
    assert total == sum(1 for o in completo.REGISTRO if o.permiso != "administrador")


def test_un_canal_tematico_tiene_la_ayuda_de_su_clase(completo):
    """«comision:educacion», «pl:3», «sr:2»: la ayuda y las frases del tema fijo de su clase."""
    assert completo.tema_base("comision:educacion") == "comisiones" and completo.tema_base("pl:3") == "proyectos"
    assert completo.tema_base("agenda") == "agenda"
    t = asyncio.run(completo.responder("/ayuda", _ctx(completo, tema="comision:educacion")))
    assert "En este tema puede" in t and "/comisiones" in t


def test_sumar_alias_no_crea_un_segundo_dueno(registro):
    assert registro.sumar_alias("hoy", "hoy_mismo") and "hoy_mismo" in registro.buscar_orden("hoy").alias
    assert registro.sumar_alias("hoy", "manana", "pendientes") and registro.buscar_orden("manana").nombre == "manana"
    assert "manana" not in registro.buscar_orden("hoy").alias and "pendientes" not in registro.buscar_orden("hoy").alias
    assert registro.sumar_alias("hoy", quitar=("hoy_mismo",)) and "hoy_mismo" not in registro.buscar_orden("hoy").alias
    assert not registro.sumar_alias("no_existe", "x")


def test_el_motor_dice_con_que_nombre_se_pidio(registro):
    registro.modulo("prueba", "🧪", "Prueba", "Órdenes de prueba.")

    @registro.orden("p_variante", "prueba", "Una con alias", alias=("p_otra_forma",))
    async def _v(_a, ctx):
        return ctx.invocada

    assert asyncio.run(registro.responder("/p_otra_forma@qillqa_bot", _ctx(registro))) == "p_otra_forma"
    assert asyncio.run(registro.responder("/p_variante", _ctx(registro))) == "p_variante"


# --- el formulario guiado ------------------------------------------------------------------------------------------------

@pytest.fixture
def formulario(registro, almacen):
    """Una orden que escribe y pide su dato: sola, contesta qué falta; con el dato, prepara la confirmación."""
    from rimay import ordenes_formato as f

    registro.modulo("prueba", "🧪", "Prueba", "Órdenes de prueba.")
    hechas = []

    async def aplicar(datos, _ctx):
        hechas.append(datos)
        return f"✅ Tarea «{f.e(datos['titulo'])}» creada."

    @registro.orden("p_crear", "prueba", "Crea una tarea", ejemplo="Revisar el oficio", escribe=True, aplicar=aplicar,
                    menu=False)
    async def _crear(args, _c):
        if not args.strip():
            return f.uso("/p_crear", "Revisar el oficio", "Escriba lo que hay que hacer.")
        return registro.Confirmar(f"Crear la tarea «{f.e(args)}».", {"titulo": args})

    return hechas


def test_una_orden_sola_abre_un_formulario_y_la_respuesta_lo_completa(registro, formulario):
    from rimay import operaciones

    ctx = _ctx(registro, canal_id=3, tema="general")
    r = asyncio.run(registro.atender("/p_crear", ctx))
    assert "Falta un dato" in r.texto and "Responda a este mensaje" in r.texto and r.formulario and r.operacion is None
    registro.ubicar_formulario(r.formulario, "telegram", 555)
    # Una respuesta que no es un pedido (en modo estricto sería conversación) es, aquí, el dato.
    datos = "Revisar el oficio de la municipalidad para el lunes"
    assert registro.es_para_el_motor(datos, ctx, responde_al_bot=True, responde_a=555)
    assert not registro.es_para_el_motor(datos, ctx, responde_al_bot=True, responde_a=556)        # otro mensaje del bot
    assert not registro.es_para_el_motor(datos, _ctx(registro, cuenta="luis", usuario_id=8, canal_id=3),
                                         responde_al_bot=True, responde_a=555)                     # otra persona
    assert not registro.es_para_el_motor(datos, _ctx(registro, canal_id=4), responde_al_bot=True, responde_a=555)
    assert not registro.es_para_el_motor(datos, _ctx(registro, origen="web", canal_id=3), responde_a=555)
    r = asyncio.run(registro.atender(datos, ctx, responde_al_bot=True, responde_a=555))
    assert r.operacion and "Crear la tarea" in r.texto and formulario == []                 # el camino de siempre
    assert asyncio.run(registro.atender("otra cosa", ctx, responde_al_bot=True, responde_a=555)) is None   # se usó una vez
    asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert formulario == [{"titulo": datos}]


def test_el_formulario_se_reconoce_antes_de_resolver_la_cuenta(registro, formulario):
    """En Telegram, la primera mirada (antes de leer la cuenta de Qillqa) solo sabe el usuario vinculado."""
    r = asyncio.run(registro.atender("/p_crear", _ctx(registro, canal_id=3)))
    registro.ubicar_formulario(r.formulario, "telegram", 700)
    assert registro.es_para_el_motor("Llamar al gremio", registro.Contexto(cuenta="ana"), responde_al_bot=True, responde_a=700)
    assert not registro.es_para_el_motor("Llamar al gremio", registro.Contexto(cuenta="luis"), responde_al_bot=True,
                                         responde_a=700)


def test_el_formulario_vence_y_se_puede_desistir(registro, formulario, monkeypatch):
    web, ctx = _ctx(registro, origen="web", canal_id=3), _ctx(registro, canal_id=3)
    r = asyncio.run(registro.atender("/p_crear", web))
    registro.ubicar_formulario(r.formulario, "web", 41)
    r2 = asyncio.run(registro.atender("cancelar", web, responde_a=41))
    assert "no se preparó" in r2.texto and r2.operacion is None
    r = asyncio.run(registro.atender("/p_crear", ctx))
    registro.ubicar_formulario(r.formulario, "telegram", 42)
    monkeypatch.setattr(registro, "VENCE_FORMULARIO", 0.0)
    assert asyncio.run(registro.atender("Revisar", ctx, responde_al_bot=True, responde_a=42)) is None


def test_sin_permiso_o_con_el_dato_no_hay_formulario(registro, formulario):
    assert asyncio.run(registro.atender("/p_crear", _ctx(registro, rol="invitado"))).formulario is None
    assert asyncio.run(registro.atender("/p_crear", _ctx(registro, usuario_id=None))).formulario is None
    assert asyncio.run(registro.atender("/p_crear Revisar", _ctx(registro))).formulario is None
    assert asyncio.run(registro.atender("/hoy", _ctx(registro))).formulario is None   # una consulta no lo abre


def test_las_ordenes_de_los_grupos_que_escriben_abren_formulario(completo, almacen, monkeypatch):
    import tiqsi.modulo

    class _Algo:
        def __getattr__(self, _n):
            async def fn(*_a, **_k):
                return []
            return fn

    monkeypatch.setattr(tiqsi.modulo, "opcional", lambda _n: _Algo())
    for nombre in ("nueva_tarea", "solicitar_reunion", "asignar_recibido"):
        r = asyncio.run(completo.atender(f"/{nombre}", _ctx(completo)))
        assert r.formulario and "Falta un dato" in r.texto and "Responda a este mensaje" in r.texto, nombre


def test_la_ayuda_de_los_modulos_nuevos_por_sus_palabras(completo):
    asesor = _ctx(completo)
    for palabra, nombre in (("atencion", "REPRESENTACIÓN"), ("denuncias", "REPRESENTACIÓN"), ("presupuesto", "PRESUPUESTO Y DATOS"),
                            ("tools", "HERRAMIENTAS"), ("equipo", "EQUIPO Y QILLQA"), ("noticias", "PRENSA Y MEDIOS")):
        t = asyncio.run(completo.responder(f"/ayuda {palabra}", asesor))
        assert f"<b>{nombre}</b>" in t, palabra
    # cada alias de módulo lleva a un módulo que existe
    assert all(clave in completo.MODULOS for clave in completo.ALIAS_MODULO.values())


def test_start_desde_un_enlace_da_la_bienvenida(completo, monkeypatch):
    import tiqsi.modulo

    monkeypatch.setattr(tiqsi.modulo, "opcional", lambda _n: None)
    assert "¡Bienvenido!" in asyncio.run(completo.responder("/start abc123", _ctx(completo)))
    assert "No entendí" in asyncio.run(completo.responder("/inicio de la sesión", _ctx(completo)))
