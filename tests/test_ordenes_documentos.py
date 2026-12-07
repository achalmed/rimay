"""Las órdenes del grupo «documentos» (2026-11-10): consultas a fondo y cambios con confirmación, contra contratos
falsos de «documentos.v1», «relaciones.v1» e «identidad.v1». Puras: sin base, sin red. Datos inventados."""
import asyncio
import importlib
import re

import pytest
import tiqsi.modulo

_ENVIADOS = ("ENVIADO", "OBSERVADO_ENVIADO")


def _fila(i, corta, estado, asunto, **extra):
    return {"id": i, "corta": corta, "numero": f"{corta}-2026-X", "serie": corta.split("-")[0], "tipo": "oficio",
            "tipo_nombre": "Oficio", "estado": estado, "asunto": asunto, "institucion": extra.pop("institucion", "Entidad Uno"),
            "fecha": "2026-11-02", "periodo": "2026", "creado_por": 7, "responsable_id": 7, "responsable": "Ana Prueba",
            "situacion": None, "vence": None, "n_respuestas": 0, "con_respuesta": False, "es_pedido": False, **extra}


class _Docs:
    """«documentos.v1» de juguete: filtra como el de verdad lo que las órdenes piden y anota cada escritura."""

    def __init__(self):
        self.filas = [
            _fila(11, "OF-0245", "EN_REVISION", "Pedido de agua potable"),
            _fila(12, "MEM-0245", "BORRADOR", "Memorando interno", tipo="memorando", tipo_nombre="Memorando"),
            _fila(13, "OF-0300", "ENVIADO", "Consulta de obras", situacion="vencido", vence="2026-11-01",
                  institucion="Municipalidad Uno", es_pedido=True),
            _fila(14, "OF-0301", "ENVIADO", "Pedido de presupuesto", situacion="en_plazo", vence="2099-01-01",
                  n_respuestas=1, con_respuesta=True, institucion="Ministerio Dos", es_pedido=True),
            _fila(15, "OF-0302", "BORRADOR", "Borrador reservado", _privado=True),
        ]
        self.escritas = []
        self.listados = []

    def _ficha(self, i):
        d = next(x for x in self.filas if x["id"] == i)
        return {**d, "vigente": d["numero"], "nombre_tipo": "Oficio", "estado_etiqueta": d["estado"].title(),
                "destinatario": "Persona Ejemplo", "autor": "Ana Prueba", "privado": bool(d.get("_privado")),
                "enlace": f"/documentos/{i}", "puede": {"observar": d["estado"] in ("EN_REVISION", "ENVIADO"),
                                                        "mandar_a_revision": d["estado"] in ("BORRADOR", "OBSERVADO"),
                                                        "escribir": True},
                "historial": [{"accion": "estado", "detalle": "Pasó a revisión", "usuario": "Ana Prueba", "fecha": "2026-11-03T15:00:00+00:00"}],
                "observaciones": [{"texto": "Falta la firma del anexo", "autor": "Beto Ejemplo", "resuelto": False}],
                "actuaciones": [{"fecha": "2026-11-04", "clase": "llamada", "clase_texto": "Llamada", "texto": "Confirmaron recepción"}],
                "plazo": {"vence": d["vence"], "situacion": d["situacion"]} if d.get("vence") else None,
                "envios": [], "pdf": {"firmado": False, "ruta": self.pdf}, "anexos": self.anexos,
                **({"cargos": self.cargos} if self.cargos is not None else {})}

    pdf = None
    anexos: list = []
    cargos = None   # un Qillqasqa anterior al 2026-11-12 no trae la clave

    async def listar(self, filtros=None, usuario_id=None, limite=200):
        filtros = dict(filtros or {})
        self.listados.append((filtros, usuario_id))
        xs = [d for d in self.filas if not d.get("_privado") or usuario_id == d["creado_por"]]
        if "texto" in filtros:
            xs = [d for d in xs if all(p in f"{d['corta']} {d['asunto']}".lower() for p in filtros["texto"].lower().split())]
        if "estados" in filtros:
            xs = [d for d in xs if d["estado"] in filtros["estados"]]
        if "numero" in filtros or "anio" in filtros:   # 2026-11-12; un Qillqasqa anterior no los conoce (`sin_numero`)
            if getattr(self, "sin_numero", False):
                raise ValueError("No conozco el filtro «anio». Los que hay: estado, …")
            if "numero" in filtros:
                xs = [d for d in xs if int(d["corta"].rsplit("-", 1)[1]) == int(filtros["numero"])]
            if "anio" in filtros:
                xs = [d for d in xs if filtros["anio"] in d["periodo"]]
        if "es_pedido" in filtros:   # 2026-11-12; un Qillqasqa anterior no lo conoce (`sin_es_pedido`)
            if getattr(self, "sin_es_pedido", False):
                raise ValueError("No conozco el filtro «es_pedido». Los que hay: estado, …")
            xs = [d for d in xs if bool(d.get("es_pedido")) == bool(filtros["es_pedido"])]
        if filtros.get("enviados"):
            xs = [d for d in xs if d["estado"] in _ENVIADOS]
        if filtros.get("en_seguimiento"):
            xs = [d for d in xs if d["situacion"] in ("vencido", "por_vencer", "en_plazo")]
        if filtros.get("con_respuesta"):
            xs = [d for d in xs if d["con_respuesta"]]
        if filtros.get("vencido"):
            xs = [d for d in xs if d["situacion"] == "vencido"]
        if "entidad" in filtros:
            xs = [d for d in xs if filtros["entidad"].lower() in d["institucion"].lower()]
        if "responsable_id" in filtros:
            xs = [d for d in xs if d["responsable_id"] == filtros["responsable_id"]]
        if "de" in filtros:
            xs = [d for d in xs if filtros["de"] in (d["creado_por"], d["responsable_id"])]
        return {"total": len(xs), "documentos": xs[:limite]}

    async def ficha_completa(self, doc_id, usuario_id):
        d = next((x for x in self.filas if x["id"] == doc_id), None)
        if d is None or (d.get("_privado") and usuario_id != d["creado_por"]):
            raise ValueError("El documento no existe.")
        return self._ficha(doc_id)

    async def _escribe(self, que, doc_id, **datos):
        self.escritas.append((que, doc_id, datos))
        return {**self._ficha(doc_id), "visible": True, "hecho": {"accion": que}}

    async def registrar_actuacion(self, doc_id, texto, usuario_id, clase="nota", fecha=None):
        return await self._escribe("actuacion", doc_id, texto=texto, usuario_id=usuario_id, clase=clase)

    async def observar(self, doc_id, texto, usuario_id):
        return await self._escribe("observar", doc_id, texto=texto, usuario_id=usuario_id)

    async def mandar_a_revision(self, doc_id, usuario_id, revisor_id=None):
        return await self._escribe("a_revision", doc_id, usuario_id=usuario_id, revisor_id=revisor_id)

    async def reasignar(self, doc_id, responsable_id, usuario_id, nota=""):
        return await self._escribe("reasignar", doc_id, responsable_id=responsable_id, usuario_id=usuario_id, nota=nota)

    async def cuantos_por_estado(self):
        return {"BORRADOR": 2, "EN_REVISION": 1, "ENVIADO": 2}

    async def externos(self):
        return [{"id": 14}]

    async def publicos(self, ids):
        return {i for i in ids if i in {11, 12, 13, 14}}

    async def destinatarios_de(self, doc_id):
        return {"destinatarios": ["Persona Ejemplo — Gerente"], "institucion": "Entidad Uno", "copias": []}

    async def breves(self, ids):
        return {i: {"id": i, "numero": f"OF-{i:04d}", "asunto": "Otro documento"} for i in ids}


