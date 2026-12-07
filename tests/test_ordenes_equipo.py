"""Las órdenes del Equipo (2026-11-10): puras, sin base ni red; los contratos del núcleo de Qillqa se simulan."""
import asyncio
import importlib
import re

import tiqsi.modulo


class _Identidad:
    async def cuentas(self):
        return [
            {"id": 1, "usuario": "admin", "nombre": "Zoila Quispe", "cargo_vigente": "Coordinadora", "rol": "administrador",
             "activo": True, "dni": "00000001", "es_invitado": False},
            {"id": 2, "usuario": "ana", "nombre": "Ana Rojas", "cargo": "Asesora", "cargo_vigente": "Asesora", "rol": "asesor",
             "activo": True, "dni": "00000002"},
            {"id": 3, "usuario": "visita", "nombre": "Invitada Prueba", "rol": "invitado", "activo": True, "es_invitado": True},
            {"id": 4, "usuario": "baja", "nombre": "Cuenta De Baja", "rol": "asesor", "activo": False},
        ]


_MEF = {"id": 45, "nombre": "Ministerio de Economía y Finanzas", "siglas": "MEF", "tipo": "ministerio", "sector": "Economía",
        "lugar": "Lima", "url_mesa_partes": "https://mesa.ejemplo.pe", "email_mesa_partes": "mesa@ejemplo.pe",
        "horario": "8:30 a 16:30", "telefono": "01 000 0000", "direccion": "Jr. Ejemplo 123", "matriz": None,
        "personas": [{"id": 10, "nombre": "Carla Torres", "cargo": "Directora General de Presupuesto", "area": "DGPP"},
                     {"id": 11, "nombre": "Beto Ramos", "cargo": "Ministro de Economía", "area": ""},
                     {"id": 12, "nombre": "Dora Paz", "cargo": "Asistente", "area": "Despacho"}],
        "total_personas": 3}
_MUNI = {"id": 46, "nombre": "Municipalidad Provincial de Ejemplo", "siglas": "MPE", "lugar": "Ejemplo"}


class _Directorio:
    def __init__(self):
        self.llamadas = []

    async def buscar_personas(self, q, limite=8):
        self.llamadas.append(("personas", q, limite))
        if "nadie" in q:
            return []
        return [{"id": 10, "nombre": "Carla Torres", "cargo": "Directora General", "institucion_id": 45,
                 "institucion_nombre": "Ministerio de Economía y Finanzas", "institucion_siglas": "MEF",
                 "celular": "999 000 111", "telefono": "01 000 0000", "anexo": "12", "email": "ctorres@ejemplo.pe",
                 "notas": "dato interno que no se muestra", "activo": True}]

    async def buscar_instituciones(self, q, limite=8):
        self.llamadas.append(("instituciones", q, limite))
        if "nadie" in q:
            return []
        if q.lower().startswith("muni"):
            return [_MUNI, {**_MUNI, "id": 47, "nombre": "Municipalidad Distrital de Ejemplo", "siglas": "MDE"}]
        return [{k: v for k, v in _MEF.items() if k not in ("personas", "total_personas", "matriz")}]

    async def institucion(self, iid):
        return {45: _MEF, 46: {**_MUNI, "personas": [], "total_personas": 0}}.get(int(iid))

    async def fichas(self, personas=(), instituciones=()):
        return {"personas": {p: {"id": p, "nombre": "Carla Torres", "cargo": "Directora General", "institucion_id": 45,
                                 "email": "ctorres@ejemplo.pe", "activo": True} for p in personas if p == 10},
                "instituciones": {i: {"id": i, "nombre": "Ministerio de Economía y Finanzas", "siglas": "MEF"}
                                  for i in instituciones if i == 45}}

    async def contactos(self, usuario_id=None):
        return [{"id": 10, "nombre": "Carla Torres", "cargo": "Directora", "institucion_id": 45, "etiquetas": ["Presupuesto"],
                 "favorito": usuario_id == 2, "destacado": False},
                {"id": 20, "nombre": "Eva Luna", "cargo": "Periodista", "institucion_id": None, "organizacion": "Radio Ejemplo",
                 "etiquetas": ["Prensa"], "favorito": False, "destacado": usuario_id == 2}]


