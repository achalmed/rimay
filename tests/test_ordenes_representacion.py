"""Las órdenes de Representación (2026-11-10): la Semana de representación, la atención ciudadana y las denuncias, puras,
con «semanas.v1» y «recibidos.v1» simulados. Datos inventados y neutros."""
import asyncio
import importlib
import re
from datetime import date, timedelta

import tiqsi.modulo
import unicodedata


def _llano(texto) -> str:
    """Como `_llano` de semanas_contrato y `normalizar` de Punku: minúsculas y sin tildes."""
    return "".join(c for c in unicodedata.normalize("NFD", str(texto or "").lower()) if unicodedata.category(c) != "Mn")

HOY = date.today()
INICIO, FIN = (HOY - timedelta(days=1)).isoformat(), (HOY + timedelta(days=4)).isoformat()


def _actividad(id_, codigo, distrito, fecha=None, **extra):
    base = {"id": id_, "semana": "SR-02", "semana_id": 2, "semana_tema": "Agua y saneamiento", "codigo": codigo,
            "fecha": fecha or HOY.isoformat(), "titulo": f"Reunión con la junta vecinal {codigo}", "tipo": "reunion",
            "sector": "Saneamiento", "lugar": "Local comunal", "localidad": None, "distrito": distrito, "provincia": "Provincia Uno",
            "hora_inicio": "10:00", "hora_fin": "12:00", "participantes": ["Persona Inventada Uno", "Persona Inventada Dos"],
            "instituciones": ["Municipalidad Distrital de Ejemplo"], "hallazgos": ["El reservorio no abastece"],
            "n_hallazgos": 1, "pedidos": ["Ampliar la red"], "n_pedidos": 1, "documentos": None, "n_fotos": 3,
            "contexto": None, "observaciones": None}
    base.update(extra)
    return base


def _pedido(codigo, estado="registrado", actividad="A-01", **extra):
    base = {"id": int(codigo[2:]), "semana": "SR-02", "semana_id": 2, "codigo": codigo, "actividad": actividad,
            "actividad_titulo": "Reunión con la junta vecinal", "fecha": HOY.isoformat(), "distrito": "Distrito Uno",
            "provincia": "Provincia Uno", "sector": "Saneamiento", "pedido": f"Ampliar la red de agua ({codigo})",
            "actuacion": None, "entidades": ["Empresa de Agua de Ejemplo"], "estado_etiqueta": estado.capitalize(),
            "estado": estado, "prioridad": "Alta", "plazo": None, "responsable": None, "documento_salida": None,
            "documento_id": None, "con_oficio": False, "observaciones": None}
    base.update(extra)
    return base