class _Identidad:
    async def cuentas(self):
        return [{"id": 7, "usuario": "ana", "nombre": "Ana Prueba", "nombre_completo": "Ana Prueba", "rol": "asesor", "activo": True},
                {"id": 8, "usuario": "beto", "nombre": "Beto Ejemplo", "nombre_completo": "Beto Ejemplo", "rol": "asesor", "activo": True},
                {"id": 9, "usuario": "beta", "nombre": "Beto Otro", "nombre_completo": "Beto Otro", "rol": "asesor", "activo": True},
                {"id": 10, "usuario": "visita", "nombre": "Visita Ejemplo", "nombre_completo": "Visita Ejemplo", "rol": "invitado", "activo": True}]


class _Relaciones:
    async def de(self, entidad):
        return [{"origen": "entrada:57", "destino": entidad, "tipo": "responde"},
                {"origen": entidad, "destino": "doc:13", "tipo": "cita"},
                {"origen": entidad, "destino": "doc:99", "tipo": "cita"}]


@pytest.fixture
def grupo(monkeypatch):
    docs = _Docs()
    contratos = {"documentos.v1": docs, "identidad.v1": _Identidad(), "relaciones.v1": _Relaciones()}
    monkeypatch.setattr(tiqsi.modulo, "opcional", lambda nombre: contratos.get(nombre))

    def cargar():
        # `cargar()` ya importó el grupo: recargarlo registra sus órdenes en el registro aislado de la prueba.
        importlib.reload(importlib.import_module("rimay.ordenes_extra.documentos"))
    cargar()
    return docs, contratos


