"""Las órdenes globales y la administración del asistente (2026-11-10, `rimay/ordenes_extra/general.py`): puras, sin
base ni red; los contratos se simulan sustituyendo `tiqsi.modulo.opcional`. Los datos son inventados."""
import asyncio
import importlib
import re
from types import SimpleNamespace

import pytest
import tiqsi.modulo


class _Async:
    """Un contrato simulado: cada atributo es una función async que devuelve lo dado (o lo que calcule, si es función)."""

    def __init__(self, **respuestas):
        self.respuestas, self.llamadas = respuestas, []

    def __getattr__(self, nombre):
        if nombre not in self.respuestas:
            raise AttributeError(nombre)

        async def fn(*a, **k):
            self.llamadas.append((nombre, a, k))
            r = self.respuestas[nombre]
            return r(*a, **k) if callable(r) else r
        return fn


_ANA = {"id": 7, "usuario": "ana", "nombre": "Ana Prueba", "nombre_completo": "Ana Prueba", "cargo": "",
        "cargo_vigente": "Asesora", "rol": "asesor", "activo": True, "es_administrador": False, "puede_escribir": True,
        "es_invitado": False, "dni": "00000000"}
_LUIS = {"id": 9, "usuario": "luis", "nombre": "Luis Ejemplo", "cargo_vigente": "Técnico", "rol": "administrador",
         "activo": True, "es_administrador": True, "puede_escribir": True, "es_invitado": False, "dni": "11111111"}
_EVA = {"id": 11, "usuario": "eva", "nombre": "Eva Muestra", "cargo_vigente": "", "rol": "invitado", "activo": False,
        "es_administrador": False, "puede_escribir": False, "es_invitado": True, "dni": "22222222"}


def _identidad(*cuentas):
    por_id = {c["id"]: c for c in cuentas}
    return _Async(cuenta=lambda i: por_id.get(i), cuentas=list(cuentas),
                  por_usuario=lambda u: next((c for c in cuentas if c["usuario"] == u.strip().lower()), None))


def _grupo(monkeypatch, **contratos):
    """Monta los contratos dados (clave con «_» en lugar de «.») y vuelve a cargar el grupo en el registro de la prueba."""
    por_nombre = {k.replace("_v", ".v"): v for k, v in contratos.items()}
    monkeypatch.setattr(tiqsi.modulo, "opcional", lambda nombre: por_nombre.get(nombre))
    importlib.reload(importlib.import_module("rimay.ordenes_extra.general"))


def _ctx(registro, **k):
    datos = {"cuenta": "ana", "usuario_id": 7, "rol": "asesor"}
    datos.update(k)
    return registro.Contexto(**datos)


def _corre(registro, texto, ctx):
    return asyncio.run(registro.atender(texto, ctx))


def _llano(html):
    return re.sub(r"<[^>]+>", "", html)


@pytest.fixture
def telegram_apagado(monkeypatch):
    from rimay.config import config

    for clave in ("telegram_token", "telegram_chat", "telegram_cuentas", "telegram_usuario", "qillqa_url_publica"):
        monkeypatch.setattr(config, clave, "")
    return config


# --- el registro --------------------------------------------------------------------------------------------------------