class _Semanas:
    """«semanas.v1» simulado: guarda lo que se le pidió."""

    def __init__(self):
        self.llamadas = []
        self.derivados = []
        self.acts = [_actividad(41, "A-01", "Distrito Uno"), _actividad(42, "A-02", "Distrito Dos"),
                     _actividad(43, "A-03", "Distrito Uno", fecha=(HOY + timedelta(days=1)).isoformat())]
        self.peds = [_pedido("P-001"), _pedido("P-002", "derivado", documento_salida="OF-0045-2026", documento_id=88,
                                                con_oficio=True),
                     _pedido("P-003", actividad="A-02")]

    async def periodos(self, desde, hasta):
        self.llamadas.append(("periodos", desde, hasta))
        return [{"id": 2, "codigo": "SR-02", "inicio": INICIO, "fin": FIN}] if desde <= FIN and hasta >= INICIO else []

    async def ficha(self, semana_id):
        return {"id": 2, "codigo": "SR-02", "tema": "Agua y saneamiento", "inicio": INICIO, "fin": FIN,
                "provincias": ["Provincia Uno"], "region": "Región Uno", "carpeta": "x"} if semana_id == 2 else None

    async def actividades(self, semana_id):
        return [{"codigo": a["codigo"], "fecha": a["fecha"], "hora_inicio": a["hora_inicio"], "hora_fin": a["hora_fin"],
                 "titulo": a["titulo"], "lugar": a["lugar"], "localidad": "", "distrito": a["distrito"],
                 "provincia": a["provincia"], "evento": None, "estado": "confirmado", "por_revisar": False} for a in self.acts]

    async def responsables(self, semana_id):
        return [{"nombre": "Asesora Inventada", "rol": "Coordinación"}] if semana_id == 2 else None

    async def mapa(self):
        return {"semanas": [{"id": 2, "codigo": "SR-02", "tema": "Agua", "estado": "activo", "documento_id": None}], "pedidos": []}

    async def pedidos_de(self, semana=None, estado=None, distrito=None, con_oficio=None):
        self.llamadas.append(("pedidos_de", semana, estado, distrito, con_oficio))
        lugar = _llano(distrito)                                 # como `filtrar_pedidos`: el texto, dentro del distrito
        return [p for p in self.peds if (not semana or p["semana"] == semana) and (not estado or p["estado"] == estado)
                and (not lugar or lugar in _llano(p["distrito"]))
                and (con_oficio is None or p["con_oficio"] == con_oficio)]

    async def actividades_por_distrito(self, distrito=None, semana=None):
        self.llamadas.append(("actividades_por_distrito", distrito, semana))
        grupos = {}
        for a in self.acts:
            if (not semana or a["semana"] == semana) and (not distrito or _llano(distrito) in _llano(a["distrito"])):
                grupos.setdefault(a["distrito"], []).append(a)
        return dict(sorted(grupos.items()))

    async def actas(self, desde=None, hasta=None, texto=None, usuario_id=None, limite=50):
        self.llamadas.append(("actas", desde, hasta, texto, usuario_id))
        return {"total": 1, "documentos": [{"id": 90, "corta": "ACTA-0003", "asunto": "Acta de la reunión vecinal",
                                            "fecha": HOY.isoformat(), "estado_etiqueta": "Borrador"}]}

    async def derivar_pedido(self, semana, codigo, usuario_id):
        if getattr(self, "rechazo", None):
            raise self.rechazo
        self.derivados.append((semana, codigo, usuario_id))
        return {"documento_id": 99, "pedidos": [codigo], "semana_id": 2, "semana": "SR-02", "enlace": "/documentos/99"}


def _recibido(n, **extra):
    base = {"id": n, "registro": f"REC-2026-{n:05d}", "asunto": f"Pedido de alumbrado público {n}", "documento": "Solicitud",
            "remitente": "Ciudadana Inventada Pérez", "remitente_cargo": "", "remitente_persona_id": 5,
            "remitente_institucion_id": None, "via": "mesa_virtual", "clase": "solicitud", "tipo_documental": "servicio_publico",
            "etiqueta_materia": "Servicios públicos", "estado": "nueva", "etiqueta_estado": "Nueva", "estado_etiqueta": "Nueva",
            "atencion": "responder", "etiqueta_atencion": "Responder", "abierta": True, "responsable_id": None,
            "responsable": "", "plazo": (HOY + timedelta(days=3)).isoformat(), "vencida": False, "fecha_recepcion": HOY.isoformat(),
            "distrito": "Distrito Uno", "provincia": "Provincia Uno", "departamento": "Región Uno",
            "resumen": "Texto con datos de la persona: DNI 00000000", "nota": "", "historia": [
                {"fecha": HOY.isoformat(), "texto": "Registrado · llegó por la mesa virtual", "usuario": "", "nota": ""}],
            "casos": [], "acciones": [], "adjuntos": [{"nombre": "REC.pdf", "ruta": "/no/existe/REC.pdf"}],
            "seguimiento_publico": True, "respuesta_documento_id": None}
    base.update(extra)
    return base