def _ctx(registro, **k):
    return registro.Contexto(**{"cuenta": "ana", "usuario_id": 7, "rol": "asesor", **k})


def _corre(registro, texto, ctx):
    return asyncio.run(registro.atender(texto, ctx))


def _botones(r):
    return [b.orden for b in r.botones]


# --- el registro --------------------------------------------------------------------------------------------------------

def test_nombres_validos_y_pocas_en_el_menu(registro, grupo):
    propias = [o for o in registro.REGISTRO if o.modulo == "documentos"]
    for o in propias:
        assert re.fullmatch(r"[a-z0-9_]{1,32}", o.nombre), o.nombre
        assert all(re.fullmatch(r"[a-z0-9_]{1,32}", a) for a in o.alias), o.alias
        assert o.temas, f"/{o.nombre} sin temas"
    assert len([o for o in propias if o.menu]) <= 8
    nombres = [o.nombre for o in registro.REGISTRO] + [a for o in registro.REGISTRO for a in o.alias]
    assert len(nombres) == len(set(nombres))
    escriben = {o.nombre for o in propias if o.escribe}
    assert escriben == {"actuacion", "observar", "a_revision", "reasignar"}
    assert all(not o.menu for o in propias if o.escribe)
    # Los alias del catálogo llevan a la orden de su capacidad.
    assert registro.buscar_orden("doc_seguimiento_registrar").nombre == "actuacion"
    assert registro.buscar_orden("documento_pdf").nombre == "pdf_documento"
    assert registro.buscar_orden("doc_revision").nombre == "enrevision"


def test_la_ayuda_del_tema_pone_primero_lo_suyo(registro, grupo):
    t = asyncio.run(registro.responder("/ayuda", _ctx(registro, tema="seguimiento")))
    casa = t[:t.index("Y en cualquier tema")] if "Y en cualquier tema" in t else t
    assert "/enseguimiento" in casa and "/actuacion" in casa and "/porfirmar" not in casa


# --- la ficha -----------------------------------------------------------------------------------------------------------

def test_ficha_completa_con_plazo_observaciones_seguimiento_y_botones(registro, grupo, tmp_path):
    docs, _ = grupo
    docs.pdf = str(tmp_path / "OF-0300.pdf")
    r = _corre(registro, "/documento 300", _ctx(registro, base="https://qillqa.ejemplo"))
    assert "<b>OF-0300-2026-X</b>" in r.texto and "Consulta de obras" in r.texto
    assert "Plazo de respuesta" in r.texto and "venció" in r.texto
    assert "Falta la firma del anexo" in r.texto and "Confirmaron recepción" in r.texto
    assert "3 relacionados (1 respuesta)" in r.texto and 'href="https://qillqa.ejemplo/documentos/13"' in r.texto
    assert {"/pdf_documento #13", "/documento_historial #13", "/documento_relacionados #13"} <= set(_botones(r))


def test_un_numero_de_dos_series_ofrece_las_dos(registro, grupo):
    r = _corre(registro, "/documento 245", _ctx(registro))
    assert "VARIOS DOCUMENTOS" in r.texto and _botones(r) == ["/documento #11", "/documento #12"]
    r = _corre(registro, "/documento OF-0245", _ctx(registro))
    assert "Pedido de agua potable" in r.texto and "Memorando" not in r.texto
    assert "No encontré un documento con el número 999" in _corre(registro, "/documento 999", _ctx(registro)).texto
    assert "Falta un dato" in _corre(registro, "/documento", _ctx(registro)).texto