def test_nombres_validos_pocas_en_el_menu_y_sin_pisar_las_de_telegram(registro, monkeypatch):
    _grupo(monkeypatch)
    from rimay import telegram as tg

    propias = [o for o in registro.REGISTRO if o.modulo == "inicio"]
    assert {o.nombre for o in propias} >= {"start", "perfil", "permisos", "estado", "version", "menu", "resumen", "abrir",
                                           "admin_estado", "admin_usuarios", "admin_usuario", "admin_topics"}
    assert all(re.fullmatch(r"[a-z0-9_]{1,32}", n) for o in propias for n in (o.nombre, *o.alias))
    assert sum(1 for o in propias if o.menu) <= 8
    assert not any(o.escribe for o in propias)                     # este grupo solo lee
    assert all(not o.menu and o.permiso == "administrador" for o in propias if o.nombre.startswith("admin_"))
    # /vincular, /fusionar y /temas son de los temas de Telegram: ninguna orden ni alias del motor se llama así
    todos = {n for o in registro.REGISTRO for n in (o.nombre, *o.alias)}
    assert not todos & {x.lstrip("/") for x in tg.ORDENES_DE_TEMAS}
    # una orden pública por capacidad: los nombres del catálogo son alias
    assert registro.buscar_orden("consultar").nombre == "buscar"
    assert registro.buscar_orden("admin_auditoria").nombre == "operaciones"
    assert registro.buscar_orden("sesion").nombre == "perfil"
    assert registro.buscar_orden("admin_permisos").nombre == "admin_usuario"
    assert registro.buscar_orden("topic_config").nombre == "admin_topics"
    assert registro.buscar_orden("start").nombre == "start" and registro.buscar_orden("inicio").nombre == "start"
    assert "start" not in registro.buscar_orden("ayuda").alias and "help" in registro.buscar_orden("ayuda").alias


# --- /start, /perfil, /permisos -------------------------------------------------------------------------------------

def test_start_da_la_bienvenida_y_dice_con_que_cuenta(registro, monkeypatch, telegram_apagado):
    _grupo(monkeypatch, identidad_v1=_identidad(_ANA))
    r = _corre(registro, "/start", _ctx(registro))
    assert r.texto.startswith("🏛️ <b>QILLQA · ASISTENTE DE LA ENTIDAD</b>") and "¡Bienvenido!" in r.texto
    assert "Usted entra como <b>Ana Prueba</b> · Asesor" in r.texto and "gestionar desde el chat" in r.texto
    assert "/menu" in [b.orden for b in r.botones] and len(r.texto) < 4000
    sin = _corre(registro, "/start", _ctx(registro, cuenta=None, usuario_id=None, rol=""))
    assert "aún no está vinculado" in sin.texto and "Usted entra como" not in sin.texto
    assert _corre(registro, "/inicio", _ctx(registro)).texto.startswith("🏛️")


def test_perfil_muestra_la_cuenta_sin_el_dni(registro, monkeypatch):
    _grupo(monkeypatch, identidad_v1=_identidad(_ANA))
    t = _corre(registro, "/perfil", _ctx(registro)).texto
    assert "Ana Prueba" in t and "Asesora" in t and "Asesor" in t and "00000000" not in t
    assert "✅ <b>Consultar</b>" in t and "✅ <b>Gestionar con confirmación</b>" in t and "🔒 <b>Administrar" in t
    # sin el contrato de cuentas, lo que sabe el asistente, sin fallar
    _grupo(monkeypatch)
    t = _corre(registro, "/perfil", _ctx(registro)).texto
    assert "ana" in t and "no respondieron" in t
    # sin cuenta resuelta: puede consultar, no gestionar
    t = _corre(registro, "/sesion", _ctx(registro, cuenta=None, usuario_id=None, rol="")).texto
    assert "aún no está vinculado" in t and "🔒 <b>Gestionar con confirmación</b>" in t


def test_permisos_con_las_reglas_del_motor(registro, monkeypatch):
    _grupo(monkeypatch, identidad_v1=_identidad(_ANA, _LUIS))

    async def _aplicar(_d, _c):
        return "hecho"

    @registro.orden("prueba_escribe", "inicio", "Una orden de prueba que escribe", escribe=True, aplicar=_aplicar, menu=False)
    async def _escribe(_a, _c):
        return "x"

    asesor = _llano(_corre(registro, "/permisos", _ctx(registro)).texto)
    assert "Con confirmación" in asesor and "Nunca desde el chat" in asesor and "firmar, numerar" in asesor
    admin = _corre(registro, "/permisos", _ctx(registro, cuenta="luis", usuario_id=9, rol="administrador")).texto
    assert "✅ <b>Administrar el asistente</b>" in admin
    n_admin = int(re.search(r"De administración\s+(\d+)", _llano(admin)).group(1))
    n_asesor = int(re.search(r"De administración\s+(\d+)", asesor).group(1))
    assert n_admin >= 5 and n_asesor == 0
    sin = _llano(_corre(registro, "/permisos", _ctx(registro, cuenta=None, usuario_id=None, rol="")).texto)
    assert int(re.search(r"Con confirmación\s+(\d+)", sin).group(1)) == 0


