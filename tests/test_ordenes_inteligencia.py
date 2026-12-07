"""Las órdenes de Inteligencia Legislativa (2026-11-10, `rimay/ordenes_extra/inteligencia.py`): la ficha de una norma,
El Peruano de un día, el acervo con el rol de quien pregunta, lo que se sigue, las alertas y los cuadernos. Puras: los
contratos «normas.v1» y «cuadernos.v1» se simulan, con datos inventados y neutros."""
import asyncio
import importlib
import re

import tiqsi.modulo

from rimay import chat


# --- contratos simulados ------------------------------------------------------------------------------------------------

_ALERTAS = [{"documento": "Oficio de ejemplo sobre agua", "tipo": "Oficio", "fecha": "2026-10-01", "ruta": "/inteligencia/documento/5",
             "en_curso": True, "nivel": 3,
             "normas": [{"norma": "ley_27444", "nombre": "Ley 27444", "motivo": "está derogada", "nivel": 3,
                         "ruta": "/inteligencia/norma/ley_27444", "alerta_id": 12, "tarea_id": 40}]},
            {"documento": "Informe de prueba", "tipo": "Informe", "fecha": "2026-09-01", "ruta": "/inteligencia/documento/6",
             "en_curso": False, "nivel": 2,
             "normas": [{"norma": "ley_30000", "nombre": "Ley 30000", "motivo": "podría estar suspendida (falta confirmarlo)",
                         "nivel": 2, "ruta": "/inteligencia/norma/ley_30000", "alerta_id": 13, "tarea_id": None}]}]

_PERUANO = {
    "2026-11-10": [{"titulo": "Decreto Supremo N.° 001-2026-SA: Decreto Supremo que aprueba un reglamento", "tipo": "norma",
                    "fecha": "2026-11-10", "entidad": "Ministerio de Salud", "cuadernillo": "Normas legales",
                    "enlace": "https://ejemplo.invalid/ds-001", "ruta": "/inteligencia/documento/90"},
                   {"titulo": "Resolución Ministerial N.° 10-2026-VIVIENDA: Designan a una persona", "tipo": "norma",
                    "fecha": "2026-11-10", "entidad": "Ministerio de Vivienda", "cuadernillo": "Normas legales",
                    "enlace": "", "ruta": "/inteligencia/documento/91"}],
    "2026-11-07": [{"titulo": "Resolución Ministerial N.° 5-2026-MINSA: Aprueban una guía", "tipo": "norma", "fecha": "2026-11-07",
                    "entidad": "Ministerio de Salud", "cuadernillo": "Normas legales", "enlace": "", "ruta": "/inteligencia/documento/80"}],
}