class _Plataforma:
    def __init__(self):
        self.publicados = []

    async def anuncios(self):
        return [{"id": 3, "texto": "Corte de luz el viernes", "accion": "entendido", "creado_en": "2026-11-10T13:00:00+00:00",
                 "vence_en": "2026-11-11T13:00:00+00:00"}]

    async def publicar_anuncio(self, texto, usuario_id, accion="entendido", horas=24, chat=False):
        self.publicados.append({"texto": texto, "usuario_id": usuario_id, "accion": accion, "horas": horas, "chat": chat})
        return {"anuncio": {"id": 4, "texto": texto, "accion": accion, "creado_en": "2026-11-10T15:00:00+00:00",
                            "vence_en": "2026-11-11T15:00:00+00:00"}, "chat": chat}

    async def novedades(self):
        return {"version": "Unreleased", "items": [f"Novedad {i}: algo mejor" for i in range(1, 11)]}

    async def manual(self, tema, limite=5):
        if "documento" in tema and "registro" not in tema:
            return [{"titulo": "Cómo crear un documento", "texto": "Abra Documentos y pulse Nuevo.", "ancla": "x",
                     "parte": "Parte B, Uso diario"}]
        if "mesa" in tema:
            return [{"titulo": "Mesa de Partes", "texto": "Lo que llega <al> despacho.", "ancla": "y", "parte": "Parte B"}]
        return []


class _Tareas:
    async def tareas_de(self, usuario_id=None, limite=30):
        return [{"id": 1, "responsable_id": 2, "vencida": True}, {"id": 2, "responsable_id": 2, "vencida": False},
                {"id": 3, "responsable_id": None, "vencida": False}]


class _Recibidos:
    async def todas(self, archivadas=False):
        return [{"id": 128, "responsable_id": 1, "abierta": True, "plazo": "2000-01-01"},
                {"id": 129, "responsable_id": 1, "abierta": False, "plazo": None}]


class _SinFunciones:
    """Un contrato de antes: no ofrece las funciones nuevas."""


def _grupo(monkeypatch, **contratos):
    monkeypatch.setattr(tiqsi.modulo, "opcional", lambda nombre: contratos.get(nombre.replace(".", "_")))
    importlib.reload(importlib.import_module("rimay.ordenes_extra.equipo"))


def _ctx(registro, **k):
    datos = {"cuenta": "ana", "usuario_id": 2, "rol": "asesor", "tema": "directorio"}
    datos.update(k)
    return registro.Contexto(**datos)


def _corre(registro, texto, **k):
    return asyncio.run(registro.atender(texto, _ctx(registro, **k)))


def _llano(html):
    return re.sub(r"<[^>]+>", "", html)


def test_equipo_muestra_nombre_y_cargo_sin_dni_ni_invitados(registro, monkeypatch):
    _grupo(monkeypatch, identidad_v1=_Identidad())
    r = _corre(registro, "/equipo", tema="general")
    texto = _llano(r.texto)
    assert "EQUIPO DE LA ENTIDAD" in texto and "2 personas" in texto
    assert texto.index("Ana Rojas") < texto.index("Zoila Quispe") and "Coordinadora" in texto and "Asesora" in texto
    assert "0000000" not in texto and "Invitada" not in texto and "De Baja" not in texto and "admin" not in texto
    assert [b.orden for b in r.botones] == ["/resumen_equipo"]


def test_resumen_equipo_por_persona_con_lo_vencido_primero(registro, monkeypatch):
    _grupo(monkeypatch, identidad_v1=_Identidad(), tareas_v1=_Tareas(), recibidos_v1=_Recibidos())
    texto = _llano(_corre(registro, "/resumen_equipo", tema="coordinacion").texto)
    assert "Ana Rojas" in texto and "2 tareas, 1 vencida" in texto and "1 recibido, 1 vencido" in texto
    assert "Sin responsable: 1 tarea" in texto
    # sin la Mesa de Partes, las tareas salen igual y se dice qué falta
    _grupo(monkeypatch, identidad_v1=_Identidad(), tareas_v1=_Tareas())
    texto = _llano(_corre(registro, "/resumen_equipo").texto)
    assert "2 tareas" in texto and "No disponible ahora: Mesa de Partes" in texto


