"""Las órdenes del Legislativo (2026-11-10, `rimay/ordenes_extra/legislativo.py`): los proyectos de la entidad y sus
partes, los del Congreso, sus antecedentes y parecidos, y las sesiones. Puras: los contratos se simulan (datos
inventados)."""
import asyncio
import importlib

import pytest
import tiqsi.modulo

from rimay import chat
from rimay import ordenes_formato as f


# --- contratos simulados ------------------------------------------------------------------------------------------------

def _fila(i, codigo, titulo, estado, etiqueta, **extra):
    return {"id": i, "codigo": codigo, "titulo": titulo, "estado": estado, "estado_etiqueta": etiqueta, "numero_oficial": None,
            "materia": "Agua y saneamiento", "comisiones": ["Comisión de Salud"], "responsable_id": 7, "n_documentos": 0,
            "n_partes": 4, "n_partes_aprobadas": 2, "n_partes_observadas": 1, "pendiente": True, **extra}


class _Proyectos:
    def __init__(self):
        self.llamadas, self.observadas = [], []
        self.filas = [
            _fila(2, "PL-2026-002", "Ley de agua potable rural", "en_elaboracion", "en elaboración", n_documentos=2),
            _fila(1, "PL-2026-001", "Ley de caminos vecinales", "en_comision", "en comisión", numero_oficial="1234/2025-CR",
                  pendiente=False),
        ]

    async def resumenes(self):
        self.llamadas.append(("resumenes",))
        return list(self.filas)

    async def pendientes(self):
        self.llamadas.append(("pendientes",))
        return [x for x in self.filas if x["pendiente"]]

    async def observados(self):
        self.llamadas.append(("observados",))
        return [x for x in self.filas if x["n_partes_observadas"]]

    async def por_tema(self, tema):
        self.llamadas.append(("por_tema", tema))
        return [x for x in self.filas if tema.lower() in x["titulo"].lower()]

    async def partes(self, proyecto):
        self.llamadas.append(("partes", proyecto))
        x = next(x for x in self.filas if x["id"] == proyecto)
        return {"proyecto": {"id": x["id"], "codigo": x["codigo"], "titulo": x["titulo"], "estado": x["estado"],
                             "estado_etiqueta": x["estado_etiqueta"], "numero_oficial": x["numero_oficial"] or "",
                             "responsable": "Ana Prueba", "pendiente": x["pendiente"], "enlace": f"/proyectos/{x['id']}"},
                "partes": [
                    {"clave": "exposicion", "titulo": "Exposición de motivos", "estado": "aprobada", "estado_etiqueta": "aprobada",
                     "obligatoria": True, "responsable": "Ana Prueba", "version": 3, "editando": "", "comentarios": []},
                    {"clave": "articulado", "titulo": "Articulado", "estado": "en_revision", "estado_etiqueta": "en revisión",
                     "obligatoria": True, "responsable": "Luis Ejemplo", "version": 2, "editando": "Luis Ejemplo",
                     "comentarios": [{"texto": "Falta el artículo 3", "autor": "Ana Prueba", "resuelto": False}]},
                    {"clave": "costo", "titulo": "Análisis costo beneficio", "estado": "observada", "estado_etiqueta": "observada",
                     "obligatoria": False, "responsable": "", "version": 1, "editando": "", "comentarios": []},
                ],
                "avance": {"fases_hechas": 1, "fases_total": 4, "partes_aprobadas": 1, "partes_total": 2, "tareas_abiertas": 3}}

    async def mapa(self):
        return {"documentos": [{"proyecto_id": 2, "documento_id": 50, "rol": "oficio"},
                               {"proyecto_id": 2, "documento_id": 51, "rol": "oficio"}]}

    async def observar_parte(self, proyecto, clave, texto, usuario_id):
        self.observadas.append((proyecto, clave, texto, usuario_id))
        return {**await self.partes(proyecto), "hecho": {"accion": "parte_observada", "clave": clave, "parte": "Articulado"}}