class _Normas:
    """«normas.v1» simulado: guarda lo que se le pidió."""

    def __init__(self):
        self.llamadas = []
        self.siguiendo = [{"id": 1, "objetivo": "norma:ley_30000", "clase": "norma", "creado_en": "2026-11-01", "titulo": "Ley de prueba",
                           "legible": "Ley 30000", "ruta": "/inteligencia/norma/ley_30000"},
                          {"id": 2, "objetivo": "pl:01234/2025-CR", "clase": "pl", "creado_en": "2026-11-02", "titulo": "Ley de caminos",
                           "legible": "PL 01234/2025-CR", "ruta": "/inteligencia/congreso/01234~2025-CR", "estado": "en comisión"}]
        self.alertas_cerradas = []

    async def ficha(self, entrada):
        llano = entrada.lower().replace(" ", "_")
        if "27444" in llano:
            return {"clave": "ley_27444", "legible": "Ley 27444", "titulo": "Ley del procedimiento de ejemplo", "ruta": "/inteligencia/norma/ley_27444"}
        if "30000" in llano:
            return {"clave": "ley_30000", "legible": "Ley 30000", "titulo": "Ley de prueba", "ruta": "/inteligencia/norma/ley_30000"}
        return None

    async def proyecto(self, valor):
        if "1234" in valor:
            return {"numero": "01234/2025-CR", "titulo": "Ley de caminos", "estado": "en comisión", "fecha": "2025-05-02",
                    "proponente": "Congreso", "ruta": "/inteligencia/congreso/01234~2025-CR"}
        return None

    async def norma_completa(self, entrada, usuario_id=0):
        self.llamadas.append(("norma_completa", entrada, usuario_id))
        n = await self.ficha(entrada)
        if n is None:
            raise ValueError("Esa norma no está en el acervo.")
        return {**n, "tipo": "Ley", "numero": "27444", "anio": 2001, "publicada": "2001-04-11", "calibre_id": None,
                "vigencia": {"estado": "modificada", "propuesto": "derogada"}, "linea": [],
                "entrantes": [{"tipo": "modifica", "origen_legible": "Ley 31000", "destino_legible": "Ley 27444", "fecha": "2025-01-02",
                               "estado_verificacion": "verificada_script", "parcial": False}],
                "salientes": [], "proyectos": [{"numero": "01234/2025-CR", "titulo": "Ley de caminos", "estado": "en comisión"}],
                "documento": None, "articulos": [], "sigo": None, "edita": False,
                "enlaces": {"spij": "https://ejemplo.invalid/spij", "elperuano": "https://ejemplo.invalid/ep"}}

    async def buscar_acervo(self, q, rol=None, limite=5, usuario_id=0):
        self.llamadas.append(("buscar_acervo", q, rol, limite, usuario_id))
        resultados = [{"titulo": "Ley 27444 sobre agua", "tipo": "norma", "fecha": "2001-04-11", "fuente": "spij", "pasaje": "el agua",
                       "ruta": "/inteligencia/documento/1", "enlace": ""},
                      {"titulo": "Oficio interno sobre agua", "tipo": "documento", "fecha": "2026-10-01", "fuente": "qillqa",
                       "pasaje": "agua", "ruta": "/inteligencia/documento/2", "enlace": ""},
                      {"titulo": "Nota: agua rural", "tipo": "nota", "fecha": "2026-10-03", "fuente": "cuadernos", "pasaje": "agua",
                       "ruta": "/inteligencia/documento/3", "enlace": ""}]
        return {"total": len(resultados), "resultados": resultados[:limite]}

    async def peruano_del_dia(self, fecha=None, limite=40):
        self.llamadas.append(("peruano_del_dia", fecha, limite))
        if fecha and fecha not in _PERUANO and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", fecha):
            raise ValueError("Fecha no válida (AAAA-MM-DD).")
        dia = fecha or "2026-11-10"
        normas = _PERUANO.get(dia, [])
        return {"fecha": dia, "hoy": "2026-11-10", "total": len(normas), "normas": normas[:limite],
                "dias": [{"fecha": "2026-11-10", "n": 2}, {"fecha": "2026-11-07", "n": 1}],
                "ultima_lectura": {"en": "2026-11-10T07:00:00-05:00", "error": "", "nuevos": 2}}

    async def resumen_hoy(self, usuario_id=0):
        self.llamadas.append(("resumen_hoy", usuario_id))
        return {"fecha": "2026-11-10", "frase": "2 documentos citan normas que cambiaron.",
                "cifras": {"alertas": 2, "por_revisar": 1, "normas_citadas": 9}, "alertas": _ALERTAS,
                "cambios": [{"fecha": "2026-11-05", "texto": "La Ley 31000 modificó la Ley 27444", "seguro": True}],
                "peruano": [], "congreso": [{"numero": "01234/2025-CR", "titulo": "Ley de caminos", "estado": "en comisión"}]}

    async def seguidas(self, usuario_id, clase=""):
        self.llamadas.append(("seguidas", usuario_id, clase))
        if not usuario_id:
            raise ValueError("Falta saber quién lo pide.")
        if usuario_id != 7:
            return []
        return [x for x in self.siguiendo if not clase or x["clase"] == clase]

    async def seguir(self, norma, usuario_id):
        self.llamadas.append(("seguir", norma, usuario_id))
        return {"id": 9, "objetivo": f"norma:{norma}", "creado_en": "2026-11-10", "legible": "Ley 27444", "ruta": "/inteligencia/norma/ley_27444"}

    async def dejar_de_seguir(self, norma, usuario_id):
        self.llamadas.append(("dejar_de_seguir", norma, usuario_id))
        return {"ok": True, "objetivo": f"norma:{norma}", "legible": "Ley 30000"}

    async def cerrar_alerta(self, alerta_id, usuario_id, estado="atendida", nota=""):
        self.alertas_cerradas.append((alerta_id, usuario_id, estado, nota))
        return {"id": alerta_id, "estado": estado, "norma": "ley_27444", "legible": "Ley 27444", "motivo": "está derogada",
                "nota": nota, "documento_id": 5, "ruta": "/inteligencia/norma/ley_27444"}