# --- /estado y /version ---------------------------------------------------------------------------------------------

def test_estado_dice_que_modulos_hay_sin_secretos(registro, monkeypatch, telegram_apagado):
    _grupo(monkeypatch, recibidos_v1=object(), agenda_v1=object(), identidad_v1=_identidad(_ANA))
    t = _corre(registro, "/estado", _ctx(registro, tema="agenda")).texto
    assert "Telegram:</b> apagado" in t and "tema <code>agenda</code>" in t
    disponibles = t.split("Módulos disponibles (3)")[1].split("No disponibles")[0]
    assert "Mesa de Partes" in disponibles and "Agenda" in disponibles and "Cuentas" in disponibles
    assert "Gestión documental" in t.split("No disponibles")[1]
    telegram_apagado.telegram_token = "123:secreto-de-prueba"
    telegram_apagado.telegram_chat = "-1001"
    t = _corre(registro, "/estado", _ctx(registro)).texto
    assert "configurado (envía avisos y lee el grupo)" in t and "secreto" not in t and "-1001" not in t


def test_version_de_qillqa_y_del_chat(registro, monkeypatch):
    plataforma = _Async(version={"version": "9.9.9", "commit": "abcdef0123456", "fecha_commit": "2026-11-09T15:00:00+00:00",
                                 "arranque": "2026-11-10T13:00:00+00:00"})
    _grupo(monkeypatch, plataforma_v1=plataforma)
    t = _corre(registro, "/version", _ctx(registro)).texto
    assert "9.9.9" in t and "abcdef0" in t and "abcdef01" not in t and "10/11/2026, 08:00 h" in t and "Chat (Rimay)" in t
    _grupo(monkeypatch, plataforma_v1=_Async())          # una superficie sin `version`
    assert "no está disponible" in _corre(registro, "/version", _ctx(registro)).texto


# --- /menu ----------------------------------------------------------------------------------------------------------

def test_menu_del_tema_con_botones(registro, monkeypatch):
    _grupo(monkeypatch)
    r = _corre(registro, "/menu", _ctx(registro, tema="agenda"))
    assert "<i>agenda</i>" in r.texto and "/hoy" in r.texto and 0 < len(r.botones) <= 8
    for b in r.botones:      # en un botón, solo lo que se consulta de un toque: sin dato y sin cambios
        o = registro.buscar_orden(b.orden)
        assert o is not None and not o.ejemplo and not o.escribe and "agenda" in o.temas, b.orden
    con_dato = [o for o in registro.del_tema("agenda") if o.ejemplo and not o.escribe]
    assert con_dato and all(f"/{o.nombre} " in r.texto for o in con_dato)
    r = _corre(registro, "/menu recibidos", _ctx(registro, tema="agenda"))
    assert "/pendientes" in [b.orden for b in r.botones] and "/hoy" not in [b.orden for b in r.botones]
    assert "No conozco el tema" in _corre(registro, "/menu cocina", _ctx(registro)).texto
    fuera = _corre(registro, "/menu", _ctx(registro))
    assert "Lo más consultado" in fuera.texto and "/resumen" in [b.orden for b in fuera.botones]


# --- /resumen -------------------------------------------------------------------------------------------------------

def _partes(registro, **manejadores):
    """Sustituye, en el registro de la prueba, las órdenes que el resumen reúne: así se prueba cómo las junta, sin depender
    de los contratos que cada grupo use por dentro (las órdenes de cada grupo tienen sus propias pruebas)."""
    for nombre, (modulo_, fn) in manejadores.items():
        registro.orden(nombre, modulo_, f"Prueba de /{nombre}", menu=False)(fn)