def test_resumen_equipo_no_esconde_lo_de_cuentas_de_baja_o_invitado(registro, monkeypatch):
    class _TareasHuerfanas:
        async def tareas_de(self, usuario_id=None, limite=30):
            return [{"id": 1, "responsable_id": 4, "vencida": True}, {"id": 2, "responsable_id": 3, "vencida": True}]

    class _RecibidosHuerfanos:
        async def todas(self, archivadas=False):
            return [{"id": 128, "responsable_id": 4, "abierta": True, "plazo": "2000-01-01"}]

    _grupo(monkeypatch, identidad_v1=_Identidad(), tareas_v1=_TareasHuerfanas(), recibidos_v1=_RecibidosHuerfanos())
    texto = _llano(_corre(registro, "/resumen_equipo", tema="coordinacion").texto)
    assert "Nadie tiene" not in texto
    assert "A cargo de cuentas inactivas o de invitado: 2 tareas, 2 vencidas · 1 recibido, 1 vencido" in texto


def test_contacto_con_la_busqueda_rica(registro, monkeypatch):
    d = _Directorio()
    _grupo(monkeypatch, directorio_v1=d)
    r = _corre(registro, "/contacto Torres")
    texto = _llano(r.texto)
    assert "Carla Torres" in texto and "Directora General" in texto and "MEF" in texto
    assert "01 000 0000 (anexo 12)" in texto and "ctorres@ejemplo.pe" in texto
    assert "dato interno" not in texto
    # en un tema del chat el celular no sale (lo lee todo el grupo): se dice dónde verlo
    assert "999 000 111" not in texto and "Celulares y correos personales, en Contactos" in texto
    assert ("personas", "Torres", 8) in d.llamadas and "/entidad 45" in [b.orden for b in r.botones]
    assert "Falta un dato" in _corre(registro, "/contacto x").texto
    assert "No hay coincidencias" in _corre(registro, "/contacto nadie").texto


def test_entidad_exacta_por_numero_y_con_opciones(registro, monkeypatch):
    _grupo(monkeypatch, directorio_v1=_Directorio())
    texto = _llano(_corre(registro, "/entidad MEF").texto)
    assert "MINISTERIO DE ECONOMÍA Y FINANZAS" in texto and "https://mesa.ejemplo.pe" in texto and "8:30 a 16:30" in texto
    assert "Personas registradas" in texto and "Carla Torres" in texto
    assert "MINISTERIO" in _corre(registro, "/entidad 45").texto
    assert "No hay una institución con el número 9" in _corre(registro, "/entidad 9").texto
    r = _corre(registro, "/entidad muni")
    assert "Hay varias" in r.texto and [b.orden for b in r.botones] == ["/entidad 46", "/entidad 47"]
    assert registro.buscar_orden("institucion").nombre == "entidad"


def test_responsable_ordena_los_cargos_directivos_sin_afirmar_quien_dirige(registro, monkeypatch):
    _grupo(monkeypatch, directorio_v1=_Directorio())
    texto = _llano(_corre(registro, "/responsable MEF").texto)
    assert "Quien la dirige" not in texto
    directivos = texto[texto.index("Cargos directivos registrados"):texto.index("Más personas")]
    # el ministro (cargo de titular) antes que la directora general de línea; la asistente, fuera
    assert directivos.index("Beto Ramos") < directivos.index("Carla Torres") and "Dora Paz" not in directivos
    assert "no marca quién dirige" in texto
    assert "sale en su ficha" in _corre(registro, "/responsable EXP-2026-001").texto
    assert "sale en su ficha" in _corre(registro, "/responsable la tarea 5").texto
    assert "sale en su ficha" in _corre(registro, "/responsable los recibidos vencidos").texto
    assert "no hay un cargo directivo" in _llano(_corre(registro, "/responsable 46").texto)