class _Cuadernos:
    """«cuadernos.v1» simulado."""

    def __init__(self):
        self.llamadas = []
        self.lista = [{"id": 4, "titulo": "Agua potable rural", "resumen": "El acceso al agua en zonas rurales", "ruta": "/inteligencia/tema/4"},
                      {"id": 7, "titulo": "Caminos vecinales", "resumen": "", "ruta": "/inteligencia/tema/7"}]

    async def temas(self):
        return list(self.lista)

    async def cuaderno(self, tema, usuario_id):
        self.llamadas.append(("cuaderno", tema, usuario_id))
        if not usuario_id:
            raise ValueError("Los cuadernos son del equipo de la entidad.")
        t = str(tema).strip().lstrip("#")
        hallado = next((x for x in self.lista if str(x["id"]) == t or x["titulo"].lower() == t.lower()), None)
        if hallado is None:
            raise ValueError("Ese tema no existe.")
        return {**hallado, "estado": "activo", "ficha": {},
                "fuentes": [{"clave": "norma:ley_27444", "nota": "base", "titulo": "Ley 27444", "tipo": "norma", "ruta": "", "enlace": "",
                             "visible": True},
                            {"clave": "calibre:1", "nota": "", "titulo": "", "tipo": "", "ruta": "", "enlace": "", "visible": False}],
                "notas": [{"id": 31, "tipo": "Apunte", "titulo": "Lo que dijo la entidad", "estado": "publicada", "actualizada": "",
                           "publicada_en": "2026-11-01", "ruta": "/inteligencia/nota/31"},
                          {"id": 32, "tipo": "Apunte", "titulo": "Borrador de prueba", "estado": "borrador", "actualizada": "2026-11-02",
                           "publicada_en": "", "ruta": "/inteligencia/nota/32"}],
                "sigo": False, "edita": True}

    async def nota(self, nota_id):
        if nota_id != 31:
            return None
        return {"id": 31, "tipo": "Apunte", "titulo": "Lo que dijo la entidad", "tema_id": 4, "texto": "Primer párrafo.\nSegundo.",
                "ruta": "/inteligencia/nota/31", "afirmaciones": [{"clase": "hecho", "texto": "La entidad respondió.", "citas": ["Ley N.° 27444, art. 5"]}]}

    async def crear_nota(self, tema, texto, usuario_id, titulo="", tipo="apunte"):
        self.llamadas.append(("crear_nota", tema, texto, usuario_id))
        return {"id": 50, "titulo": texto.splitlines()[0][:80], "tipo": tipo, "tipo_nombre": "Apunte", "estado": "borrador",
                "tema_id": tema, "tema": "Agua potable rural", "ruta": "/inteligencia/nota/50"}

    async def sumar_fuente(self, tema, fuente, usuario_id, nota=""):
        self.llamadas.append(("sumar_fuente", tema, fuente, usuario_id, nota))
        return {"id": 3, "tema_id": tema, "clave": "norma:ley_30000", "legible": "Ley 30000", "ruta": "/inteligencia/norma/ley_30000"}

    async def crear_tema(self, titulo, usuario_id, resumen=""):
        self.llamadas.append(("crear_tema", titulo, usuario_id, resumen))
        return {"id": 8, "titulo": titulo, "ruta": "/inteligencia/tema/8"}


def _grupo(monkeypatch, normas, cuadernos):
    contratos = {"normas.v1": normas, "cuadernos.v1": cuadernos}
    monkeypatch.setattr(tiqsi.modulo, "opcional", lambda nombre: contratos.get(nombre))
    importlib.reload(importlib.import_module("rimay.ordenes_extra.inteligencia"))


def _ctx(registro, rol="asesor", usuario_id=7, tema="inteligencia", **extra):
    return registro.Contexto(cuenta="ana", usuario_id=usuario_id, rol=rol, tema=tema, base="https://qillqa.invalid", **extra)


def _r(registro, texto, ctx):
    return asyncio.run(registro.atender(texto, ctx))


# --- registro -------------------------------------------------------------------------------------------------------

def test_nombres_temas_alias_y_menu(registro, monkeypatch):
    _grupo(monkeypatch, _Normas(), _Cuadernos())
    mias = [o for o in registro.REGISTRO if o.modulo == "inteligencia"]
    for o in mias:
        assert re.fullmatch(r"[a-z0-9_]{1,32}", o.nombre), o.nombre
        assert all(re.fullmatch(r"[a-z0-9_]{1,32}", a) for a in o.alias), o.alias
        assert o.temas and set(o.temas) <= set(chat.ORDEN_TEMAS), (o.nombre, o.temas)
        assert not o.escribe or not o.menu, o.nombre                       # las que escriben, fuera del menú
    assert len([o for o in mias if o.menu]) <= 8
    nombres = [o.nombre for o in registro.REGISTRO]
    assert len(nombres) == len(set(nombres))                               # una orden por capacidad, sin duplicados
    alias = {"elperuano_dia": "normas", "norma_guardar": "seguir", "alertas_normativas": "alertas",
             "alerta_normativa_revisar": "cerrar_alerta", "proyecto_congreso": "pl", "normas_resumen": "elperuano",
             "proyectos_congreso": "pls", "proyectos_congreso_similares": "parecidos", "proposicion": "pl"}
    for a, nombre in alias.items():
        assert registro.buscar_orden(a).nombre == nombre, a
    assert {o.nombre for o in mias if o.escribe} == {"seguir", "dejar_de_seguir", "cerrar_alerta", "nota", "cuaderno_agregar",
                                                     "cuaderno_crear"}


def test_con_el_modulo_apagado(registro, monkeypatch):
    _grupo(monkeypatch, None, None)
    ctx = _ctx(registro)
    for texto in ("/norma Ley 27444", "/normas", "/cuaderno 4", "/seguir Ley 27444", "/nota 4 Un texto de prueba"):
        r = _r(registro, texto, ctx)
        assert "no está disponible" in r.texto and r.operacion is None, texto


# --- lecturas -------------------------------------------------------------------------------------------------------