def _texto(t):
    async def fn(_a, _c):
        return t
    return fn


def test_resumen_reune_las_ordenes_de_siempre(registro, monkeypatch):
    _grupo(monkeypatch)
    vistos = []

    async def hoy(args, ctx):
        vistos.append((args, ctx.usuario_id))
        return "🗓️ <b>AGENDA DE HOY</b>\nReunión de prueba"

    async def vencidas(_a, _c):     # pide un dato: no entra, y se prueba la siguiente candidata
        from rimay import ordenes_formato as f

        return f.uso("/vencidas", "@ana", "Diga de quién.")

    _partes(registro, hoy=("agenda", hoy), pendientes=("mesa", _texto("📥 <b>MESA DE PARTES · POR ATENDER</b>")),
            porfirmar=("documentos", _texto("🔢 <b>DOCUMENTOS POR FIRMAR</b>\nOFICIO 1-2026")),
            vencidas=("tareas", vencidas), tareas=("tareas", _texto("📋 <b>TAREAS DEL EQUIPO</b>\nRevisar respuesta")))
    r = _corre(registro, "/resumen", _ctx(registro))
    t = r.texto
    assert t.startswith("🗞️ <b>RESUMEN DEL DÍA</b>") and vistos == [("", 7)]
    for parte in ("AGENDA DE HOY", "MESA DE PARTES · POR ATENDER", "DOCUMENTOS POR FIRMAR", "OFICIO 1-2026",
                  "TAREAS DEL EQUIPO", "Revisar respuesta"):
        assert parte in t, parte
    assert "Falta un dato" not in t
    assert t.index("AGENDA") < t.index("MESA DE PARTES") < t.index("DOCUMENTOS") < t.index("TAREAS")
    assert {"/semana", "/vencimientos", "/documentos", "/mistareas"} <= {b.orden for b in r.botones}
    # dentro de un tema de la Mesa de Partes, lo suyo primero
    t = _corre(registro, "/resumen", _ctx(registro, seccion="Mesa de Partes")).texto
    assert t.index("MESA DE PARTES") < t.index("AGENDA DE HOY")
    # una sección sola, también dicha con palabras
    t = _corre(registro, "/resumen agenda", _ctx(registro)).texto
    assert "AGENDA DE HOY" in t and "MESA DE PARTES" not in t
    assert "MESA DE PARTES" in _corre(registro, "/resumen de la mesa", _ctx(registro)).texto
    # las palabras de tiempo y de relleno no son una sección: con ellas va el resumen entero, sin «Falta un dato»
    for pedido in ("/resumen de hoy", "/resumen del día", "/resumen hoy", "/resumen de la entidad"):
        t = _corre(registro, pedido, _ctx(registro)).texto
        assert "Falta un dato" not in t and "AGENDA DE HOY" in t and "TAREAS DEL EQUIPO" in t, pedido
    t = _corre(registro, "/resumen de la agenda de hoy", _ctx(registro)).texto
    assert "AGENDA DE HOY" in t and "MESA DE PARTES" not in t
    # lo que no es una sección lo dice, con los resúmenes que sí hay como botones
    r = _corre(registro, "/resumen cocina", _ctx(registro))
    assert "Falta un dato" not in r.texto and "No tiene una parte «cocina»" in r.texto
    assert {"/resumen", "/resumen agenda", "/resumen mesa"} <= {b.orden for b in r.botones}