def test_lo_privado_no_sale_nunca_por_el_chat(registro, grupo):
    """Un `canal_id` en None no es un chat privado: es también el General del grupo (o un tema sin tema de Qillqa), que
    lee todo el equipo, y el bot de Telegram descarta los chats privados. El borrador privado no sale en ningún lugar."""
    docs, _ = grupo
    base = "https://qillqa.ejemplo"
    lugares = (_ctx(registro, base=base),                                    # el General del grupo: canal_id None
               _ctx(registro, base=base, canal_id=3, tema="borradores"),     # un tema
               _ctx(registro, base=base, origen="web", canal_id=5))          # un canal de la web
    for ctx in lugares:
        r = _corre(registro, "/documento #15", ctx)
        assert "borrador privado" in r.texto and "Borrador reservado" not in r.texto
        assert "chat privado" not in r.texto and "https://qillqa.ejemplo/documentos/15" in r.texto
        r = _corre(registro, "/misdocumentos", ctx)
        assert docs.listados[-1] == ({"de": 7}, None) and "OF-0302" not in r.texto
        assert "están en Qillqa" in r.texto and "chat privado" not in r.texto
        r = _corre(registro, "/documentos_csv", ctx)
        assert all("OF-0302" not in a.contenido.decode("utf-8") for a in r.adjuntos)
        r = asyncio.run(registro.buscar_en_todo("reservado", ctx))
        assert "Borrador reservado" not in r.texto
    # Una orden que escribe tampoco abre un borrador privado.
    assert "borrador privado" in _corre(registro, "/observar #15 falta la referencia", lugares[0]).texto
    assert docs.escritas == []


def test_sin_cuenta_vinculada_la_ficha_breve_de_lo_publico(registro, grupo):
    ctx = registro.Contexto(cuenta=None, usuario_id=None)
    r = _corre(registro, "/documento OF-0245", ctx)
    assert "Persona Ejemplo — Gerente" in r.texto and "cuentas vinculadas" in r.texto
    assert "cuenta de Qillqa vinculada" in _corre(registro, "/pdf_documento 300", ctx).texto


def test_con_un_contrato_anterior_la_ficha_de_siempre(registro, monkeypatch):
    """Un Qillqasqa sin «listar» ni «ficha_completa» (todavía no actualizado): el número se busca como antes y sale la
    ficha breve, sin trazas."""
    class _Viejo:
        async def por_numero(self, n):
            return {"id": 9, "numero": "OFICIO N.° 245-2026", "estado": "ENVIADO", "asunto": "Pedido"} if n == 245 else None

        async def publicos(self, ids):
            return set(ids)

        async def destinatarios_de(self, _i):
            return {"destinatarios": ["Persona Ejemplo — Jefa"], "institucion": "Entidad", "copias": []}

        def __getattr__(self, nombre):
            raise AttributeError(f"«{nombre}» no es parte de «documentos.v1»")

    monkeypatch.setattr(tiqsi.modulo, "opcional", lambda n: _Viejo() if n == "documentos.v1" else None)
    importlib.reload(importlib.import_module("rimay.ordenes_extra.documentos"))
    t = asyncio.run(registro.responder("/documento 245", _ctx(registro)))
    assert "<b>OFICIO N.° 245-2026</b>" in t and "Persona Ejemplo — Jefa" in t


def test_pdf_y_anexos_se_adjuntan(registro, grupo, tmp_path):
    docs, _ = grupo
    pdf = tmp_path / "OF-0245.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    anexo = tmp_path / "anexo.xlsx"
    anexo.write_bytes(b"x")
    docs.pdf = str(pdf)
    docs.anexos = [{"nombre": "anexo.xlsx", "etiqueta": "Cuadro", "ruta": str(anexo), "tipo_mime": "application/vnd.ms-excel"},
                   {"nombre": "perdido.pdf", "etiqueta": "", "ruta": None}]
    r = _corre(registro, "/pdf_documento OF-0245", _ctx(registro))
    assert [(a.nombre, a.ruta, a.tipo) for a in r.adjuntos] == [("OF-0245.pdf", str(pdf), "application/pdf")]
    r = _corre(registro, "/documento_anexos #11", _ctx(registro))
    assert [a.ruta for a in r.adjuntos] == [str(anexo)] and "no están en el servidor" in r.texto
    docs.pdf = str(tmp_path / "no-existe.pdf")
    assert "todavía no tiene un PDF" in _corre(registro, "/pdf_documento #11", _ctx(registro)).texto