def test_norma_ficha_completa_con_la_cuenta(registro, monkeypatch):
    normas = _Normas()
    _grupo(monkeypatch, normas, _Cuadernos())
    r = _r(registro, "/norma Ley 27444", _ctx(registro))
    assert ("norma_completa", "Ley 27444", 7) in normas.llamadas
    assert "LEY 27444" in r.texto and "Modifica por Ley 31000" in r.texto and "PL 01234/2025-CR" in r.texto
    assert "https://qillqa.invalid/inteligencia/norma/ley_27444" in r.texto and "SPIJ" in r.texto
    assert [b.orden for b in r.botones][:2] == ["/seguir Ley 27444", "/antecedentes Ley 27444"]
    assert "no está en el acervo" in _r(registro, "/norma Ley 99999", _ctx(registro)).texto


def test_pl_con_seguir_parecidos_y_antecedentes(registro, monkeypatch):
    _grupo(monkeypatch, _Normas(), _Cuadernos())
    r = _r(registro, "/proyecto_congreso 1234/2025-CR", _ctx(registro, tema="congreso-proyectos"))
    assert "01234/2025-CR" in r.texto and "Lo sigue" in r.texto
    assert [b.orden for b in r.botones] == ["/dejar_de_seguir pl:01234/2025-CR", "/parecidos 01234/2025-CR", "/antecedentes 01234/2025-CR"]


def test_normas_de_un_dia_y_navegacion(registro, monkeypatch):
    normas = _Normas()
    _grupo(monkeypatch, normas, _Cuadernos())
    r = _r(registro, "/normas 10/11/2026", _ctx(registro, tema="normas-del-dia"))
    assert ("peruano_del_dia", "2026-11-10", 200) in normas.llamadas
    assert "Decreto Supremo N.° 001-2026-SA" in r.texto and 'href="https://ejemplo.invalid/ds-001"' in r.texto
    assert [b.orden for b in r.botones] == ["/normas 2026-11-07"]
    r = _r(registro, "/elperuano_dia 2026-11-07", _ctx(registro))
    assert [b.orden for b in r.botones] == ["/normas 2026-11-10"]
    assert "Falta un dato" in _r(registro, "/normas salud", _ctx(registro)).texto


def test_normas_de_una_entidad_en_varios_dias(registro, monkeypatch):
    normas = _Normas()
    _grupo(monkeypatch, normas, _Cuadernos())
    r = _r(registro, "/normas_entidad ministerio de salud", _ctx(registro))
    assert "001-2026-SA" in r.texto and "5-2026-MINSA" in r.texto and "VIVIENDA" not in r.texto
    assert "2 normas" in r.texto


def test_acervo_y_normas_tema_con_el_rol_de_quien_pregunta(registro, monkeypatch):
    normas = _Normas()
    _grupo(monkeypatch, normas, _Cuadernos())
    r = _r(registro, "/acervo agua", _ctx(registro, usuario_id=11, privado=True))     # «Mis notas»: con su rol
    assert ("buscar_acervo", "agua", None, 5, 11) in normas.llamadas and "Oficio interno" in r.texto
    r = _r(registro, "/normas_tema agua", _ctx(registro, usuario_id=11, privado=True))
    assert "Ley 27444 sobre agua" in r.texto and "Oficio interno" not in r.texto


def test_seguidas_filtra_por_el_tema(registro, monkeypatch):
    normas = _Normas()
    _grupo(monkeypatch, normas, _Cuadernos())
    r = _r(registro, "/seguidas", _ctx(registro, tema="congreso-proyectos"))
    assert ("seguidas", 7, "pl") in normas.llamadas and "PL 01234/2025-CR" in r.texto and "/seguidas todo" in r.texto
    r = _r(registro, "/seguidas todo", _ctx(registro, tema="congreso-proyectos"))
    assert "Ley 30000" in r.texto and "PL 01234/2025-CR" in r.texto
    assert "/norma Ley 30000" in [b.orden for b in r.botones]


def test_alertas_con_su_numero_y_una_alerta(registro, monkeypatch):
    normas = _Normas()
    _grupo(monkeypatch, normas, _Cuadernos())
    r = _r(registro, "/alertas_normativas", _ctx(registro))
    assert ("resumen_hoy", 7) in normas.llamadas
    assert "#12" in r.texto and "#13" in r.texto and "Cambios recientes" in r.texto
    assert [b.orden for b in r.botones] == ["/alerta_normativa 12", "/alerta_normativa 13"]
    r = _r(registro, "/alertas 30000", _ctx(registro))
    assert "#13" in r.texto and "#12" not in r.texto
    r = _r(registro, "/alerta_normativa 12", _ctx(registro))
    assert "Derogada o suspendida" in r.texto and "Oficio de ejemplo" in r.texto
    assert [b.orden for b in r.botones] == ["/cerrar_alerta 12", "/cerrar_alerta 12 no aplica", "/norma Ley 27444", "/tarea 40"]
    assert "No hay una alerta abierta N.º 99" in _r(registro, "/alerta_normativa 99", _ctx(registro)).texto