class _Documentos:
    def __init__(self):
        self.llamadas = []

    async def listar(self, filtros=None, usuario_id=None, limite=200):
        self.llamadas.append((filtros, usuario_id, limite))
        # Como «documentos.v1»: con `usuario_id`, también los borradores privados de esa cuenta (el 51 es de la 7).
        docs = [{"id": 50, "corta": "OFICIO 12-2026", "estado_etiqueta": "Enviado", "asunto": "Pedido de opinión"}]
        if usuario_id == 7:
            docs.append({"id": 51, "corta": "OFICIO-BORRADOR", "estado_etiqueta": "Borrador", "asunto": "Borrador privado secreto"})
        return {"total": len(docs), "documentos": docs}


class _Normas:
    def __init__(self):
        self.llamadas = []

    async def proyectos(self, **k):
        self.llamadas.append(("proyectos", k))
        return {"total": 12, "proyectos": [{"numero": "01234/2025-CR", "titulo": "Ley de riego", "estado": "EN COMISIÓN",
                                            "fecha": "2025-10-01", "proponente": "Congreso", "sigo": True}]}

    async def antecedentes(self, **k):
        self.llamadas.append(("antecedentes", k))
        if k.get("tema") == "inexistente":
            raise ValueError("Ese tema no existe.")
        return {"frase": "Desde 2024, 2 proyectos tocaron la Ley 27444.", "total": 2,
                "anios": [{"anio": 2024, "ley": 1, "avanzo": 0, "comision": 1, "archivo": 0}],
                "proyectos": [{"numero": "00100/2024-CR", "titulo": "Ley que modifica el procedimiento", "estado": "PUBLICADA",
                               "fecha": "2024-05-02"}],
                "normas": [{"nombre": "Ley 27444"}]}

    async def parecidos(self, **k):
        self.llamadas.append(("parecidos", k))
        return {"parecidos": [{"numero": "00999/2025-CR", "titulo": "Ley de agua rural", "estado": "AL ARCHIVO",
                               "fecha": "2025-03-01", "comunes": ["agua", "rural"]}], "palabras": ["agua", "rural"],
                **({"pl": "01234/2025-CR"} if k.get("pl") else {})}


class _Agenda:
    def __init__(self):
        self.llamadas = []

    async def agenda_entre(self, desde, hasta, tipo=None):
        self.llamadas.append((desde, hasta, tipo))
        todas = [
            {"id": 31, "titulo": "Sesión del Pleno", "tipo": "pleno", "estado": "confirmado", "inicio": "2026-11-12T15:00:00+00:00",
             "todo_el_dia": False, "lugar": "Hemiciclo"},
            {"id": 32, "titulo": "Sesión de la Comisión de Salud", "tipo": "comision", "estado": "confirmado",
             "inicio": "2026-11-13T14:00:00+00:00", "todo_el_dia": False, "lugar": "Sala 2"},
            {"id": 33, "titulo": "Comisión de Defensa Nacional", "tipo": "comision", "estado": "confirmado",
             "inicio": "2026-11-14T14:00:00+00:00", "todo_el_dia": False, "lugar": ""},
        ]
        return [o for o in todas if tipo is None or o["tipo"] == tipo]


class _Catalogos:
    @staticmethod
    def comisiones():
        return ["Comisión de Salud", "Comisión de Defensa Nacional y Orden Interno",
                "Comisión de Defensa del Consumidor y Regulación de los Servicios Públicos"]


@pytest.fixture
def falsos():
    return {"proyectos.v1": _Proyectos(), "normas.v1": _Normas(), "agenda.v1": _Agenda(), "catalogos.v1": _Catalogos(),
            "documentos.v1": _Documentos()}


def _grupo(monkeypatch, contratos):
    monkeypatch.setattr(tiqsi.modulo, "opcional", lambda nombre: contratos.get(nombre))
    # `cargar()` ya importó el grupo: recargarlo registra sus órdenes en el registro aislado de la prueba.
    importlib.reload(importlib.import_module("rimay.ordenes_extra.legislativo"))