def test_relacionados_sin_mostrar_lo_reservado(registro, grupo):
    r = _corre(registro, "/documento_relacionados #11", _ctx(registro))
    assert "Recibido N.º 57" in r.texto and "OF-0013" in r.texto and "Un documento reservado" in r.texto
    assert "/recibido 57" in _botones(r) and "/documento #13" in _botones(r) and "/documento #99" not in _botones(r)


# --- las listas ---------------------------------------------------------------------------------------------------------

def test_listas_por_paso_y_filtros(registro, grupo):
    docs, _ = grupo
    r = _corre(registro, "/enrevision", _ctx(registro))
    assert "OF-0245" in r.texto and "/documento #11" in _botones(r)
    _corre(registro, "/porfirmar @beto", _ctx(registro))
    assert docs.listados[-1][0] == {"estados": ["APROBADO"], "responsable_id": 8}
    _corre(registro, '/documentos estado=por_enviar,enviado desde=01/11/2026 entidad="Ministerio Dos" obras', _ctx(registro))
    assert docs.listados[-1][0] == {"estados": ["ENVIADO", "FIRMADO", "OBSERVADO_ENVIADO"], "desde": "2026-11-01",
                                    "entidad": "Ministerio Dos", "texto": "obras"}
    assert "No conozco el estado «pendiente»" in _corre(registro, "/documentos estado=pendiente", _ctx(registro)).texto
    assert "No conozco el filtro «color»" in _corre(registro, "/documentos color=rojo", _ctx(registro)).texto
    assert "TABLERO" in _corre(registro, "/documentos", _ctx(registro)).texto
    r = _corre(registro, "/enviados 01/11/2026 municipalidad", _ctx(registro))
    assert docs.listados[-1][0] == {"enviados": True, "desde": "2026-11-01", "entidad": "municipalidad"} and "OF-0300" in r.texto


def test_seguimiento_por_plazo_y_vencidos(registro, grupo):
    r = _corre(registro, "/enseguimiento", _ctx(registro, tema="seguimiento"))
    assert r.texto.index("Plazo vencido") < r.texto.index("En plazo") and "OF-0300" in r.texto and "OF-0301" in r.texto
    assert "ESPERAN RESPUESTA" in _corre(registro, "/esperanrespuesta", _ctx(registro)).texto
    r = _corre(registro, "/seguimiento_vencido", _ctx(registro))
    assert "OF-0300" in r.texto and "OF-0301" not in r.texto


def test_respuestas_por_el_tema_y_pedidos(registro, grupo):
    r = _corre(registro, "/respuestas", _ctx(registro, tema="respuestas-externas"))
    assert "DE ENTIDADES EXTERNAS" in r.texto and "OF-0301" in r.texto and "1 respuesta" in r.texto and "1 documento<" in r.texto
    r = _corre(registro, "/respuesta_congreso", _ctx(registro))
    assert "DEL CONGRESO" in r.texto and "Todavía no hay respuestas" in r.texto
    r = _corre(registro, "/pedidos_info", _ctx(registro))
    assert "1 esperan · 1 respondidos" in r.texto and "OF-0300" in r.texto
    r = _corre(registro, "/pedidos_info respondidos", _ctx(registro))
    assert "OF-0301" in r.texto and "OF-0300" not in r.texto