def test_resumen_con_un_modulo_apagado_sigue_sin_traza(registro, monkeypatch):
    _grupo(monkeypatch)

    async def apagado(_a, _c):
        raise registro.ModuloAusente("La Mesa de Partes")

    async def roto(_a, _c):
        return 1 / 0

    _partes(registro, hoy=("agenda", _texto("🗓️ <b>AGENDA DE HOY</b>")), pendientes=("mesa", apagado),
            porfirmar=("documentos", roto), vencidas=("tareas", _texto("🔴 <b>TAREAS VENCIDAS</b>")))
    t = _corre(registro, "/resumen", _ctx(registro)).texto
    assert "La Mesa de Partes no está disponible" in t and "AGENDA DE HOY" in t and "TAREAS VENCIDAS" in t
    assert "No se pudo leer /porfirmar" in t and "Traceback" not in t and "ZeroDivision" not in t
    # una parte que esta persona no puede usar no sale
    _partes(registro, hoy=("agenda", _texto("🗓️ <b>AGENDA DE HOY</b>")))
    registro.buscar_orden("hoy").permiso = "administrador"
    assert "AGENDA DE HOY" not in _corre(registro, "/resumen", _ctx(registro)).texto


# --- /abrir ---------------------------------------------------------------------------------------------------------

def test_abrir_da_el_enlace_de_la_web(registro, monkeypatch):
    docs = _Async(por_numero=lambda n: {"id": 40, "numero": "OFICIO 245-2026"} if n == 245 else None,
                  publicos=lambda ids: set(ids) - {41})
    _grupo(monkeypatch, recibidos_v1=_Async(ficha=lambda n: {"id": n} if n == 128 else None), documentos_v1=docs,
           tareas_v1=_Async(tarea=lambda n: {"id": n} if n == 3 else None),
           agenda_v1=_Async(evento=lambda n: {"id": n, "estado": "confirmado"} if n == 57 else None))
    ctx = _ctx(registro, base="https://qillqa.ejemplo.test")
    r = _corre(registro, "/abrir recibido 128", ctx)
    assert 'href="https://qillqa.ejemplo.test/ir?a=entrada:128"' in r.texto and r.botones[0].orden == "/recibido 128"
    assert "ir?a=doc:40" in _corre(registro, "/abrir documento 245", ctx).texto
    assert "ir?a=tarea:3" in _corre(registro, "/abrir tarea N.º 3", ctx).texto
    assert "ir?a=evento:57" in _corre(registro, "/abrir actividad 57", ctx).texto
    assert "ir?a=inst:12" in _corre(registro, "/abrir inst:12", ctx).texto
    assert "No hay un recibido N.º 5" in _corre(registro, "/abrir recibido 5", ctx).texto
    assert "Falta un dato" in _corre(registro, "/abrir la cocina", ctx).texto
    sin_base = _corre(registro, "/abrir recibido 128", _ctx(registro)).texto
    assert "href" not in sin_base and "dirección pública" in sin_base and "/recibido 128" in sin_base


def _fila_doc(i, corta, asunto="Asunto de prueba", periodo="2026", serie=""):
    return {"id": i, "corta": corta, "numero": corta.replace("-", " "), "asunto": asunto, "periodo": periodo,
            "serie": serie or corta.split("-")[0], "tipo_nombre": {"OF": "Oficio", "INF": "Informe"}.get(corta.split("-")[0], ""),
            "estado": "ENVIADO"}