def test_cuadernos_cuaderno_y_nota_publicada(registro, monkeypatch):
    cuadernos = _Cuadernos()
    _grupo(monkeypatch, _Normas(), cuadernos)
    r = _r(registro, "/cuadernos agua", _ctx(registro, tema="cuadernos"))
    assert "Agua potable rural" in r.texto and "Caminos" not in r.texto and r.botones[0].orden == "/cuaderno 4"
    r = _r(registro, "/cuaderno 4", _ctx(registro, tema="cuadernos", privado=True))
    assert ("cuaderno", "4", 7) in cuadernos.llamadas
    assert "Borrador de prueba" in r.texto and "1 más que su cuenta no puede ver" in r.texto
    assert [b.orden for b in r.botones] == ["/seguir tema:4", "/cuaderno_nota 31"]
    r = _r(registro, "/cuaderno 99", _ctx(registro, tema="cuadernos"))
    assert "Ese tema no existe." in r.texto and "/cuadernos" in r.texto
    r = _r(registro, "/cuaderno_nota 31", _ctx(registro))
    assert "Primer párrafo.\nSegundo." in r.texto and "Ley N.° 27444, art. 5" in r.texto
    r = _r(registro, "/cuaderno_buscar agua", _ctx(registro, privado=True))
    assert "Agua potable rural" in r.texto and "Nota: agua rural" in r.texto and "Oficio interno" not in r.texto


def test_buscadores(registro, monkeypatch):
    _grupo(monkeypatch, _Normas(), _Cuadernos())
    r = asyncio.run(registro.buscar_en_todo("agua", _ctx(registro)))
    assert "Ley 27444 sobre agua" in r.texto and "Agua potable rural" in r.texto


# --- escrituras: nada se escribe sin el «sí» ------------------------------------------------------------------------

def test_seguir_pide_confirmacion_y_aplica(registro, almacen, monkeypatch):
    from rimay import operaciones

    normas = _Normas()
    _grupo(monkeypatch, normas, _Cuadernos())
    ctx = _ctx(registro, rol="secretaria")                          # cualquier cuenta del equipo puede seguir
    r = _r(registro, "/norma_guardar Ley 27444", ctx)
    assert r.operacion and not [x for x in normas.llamadas if x[0] == "seguir"]
    r = asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert ("seguir", "ley_27444", 7) in normas.llamadas and "Ahora sigue" in r.texto
    assert "Ya sigue Ley 30000" in _r(registro, "/seguir Ley 30000", ctx).texto
    assert "no está en el acervo" in _r(registro, "/seguir Ley 99999", ctx).texto
    r = _r(registro, "/seguir 1234/2025-CR", _ctx(registro, usuario_id=8))
    assert r.operacion and "PL 01234/2025-CR" in r.texto
    r = _r(registro, "/seguir tema 4", _ctx(registro, usuario_id=8))
    assert r.operacion and "Agua potable rural" in r.texto


def test_dejar_de_seguir(registro, almacen, monkeypatch):
    from rimay import operaciones

    normas = _Normas()
    _grupo(monkeypatch, normas, _Cuadernos())
    ctx = _ctx(registro)
    assert "No sigue «Ley 27444»" in _r(registro, "/dejar_de_seguir Ley 27444", ctx).texto
    r = _r(registro, "/dejar_de_seguir Ley 30000", ctx)
    assert r.operacion
    asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert ("dejar_de_seguir", "ley_30000", 7) in normas.llamadas
    r = _r(registro, "/dejar_de_seguir PL 01234/2025-CR", ctx)
    assert r.operacion
    asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert ("dejar_de_seguir", "pl:01234/2025-CR", 7) in normas.llamadas


def test_cerrar_alerta(registro, almacen, monkeypatch):
    from rimay import operaciones

    normas = _Normas()
    _grupo(monkeypatch, normas, _Cuadernos())
    ctx = _ctx(registro)
    r = _r(registro, "/alerta_normativa_revisar 12 no aplica Se revisó el oficio", ctx)
    assert r.operacion and "no aplica" in r.texto and "Ley 27444" in r.texto and normas.alertas_cerradas == []
    r = asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert normas.alertas_cerradas == [(12, 7, "no_aplica", "Se revisó el oficio")] and "no aplica" in r.texto
    assert "Solo los asesores cierran" in _r(registro, "/cerrar_alerta 12", _ctx(registro, rol="secretaria")).texto
    assert "No hay una alerta abierta N.º 99" in _r(registro, "/cerrar_alerta 99", ctx).texto
    r = _r(registro, "/cerrar_alerta 99 reabrir", ctx)
    assert r.operacion and "reabrirla" in r.texto
    assert "Falta un dato" in _r(registro, "/cerrar_alerta", ctx).texto