def test_respuestas_y_pedidos_filtran_por_la_entidad(registro, grupo):
    docs, _ = grupo
    r = _corre(registro, "/respuesta_externa Entidad Inexistente", _ctx(registro, tema="respuestas-externas"))
    assert docs.listados[-1][0] == {"con_respuesta": True, "entidad": "Entidad Inexistente"}
    assert "OF-0301" not in r.texto and "Entidad Inexistente" in r.texto
    r = _corre(registro, "/respuesta_externa Ministerio", _ctx(registro))
    assert "OF-0301" in r.texto and "a «Ministerio»" in r.texto
    r = _corre(registro, "/respuestas pendientes Municipalidad", _ctx(registro))
    assert docs.listados[-1][0] == {"en_seguimiento": True, "entidad": "Municipalidad"} and "OF-0300" in r.texto
    r = _corre(registro, "/pedidos_info pendientes Municipalidad", _ctx(registro))
    assert docs.listados[-1][0] == {"enviados": True, "entidad": "Municipalidad", "es_pedido": True}
    assert "OF-0300" in r.texto and "OF-0301" not in r.texto and "a «Municipalidad»" in r.texto
    docs.sin_es_pedido = True   # un Qillqasqa anterior: se separan aquí, como antes
    r = _corre(registro, "/pedidos_info pendientes Municipalidad", _ctx(registro))
    assert docs.listados[-1][0] == {"enviados": True, "entidad": "Municipalidad"}
    assert "OF-0300" in r.texto and "OF-0301" not in r.texto
    docs.sin_es_pedido = False
    r = _corre(registro, "/pedidos_info Entidad Inexistente", _ctx(registro))
    assert "No hay pedidos de información enviados a «Entidad Inexistente»." in r.texto


def test_el_listado_en_csv(registro, grupo):
    r = _corre(registro, "/documentos_csv estado=enviado", _ctx(registro))
    (adjunto,) = r.adjuntos
    texto = adjunto.contenido.decode("utf-8")
    assert adjunto.nombre.endswith(".csv") and adjunto.tipo == "text/csv" and texto.startswith("﻿Id,Código")
    assert "OF-0300" in texto and "OF-0245" not in texto


def test_buscar_tambien_en_documentos(registro, grupo):
    r = asyncio.run(registro.buscar_en_todo("agua", _ctx(registro)))
    assert "Pedido de agua potable" in r.texto and "/documento #11" in _botones(r)


def test_frases_del_grupo_sin_quitarle_las_suyas_a_las_de_siempre(registro, grupo):
    from rimay import intenciones as it

    ctx = _ctx(registro, tema="consultas")
    assert it.a_orden("qué documentos enviamos", ctx) == "/enviados"
    assert it.a_orden("lista de documentos enviados", ctx) == "/enviados"
    assert it.a_orden("respuestas del Congreso", ctx) == "/respuesta_congreso"
    # Un acuse de recibo, en respuesta a un aviso del bot, sigue siendo conversación.
    general = _ctx(registro, tema="general")
    for acuse in ("Documento enviado, gracias", "Respuesta del Congreso", "En seguimiento", "Respuesta recibida, gracias"):
        assert not registro.es_para_el_motor(acuse, general, responde_al_bot=True), acuse
    assert it.a_orden("mis documentos", ctx) == "/misdocumentos"
    assert it.a_orden("pedidos de información", ctx) == "/pedidos_info"
    assert it.a_orden("documentos por firmar", ctx) == "/porfirmar"
    assert it.a_orden("ficha del documento 45", ctx) == "/documento 45"
    assert it.a_orden("pdf del documento 245", ctx) == "/pdf_documento 245"


# --- los cambios ----------------------------------------------------------------------------------------------------------

def test_actuacion_pide_confirmacion_y_aplica(registro, almacen, grupo):
    from rimay import operaciones

    docs, _ = grupo
    ctx = _ctx(registro, canal_id=3, tema="seguimiento")
    r = _corre(registro, "/actuacion OF-0300 llamada: confirmaron que lo derivan", ctx)
    assert r.operacion and docs.escritas == [] and "Llamada" in r.texto and "confirmaron que lo derivan" in r.texto
    r = asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert docs.escritas == [("actuacion", 13, {"texto": "confirmaron que lo derivan", "usuario_id": 7, "clase": "llamada"})]
    assert "anotada en el seguimiento" in r.texto and "/documento #13" in _botones(r)
    # Sin clase conocida es una nota; sin texto, cómo se usa.
    r = _corre(registro, "/actuacion #13 dijeron: que llamemos mañana", ctx)
    assert r.operacion and almacen.filas[r.operacion]["datos"]["clase"] == "nota"
    assert "Falta un dato" in _corre(registro, "/actuacion #13", ctx).texto