def _ctx(registro, **extra):
    return registro.Contexto(**{"cuenta": "ana", "usuario_id": 7, "rol": "asesor", "base": "https://q.ejemplo.test", **extra})


def _atender(registro, texto, ctx):
    return asyncio.run(registro.atender(texto, ctx))


# --- registro ---------------------------------------------------------------------------------------------------------

_MIAS = ("proyectos", "proyectos_pendientes", "proyectos_tema", "proyecto", "partes", "observar_parte", "aprobar_parte",
         "pls", "antecedentes", "parecidos", "pleno", "comisiones", "sesiones")


def test_nombres_temas_alias_y_menu(registro, monkeypatch, falsos):
    _grupo(monkeypatch, falsos)
    mias = [registro.buscar_orden(n) for n in _MIAS]
    assert all(o is not None for o in mias)
    assert all(set(o.temas) <= set(chat.ORDEN_TEMAS) for o in mias)
    assert sum(1 for o in mias if o.menu) <= 8
    assert [o.nombre for o in mias if o.escribe] == ["observar_parte"]
    for alias, nombre in (("proyecto_documentos", "proyecto"), ("proyecto_versiones", "partes"),
                          ("proyecto_observaciones", "partes"), ("proyecto_pendientes", "proyectos_pendientes"),
                          ("proposiciones", "pls"), ("proposicion", "pl"), ("analisis_antecedentes", "antecedentes"),
                          ("analisis_similares", "parecidos"), ("comision", "comisiones")):
        assert registro.buscar_orden(alias).nombre == nombre, alias
    # /pleno y /comisiones conservan los temas de la Agenda y del Legislativo
    assert {"agenda", "pleno", "comisiones"} <= set(registro.buscar_orden("pleno").temas)
    nombres = [o.nombre for o in registro.REGISTRO]
    assert len(nombres) == len(set(nombres))


# --- proyectos de la entidad -------------------------------------------------------------------------------------------

def test_proyectos_lista_por_estado_pendientes_y_tema(registro, monkeypatch, falsos):
    _grupo(monkeypatch, falsos)
    ctx = _ctx(registro, tema="proyectos")
    r = _atender(registro, "/proyectos", ctx)
    assert "PL-2026-002" in r.texto and "2 de 4 partes aprobadas · 1 observada" in r.texto
    assert [b.orden for b in r.botones] == ["/proyecto PL-2026-002", "/proyecto PL-2026-001"]
    r = _atender(registro, "/proyectos en comisión", ctx)
    assert "PL-2026-001" in r.texto and "PL-2026-002" not in r.texto
    r = _atender(registro, "/proyectos pendientes", ctx)
    assert ("pendientes",) in falsos["proyectos.v1"].llamadas and "PL-2026-001" not in r.texto
    r = _atender(registro, "/proyectos agua", ctx)
    assert ("por_tema", "agua") in falsos["proyectos.v1"].llamadas and "Tema «agua»" in r.texto
    r = _atender(registro, "/proyecto_pendientes míos", ctx)
    assert "PL-2026-002" in r.texto
    assert "vinculada" in _atender(registro, "/proyectos_pendientes míos", registro.Contexto(rol="asesor")).texto