def test_abrir_un_documento_cuyo_numero_se_repite_ofrece_cada_uno(registro, monkeypatch):
    filas = [_fila_doc(50, "INF-015"), _fila_doc(10, "OF-015", periodo="2025"), _fila_doc(12, "OF-150")]
    listados = []

    def listar(filtros, usuario_id=None, limite=200):
        listados.append(usuario_id)
        if "numero" in filtros:                     # el filtro del módulo (desde el 2026-11-12)
            return {"total": 0, "documentos": [d for d in filas if d["corta"].endswith(f"-{filtros['numero']:03d}")
                                               and filtros.get("anio", d["periodo"]) in d["periodo"]]}
        return {"total": len(filas), "documentos": [d for d in filas if filtros["texto"] in d["corta"]]}

    docs = _Async(listar=listar, publicos=lambda ids: set(ids), por_numero={"id": 50, "numero": "INF 015"})
    _grupo(monkeypatch, documentos_v1=docs)
    ctx = _ctx(registro, base="https://qillqa.ejemplo.test", canal_id=3)
    varios = _corre(registro, "/abrir documento 15", ctx)
    assert "VARIOS DOCUMENTOS" in varios.texto and "href" not in varios.texto
    assert [b.orden for b in varios.botones] == ["/abrir documento #50", "/abrir documento #10"]
    assert listados == [None]                       # en un tema compartido, solo lo público
    assert [a[0] for n_, a, _k in docs.llamadas if n_ == "listar"] == [{"numero": 15}]   # busca el módulo, no el texto
    # con la serie o el año, uno solo: el enlace y la ficha son del mismo documento
    for pedido in ("/abrir documento OF 15", "/abrir documento oficio 15", "/abrir documento 15-2025"):
        r = _corre(registro, pedido, ctx)
        assert "ir?a=doc:10" in r.texto and r.botones[0].orden == "/documento #10", pedido
    r = _corre(registro, "/abrir documento #50", ctx)
    assert "ir?a=doc:50" in r.texto and r.botones[0].orden == "/documento #50"
    assert "por_numero" not in [n for n, _a, _k in docs.llamadas]
    # cada botón de las opciones lleva a su documento
    assert "ir?a=doc:10" in _corre(registro, varios.botones[1].orden, ctx).texto
    # sin canal en Telegram (el General, un tema sin canal de Qillqa) también es compartido: solo lo público
    _corre(registro, "/abrir documento 150", _ctx(registro, base="https://qillqa.ejemplo.test", origen="telegram"))
    assert listados[-1] is None
    # en «Mis notas» (`privado`), la lista es la de quien pregunta
    _corre(registro, "/abrir documento 150", _ctx(registro, base="https://qillqa.ejemplo.test", canal_id=9, privado=True))
    assert listados[-1] == 7


def test_abrir_con_un_qillqasqa_que_no_filtra_por_numero_lista_por_texto(registro, monkeypatch):
    """La misma búsqueda que el grupo de Documentos (`_documento.candidatos`): un módulo anterior al filtro `numero`
    lo rechaza nombrándolo y se lista por texto, como antes."""
    filas = [_fila_doc(10, "OF-015", periodo="2025"), _fila_doc(12, "OF-150")]

    def listar(filtros, usuario_id=None, limite=200):
        if "numero" in filtros:
            raise ValueError("Filtro desconocido: numero")
        return {"total": len(filas), "documentos": [d for d in filas if filtros["texto"] in d["corta"]]}

    _grupo(monkeypatch, documentos_v1=_Async(listar=listar, publicos=lambda ids: set(ids)))
    r = _corre(registro, "/abrir documento 15-2025", _ctx(registro, base="https://qillqa.ejemplo.test", canal_id=3))
    assert "ir?a=doc:10" in r.texto and r.botones[0].orden == "/documento #10"


def test_abrir_un_documento_privado_solo_en_privado_y_de_quien_lo_ve(registro, monkeypatch):
    def ficha_completa(i, usuario_id):
        if usuario_id != 7:
            raise ValueError("No puede ver ese documento.")
        return {"id": i}

    docs = _Async(listar={"total": 0, "documentos": []}, publicos=set(), ficha_completa=ficha_completa)
    _grupo(monkeypatch, documentos_v1=docs)
    base = "https://qillqa.ejemplo.test"
    mis_notas = {"base": base, "canal_id": 9, "origen": "web", "privado": True}
    assert "ir?a=doc:88" in _corre(registro, "/abrir documento #88", _ctx(registro, **mis_notas)).texto
    assert "doc:88" not in _corre(registro, "/abrir documento #88", _ctx(registro, base=base, canal_id=3)).texto
    assert "doc:88" not in _corre(registro, "/abrir documento #88", _ctx(registro, base=base, origen="telegram")).texto
    assert "doc:88" not in _corre(registro, "/abrir documento #88", _ctx(registro, **{**mis_notas, "usuario_id": 9})).texto