class _Recibidos:
    """«recibidos.v1» simulado: `listar` filtra como la analítica de Punku (la `q` del texto busca también en el
    remitente y en el resumen, como la consulta real)."""

    def __init__(self):
        self.llamadas = []
        ayer = (HOY - timedelta(days=1)).isoformat()
        self.fichas = {128: _recibido(128), 129: _recibido(129, via="std", clase="oficio"),
                       130: _recibido(130, via="std", clase="oficio", tipo_documental="denuncia", etiqueta_materia="Denuncia",
                                      remitente="Asociación Inventada", remitente_institucion_id=3, remitente_persona_id=None),
                       131: _recibido(131, via="std", clase="oficio", tipo_documental="fiscalizacion", fecha_recepcion=ayer,
                                      remitente="Vecino Inventado Pérez", resumen="Denuncia con DNI 11111111")}

    async def listar(self, filtros=None, limite=50, orden="recientes"):
        filtros = dict(filtros or {})
        self.llamadas.append(("listar", filtros, limite))
        if filtros.get("materia") == "informe_control":
            raise ValueError("La materia «informe_control» no existe. Opciones: …")
        estado, texto, lugar = filtros.get("estado") or "", _llano(filtros.get("texto")), _llano(filtros.get("lugar"))
        filas = [x for x in self.fichas.values()
                 if (filtros.get("canal") is None or x["via"] == filtros["canal"])
                 and (filtros.get("clase") is None or x["clase"] == filtros["clase"])
                 and (filtros.get("materia") is None or x["tipo_documental"] == filtros["materia"])
                 and (not estado or (x["estado"] in ("nueva", "en_atencion") if estado == "abiertas" else x["estado"] == estado))
                 and (not texto or texto in _llano(" ".join((x["asunto"], x["remitente"], x["documento"], x["resumen"]))))
                 and (not lugar or lugar in _llano(f"{x['departamento']} {x['provincia']} {x['distrito']}"))
                 and (not filtros.get("desde") or x["fecha_recepcion"] >= filtros["desde"])
                 and (not filtros.get("hasta") or x["fecha_recepcion"] <= filtros["hasta"])]
        return {"total": len(filas), "items": filas[:limite]}

    async def ficha_completa(self, n):
        return self.fichas.get(int(n))


def _grupo(monkeypatch, semanas=None, recibidos=None):
    contratos = {"semanas.v1": semanas, "recibidos.v1": recibidos}
    monkeypatch.setattr(tiqsi.modulo, "opcional", lambda nombre: contratos.get(nombre))
    importlib.reload(importlib.import_module("rimay.ordenes_extra.representacion"))


def _ctx(registro, tema="representacion", **k):
    datos = {"cuenta": "ana", "usuario_id": 7, "rol": "asesor", "tema": tema, "canal_id": 3}
    datos.update(k)
    return registro.Contexto(**datos)


def _atender(registro, texto, ctx):
    return asyncio.run(registro.atender(texto, ctx))


# --- la Semana --------------------------------------------------------------------------------------------------------

def test_la_semana_en_curso_con_actividades_pedidos_y_atajos(registro, monkeypatch):
    sr = _Semanas()
    _grupo(monkeypatch, semanas=sr)
    for orden_ in ("/semanasr", "/representacion"):
        r = _atender(registro, orden_, _ctx(registro))
        assert "SEMANA DE REPRESENTACIÓN SR-02" in r.texto and "En curso" in r.texto
        assert "Reunión con la junta vecinal A-01" in r.texto and "Agua y saneamiento" in r.texto
        assert "Pedidos (3)" in r.texto and "Asesora Inventada · Coordinación" in r.texto
        assert {b.orden for b in r.botones} >= {"/pedidos SR-02", "/sr_actividades SR-02", "/sr_oficios SR-02"}


def test_la_semana_de_una_fecha_solo_trae_ese_dia(registro, monkeypatch):
    sr = _Semanas()
    _grupo(monkeypatch, semanas=sr)
    manana = HOY + timedelta(days=1)
    r = _atender(registro, f"/representacion {manana:%d/%m/%Y}", _ctx(registro))
    assert "A-03" in r.texto and "junta vecinal A-01" not in r.texto
    assert ("periodos", manana.isoformat(), manana.isoformat()) in sr.llamadas
    lejos = HOY + timedelta(days=200)
    assert "No hay una Semana de representación" in _atender(registro, f"/semanasr {lejos:%d/%m/%Y}", _ctx(registro)).texto
    assert "No encuentro la semana «SR-09»" in _atender(registro, "/semanasr SR-9", _ctx(registro)).texto