def test_observar_solo_lo_que_se_puede_observar(registro, almacen, grupo):
    from rimay import operaciones

    docs, _ = grupo
    ctx = _ctx(registro, canal_id=3)
    assert "no se puede observar" in _corre(registro, "/observar #12 falta la referencia", ctx).texto
    assert "al menos 5 letras" in _corre(registro, "/observar #11 mal", ctx).texto
    r = _corre(registro, "/observar #11 falta la referencia del pedido", ctx)
    assert r.operacion and "→" in r.texto
    asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert docs.escritas[-1] == ("observar", 11, {"texto": "falta la referencia del pedido", "usuario_id": 7})


def test_a_revision_con_quien_revisa(registro, almacen, grupo):
    from rimay import operaciones

    docs, _ = grupo
    ctx = _ctx(registro, canal_id=3)
    assert "Diga quién revisa" in _corre(registro, "/a_revision #12", ctx).texto
    assert "ya está en revisión" in _corre(registro, "/a_revision #11", ctx).texto
    r = _corre(registro, "/a_revision #12 @beto", ctx)
    assert r.operacion and "Beto Ejemplo" in r.texto
    asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert docs.escritas[-1] == ("a_revision", 12, {"usuario_id": 7, "revisor_id": 8})
    r = _corre(registro, "/a_revision #12 yo", ctx)
    assert almacen.filas[r.operacion]["datos"]["revisor_id"] == 7


def test_reasignar_reconoce_a_la_persona(registro, almacen, grupo):
    from rimay import operaciones

    docs, _ = grupo
    ctx = _ctx(registro, canal_id=3)
    assert "ya tiene a su cargo" in _corre(registro, "/reasignar #11 @ana", ctx).texto
    assert "Hay varias personas" in _corre(registro, "/reasignar #11 Beto", ctx).texto
    assert "No encuentro a «Visita»" in _corre(registro, "/reasignar #11 Visita", ctx).texto   # invitado: no se encarga
    r = _corre(registro, "/reasignar #11 Beto Ejemplo: revise el anexo", ctx)
    assert r.operacion and "Ana Prueba" in r.texto and "revise el anexo" in r.texto
    asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert docs.escritas[-1] == ("reasignar", 11, {"responsable_id": 8, "usuario_id": 7, "nota": "revise el anexo"})
    r = _corre(registro, "/reasignar #11 @beto revise el anexo", ctx)
    assert almacen.filas[r.operacion]["datos"]["nota"] == "revise el anexo"


def test_numero_ambiguo_en_una_orden_que_escribe(registro, almacen, grupo):
    """Si el número es de dos series, el botón de elección no pierde el resto de la orden (cabe en 60 bytes) o, si no
    cabe, abre la ficha y el texto dice cómo repetirla."""
    from rimay import operaciones

    docs, _ = grupo
    ctx = _ctx(registro, canal_id=3)
    r = _corre(registro, "/reasignar 245 @beto: revise el anexo", ctx)
    assert "VARIOS DOCUMENTOS" in r.texto and r.operacion is None
    assert _botones(r) == ["/reasignar #11 @beto: revise el anexo", "/reasignar #12 @beto: revise el anexo"]
    r = _corre(registro, _botones(r)[0], ctx)    # tocar el botón sigue a la confirmación
    assert r.operacion and "Falta un dato" not in r.texto
    asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert docs.escritas[-1] == ("reasignar", 11, {"responsable_id": 8, "usuario_id": 7, "nota": "revise el anexo"})
    largo = "falta la referencia del pedido y la copia del anexo firmado"
    r = _corre(registro, f"/observar 245 {largo}", ctx)
    assert _botones(r) == ["/documento #11", "/documento #12"] and "Repita la orden con el #id" in r.texto
    assert "/observar #11 falta la referencia" in r.texto
    # Una consulta ambigua sigue ofreciendo la misma orden con el #id.
    assert _botones(_corre(registro, "/documento 245", ctx)) == ["/documento #11", "/documento #12"]