def test_responsable_con_la_lista_cortada_en_30_no_afirma_que_falta(registro, monkeypatch):
    """`institucion()` trae 30 personas por nombre: si no hay un directivo entre ellas, no se dice que no exista."""
    class _Grande(_Directorio):
        async def institucion(self, iid):
            gente = [{"id": 100 + k, "nombre": f"Persona {k:02d}", "cargo": "Especialista", "area": ""} for k in range(30)]
            return {"id": 50, "nombre": "Municipalidad Grande", "siglas": "MG", "personas": gente, "total_personas": 45}

    _grupo(monkeypatch, directorio_v1=_Grande())
    texto = _llano(_corre(registro, "/responsable 50", origen="web").texto)
    assert "no tiene registrado" not in texto and "30 primeras personas" in texto and "de 45" in texto
    assert "… y 39 más" in texto and "45 personas activas" in texto


def test_responsable_mas_de_un_titular_lo_dice(registro, monkeypatch):
    class _Dos(_Directorio):
        async def institucion(self, iid):
            return {"id": 51, "nombre": "Municipalidad Dos", "personas": [
                {"id": 1, "nombre": "Tomás Tres", "cargo": "Jefe de la Oficina de Logística", "area": ""},
                {"id": 2, "nombre": "Diana Dos", "cargo": "Alcaldesa (encargada)", "area": ""},
                {"id": 3, "nombre": "Ursula Uno", "cargo": "Alcalde", "area": ""}], "total_personas": 3}

    _grupo(monkeypatch, directorio_v1=_Dos())
    texto = _llano(_corre(registro, "/responsable 51").texto)
    assert "Hay 2 cargos de titular" in texto
    # los titulares primero, en el orden del directorio; el jefe de oficina, después
    assert texto.index("Diana Dos") < texto.index("Tomás Tres") and texto.index("Ursula Uno") < texto.index("Tomás Tres")


def test_contactos_favoritos_y_por_grupo(registro, monkeypatch):
    _grupo(monkeypatch, directorio_v1=_Directorio())
    texto = _llano(_corre(registro, "/contactos").texto)
    assert "Carla Torres" in texto and "Eva Luna" in texto and "Radio Ejemplo" in texto
    texto = _llano(_corre(registro, "/contactos favoritos").texto)
    assert "Carla Torres" in texto and "Eva Luna" not in texto
    r = _corre(registro, "/contactos prensa")
    assert "Eva Luna" in r.texto and "Carla" not in r.texto and [b.orden for b in r.botones] == ["/persona 20"]
    texto = _llano(_corre(registro, "/contactos cocina").texto)
    assert "No hay contactos con ese grupo" in texto and "Presupuesto" in texto and "Prensa" in texto
    assert "cuenta de Qillqa vinculada" in _corre(registro, "/contactos", usuario_id=None).texto
    assert registro.buscar_orden("contactos_frecuentes").nombre == "contactos"


def test_persona_por_numero(registro, monkeypatch):
    _grupo(monkeypatch, directorio_v1=_Directorio())
    r = _corre(registro, "/persona 10")
    assert "Carla Torres" in r.texto and "MEF" in r.texto and [b.orden for b in r.botones] == ["/entidad 45"]
    assert "No hay una persona con el número 99" in _corre(registro, "/persona 99").texto


def test_el_celular_solo_lo_ve_una_cuenta_vinculada_en_mis_notas(registro, monkeypatch):
    class _ConCelular(_Directorio):
        async def fichas(self, personas=(), instituciones=()):
            return {"personas": {10: {"id": 10, "nombre": "Carla Torres", "celular": "999 000 111",
                                      "email_alterno": "carla@personal.ejemplo"}}, "instituciones": {}}

    _grupo(monkeypatch, directorio_v1=_ConCelular())
    # sin cuenta vinculada (Telegram sin TELEGRAM_CUENTAS), aunque sea fuera de un tema
    sin_cuenta = _llano(_corre(registro, "/persona 10", cuenta=None, usuario_id=None, rol="", tema="").texto)
    assert "999 000 111" not in sin_cuenta and "carla@personal" not in sin_cuenta
    # con cuenta, en un tema del grupo: tampoco
    en_tema = _llano(_corre(registro, "/persona 10", canal_id=5, tema="directorio").texto)
    assert "999 000 111" not in en_tema and "en Contactos de Qillqa" in en_tema
    # con cuenta, sin canal ni tema en Telegram (el General, un tema hecho a mano en el grupo, un grupo sin temas): no
    # es un privado, lo lee todo el grupo (revisión del 2026-11-10)
    for tema in ("", "directorio"):
        sin_canal = _llano(_corre(registro, "/persona 10", tema=tema, canal_id=None, origen="telegram").texto)
        assert "999 000 111" not in sin_canal and "carla@personal" not in sin_canal, tema
        assert "999 000 111" not in _llano(_corre(registro, "/contacto Carla", tema=tema, canal_id=None, origen="telegram").texto)
    # solo en «Mis notas» (lo marca el motor: `privado`, aunque tenga canal): sí
    privado = _llano(_corre(registro, "/persona 10", tema="", canal_id=9, origen="web", privado=True).texto)
    assert "999 000 111" in privado and "carla@personal.ejemplo" in privado
    # y sin cuenta, ni ahí
    assert "999 000 111" not in _llano(_corre(registro, "/persona 10", usuario_id=None, rol="", privado=True).texto)