def test_actividades_por_distrito_y_su_alias(registro, monkeypatch):
    sr = _Semanas()
    _grupo(monkeypatch, semanas=sr)
    r = _atender(registro, "/sr_actividades", _ctx(registro))
    assert ("actividades_por_distrito", None, "SR-02") in sr.llamadas          # sin nada: la semana en curso
    assert "Distrito Dos" in r.texto and "Distrito Uno" in r.texto
    r = _atender(registro, "/semana_distrito Distrito Uno", _ctx(registro))
    assert ("actividades_por_distrito", "Uno", None) in sr.llamadas            # un distrito («distrito», relleno): todas las semanas
    assert "Distrito Dos" not in r.texto
    assert [b.orden for b in r.botones] == ["/sr_actividad 41", "/sr_actividad 43"]


def test_la_ficha_de_una_actividad_sin_nombres_de_participantes(registro, monkeypatch):
    _grupo(monkeypatch, semanas=_Semanas())
    for orden_ in ("/sr_actividad 41", "/sr_actividad SR-02 A-1"):
        r = _atender(registro, orden_, _ctx(registro))
        assert "ACTIVIDAD A-01 · SR-02" in r.texto and "El reservorio no abastece" in r.texto
        assert "P-001" in r.texto and "P-003" not in r.texto                   # solo los pedidos de esa actividad
        assert "Persona Inventada" not in r.texto and "Participantes:</b> 2" in r.texto
        assert "/derivar_pedido SR-02 P-001" in [b.orden for b in r.botones]
    assert "No encuentro esa actividad" in _atender(registro, "/sr_actividad 999", _ctx(registro)).texto


def test_pedidos_por_estado_y_la_ficha_de_uno(registro, monkeypatch):
    sr = _Semanas()
    _grupo(monkeypatch, semanas=sr)
    r = _atender(registro, "/pedidos SR-02 registrados", _ctx(registro))
    assert ("pedidos_de", "SR-02", "registrado", None, None) in sr.llamadas
    assert "P-001" in r.texto and "P-002" not in r.texto
    assert "/derivar_pedido SR-02 P-001" in [b.orden for b in r.botones]
    r = _atender(registro, "/sr_pedidos con oficio", _ctx(registro))
    assert ("pedidos_de", None, None, None, True) in sr.llamadas
    r = _atender(registro, "/pedidos SR-02 P-2", _ctx(registro))
    assert "PEDIDO P-002 · SR-02" in r.texto and "OF-0045-2026" in r.texto
    assert [b.orden for b in r.botones][0] == "/documento #88"


def test_derivar_un_pedido_pide_confirmacion_y_no_numera(registro, almacen, monkeypatch):
    from rimay import operaciones

    sr = _Semanas()
    _grupo(monkeypatch, semanas=sr)
    ctx = _ctx(registro)
    r = _atender(registro, "/derivar_pedido SR-02 P-001", ctx)
    assert r.operacion and sr.derivados == []                                   # nada se escribe sin el «sí»
    assert "borrador, sin número" in r.texto
    r = asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert sr.derivados == [("SR-02", "P-001", 7)]
    assert "derivado" in r.texto and [b.orden for b in r.botones] == ["/documento #99"]
    assert "ya tiene su oficio (OF-0045-2026)" in _atender(registro, "/derivar_pedido SR-02 P-002", ctx).texto
    assert "No encuentro el pedido P-009" in _atender(registro, "/derivar_pedido SR-02 P-9", ctx).texto


def test_derivar_exige_cuenta_del_equipo(registro, almacen, monkeypatch):
    sr = _Semanas()
    _grupo(monkeypatch, semanas=sr)
    sin_cuenta = _ctx(registro, usuario_id=None)
    r = _atender(registro, "/derivar_pedido SR-02 P-001", sin_cuenta)
    assert "Sin permiso" in r.texto and r.operacion is None
    r = _atender(registro, "/derivar_pedido SR-02 P-001", _ctx(registro, rol="invitado"))
    assert "Sin permiso" in r.texto and sr.derivados == []


def test_oficios_de_la_semana(registro, monkeypatch):
    _grupo(monkeypatch, semanas=_Semanas())
    r = _atender(registro, "/sr_oficios SR-02", _ctx(registro))
    assert "OF-0045-2026" in r.texto and "2 pedidos aún sin oficio" in r.texto
    assert [b.orden for b in r.botones] == ["/documento #88"]