def test_abrir_no_abre_un_documento_privado_ni_falla_sin_modulo(registro, monkeypatch):
    docs = _Async(por_numero={"id": 41, "numero": "INFORME 9-2026"}, publicos=set())
    _grupo(monkeypatch, documentos_v1=docs)
    ctx = _ctx(registro, base="https://qillqa.ejemplo.test")
    t = _corre(registro, "/abrir documento 9", ctx).texto
    assert "No encontré un documento" in t and "doc:41" not in t
    assert "no está disponible" in _corre(registro, "/abrir recibido 128", ctx).texto


# --- frases ---------------------------------------------------------------------------------------------------------

def test_frases_dirigidas_al_bot(registro, monkeypatch):
    from rimay import intenciones as it

    _grupo(monkeypatch)
    ctx = _ctx(registro)
    assert it.a_orden("bot, mi perfil", ctx) == "/perfil"
    assert it.a_orden("bot, resumen del día", ctx) == "/resumen"
    assert it.a_orden("bot, estado del asistente", ctx) == "/estado"
    assert it.a_orden("bot, abre el recibido 128", ctx) == "/abrir recibido 128"
    assert it.a_orden("bot, mis permisos", ctx) == "/permisos"


def test_las_ordenes_sin_dato_no_contestan_otra_cosa(registro, monkeypatch, telegram_apagado):
    """En Consultas, una frase que empieza con el nombre de una orden la corre: «estado de mi trámite» no es el estado
    del asistente ni «versión del proyecto» la de Qillqa. Esas órdenes dicen que no entendieron."""
    from rimay import intenciones as it

    _grupo(monkeypatch, plataforma_v1=_Async(version={"version": "9.9.9"}), identidad_v1=_identidad(_ANA))
    ctx = _ctx(registro, tema="consultas")
    for frase, no_es in (("estado de mi tramite", "ESTADO DEL ASISTENTE"), ("inicio de la sesion", "¡Bienvenido!"),
                         ("version del proyecto", "9.9.9")):
        orden_ = it.a_orden(frase, ctx)
        t = _corre(registro, orden_, ctx).texto
        assert no_es not in t and "No entendí" in t, frase
    # con las palabras de la propia orden o de relleno, contestan como siempre
    assert "ESTADO DEL ASISTENTE" in _corre(registro, "/estado del asistente", ctx).texto
    assert "ESTADO DEL ASISTENTE" in _corre(registro, it.a_orden("bot, estado del bot", ctx), ctx).texto
    assert "9.9.9" in _corre(registro, "/version de qillqa", ctx).texto
    assert "¡Bienvenido!" in _corre(registro, "/start", ctx).texto
    t = _corre(registro, it.a_orden("resumen de la semana", ctx), ctx).texto
    assert "Falta un dato" not in t and "No tiene una parte" in t


# --- otros nombres y administración ---------------------------------------------------------------------------------

def test_consultar_es_buscar_y_auditoria_es_operaciones(registro, almacen, monkeypatch):
    _grupo(monkeypatch)
    assert "Falta un dato" in _corre(registro, "/consultar", _ctx(registro)).texto
    assert "Sin permiso" in _corre(registro, "/admin_auditoria", _ctx(registro)).texto
    assert any(f["estado"] == "rechazada" and f["orden"] == "operaciones" for f in almacen.filas.values())
    admin = _ctx(registro, cuenta="luis", usuario_id=9, rol="administrador")
    assert "OPERACIONES DESDE EL CHAT" in _corre(registro, "/admin_auditoria", admin).texto


def test_administracion_solo_para_el_administrador(registro, almacen, monkeypatch, telegram_apagado):
    _grupo(monkeypatch, identidad_v1=_identidad(_ANA, _LUIS, _EVA))
    for orden_ in ("/admin_estado", "/admin_usuarios", "/admin_usuario ana", "/admin_topics"):
        assert "Sin permiso" in _corre(registro, orden_, _ctx(registro)).texto, orden_
    assert sum(1 for f in almacen.filas.values() if f["estado"] == "rechazada") == 4