def test_el_directorio_es_un_buscador_de_buscar(registro, monkeypatch):
    _grupo(monkeypatch, directorio_v1=_Directorio())
    r = asyncio.run(registro.buscar_en_todo("Torres", _ctx(registro)))
    assert "Directorio" in r.texto and "Carla Torres" in r.texto
    assert {"/persona 10", "/entidad 45"} <= {b.orden for b in r.botones}


def test_avisos_vigentes(registro, monkeypatch):
    _grupo(monkeypatch, plataforma_v1=_Plataforma())
    texto = _corre(registro, "/avisos", tema="general").texto
    assert "Corte de luz el viernes" in texto and "desde 10/11/2026, 08:00 h" in texto and "/aviso" not in texto
    assert "/aviso" in _corre(registro, "/avisos", rol="administrador", usuario_id=1).texto


def test_aviso_solo_quien_administra_y_con_confirmacion(registro, almacen, monkeypatch):
    from rimay import operaciones

    p = _Plataforma()
    _grupo(monkeypatch, plataforma_v1=p)
    r = _corre(registro, "/aviso Mañana no hay atención presencial.", tema="general")
    assert "Sin permiso" in r.texto and r.operacion is None and p.publicados == []
    admin = _ctx(registro, cuenta="zoila", usuario_id=1, rol="administrador", tema="general")
    r = asyncio.run(registro.atender("/aviso 48h Mañana no hay atención presencial.", admin))
    assert r.operacion and p.publicados == []                       # nada se escribe sin el «sí»
    assert "48 horas" in r.texto and "Corte de luz el viernes" in r.texto and "General" in r.texto
    r = asyncio.run(operaciones.resolver(r.operacion, "s", admin))
    assert p.publicados == [{"texto": "Mañana no hay atención presencial.", "usuario_id": 1, "accion": "entendido",
                             "horas": 48, "chat": True}]
    assert "Aviso publicado" in r.texto and "General" in r.texto
    assert "como mucho 300" in asyncio.run(registro.responder("/aviso " + "x" * 301, admin))
    assert "Falta un dato" in asyncio.run(registro.responder("/aviso", admin))


def test_aviso_con_el_contrato_viejo_o_apagado(registro, almacen, monkeypatch):
    admin = _ctx(registro, cuenta="zoila", usuario_id=1, rol="administrador")
    _grupo(monkeypatch, plataforma_v1=_SinFunciones())
    assert "no está disponible" in asyncio.run(registro.responder("/aviso Hola equipo", admin))
    _grupo(monkeypatch)
    assert "no está disponible" in asyncio.run(registro.responder("/novedades", admin))
    assert "no está disponible" in asyncio.run(registro.responder("/contacto Torres", admin))
    assert "no está disponible" in asyncio.run(registro.responder("/equipo", admin))


def test_novedades_y_manual(registro, monkeypatch):
    _grupo(monkeypatch, plataforma_v1=_Plataforma())
    texto = _llano(_corre(registro, "/novedades", tema="qillqa-novedades").texto)
    assert "Versión en preparación" in texto and "Novedad 8" in texto and "Novedad 9" not in texto and "… y 2 más" in texto
    assert "Solo se consultan" in _corre(registro, "/novedades 0.1.0").texto
    texto = _llano(_corre(registro, "/tutorial mesa_de_partes").texto)
    assert "«mesa de partes»" in texto and "Mesa de Partes" in texto and "Lo que llega &lt;al&gt; despacho." in texto
    # «registro un documento»: sin el verbo, el manual sí tiene la sección
    assert "Cómo crear un documento" in _llano(_corre(registro, "/manual registro un documento").texto)
    assert "no tiene una sección" in _corre(registro, "/faq cocina").texto