def test_ficha_con_avance_y_solo_los_documentos_visibles(registro, monkeypatch, falsos):
    _grupo(monkeypatch, falsos)
    r = _atender(registro, "/proyecto PL-2026-002", _ctx(registro))
    t = r.texto
    assert "<b>PL-2026-002</b>" in t and "1 de 2 aprobadas" in t and "Análisis costo beneficio" in t
    assert "OFICIO 12-2026" in t and "Pedido de opinión" in t and "Borrador privado secreto" not in t
    assert falsos["documentos.v1"].llamadas[0][1] is None         # en un lugar compartido, solo lo público
    # Tampoco sin canal en Telegram (el General o un tema sin canal de Qillqa: lo lee todo el grupo).
    for ctx in (_ctx(registro, canal_id=None, origen="telegram"), _ctx(registro, canal_id=5, origen="web", tema="proyectos")):
        assert "Borrador privado secreto" not in _atender(registro, "/proyecto PL-2026-002", ctx).texto
    # Solo en «Mis notas» (`privado`), con lo propio.
    assert "Borrador privado secreto" in _atender(registro, "/proyecto PL-2026-002", _ctx(registro, privado=True)).texto
    assert falsos["documentos.v1"].llamadas[-1][1] == 7
    assert 'href="https://q.ejemplo.test/proyectos/2"' in t
    assert [b.orden for b in r.botones] == ["/partes PL-2026-002", "/parecidos PL-2026-002"]
    # por su número oficial, y el botón al Congreso
    r = _atender(registro, "/proyecto_documentos 1234/2025-cr", _ctx(registro))
    assert "PL-2026-001" in r.texto and "/pl 1234/2025-CR" in [b.orden for b in r.botones]
    assert "No encontré el proyecto" in _atender(registro, "/proyecto PL-2026-099", _ctx(registro)).texto
    assert "Falta un dato" in _atender(registro, "/proyecto", _ctx(registro)).texto


def test_partes_con_estado_quien_escribe_y_lo_observado(registro, monkeypatch, falsos):
    _grupo(monkeypatch, falsos)
    r = _atender(registro, "/proyecto_versiones PL-2026-002", _ctx(registro))
    t = r.texto
    assert "PARTES DE PL-2026-002" in t and "✍️ la escribe Luis Ejemplo ahora" in t and "v2" in t
    assert "💬 «Falta el artículo 3» · Ana Prueba" in t and "/observar_parte PL-2026-002" in t
    assert [b.orden for b in r.botones] == ["/proyecto PL-2026-002"]


def test_observar_una_parte_pide_confirmacion_y_aplica(registro, almacen, monkeypatch, falsos):
    from rimay import operaciones

    _grupo(monkeypatch, falsos)
    ctx = _ctx(registro, tema="proyectos")
    r = _atender(registro, "/observar_parte PL-2026-002 2 Falta el artículo de vigencia", ctx)
    assert r.operacion and falsos["proyectos.v1"].observadas == []        # nada se escribe sin el «sí»
    assert "Articulado" in r.texto and "Falta el artículo de vigencia" in r.texto and "Confirme el cambio" in r.texto
    r = asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert falsos["proyectos.v1"].observadas == [(2, "articulado", "Falta el artículo de vigencia", 7)]
    assert "Quedó observada «Articulado»" in r.texto
    # por la clave también; lo que no procede no llega a confirmarse
    assert _atender(registro, "/observar_parte PL-2026-002 articulado Revisar la redacción", ctx).operacion
    for texto, motivo in (("/observar_parte PL-2026-002 3 Revisar las cifras", "ya está observada"),
                          ("/observar_parte PL-2026-002 9 Revisar las cifras", "no tiene una parte «9»"),
                          ("/observar_parte PL-2026-002 2 ok", "Escriba qué hay que corregir"),
                          ("/observar_parte PL-2026-077 2 Revisar las cifras", "No encontré el proyecto")):
        r = _atender(registro, texto, ctx)
        assert r.operacion is None and motivo in r.texto, texto
    assert "Falta un dato" in _atender(registro, "/observar_parte PL-2026-002", ctx).texto


def test_observar_sin_cuenta_o_como_invitado_no_procede(registro, almacen, monkeypatch, falsos):
    _grupo(monkeypatch, falsos)
    r = _atender(registro, "/observar_parte PL-2026-002 2 Falta el artículo de vigencia", registro.Contexto(rol="asesor"))
    assert "Sin permiso" in r.texto and r.operacion is None
    r = _atender(registro, "/observar_parte PL-2026-002 2 Falta el artículo", _ctx(registro, rol="invitado"))
    assert "Sin permiso" in r.texto and falsos["proyectos.v1"].observadas == []