def test_sin_cuenta_o_de_invitado_no_se_escribe(registro, almacen, grupo):
    docs, _ = grupo
    for ctx in (registro.Contexto(cuenta=None, usuario_id=None), _ctx(registro, rol="invitado")):
        r = _corre(registro, "/observar #11 falta la referencia", ctx)
        assert "Sin permiso" in r.texto and r.operacion is None
    assert docs.escritas == []


def test_lo_que_nunca_se_hace_desde_el_chat(registro, grupo):
    docs, _ = grupo
    for orden_ in ("/doc_aprobar_revision 300", "/doc_solicitar_firma 300", "/doc_enviar 300", "/doc_eliminar 300"):
        r = _corre(registro, orden_, _ctx(registro, base="https://qillqa.ejemplo"))
        assert "se hace en Qillqa" in r.texto and "/documentos/13" in r.texto and r.operacion is None
    assert docs.escritas == []


def test_con_el_modulo_apagado(registro, almacen, monkeypatch):
    monkeypatch.setattr(tiqsi.modulo, "opcional", lambda nombre: None)
    importlib.reload(importlib.import_module("rimay.ordenes_extra.documentos"))
    ctx = _ctx(registro)
    for texto in ("/documento 245", "/enseguimiento", "/actuacion #13 llamada: hola", "/documentos_csv"):
        assert "no está disponible" in asyncio.run(registro.responder(texto, ctx)), texto


# --- lo que llegó a «documentos.v1» el 2026-11-12 ---------------------------------------------------------------------

def test_el_numero_lo_busca_el_modulo_y_sin_el_filtro_se_lista_por_texto(registro, grupo):
    docs, _ = grupo
    r = _corre(registro, "/documento OF-0245", _ctx(registro))
    assert docs.listados[-1][0] == {"numero": 245} and "Pedido de agua potable" in r.texto
    _corre(registro, "/documento 245-2026", _ctx(registro))
    assert docs.listados[-1][0] == {"numero": 245, "anio": "2026"}
    docs.sin_numero = True   # un Qillqasqa anterior: por texto, y se separa aquí como antes
    r = _corre(registro, "/documento OF-0245", _ctx(registro))
    assert docs.listados[-1][0] == {"texto": "245"} and "Pedido de agua potable" in r.texto and "Memorando" not in r.texto


def test_el_ambito_de_la_fila_reparte_las_respuestas(registro, grupo):
    docs, _ = grupo
    for d in docs.filas:
        d["ambito"] = "interno"   # con el ámbito en la fila no hace falta `externos()` (que dice que el 14 es externo)
    r = _corre(registro, "/respuesta_congreso", _ctx(registro))
    assert "DEL CONGRESO" in r.texto and "OF-0301" in r.texto
    docs.filas[3]["ambito"] = "externo"
    r = _corre(registro, "/respuesta_congreso", _ctx(registro))
    assert "OF-0301" not in r.texto


def test_el_cargo_de_recepcion_en_la_ficha_y_por_su_orden(registro, grupo, tmp_path):
    docs, _ = grupo
    r = _corre(registro, "/documento_cargo #11", _ctx(registro))
    assert "todavía no entrega el cargo" in r.texto   # un Qillqasqa anterior
    assert "/documento_cargo #11" not in _botones(_corre(registro, "/documento #11", _ctx(registro)))
    docs.cargos = []
    assert "aún no tiene cargo" in _corre(registro, "/documento_cargo #11", _ctx(registro)).texto
    cargo = tmp_path / "CR-OF-0245.pdf"
    cargo.write_bytes(b"%PDF-1.4")
    docs.cargos = [{"nombre": "CR-OF-0245.pdf", "ruta": str(cargo), "fecha_recepcion": "2026-11-10", "medio": "presencial",
                    "de_copia": False, "tipo_mime": "application/pdf"},
                   {"nombre": "CR-copia.pdf", "ruta": None, "fecha_recepcion": "", "de_copia": True}]
    r = _corre(registro, "/documento #11", _ctx(registro))
    assert "Cargo de recepción del 10/11/2026 (y 1 de las copias)" in r.texto and "/documento_cargo #11" in _botones(r)
    r = _corre(registro, "/documento_cargo #11", _ctx(registro))
    assert [a.ruta for a in r.adjuntos] == [str(cargo)] and "Del destinatario" in r.texto and "De una copia" in r.texto
    assert "no están en el servidor" in r.texto