def test_nota_en_borrador(registro, almacen, monkeypatch):
    from rimay import operaciones

    cuadernos = _Cuadernos()
    _grupo(monkeypatch, _Normas(), cuadernos)
    ctx = _ctx(registro, tema="cuadernos")
    r = _r(registro, "/nota 4 Lo que dijo la entidad\nSegundo párrafo", ctx)
    assert r.operacion and "borrador" in r.texto and "Agua potable rural" in r.texto
    assert not [x for x in cuadernos.llamadas if x[0] == "crear_nota"]
    r = asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert ("crear_nota", 4, "Lo que dijo la entidad\nSegundo párrafo", 7) in cuadernos.llamadas and "N.º 50" in r.texto
    r = _r(registro, "/nota Caminos vecinales: Una idea para el tema", ctx)
    assert r.operacion and "Caminos vecinales" in r.texto
    assert "Falta un dato" in _r(registro, "/nota sin tema", ctx).texto
    assert "Solo los asesores" in _r(registro, "/nota 4 Un texto", _ctx(registro, rol="prensa")).texto
    assert "Ese tema no existe." in _r(registro, "/nota 99 Un texto", ctx).texto


def test_cuaderno_agregar_y_crear(registro, almacen, monkeypatch):
    from rimay import operaciones

    cuadernos = _Cuadernos()
    _grupo(monkeypatch, _Normas(), cuadernos)
    ctx = _ctx(registro, tema="cuadernos")
    r = _r(registro, "/cuaderno_agregar 4 Ley 30000 | base del análisis", ctx)
    assert r.operacion and "Ley 30000" in r.texto and "base del análisis" in r.texto
    asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert ("sumar_fuente", 4, "Ley 30000", 7, "base del análisis") in cuadernos.llamadas
    assert "Ya está" in _r(registro, "/cuaderno_agregar 4 Ley 27444", ctx).texto
    assert "no está en el acervo" in _r(registro, "/cuaderno_agregar 4 Ley 99999", ctx).texto
    r = _r(registro, "/cuaderno_crear Riego tecnificado | Lo que hay sobre riego", ctx)
    assert r.operacion and "Riego tecnificado" in r.texto
    r = asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert ("crear_tema", "Riego tecnificado", 7, "Lo que hay sobre riego") in cuadernos.llamadas and "N.º 8" in r.texto
    assert "Ya hay un cuaderno con ese título" in _r(registro, "/cuaderno_crear Agua potable rural", ctx).texto


def test_un_invitado_no_escribe(registro, almacen, monkeypatch):
    normas = _Normas()
    _grupo(monkeypatch, normas, _Cuadernos())
    r = _r(registro, "/seguir Ley 27444", _ctx(registro, rol="invitado"))
    assert r.operacion is None and "Sin permiso" in r.texto


# --- frases sin «/» -------------------------------------------------------------------------------------------------

def test_frases(registro, monkeypatch):
    from rimay import intenciones

    _grupo(monkeypatch, _Normas(), _Cuadernos())
    ctx = _ctx(registro, tema="consultas")
    assert intenciones.a_orden("quiero seguir la ley 27444", ctx) == "/seguir ley 27444"
    assert intenciones.a_orden("dejar de seguir la ley 30000", ctx) == "/dejar_de_seguir ley 30000"
    assert intenciones.a_orden("cerrar la alerta 12", ctx) == "/cerrar_alerta 12"
    assert intenciones.a_orden("alerta 12", ctx) == "/alerta_normativa 12"
    assert intenciones.a_orden("normas del 10/11", ctx) == "/normas 10/11"
    assert intenciones.a_orden("alertas", ctx) == "/alertas"
    assert intenciones.a_orden("cuaderno sobre agua potable", ctx) == "/cuaderno agua potable"


# --- revisión del 2026-11-10: confirma otro, el tema compartido y las frases sin dato --------------------------------

def _admin(registro):
    return _ctx(registro, rol="administrador", usuario_id=1)


def test_si_confirma_otro_se_aplica_sobre_quien_pidio(registro, almacen, monkeypatch):
    from rimay import operaciones

    normas, cuadernos = _Normas(), _Cuadernos()
    _grupo(monkeypatch, normas, cuadernos)
    admin = _admin(registro)

    r = _r(registro, "/seguir Ley 27444", _ctx(registro, rol="secretaria", usuario_id=8))
    r = asyncio.run(operaciones.resolver(r.operacion, "s", admin))
    assert ("seguir", "ley_27444", 8) in normas.llamadas and ("seguir", "ley_27444", 1) not in normas.llamadas
    assert "<b>ana</b> ahora sigue" in r.texto

    r = _r(registro, "/dejar_de_seguir Ley 30000", _ctx(registro))                 # lo sigue la cuenta 7
    r = asyncio.run(operaciones.resolver(r.operacion, "s", admin))
    assert ("dejar_de_seguir", "ley_30000", 7) in normas.llamadas and "dejó de seguir" in r.texto

    r = _r(registro, "/nota 4 Texto de la asesora", _ctx(registro, tema="cuadernos"))
    asyncio.run(operaciones.resolver(r.operacion, "s", admin))
    assert ("crear_nota", 4, "Texto de la asesora", 7) in cuadernos.llamadas

    r = _r(registro, "/cuaderno_agregar 4 Ley 30000", _ctx(registro, tema="cuadernos"))
    asyncio.run(operaciones.resolver(r.operacion, "s", admin))
    assert ("sumar_fuente", 4, "Ley 30000", 7, "") in cuadernos.llamadas

    r = _r(registro, "/cuaderno_crear Riego tecnificado", _ctx(registro, tema="cuadernos"))
    r = asyncio.run(operaciones.resolver(r.operacion, "s", admin))
    assert ("crear_tema", "Riego tecnificado", 7, "") in cuadernos.llamadas and "lo sigue <b>ana</b>" in r.texto

    # Cerrar una alerta registra a quien la cierra: la de quien confirma.
    r = _r(registro, "/cerrar_alerta 12", _ctx(registro))
    asyncio.run(operaciones.resolver(r.operacion, "s", admin))
    assert normas.alertas_cerradas == [(12, 1, "atendida", "")]