def test_aprobar_no_se_hace_desde_el_chat(registro, monkeypatch, falsos):
    _grupo(monkeypatch, falsos)
    r = _atender(registro, "/aprobar_parte PL-2026-002", _ctx(registro))
    assert "no se hace desde el chat" in r.texto and "/proyectos/2" in r.texto and r.operacion is None
    assert falsos["proyectos.v1"].observadas == []


def test_con_los_modulos_apagados(registro, almacen, monkeypatch):
    _grupo(monkeypatch, {})
    ctx = _ctx(registro)
    for texto in ("/proyectos", "/proyecto PL-2026-001", "/observar_parte PL-2026-001 2 Revisar las cifras", "/pls agua",
                  "/antecedentes Ley 27444", "/pleno", "/comisiones salud"):
        assert "no está disponible" in _atender(registro, texto, ctx).texto, texto


# --- proyectos del Congreso -------------------------------------------------------------------------------------------

def test_pls_por_palabras_etapa_y_tema(registro, monkeypatch, falsos):
    _grupo(monkeypatch, falsos)
    normas = falsos["normas.v1"]
    r = _atender(registro, "/pls agua potable", _ctx(registro))
    assert normas.llamadas[-1] == ("proyectos", {"q": "agua potable", "etapa": "", "limite": 10, "usuario_id": 7})
    assert "PL 01234/2025-CR" in r.texto and "En comisión" in r.texto and "👁️ lo sigue" in r.texto
    assert "Se muestran 1 de 12" in r.texto and [b.orden for b in r.botones] == ["/pl 01234/2025-CR"]
    _atender(registro, "/proposiciones en comisión riego", _ctx(registro))
    assert normas.llamadas[-1][1]["etapa"] == "En comisión" and normas.llamadas[-1][1]["q"] == "riego"
    _atender(registro, "/pls ley de aguas", _ctx(registro))
    assert normas.llamadas[-1][1]["etapa"] == "" and normas.llamadas[-1][1]["q"] == "ley de aguas"
    _atender(registro, "/pls", _ctx(registro, tema="pleno"))                # el tema filtra
    assert normas.llamadas[-1][1]["etapa"] == "Agenda del Pleno"
    _atender(registro, "/pls", _ctx(registro, tema="comision:salud"))
    assert normas.llamadas[-1][1]["etapa"] == "En comisión"


def test_pl_suma_el_alias_del_catalogo(registro, monkeypatch, falsos):
    _grupo(monkeypatch, falsos)
    assert registro.buscar_orden("proposicion") is registro.buscar_orden("pl")


def test_antecedentes_por_norma_proyecto_o_tema(registro, monkeypatch, falsos):
    _grupo(monkeypatch, falsos)
    normas = falsos["normas.v1"]
    r = _atender(registro, "/antecedentes Ley 27444", _ctx(registro))
    assert normas.llamadas[-1] == ("antecedentes", {"norma": "Ley 27444", "usuario_id": 7})
    assert "Desde 2024" in r.texto and "1 es ley · 1 en comisión" in r.texto and "PL 00100/2024-CR" in r.texto
    assert [b.orden for b in r.botones] == ["/pl 00100/2024-CR"]
    _atender(registro, "/analisis_antecedentes 1234/2025-CR", _ctx(registro))
    assert normas.llamadas[-1][1] == {"pl": "1234/2025-CR", "usuario_id": 7}
    _atender(registro, "/antecedentes tema 4", _ctx(registro))
    assert normas.llamadas[-1][1] == {"tema": 4, "usuario_id": 7}
    _atender(registro, "/antecedentes DS 004-2019-JUS", _ctx(registro))
    assert normas.llamadas[-1][1] == {"norma": "DS 004-2019-JUS", "usuario_id": 7}
    r = _atender(registro, "/antecedentes inexistente", _ctx(registro))
    assert "Ese tema no existe." in r.texto and "/antecedentes Ley 27444" in r.texto
    _atender(registro, "/antecedentes Ley 27444", registro.Contexto(rol="asesor"))   # sin cuenta: el contrato decide
    assert normas.llamadas[-1][1]["usuario_id"] == 0
    assert "Un número solo no basta" in _atender(registro, "/antecedentes 27444", _ctx(registro)).texto