def test_frases_inequivocas(registro, monkeypatch):
    from rimay import intenciones

    _grupo(monkeypatch, directorio_v1=_Directorio(), plataforma_v1=_Plataforma())
    ctx = _ctx(registro, tema="consultas")
    assert intenciones.a_orden("¿Cuál es la mesa de partes del MEF?", ctx) == "/entidad MEF"
    assert intenciones.a_orden("¿Cómo registro un documento recibido en físico?", ctx) == \
        "/tutorial registro un documento recibido en físico"
    assert intenciones.a_orden("responsable del recibido 128", ctx) != "/responsable recibido 128"
    assert intenciones.a_orden("mis contactos", ctx) == "/contactos"
    assert intenciones.a_orden("quienes somos", ctx) == "/equipo"
    assert intenciones.a_orden("¿Quién es quién?", ctx) == "/equipo"
    # «¿Quién es …?» ya no se va a /equipo
    assert intenciones.a_orden("¿Quién es el alcalde de Huanta?", ctx) != "/equipo"
    assert intenciones.a_orden("quien es el encargado del recibido 128", ctx) != "/equipo"
    # la frase de /responsable no se queda con una tarea ni con los recibidos, con artículo o en plural
    for frase in ("responsable de la tarea 5", "¿Quién es el responsable de la tarea 12?",
                  "responsable de los recibidos vencidos"):
        r = intenciones.a_orden(frase, ctx)
        assert not any(str(x).startswith("/responsable") for x in (r if isinstance(r, list) else [r])), (frase, r)
    assert intenciones.a_orden("responsable de la Municipalidad de Huanta", ctx) == "/responsable Municipalidad de Huanta"


def test_temas_y_menu_del_grupo(registro, monkeypatch):
    _grupo(monkeypatch)
    propias = [o for o in registro.REGISTRO if o.manejar.__module__ == "rimay.ordenes_extra.equipo"]
    assert all(o.temas and set(o.temas) <= {"general", "coordinacion", "directorio", "qillqa-novedades"} for o in propias)
    assert sum(1 for o in propias if o.menu) <= 8
    assert all(not o.menu for o in propias if o.escribe)
    aviso = registro.buscar_orden("aviso")
    assert aviso.escribe and aviso.permiso == "administrador"
    # /contacto mejorado conserva las frases de siempre
    assert registro.buscar_orden("contacto").frases


def test_novedades_de_una_version(registro, monkeypatch):
    """Con un núcleo que sabe de versiones (2026-11-12), `/novedades 0.1.0` trae las de esa; la que no existe, se dice."""
    class ConVersion(_Plataforma):
        async def novedades(self, version=""):
            if version == "0.1.0":
                return {"version": "0.1.0", "items": ["Lo primero"]}
            if version:
                return {}
            return await super().novedades()

    _grupo(monkeypatch, plataforma_v1=ConVersion())
    texto = _llano(_corre(registro, "/novedades 0.1.0").texto)
    assert "Versión 0.1.0" in texto and "Lo primero" in texto and "Solo se consultan" not in texto
    assert "No encuentro la versión 9.9" in _llano(_corre(registro, "/novedades 9.9").texto)


def test_responsable_con_personas_de_revisa_toda_la_institucion(registro, monkeypatch):
    """`personas_de` (2026-11-12): con todas las personas, un alcalde que va después de las 30 primeras sí sale."""
    gente = [{"id": 100 + k, "nombre": f"Persona {k:02d}", "cargo": "Especialista", "area": ""} for k in range(44)]
    gente.append({"id": 200, "nombre": "Zoila Zeta", "cargo": "Alcaldesa provincial", "area": ""})

    class _Grande(_Directorio):
        async def institucion(self, iid):
            return {"id": 50, "nombre": "Municipalidad Grande", "siglas": "MG", "personas": gente[:30], "total_personas": 45}

        async def personas_de(self, iid, limite=200, desde=0):
            self.llamadas.append(("personas_de", iid, limite))
            return {"total": len(gente), "personas": gente[:limite]}

    d = _Grande()
    _grupo(monkeypatch, directorio_v1=d)
    texto = _llano(_corre(registro, "/responsable 50").texto)
    assert ("personas_de", 50, 500) in d.llamadas
    assert "Zoila Zeta" in texto and "Cargos directivos registrados" in texto and "primeras personas" not in texto