def test_en_un_tema_compartido_el_acervo_se_busca_con_lo_del_equipo(registro, monkeypatch):
    normas = _Normas()
    _grupo(monkeypatch, normas, _Cuadernos())
    en_tema = _ctx(registro, usuario_id=11, canal_id=3)
    r = _r(registro, "/acervo agua", en_tema)
    assert ("buscar_acervo", "agua", "diputado", 5, 0) in normas.llamadas and "lo que ve todo el equipo" in r.texto
    for texto in ("/normas_tema agua", "/cuaderno_buscar agua"):
        normas.llamadas.clear()
        _r(registro, texto, en_tema)
        assert ("buscar_acervo", "agua", "diputado", 10, 0) in normas.llamadas, texto
    normas.llamadas.clear()
    asyncio.run(registro.buscar_en_todo("agua", en_tema))
    assert ("buscar_acervo", "agua", "diputado", 5, 0) in normas.llamadas
    assert not [x for x in normas.llamadas if x[0] == "buscar_acervo" and x[4]]   # nunca con el rol propio en un tema
    # Lo mismo sin canal en Telegram: lo lee todo el grupo.
    normas.llamadas.clear()
    _r(registro, "/acervo agua", _ctx(registro, usuario_id=11, origen="telegram", tema=""))
    asyncio.run(registro.buscar_en_todo("agua", _ctx(registro, usuario_id=11, origen="telegram", tema="")))
    assert normas.llamadas and not [x for x in normas.llamadas if x[0] == "buscar_acervo" and x[4]]


def test_en_un_tema_compartido_el_cuaderno_no_muestra_borradores(registro, monkeypatch):
    _grupo(monkeypatch, _Normas(), _Cuadernos())
    r = _r(registro, "/cuaderno 4", _ctx(registro, tema="cuadernos", canal_id=3))
    assert "Lo que dijo la entidad" in r.texto and "Borrador de prueba" not in r.texto
    assert "Notas publicadas (1)" in r.texto and "Ley 27444" in r.texto
    # Sin canal en Telegram (el General, un tema sin canal de Qillqa, un grupo sin temas) también es compartido.
    for ctx in (_ctx(registro, tema="cuadernos", origen="telegram"), _ctx(registro, tema="", origen="telegram")):
        r = _r(registro, "/cuaderno 4", ctx)
        assert "Borrador de prueba" not in r.texto and "Notas publicadas (1)" in r.texto
    r = _r(registro, "/cuaderno 4", _ctx(registro, tema="cuadernos", privado=True))  # en «Mis notas», su cuenta
    assert "Borrador de prueba" in r.texto


def test_frases_de_lista_no_traen_filtro(registro, monkeypatch):
    from rimay import intenciones

    _grupo(monkeypatch, _Normas(), _Cuadernos())
    for tema in ("consultas", "normas-del-dia"):
        ctx = _ctx(registro, tema=tema)
        assert intenciones.a_orden("bot, alertas normativas de hoy", ctx) == "/alertas", tema
    ctx = _ctx(registro, tema="consultas")
    assert intenciones.a_orden("alertas abiertas", ctx) == "/alertas"
    r = _r(registro, "/alertas", ctx)
    assert "#12" in r.texto and "No hay alertas abiertas" not in r.texto
    assert intenciones.a_orden("muestrame los cuadernos de investigacion", ctx) == "/cuadernos"
    r = _r(registro, "/cuadernos", ctx)
    assert "2 temas" in r.texto
    assert intenciones.a_orden("cuadernos sobre agua", ctx) == "/cuadernos agua"


def test_norma_con_el_tipo_como_lo_da_yachay(registro, monkeypatch):
    """Yachay da el tipo como clave («decreto_supremo»): la ficha lo muestra legible (prueba aislada del 2026-11-10)."""
    normas = _Normas()
    original = normas.norma_completa

    async def _con_clave(entrada, usuario_id=0):
        return {**await original(entrada, usuario_id), "tipo": "decreto_supremo"}

    normas.norma_completa = _con_clave
    _grupo(monkeypatch, normas, _Cuadernos())
    r = _r(registro, "/norma Ley 27444", _ctx(registro))
    assert "<b>Tipo:</b> Decreto supremo" in r.texto and "decreto_supremo" not in r.texto