def test_parecidos_a_un_texto_a_un_pl_o_a_un_proyecto_del_despacho(registro, monkeypatch, falsos):
    _grupo(monkeypatch, falsos)
    normas = falsos["normas.v1"]
    r = _atender(registro, "/parecidos agua potable rural", _ctx(registro))
    assert normas.llamadas[-1] == ("parecidos", {"texto": "agua potable rural", "limite": 5, "usuario_id": 7})
    assert "PL 00999/2025-CR" in r.texto and "en común: agua, rural" in r.texto
    r = _atender(registro, "/analisis_similares 1234/2025-CR", _ctx(registro))
    assert normas.llamadas[-1][1]["pl"] == "1234/2025-CR" and "PL 01234/2025-CR" in r.texto
    r = _atender(registro, "/parecidos PL-2026-002", _ctx(registro))
    assert normas.llamadas[-1][1]["texto"] == "Ley de agua potable rural" and "PL-2026-002" in r.texto


# --- sesiones ---------------------------------------------------------------------------------------------------------

def test_pleno_y_comisiones_de_la_agenda(registro, monkeypatch, falsos):
    _grupo(monkeypatch, falsos)
    agenda = falsos["agenda.v1"]
    r = _atender(registro, "/pleno", _ctx(registro))
    assert agenda.llamadas[-1][2] == "pleno" and "Sesión del Pleno" in r.texto and "orden del día" in r.texto
    assert [b.orden for b in r.botones] == ["/evento 31"]
    _atender(registro, "/pleno 12/11/2026", _ctx(registro))
    assert agenda.llamadas[-1][:2] == ("2026-11-12", "2026-11-12")
    assert "No entendí la fecha «suspendido»" in _atender(registro, "/pleno suspendido", _ctx(registro)).texto
    r = _atender(registro, "/comision salud", _ctx(registro))
    assert "Sesión de la Comisión de Salud" in r.texto and "Defensa Nacional" not in r.texto
    r = _atender(registro, "/comisiones", _ctx(registro, tema="comision:salud"))           # el tema de la comisión
    assert "Comisión de Salud" in r.texto and "Defensa Nacional" not in r.texto
    r = _atender(registro, "/comisiones defensa", _ctx(registro))                           # dos comisiones: opciones
    assert "¿Qué comisión?" in r.texto and [b.orden for b in r.botones] == ["/comisiones defensa nacional",
                                                                            "/comisiones defensa consumidor"]
    r = _atender(registro, "/comisiones defensa nacional", _ctx(registro))
    assert "Comisión de Defensa Nacional" in r.texto and "Salud" not in r.texto


def test_sesiones_segun_el_tema(registro, monkeypatch, falsos):
    _grupo(monkeypatch, falsos)
    agenda = falsos["agenda.v1"]
    r = _atender(registro, "/sesiones", _ctx(registro, tema="bancada"))
    assert [x[2] for x in agenda.llamadas[-2:]] == ["pleno", "comision"] and "3 sesiones" in r.texto
    _atender(registro, "/sesiones", _ctx(registro, tema="pleno"))
    assert agenda.llamadas[-1][2] == "pleno"
    r = _atender(registro, "/sesiones", _ctx(registro, tema="comision:salud"))
    assert agenda.llamadas[-1][2] == "comision" and "Defensa" not in r.texto


# --- búsqueda y frases ------------------------------------------------------------------------------------------------

def test_el_buscador_de_proyectos(registro, monkeypatch, falsos):
    _grupo(monkeypatch, falsos)
    r = asyncio.run(registro.buscar_en_todo("agua", _ctx(registro)))
    assert "Proyectos de ley" in r.texto and "PL-2026-002" in r.texto
    assert "/proyecto PL-2026-002" in [b.orden for b in r.botones]