def test_actas_por_el_periodo_de_la_semana_y_con_la_vista_de_quien_pide(registro, monkeypatch):
    sr = _Semanas()
    _grupo(monkeypatch, semanas=sr)
    r = _atender(registro, "/actas_sr SR-02", _ctx(registro))
    assert ("actas", INICIO, FIN, None, None) in sr.llamadas                      # en un tema: solo lo público
    assert "ACTA-0003" in r.texto and "no enlaza sus actas" in r.texto
    _atender(registro, "/actas_sr vecinal", _ctx(registro, canal_id=None))
    assert ("actas", None, None, "vecinal", None) in sr.llamadas                  # sin canal (el General): tampoco lo suyo
    assert all(x[4] is None for x in sr.llamadas if x[0] == "actas")


def test_el_informe_no_se_genera_desde_el_chat(registro, monkeypatch):
    _grupo(monkeypatch, semanas=_Semanas())
    r = _atender(registro, "/sr_reporte SR-02", _ctx(registro, base="https://qillqa.ejemplo"))
    assert "no se hace desde el chat" in r.texto and "/informes/2" in r.texto and r.operacion is None
    assert not registro.buscar_orden("sr_informe").escribe


# --- la atención ciudadana y las denuncias -------------------------------------------------------------------------

def test_atenciones_une_las_dos_partes_sin_datos_personales(registro, monkeypatch):
    rec = _Recibidos()
    _grupo(monkeypatch, recibidos=rec)
    r = _atender(registro, "/atenciones", _ctx(registro, tema="atencion"))
    filtros = [x[1] for x in rec.llamadas]
    assert {"canal": "mesa_virtual", "estado": "abiertas"} in filtros and {"clase": "solicitud", "estado": "abiertas"} in filtros
    assert "Pedido de alumbrado público 128" in r.texto and "129" not in r.texto
    assert "Ciudadana Inventada" not in r.texto and "DNI" not in r.texto
    assert [b.orden for b in r.botones] == ["/solicitud 128"]
    _atender(registro, "/atencion todas distrito=Distrito Uno", _ctx(registro, tema="atencion"))
    assert {"canal": "mesa_virtual", "lugar": "Distrito Uno"} in [x[1] for x in rec.llamadas]


def test_la_ficha_de_una_solicitud_reserva_al_remitente_en_el_grupo(registro, monkeypatch):
    _grupo(monkeypatch, recibidos=_Recibidos())
    r = _atender(registro, "/solicitud 128", _ctx(registro, tema="atencion"))
    assert "SOLICITUD N.º 128" in r.texto and "reservado en el chat" in r.texto
    assert "Ciudadana Inventada" not in r.texto and "DNI" not in r.texto
    assert "/asignar_recibido 128" in [b.orden for b in r.botones]
    assert "/pdf 128" not in [b.orden for b in r.botones]                    # los archivos, nunca por el chat
    # Sin canal (el General, un tema de Telegram sin canal de Qillqa, un grupo que no es foro) NO es un privado.
    for orden_ in ("/atencion 128", "/solicitud 128"):
        r = _atender(registro, orden_, _ctx(registro, tema="atencion", canal_id=None))
        assert "Ciudadana Inventada" not in r.texto and "DNI" not in r.texto and "Resumen" not in r.texto
        assert "/pdf 128" not in [b.orden for b in r.botones] and "reservado en el chat" in r.texto
    r = _atender(registro, "/solicitud 129", _ctx(registro, tema="atencion"))
    assert "no es de «Atención ciudadana»" in r.texto and r.botones[0].orden == "/recibido 129"


def test_denuncias_por_materia_y_una_materia_ausente_no_tumba_la_lista(registro, monkeypatch):
    rec = _Recibidos()
    _grupo(monkeypatch, recibidos=rec)
    r = _atender(registro, "/denuncias", _ctx(registro, tema="denuncias"))
    assert {x[1].get("materia") for x in rec.llamadas} == {"denuncia", "fiscalizacion", "informe_control"}
    assert "130" in r.texto and "131" in r.texto and "128" not in r.texto
    r = _atender(registro, "/denuncia 130", _ctx(registro, tema="denuncias"))
    assert "Asociación Inventada" in r.texto                                     # una institución sí se muestra
    assert "no es de «Denuncias»" in _atender(registro, "/denuncia 128", _ctx(registro)).texto