def test_admin_usuarios_sin_contacto_y_con_su_telegram(registro, almacen, monkeypatch, telegram_apagado):
    telegram_apagado.telegram_cuentas = "5550001:ana, 5550002:luis"
    _grupo(monkeypatch, identidad_v1=_identidad(_ANA, _LUIS, _EVA))
    admin = _ctx(registro, cuenta="luis", usuario_id=9, rol="administrador")
    t = _corre(registro, "/admin_usuarios", admin).texto
    assert "Ana Prueba" in t and "Eva Muestra" in t and "Desactivadas" in t and t.count("📱 Telegram") == 2
    assert not any(x in t for x in ("00000000", "11111111", "22222222", "5550001", "5550002"))
    t = _corre(registro, "/admin_usuarios telegram", admin).texto
    assert "Eva Muestra" not in t and "Ana Prueba" in t
    assert "Eva Muestra" in _corre(registro, "/admin_usuarios invitado", admin).texto
    t = _corre(registro, "/admin_usuario ana", admin).texto
    assert "Asesora" in t and "Tiene un Telegram vinculado" in t and "✅ <b>Gestionar con confirmación</b>" in t
    t = _corre(registro, "/admin_permisos eva", admin).texto
    assert "Desactivada" in t and "no usa el asistente" in t
    assert "No hay una cuenta «nadie»" in _corre(registro, "/admin_usuario nadie", admin).texto
    e = _corre(registro, "/admin_estado", admin).texto
    assert "2 cuentas" in e and "5550001" not in e and "Órdenes" in e


class _Sesion:
    """Una sesión de Rimay falsa: devuelve los temas dados y el ajuste `telegram_temas`."""

    def __init__(self, canales, ajuste):
        self.canales, self.ajuste = canales, ajuste

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_a):
        return False

    async def execute(self, _consulta):
        return SimpleNamespace(scalars=lambda: iter(self.canales))

    async def get(self, _modelo, _clave):
        return self.ajuste


def _canal(i, clave, nombre, **k):
    datos = dict(id=i, clase="tema", visibilidad="equipo", archivado=False, en_telegram=True, entidad="", clave=clave,
                 nombre=nombre, categoria="")
    datos.update(k)
    return SimpleNamespace(**datos)


def test_admin_topics_dice_clave_y_tema_de_telegram(registro, almacen, monkeypatch, telegram_apagado):
    import rimay.db

    telegram_apagado.telegram_token, telegram_apagado.telegram_chat = "123:x", "-100"
    canales = [_canal(1, "general", "General"), _canal(2, "agenda", "Agenda"), _canal(3, "pleno", "Pleno", en_telegram=False),
               _canal(4, "recibidos", "Recibidos · Entidades nacionales")]
    ajuste = SimpleNamespace(valor={"chat": "-100", "temas": {"2": 77}})
    monkeypatch.setattr(rimay.db, "SesionRimay", lambda: _Sesion(canales, ajuste))
    _grupo(monkeypatch)
    admin = _ctx(registro, cuenta="luis", usuario_id=9, rol="administrador")
    t = _corre(registro, "/admin_topics", admin).texto
    assert "4 temas · 1 con tema en Telegram" in t
    assert "<code>agenda</code>\n<i>📱 con tema en Telegram</i>" in t
    assert "<code>pleno</code>\n<i>⚪ no sale a Telegram</i>" in t
    assert "<code>recibidos</code>\n<i>▫️ aún sin tema en Telegram</i>" in t
    assert "es el General del grupo" in t and "Claves sin tema en Qillqa" in t
    uno = _corre(registro, "/topic_config agenda", admin).texto
    assert "Agenda" in uno and "Pleno" not in uno
    # un mapa guardado de otro grupo no vale
    monkeypatch.setattr(rimay.db, "SesionRimay", lambda: _Sesion(canales, SimpleNamespace(valor={"chat": "-999", "temas": {"2": 77}})))
    t = _corre(registro, "/admin_topics", admin).texto
    assert "0 con tema en Telegram" in t and "Aún no hay temas de Telegram guardados" in t