@pytest.mark.parametrize("frase, orden", [
    ("proyectos pendientes", "/proyectos_pendientes"),
    ("partes del proyecto PL-2026-002", "/partes PL-2026-002"),
    ("ficha del proyecto PL-2026-002", "/proyecto PL-2026-002"),
    ("antecedentes de la Ley 27444", "/antecedentes Ley 27444"),
    ("proyectos parecidos a agua potable rural", "/parecidos agua potable rural"),
    ("proyectos del congreso sobre riego", "/pls riego"),
    ("proyectos de ley sobre agua", "/proyectos_tema agua"),
    ("sesiones de la comisión de salud", "/comisiones salud"),
])
def test_frases(registro, monkeypatch, falsos, frase, orden):
    from rimay import intenciones as it

    _grupo(monkeypatch, falsos)
    assert it.a_orden(frase, _ctx(registro, tema="consultas")) == orden


@pytest.mark.parametrize("frase", ["pleno suspendido", "Proyecto aprobado", "partes iguales", "proyectos, gracias"])
def test_contestar_al_bot_sigue_siendo_conversacion(registro, monkeypatch, falsos, frase):
    _grupo(monkeypatch, falsos)
    general = _ctx(registro, tema="general")
    assert asyncio.run(registro.atender(frase, general, responde_al_bot=True)) is None


# --- revisión del 2026-11-10: la comisión del tema, las fechas y el número del PL -------------------------------------

# Las 16 comisiones del periodo 2026-2027, como las trae el catálogo legislativo (son públicas).
_COMISIONES_REALES = [
    "Comisión de Constitución, Reglamento y Relaciones Exteriores",
    "Comisión de Modernización de la Gestión del Estado y Contraloría",
    "Comisión de Economía, Banca, Finanzas e Inteligencia Financiera",
    "Comisión de Educación, Cultura y Deporte",
    "Comisión de Justicia y Derechos Humanos",
    "Comisión de Inclusión Social, Familia, Mujer y Pueblos Andinos, Amazónicos y Afroperuanos",
    "Comisión de Infraestructura, Vivienda y Transportes",
    "Comisión de Defensa Nacional y Orden Interno",
    "Comisión de Desarrollo Agrario",
    "Comisión de Defensa del Consumidor y Regulación de los Servicios Públicos",
    "Comisión de Energía y Minas",
    "Comisión de Producción, Comercio Exterior y Turismo",
    "Comisión de Medio Ambiente y Sostenibilidad",
    "Comisión de Salud",
    "Comisión de Trabajo y Seguridad Social",
    "Comisión de Ciencia, Innovación Tecnológica y Sociedad Digital",
]


class _CatalogoReal:
    @staticmethod
    def comisiones():
        return list(_COMISIONES_REALES)


class _AgendaDeComisiones:
    """Una sesión por comisión del catálogo, con su nombre como título."""

    def __init__(self):
        self.llamadas = []

    async def agenda_entre(self, desde, hasta, tipo=None):
        self.llamadas.append((desde, hasta, tipo))
        if tipo not in (None, "comision"):
            return []
        return [{"id": 100 + i, "titulo": f"Sesión de la {n}", "tipo": "comision", "estado": "confirmado",
                 "inicio": f"2026-11-{12 + i % 10:02d}T14:00:00+00:00", "todo_el_dia": False, "lugar": ""}
                for i, n in enumerate(_COMISIONES_REALES)]


def test_el_tema_de_cada_comision_la_reconoce_por_su_slug(registro, monkeypatch, falsos):
    falsos.update({"catalogos.v1": _CatalogoReal(), "agenda.v1": _AgendaDeComisiones()})
    _grupo(monkeypatch, falsos)
    for i, nombre in enumerate(_COMISIONES_REALES):
        tema = f"comision:{chat.slug(nombre)}"
        r = _atender(registro, "/comisiones", _ctx(registro, tema=tema))
        assert f.e(nombre.replace("Comisión de ", "")) in r.texto, tema          # con sus tildes, del catálogo
        assert "1 sesión" in r.texto and [b.orden for b in r.botones] == [f"/evento {100 + i}"], tema
    # el caso del revisor: Defensa del Consumidor no mezcla la sesión de Defensa Nacional
    tema = f"comision:{chat.slug(_COMISIONES_REALES[9])}"
    assert len(tema) - len("comision:") == 60                                    # el slug sale cortado
    r = _atender(registro, "/sesiones", _ctx(registro, tema=tema))
    assert "Defensa Nacional" not in r.texto and "Consumidor" in r.texto