# --- /contacto_agregar y /contacto_actualizar (2026-11-12) -----------------------------------------------------------

class _DirectorioQueEscribe(_Directorio):
    """«directorio.v1» con `crear_persona` y `editar_persona`: simula lo que hace Qillqa (rechaza el duplicado, la
    edición parcial, lo que dicta una cuenta) y anota cada llamada."""

    def __init__(self):
        super().__init__()
        self.creadas, self.editadas = [], []
        self.ficha = {"id": 30, "nombre": "Rosa Quispe Huamán", "cargo": "Jefa de área", "institucion_id": 45,
                      "email": "rosa@ejemplo.pe", "celular": "987654321", "area": "Logística", "activo": True}

    async def crear_persona(self, datos, usuario_id, simular=False):
        if datos.get("celular") == "912345678":
            raise ValueError("Ya está en el directorio: «Carla Torres» (n.º 10, mismo celular).")
        if not (datos.get("nombre") or datos.get("nombres")):
            raise ValueError("El nombre es obligatorio.")
        ficha = {"id": None if simular else 31, "activo": True, **datos}
        if not simular:
            self.creadas.append((datos, usuario_id))
        return {"persona": ficha, "simulado": simular}

    async def editar_persona(self, persona_id, cambios, usuario_id, simular=False):
        if persona_id != 30:
            raise LookupError("La persona no existe en el directorio o está dada de baja.")
        if "email" in cambios and cambios["email"] != self.ficha["email"]:
            raise PermissionError("Rosa Quispe Huamán tiene cuenta en Qillqa: su correo se cambia en Mi perfil o en "
                                  "Administración, y el directorio lo toma de ahí.")
        nueva = {**self.ficha, **cambios}
        cambiados = [c for c in cambios if self.ficha.get(c) != cambios[c]]
        if not simular:
            self.editadas.append((persona_id, cambios, usuario_id))
            self.ficha = nueva
        return {"persona": nueva, "cambiados": cambiados, "simulado": simular}


def test_partir_la_ficha_escrita():
    from rimay.ordenes_extra import equipo

    assert equipo.partir_ficha("Ana Rojas Paz cargo=Asesora, institución = MEF; Teléfono=01 000 0000") == (
        "Ana Rojas Paz", {"cargo": "Asesora", "institucion": "MEF", "telefono": "01 000 0000"})
    assert equipo.partir_ficha("  solo un nombre  ") == ("solo un nombre", {})
    assert equipo.partir_ficha("") == ("", {})
    campos, inst = equipo.campos_de_ficha({"correo": "a@ejemplo.pe", "otro_celular": "999", "area": "-"})
    assert campos == {"email": "a@ejemplo.pe", "celular2": "999", "area": ""} and inst is None
    try:
        equipo.campos_de_ficha({"apodo": "x"})
        raise AssertionError("debía rechazar la clave")
    except ValueError as x:
        assert "No conozco «apodo»" in str(x)


def test_contacto_agregar_simula_confirma_y_no_repite_el_celular(registro, almacen, monkeypatch):
    from rimay import operaciones

    d = _DirectorioQueEscribe()
    _grupo(monkeypatch, directorio_v1=d)
    ctx = _ctx(registro, canal_id=5)
    r = asyncio.run(registro.atender("/contacto_agregar Ana Rojas Paz cargo=Asesora, institucion=MEF, celular=999000111", ctx))
    texto = _llano(r.texto)
    assert r.operacion and d.creadas == []                           # nada se escribe sin el «sí»
    assert "Ana Rojas Paz" in texto and "Asesora" in texto and "MEF" in texto
    assert "999000111" not in texto and "no se muestra en los temas" in texto
    r = asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert d.creadas == [({"nombre": "Ana Rojas Paz", "cargo": "Asesora", "celular": "999000111", "institucion_id": 45}, 2)]
    texto = _llano(r.texto)
    assert "Contacto agregado" in texto and "n.º 31" in texto and "999000111" not in texto
    # En «Mis notas» sí se ve el celular.
    privado = _ctx(registro, canal_id=9, origen="web", privado=True)
    assert "999000111" in _llano(asyncio.run(registro.atender("/contacto_agregar Ana Rojas Paz celular=999000111", privado)).texto)