def test_el_pie_de_cuadernos_nombra_uno_que_existe(registro, monkeypatch):
    """El pie decía siempre «/cuaderno 4» aunque no hubiera un cuaderno 4 (prueba aislada del 2026-11-10)."""
    cuadernos = _Cuadernos()
    _grupo(monkeypatch, _Normas(), cuadernos)
    r = _r(registro, "/cuadernos caminos", _ctx(registro, tema="cuadernos"))
    primero = r.botones[0].orden
    assert primero != "/cuaderno 4" and f"Uno: {primero}" in r.texto


# --- lo que llegó a «normas.v1» el 2026-11-12 ----------------------------------------------------------------------------

class _NormasNuevas(_Normas):
    """«normas.v1» con `alerta(id)` (abierta o cerrada) y `peruano(entidad, desde, hasta)`."""

    cerradas = {14: {"estado": "atendida", "nota": "Se corrigió el oficio"}}

    async def alerta(self, alerta_id, usuario_id=0):
        self.llamadas.append(("alerta", alerta_id, usuario_id))
        for a in _ALERTAS:
            for n in a["normas"]:
                if n["alerta_id"] == alerta_id:
                    doc = {k: v for k, v in a.items() if k != "normas"}
                    return {**n, "estado": "nueva", "abierta": True, "nota": "", "documento": doc}
        if alerta_id in self.cerradas:
            return {"alerta_id": alerta_id, "norma": "ley_28000", "nombre": "Ley 28000", "motivo": "cambió después", "nivel": 1,
                    "tarea_id": None, "ruta": "/inteligencia/norma/ley_28000", "abierta": False, **self.cerradas[alerta_id],
                    "documento": {"documento": "Carta cerrada", "tipo": "Documento", "fecha": "2026-08-01",
                                  "ruta": "/inteligencia/documento/7", "en_curso": False}}
        return None

    async def peruano(self, entidad="", desde="", hasta="", limite=40):
        self.llamadas.append(("peruano", entidad, desde, hasta, limite))
        todas = [x for dia in sorted(_PERUANO, reverse=True) for x in _PERUANO[dia]
                 if (not desde or x["fecha"] >= desde) and (not hasta or x["fecha"] <= hasta)
                 and all(p in x["entidad"].lower() for p in entidad.lower().split())]
        return {"desde": desde or "2026-10-28", "hasta": hasta or "2026-11-10", "entidad": entidad, "total": len(todas),
                "normas": todas[:limite]}


def test_normas_de_una_entidad_en_una_sola_lectura(registro, monkeypatch):
    normas = _NormasNuevas()
    _grupo(monkeypatch, normas, _Cuadernos())
    r = _r(registro, "/normas_entidad ministerio de salud", _ctx(registro))
    assert ("peruano", "ministerio de salud", "", "", 200) in normas.llamadas
    assert not [x for x in normas.llamadas if x[0] == "peruano_del_dia"]
    assert "001-2026-SA" in r.texto and "5-2026-MINSA" in r.texto and "VIVIENDA" not in r.texto and "2 normas" in r.texto
    assert "del 28/10/2026 al 10/11/2026" in r.texto
    r = _r(registro, "/normas_entidad ministerio de salud 07/11/2026", _ctx(registro))
    assert normas.llamadas[-1] == ("peruano", "ministerio de salud", "2026-11-07", "2026-11-07", 200) and "1 norma" in r.texto


def test_una_alerta_cerrada_se_ve_y_se_reabre(registro, almacen, monkeypatch):
    normas = _NormasNuevas()
    _grupo(monkeypatch, normas, _Cuadernos())
    ctx = _ctx(registro)
    r = _r(registro, "/alerta_normativa 12", ctx)
    assert ("alerta", 12, 7) in normas.llamadas and ("resumen_hoy", 7) not in normas.llamadas
    assert "Oficio de ejemplo" in r.texto and "Cerrada" not in r.texto and "/cerrar_alerta 12" in [b.orden for b in r.botones]
    r = _r(registro, "/alerta_normativa 14", ctx)
    assert "Cerrada: atendida" in r.texto and "Se corrigió el oficio" in r.texto and "Carta cerrada" in r.texto
    assert [b.orden for b in r.botones] == ["/cerrar_alerta 14 reabrir", "/norma Ley 28000"]
    assert "ya está cerrada (atendida)" in _r(registro, "/cerrar_alerta 14", ctx).texto
    assert _r(registro, "/cerrar_alerta 14 reabrir", ctx).operacion
    assert "ya está abierta" in _r(registro, "/cerrar_alerta 12 reabrir", ctx).texto
    assert "No hay una alerta abierta N.º 99" in _r(registro, "/alerta_normativa 99", ctx).texto