def test_con_los_modulos_apagados(registro, monkeypatch):
    _grupo(monkeypatch)
    for orden_ in ("/semanasr", "/pedidos", "/atenciones", "/denuncia 5", "/derivar_pedido SR-02 P-001"):
        assert "no está disponible" in asyncio.run(registro.responder(orden_, _ctx(registro)))


# --- el registro, la ayuda, las frases y la búsqueda --------------------------------------------------------------

def test_nombres_menu_y_ayuda_del_tema(registro, monkeypatch):
    _grupo(monkeypatch, semanas=_Semanas())
    propias = [o for o in registro.REGISTRO if o.modulo == "semana"]
    assert {o.nombre for o in propias} >= {"semanasr", "sr_actividades", "sr_actividad", "pedidos", "derivar_pedido",
                                           "sr_oficios", "actas_sr", "sr_informe", "atenciones", "solicitud",
                                           "denuncias", "denuncia"}
    for o in propias:
        assert re.fullmatch(r"[a-z0-9_]{1,32}", o.nombre) and all(re.fullmatch(r"[a-z0-9_]{1,32}", a) for a in o.alias)
        assert o.temas, o.nombre
    assert sum(o.menu for o in propias) <= 8 and len(registro.menu()) <= 100
    ayuda = asyncio.run(registro.responder("/ayuda", _ctx(registro)))
    assert "En este tema puede" in ayuda and "/pedidos" in ayuda and "/derivar_pedido" in ayuda
    assert "REPRESENTACIÓN" in asyncio.run(registro.responder("/ayuda representacion", _ctx(registro)))


def test_frases_inequivocas(registro, almacen, monkeypatch):
    sr = _Semanas()
    _grupo(monkeypatch, semanas=sr, recibidos=_Recibidos())
    ctx = _ctx(registro)
    assert "PEDIDOS DE LA SEMANA" in _atender(registro, "bot, pedidos de la semana", ctx).texto
    assert "DENUNCIA N.º 130" in _atender(registro, "bot, denuncia 130", ctx).texto
    assert "ATENCIÓN CIUDADANA" in _atender(registro, "bot, atención ciudadana", _ctx(registro, tema="atencion")).texto
    r = _atender(registro, "bot, deriva el pedido SR-02 P-001", ctx)
    assert r.operacion                                                           # la frase pide la confirmación…
    assert sr.derivados == []                                                    # …y no escribe sin el «sí»


def test_el_buscador_de_pedidos(registro, monkeypatch):
    _grupo(monkeypatch, semanas=_Semanas())
    r = asyncio.run(registro.buscar_en_todo("red de agua P-003", _ctx(registro)))
    assert "Pedidos de la Semana" in r.texto and "/pedidos SR-02 P-003" in [b.orden for b in r.botones]


# --- lo que señaló la revisión del 2026-11-10 -----------------------------------------------------------------------

def test_la_ficha_de_una_denuncia_sin_canal_no_muestra_a_la_persona(registro, monkeypatch):
    _grupo(monkeypatch, recibidos=_Recibidos())
    r = _atender(registro, "/denuncia 131", _ctx(registro, tema="denuncias", canal_id=None))
    assert "DENUNCIA N.º 131" in r.texto and "Vecino Inventado" not in r.texto and "DNI" not in r.texto
    assert "/pdf 131" not in [b.orden for b in r.botones]


def test_el_texto_de_una_lista_no_busca_en_el_remitente_ni_en_el_resumen(registro, monkeypatch):
    rec = _Recibidos()
    _grupo(monkeypatch, recibidos=rec)
    for orden_ in ("/denuncias Pérez", "/denuncias texto=Pérez", "/denuncias 11111111"):
        r = _atender(registro, orden_, _ctx(registro, tema="denuncias"))
        assert all("texto" not in x[1] for x in rec.llamadas)                   # el texto no viaja a `listar`
        assert "131" not in r.texto and "No hay recibidos con eso" in r.texto
    r = _atender(registro, "/denuncias alumbrado 131", _ctx(registro, tema="denuncias"))
    assert "Pedido de alumbrado público 131" in r.texto and "130" not in r.texto  # el asunto sí se busca