def test_contacto_agregar_dice_el_rechazo_de_qillqa(registro, almacen, monkeypatch):
    d = _DirectorioQueEscribe()
    _grupo(monkeypatch, directorio_v1=d)
    r = _corre(registro, "/contacto_agregar Otra Persona celular=912345678")
    assert "Ya está en el directorio" in _llano(r.texto) and r.operacion is None
    assert "No conozco «apodo»" in _llano(_corre(registro, "/contacto_agregar Ana Paz apodo=x").texto)
    assert "Hay varias instituciones" in _llano(_corre(registro, "/contacto_agregar Ana Paz institucion=Municipalidad").texto)
    assert "Falta un dato" in _corre(registro, "/contacto_agregar").texto
    assert d.creadas == []


def test_contacto_actualizar_es_parcial_y_con_confirmacion(registro, almacen, monkeypatch):
    from rimay import operaciones

    d = _DirectorioQueEscribe()
    _grupo(monkeypatch, directorio_v1=d)
    ctx = _ctx(registro, canal_id=5)
    r = asyncio.run(registro.atender("/contacto_actualizar 30 cargo=Directora, celular=900111222, area=-", ctx))
    texto = _llano(r.texto)
    assert r.operacion and d.editadas == []
    assert "Rosa Quispe Huamán" in texto and "Directora" in texto and "Área: (vacío)" in texto
    assert "900111222" not in texto and "Lo demás de la ficha queda como está" in texto
    r = asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert d.editadas == [(30, {"cargo": "Directora", "celular": "900111222", "area": ""}, 2)]
    assert "Ficha actualizada" in _llano(r.texto) and "900111222" not in _llano(r.texto)


def test_contacto_actualizar_dice_lo_que_no_procede(registro, almacen, monkeypatch):
    d = _DirectorioQueEscribe()
    _grupo(monkeypatch, directorio_v1=d)
    assert "No hay una persona activa con el número 99" in _llano(_corre(registro, "/contacto_actualizar 99 cargo=X").texto)
    assert "se cambia en Mi perfil" in _llano(_corre(registro, "/contacto_actualizar 30 correo=otra@ejemplo.pe").texto)
    assert "ya dice eso" in _llano(_corre(registro, "/contacto_actualizar 30 cargo=Jefa de área").texto)
    assert "No sé qué campo es «Directora»" in _llano(_corre(registro, "/contacto_actualizar 30 Directora").texto)
    assert "Falta un dato" in _corre(registro, "/contacto_actualizar Rosa").texto
    assert d.editadas == []


def test_sin_las_escrituras_del_directorio_responde_como_hoy(registro, almacen, monkeypatch):
    _grupo(monkeypatch, directorio_v1=_Directorio())                 # un Qillqa sin crear_persona ni editar_persona
    for texto in ("/contacto_agregar Ana Rojas Paz", "/contacto_actualizar 30 cargo=X"):
        r = _corre(registro, texto)
        assert "llega con la próxima actualización" in _llano(r.texto) and r.operacion is None
    _grupo(monkeypatch)                                                 # sin el Directorio
    assert "no está disponible" in _llano(_corre(registro, "/contacto_agregar Ana Rojas Paz").texto)


def test_las_escrituras_del_directorio_no_las_hace_un_invitado(registro, almacen, monkeypatch):
    d = _DirectorioQueEscribe()
    _grupo(monkeypatch, directorio_v1=d)
    r = _corre(registro, "/contacto_agregar Ana Rojas Paz", rol="invitado")
    assert r.operacion is None and d.creadas == []
    o = registro.buscar_orden("contacto_actualizar")
    assert o.escribe and not o.menu and o.temas == ("directorio",)