def test_sin_catalogo_el_tema_filtra_con_todas_sus_palabras(registro, monkeypatch, falsos):
    falsos.pop("catalogos.v1")
    falsos["agenda.v1"] = _AgendaDeComisiones()
    _grupo(monkeypatch, falsos)
    tema = f"comision:{chat.slug(_COMISIONES_REALES[9])}"
    r = _atender(registro, "/comisiones", _ctx(registro, tema=tema))
    assert "Consumidor" in r.texto and "Defensa Nacional" not in r.texto and "1 sesión" in r.texto


def test_comision_que_no_existe_y_fechas_dichas(registro, monkeypatch, falsos):
    from rimay.ordenes_extra import legislativo

    _grupo(monkeypatch, falsos)
    agenda = falsos["agenda.v1"]
    r = _atender(registro, "/comisiones proyectos", _ctx(registro))
    assert "No reconozco la comisión «proyectos»" in r.texto
    assert "Comisión de Salud" in r.texto and "Defensa Nacional" in r.texto              # van todas
    manana = (legislativo.hoy() + legislativo.timedelta(days=1)).isoformat()
    r = _atender(registro, "/comisiones mañana", _ctx(registro))
    assert agenda.llamadas[-1][:2] == (manana, manana) and "No reconozco" not in r.texto
    _atender(registro, "/comisiones de mañana", _ctx(registro))
    assert agenda.llamadas[-1][:2] == (manana, manana)
    _atender(registro, "/comisiones salud 13/11/2026", _ctx(registro))
    assert agenda.llamadas[-1][:2] == ("2026-11-13", "2026-11-13")
    hoy = legislativo.hoy().isoformat()
    r = _atender(registro, "/pleno hoy", _ctx(registro))
    assert agenda.llamadas[-1] == (hoy, hoy, "pleno") and "No entendí" not in r.texto


def test_antecedentes_y_parecidos_del_proyecto_dicho_con_palabras(registro, monkeypatch, falsos):
    _grupo(monkeypatch, falsos)
    normas = falsos["normas.v1"]
    for texto in ("proyecto 1234/2025-CR", "del proyecto 1234/2025-CR", "PL N.º 1234/2025-CR", "pl 1234/2025-CR"):
        _atender(registro, f"/antecedentes {texto}", _ctx(registro))
        assert normas.llamadas[-1][1] == {"pl": "1234/2025-CR", "usuario_id": 7}, texto
    _atender(registro, "/parecidos al proyecto 1234/2025-CR", _ctx(registro))
    assert normas.llamadas[-1][1]["pl"] == "1234/2025-CR"
    _atender(registro, "/antecedentes PL-2026-001", _ctx(registro))                  # un código de la entidad no es un PL
    assert "pl" not in normas.llamadas[-1][1]


@pytest.mark.parametrize("frase, orden", [
    ("antecedentes del proyecto 1234/2025-CR", "/antecedentes proyecto 1234/2025-CR"),
    ("comisiones de mañana", "/comisiones mañana"),
    ("sesiones de comision de hoy", "/comisiones hoy"),
    ("pleno de mañana", "/pleno mañana"),
    ("cuando hay pleno mañana", "/pleno mañana"),
    ("proyectos en comisión", "/proyectos en comisión"),       # ya no pasa por /comisiones
])
def test_frases_de_la_revision(registro, monkeypatch, falsos, frase, orden):
    from rimay import intenciones as it

    _grupo(monkeypatch, falsos)
    assert it.a_orden(frase, _ctx(registro, tema="consultas")) == orden