def test_una_fecha_suelta_filtra_la_lista_por_ese_dia(registro, monkeypatch):
    rec = _Recibidos()
    _grupo(monkeypatch, recibidos=rec)
    ayer = HOY - timedelta(days=1)
    r = _atender(registro, f"/denuncias {ayer:%d/%m/%Y}", _ctx(registro, tema="denuncias"))
    assert all(x[1].get("desde") == x[1].get("hasta") == ayer.isoformat() for x in rec.llamadas)
    assert "131" in r.texto and "130" not in r.texto and f"el {ayer:%d/%m}" in r.texto
    rec.llamadas.clear()
    r = _atender(registro, "/atenciones hoy", _ctx(registro, tema="atencion"))
    assert all(x[1].get("desde") == HOY.isoformat() for x in rec.llamadas) and "128" in r.texto
    assert "no es una fecha" in _atender(registro, "/denuncias 31/02/2026", _ctx(registro, tema="denuncias")).texto


def test_las_palabras_de_relleno_no_son_un_distrito(registro, monkeypatch):
    sr = _Semanas()
    _grupo(monkeypatch, semanas=sr)
    r = _atender(registro, "/pedidos SR-02 todos", _ctx(registro))
    assert ("pedidos_de", "SR-02", None, None, None) in sr.llamadas and "P-001" in r.texto and "P-003" in r.texto
    r = _atender(registro, "/pedidos de la semana", _ctx(registro))
    assert ("pedidos_de", None, None, None, None) in sr.llamadas and "No hay pedidos" not in r.texto
    r = _atender(registro, "/pedidos en distrito uno", _ctx(registro))
    assert ("pedidos_de", None, None, "uno", None) in sr.llamadas and "P-001" in r.texto
    r = _atender(registro, "/sr_actividades SR-02 todas", _ctx(registro))
    assert ("actividades_por_distrito", None, "SR-02") in sr.llamadas and "Distrito Dos" in r.texto
    r = _atender(registro, "/sr_actividades distrito=Distrito Dos", _ctx(registro))
    assert "Distrito Dos" in r.texto and "Distrito Uno" not in r.texto


def test_derivar_no_lo_confirma_otra_persona(registro, almacen, monkeypatch):
    from rimay import operaciones

    sr = _Semanas()
    _grupo(monkeypatch, semanas=sr)
    r = _atender(registro, "/derivar_pedido SR-02 P-001", _ctx(registro))
    otra = _ctx(registro, cuenta="luis", usuario_id=8)
    try:
        asyncio.run(operaciones.resolver(r.operacion, "s", otra))
        raise AssertionError("otra persona no debe confirmar")
    except operaciones.NoProcede as x:
        assert x.motivo == "ajena"
    assert sr.derivados == [] and almacen.filas[r.operacion]["estado"] == "pendiente"


def test_derivar_rechazado_por_el_contrato_queda_rechazada(registro, almacen, monkeypatch):
    from rimay import operaciones

    sr = _Semanas()
    _grupo(monkeypatch, semanas=sr)
    ctx = _ctx(registro)
    r = _atender(registro, "/derivar_pedido SR-02 P-001", ctx)
    sr.rechazo = PermissionError("Solo el equipo deriva pedidos.")
    r2 = asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert "Solo el equipo deriva pedidos." in r2.texto and almacen.filas[r.operacion]["estado"] == "rechazada"
    r = _atender(registro, "/derivar_pedido SR-02 P-003", ctx)
    sr.rechazo = ValueError("El pedido P-003 ya tiene su oficio.")
    r2 = asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert "ya tiene su oficio" in r2.texto and almacen.filas[r.operacion]["estado"] == "rechazada"
    assert sr.derivados == []


def test_derivar_con_el_modulo_apagado_al_confirmar(registro, almacen, monkeypatch):
    from rimay import operaciones

    sr = _Semanas()
    _grupo(monkeypatch, semanas=sr)
    ctx = _ctx(registro)
    r = _atender(registro, "/derivar_pedido SR-02 P-001", ctx)
    monkeypatch.setattr(tiqsi.modulo, "opcional", lambda nombre: None)       # se apaga entre la pregunta y el «sí»
    r2 = asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert "no está disponible" in r2.texto and "Traceback" not in r2.texto
    assert almacen.filas[r.operacion]["estado"] == "fallida" and sr.derivados == []
