"""Las órdenes de Presupuesto y datos (2026-11-10): puras, con «observatorio.v1» y «recibidos.v1» simulados. Datos
inventados y neutros (los lugares y las entidades no son de ningún despacho)."""
import asyncio
import importlib
import re

import tiqsi.modulo

PNG = b"\x89PNG\r\n\x1a\nfalso"

_TEMAS = [
    {"clave": "salud", "titulo": "Salud", "descripcion": "Salud de la población.", "indicadores": 37, "series": 977,
     "fuentes": ["INEI"], "enlace": "/observatorio?vista=tema&tema=salud"},
    {"clave": "fiscal", "titulo": "Fiscal", "descripcion": "Presupuesto y gasto.", "indicadores": 322, "series": 2403,
     "fuentes": ["MEF"], "enlace": "/observatorio?vista=tema&tema=fiscal"},
]
_TERRITORIOS = {"00": "Perú", "01": "Norteño", "02": "Sureño", "03": "Andino"}


def _item(clave="va1b2c3d4e5", nombre="Anemia en niños pequeños", terr="00", valor=40.5):
    return {"clave": clave, "nombre": nombre, "tema": "salud", "tema_titulo": "Salud", "valor": valor,
            "valor_texto": f"{valor:.1f}", "unidad": "% de niños", "periodo": "2025", "territorio": terr,
            "territorio_nombre": _TERRITORIOS[terr], "territorios": 4, "fuente": "INEI", "decimales": 1, "componentes": [],
            "enlace": f"/observatorio?vista=variable&v={clave}&t={terr}"}


class _Observatorio:
    """«observatorio.v1» simulado (las mismas claves que qhawana/contrato.py)."""

    def __init__(self, resultados=None, png=PNG, video="/tmp/observatorio-falso.mp4", puntos=16):
        self.resultados = resultados if resultados is not None else [_item()]
        self.png = png
        self.mp4 = video
        self.puntos = puntos
        self.llamadas = []

    async def temas(self):
        return [dict(t) for t in _TEMAS]

    async def buscar_indicador(self, texto, tema="", territorio="", limite=10):
        self.llamadas.append(("buscar_indicador", texto, limite))
        if not texto.strip():
            raise ValueError("Diga qué dato busca: una palabra del nombre del indicador.")
        terr = "01" if "norteño" in texto.lower() else ""
        items = [dict(x) for x in self.resultados]
        return {"total": len(items), "territorio": terr, "territorio_nombre": _TERRITORIOS.get(terr, ""), "items": items[:limite]}

    async def indicador(self, clave, territorio="", componente=""):
        self.llamadas.append(("indicador", clave, territorio, componente))
        if clave != "va1b2c3d4e5":
            raise ValueError(f"El Observatorio no tiene el indicador «{clave}». Búsquelo por una palabra de su nombre.")
        por_nombre = {plano: k for k, plano in ((k, v.lower()) for k, v in _TERRITORIOS.items())}
        t = territorio if territorio in _TERRITORIOS else por_nombre.get(territorio.lower(), "00" if not territorio else None)
        if t is None:
            raise ValueError(f"El Observatorio no tiene el territorio «{territorio}».")
        if t == "03":
            raise ValueError("«Anemia en niños pequeños» no tiene datos de Andino. Los tiene de: Perú, Norteño y Sureño.")
        valor = {"00": 40.5, "01": 52.25, "02": 31.0}[t]
        return {"clave": clave, "nombre": "Anemia en niños pequeños", "tema": "salud", "tema_titulo": "Salud",
                "unidad": "% de niños", "decimales": 1, "frecuencia": "anual", "naturaleza": "", "tipo": "",
                "territorio": t, "territorio_nombre": _TERRITORIOS[t],
                "territorios": [{"clave": k, "nombre": v, "grupo": "pais" if k == "00" else "departamento"}
                                for k, v in _TERRITORIOS.items()],
                "periodo": "2025", "valor": valor, "valor_texto": f"{valor:.1f}",
                "serie": [{"periodo": str(a), "valor": valor + a - 2025} for a in range(2026 - self.puntos, 2026)],
                "componente": "", "componentes": [], "desde": "2010", "hasta": "2025", "ambito": "",
                "corte": {"periodo": "2025", "fecha": "2025-09-30", "nota": "Preliminar."},
                "fuente": "INEI", "cita": "Encuesta de ejemplo", "publicacion": "Publicación de ejemplo", "url": "",
                "metodo": "Promedio simple", "procesamiento": "", "universo": "", "base": "", "nota": "",
                "estudio": {"clave": "e", "titulo": "Estudio de ejemplo", "version": "1", "fecha": "2026-10-31"},
                "enlace": f"/observatorio?vista=variable&v={clave}&t={t}"}

    async def resumen(self, territorio=""):
        self.llamadas.append(("resumen", territorio))
        if territorio and territorio.lower() not in ("norteño", "01"):
            raise ValueError(f"El Observatorio no tiene el territorio «{territorio}». Sus datos llegan hasta el departamento.")
        t = "01" if territorio else "00"
        return {"generado": "2026-10-31", "variables": 1468, "indicadores": 13914, "estudios": 48, "fuentes": 9,
                "territorio": t, "territorio_nombre": _TERRITORIOS[t],
                "temas": [{**x, "destacadas": [_item(terr=t)] if x["clave"] == "salud" else []} for x in _TEMAS],
                "presupuesto": {"anio": 2026, "corte": "2026-09-30",
                                "niveles": {"todos": {"avance": 60.5, "pim": 250000.0, "dev": 151250.0},
                                            "nacional": {"avance": 62.0, "pim": None, "dev": None},
                                            "regional": {"avance": 58.1, "pim": None, "dev": None},
                                            "local": {"avance": 49.9, "pim": None, "dev": None}},
                                "departamentos": {"01": {"n": "Norteño", "avance": 55.0}, "02": {"n": "Sureño", "avance": 66.0}},
                                "fuente": "MEF, Consulta amigable", "enlace": "/observatorio?vista=fiscal&sec=presupuesto"},
                "enlace": "/observatorio"}

    async def grafico(self, clave, territorio="", componente=""):
        self.llamadas.append(("grafico", clave, territorio, componente))
        return self.png

    async def video(self, clave, territorio="", componente=""):
        self.llamadas.append(("video", clave, territorio, componente))
        return self.mp4


class _ObservatorioViejo(_Observatorio):
    """Un Qhawana sin actualizar: su contrato aún no trae `video`."""

    def __getattribute__(self, nombre):
        if nombre == "video":
            raise AttributeError(nombre)
        return super().__getattribute__(nombre)


def _caso(id_=12, clave="2345678", **extra):
    base = {"id": id_, "tipo": "proyecto_inversion", "tipo_etiqueta": "Proyecto de inversión", "clave": clave,
            "titulo": "Agua potable del centro poblado Uno", "entidad": "Municipalidad Distrital de Ejemplo",
            "departamento": "Norteño", "provincia": "Provincia Uno", "distrito": "Distrito Alto", "estado": "abierto",
            "semaforo": "ambar", "situacion": "En ejecución", "situacion_fuente": "Oficio 12-2026",
            "datos": {"nombre_proyecto": "Agua potable del centro poblado Uno", "monto_inversion": "S/ 1,234,567.00",
                      "pim": "S/ 100,000.00 (2026)", "avance_fisico": None, "consulta_mef": "2026-11-02 · En ejecución"},
            "campos": {"nombre_proyecto": "Nombre del proyecto", "monto_inversion": "Monto de inversión (según el MEF)",
                       "pim": "PIM del año (según el MEF)", "avance_fisico": "Avance físico", "consulta_mef": "Última consulta al MEF"},
            "grupos": [{"etiqueta": "El proyecto", "campos": ["nombre_proyecto"]},
                       {"etiqueta": "Según el MEF", "campos": ["monto_inversion", "pim", "avance_fisico", "consulta_mef"]}],
            "resumen": "", "nota": "", "actualizado_en": "2026-11-05T10:00:00+00:00", "n_documentos": 3, "n_pendientes": 1}
    base.update(extra)
    return base


def _recibido(n=128, **extra):
    base = {"id": n, "asunto": "Pedido de crédito suplementario", "documento": "Oficio 7-2026",
            "entidad": "Municipalidad Distrital de Ejemplo", "tipo_documental": "presupuestal",
            "tipo_documental_etiqueta": "Documento presupuestario", "fecha_recepcion": "2026-11-04", "estado_etiqueta": "Nuevo",
            "pedido_etiqueta": "", "plazo": "2026-11-20", "abierta": True, "vencida": False}
    base.update(extra)
    return base


class _Recibidos:
    """«recibidos.v1» simulado: solo lo que usa el grupo."""

    def __init__(self, casos=None, recibidos=None):
        self.casos_ = casos if casos is not None else [_caso(), _caso(13, "3456789", distrito="Distrito Bajo", n_pendientes=0,
                                                                     titulo="Pistas del barrio Dos", semaforo="verde")]
        self.recibidos = recibidos if recibidos is not None else [_recibido()]
        self.llamadas = []

    async def casos(self, filtros=None, limite=50):
        self.llamadas.append(("casos", dict(filtros or {}), limite))
        items = [x for x in self.casos_ if not (filtros or {}).get("texto") or (filtros["texto"] in x["clave"] or filtros["texto"] in x["titulo"])]
        return {"total": len(items), "items": items[:limite]}

    async def listar(self, filtros=None, limite=50, orden="recientes"):
        self.llamadas.append(("listar", dict(filtros or {}), limite, orden))
        filtros = filtros or {}
        if filtros.get("identificador") == "cui":
            items = [x for x in self.recibidos if filtros.get("valor") == "2345678"]
        else:
            items = [x for x in self.recibidos if x["tipo_documental"] == filtros.get("materia")]
        return {"total": len(items), "items": items[:limite]}

    async def acciones_pendientes(self, responsable_id=None, entrada_id=None, limite=50):
        self.llamadas.append(("acciones_pendientes", limite))
        return {"total": 2, "items": [{"id": 5, "caso_id": 12, "descripcion": "Pedir el expediente técnico", "responsable": "Ana Pérez",
                                       "plazo": "2026-11-15", "vencida": False},
                                      {"id": 6, "caso_id": 99, "descripcion": "De otro caso", "responsable": "", "plazo": ""}]}

    async def agregar(self, clave, texto, confirmar=False, extra=None, usuario_id=None):
        """El de Punku (consolidados.agregar): sin ficha, pide confirmar con lo que dice el MEF y el lugar."""
        self.llamadas.append(("agregar", clave, texto, confirmar, dict(extra or {}), usuario_id))
        if any(c["clave"] == texto for c in self.casos_):
            return {"estado": "listo", "id": "12", "mensaje": f"CUI {texto} agregado: Pistas."}
        if texto == "1111111":
            return {"estado": "error", "mensaje": "El MEF no tiene ese CUI."}
        pedir = [{"clave": "departamento", "etiqueta": "Departamento", "valor": (extra or {}).get("departamento") or "Ayacucho"},
                 {"clave": "provincia", "etiqueta": "Provincia", "valor": (extra or {}).get("provincia") or "Huanta"},
                 {"clave": "distrito", "etiqueta": "Distrito", "valor": ""}]
        if not confirmar:
            return {"estado": "confirmar", "pedir": pedir,
                    "mensaje": f"El CUI {texto} aún no tiene ficha. Se crea con los datos del MEF: «Mejoramiento del camino» (GR Ayacucho)."}
        return {"estado": "listo", "id": "40", "creado": True, "mensaje": f"Ficha del CUI {texto} creada con los datos del MEF y agregada."}

    async def consolidado(self, clave, filtros=None):
        self.llamadas.append(("consolidado", clave))
        return [{**_caso(), "documentos": ["REC-2026-00128 · Oficio 7-2026 · Pedido"], "oficios": ["OFICIO 45-2026 · Respuesta"],
                 "recibidos_cui": [], "acciones_pendientes": ["Acción de la entidad: Pedir el expediente técnico"],
                 "_procedencia": "ficha de caso 12 (Mesa de Partes); MEF: 2026-11-02", "_enlace": "/recibidos?vista=casos&caso=12"}]


def _grupo(monkeypatch, observatorio=None, recibidos=None):
    contratos = {"observatorio.v1": observatorio, "recibidos.v1": recibidos}
    monkeypatch.setattr(tiqsi.modulo, "opcional", lambda nombre: contratos.get(nombre))
    importlib.reload(importlib.import_module("rimay.ordenes_extra.datos"))


def _ctx(registro, tema="", **k):
    datos = {"cuenta": "ana", "usuario_id": 7, "rol": "asesor", "tema": tema, "canal_id": 3, "base": "https://qillqa.test"}
    datos.update(k)
    return registro.Contexto(**datos)


def _atiende(registro, texto, ctx):
    return asyncio.run(registro.atender(texto, ctx))


def _plano(html):
    return re.sub(r"<[^>]+>", "", html)


# --- registro y forma ----------------------------------------------------------------------------------------------

def test_las_ordenes_son_validas_no_escriben_y_pocas_van_al_menu(registro, monkeypatch):
    from rimay import chat
    from rimay.ordenes_extra import datos

    _grupo(monkeypatch, _Observatorio(), _Recibidos())
    propias = [o for o in registro.REGISTRO if o.manejar and o.manejar.__module__ == datos.__name__]
    nombres = {o.nombre for o in propias}
    assert {"observatorio", "indicadores", "indicador", "serie", "grafico", "comparar", "cui", "cui_buscar", "cui_distrito",
            "cui_provincia", "cui_entidad", "cui_documentos", "inversiones", "presupuesto"} <= nombres
    assert all(re.fullmatch(r"[a-z0-9_]{1,32}", n) for o in propias for n in (o.nombre, *o.alias))
    assert all(o.temas and set(o.temas) <= set(chat.ORDEN_TEMAS) for o in propias)
    assert [o.nombre for o in propias if o.escribe] == ["cui_crear"]     # la única que escribe, con su «sí»
    assert len([o for o in propias if o.menu and o.nombre != "cui"]) <= 8
    assert "datos" in registro.MODULOS
    # /cui reemplaza a la vieja en su lugar y conserva su frase.
    assert sum(1 for o in registro.REGISTRO if o.nombre == "cui") == 1
    assert registro.buscar_orden("cui").frases and registro.buscar_orden("cui_ficha").nombre == "cui"
    assert registro.buscar_orden("presupuesto_documentos").nombre == "presupuesto"


def test_con_los_modulos_apagados(registro, monkeypatch):
    _grupo(monkeypatch)
    ctx = _ctx(registro)
    assert "Observatorio no está disponible" in _atiende(registro, "/observatorio", ctx).texto
    assert "Mesa de Partes no está disponible" in _atiende(registro, "/cui 2345678", ctx).texto
    assert "Mesa de Partes no está disponible" in _atiende(registro, "/inversiones", ctx).texto


# --- Observatorio ---------------------------------------------------------------------------------------------------

def test_observatorio_resume_los_temas_y_la_ejecucion(registro, monkeypatch):
    _grupo(monkeypatch, _Observatorio())
    r = _atiende(registro, "/observatorio", _ctx(registro, "observatorio"))
    t = _plano(r.texto)
    assert "OBSERVATORIO" in t and "31/10/2026" in t and "Salud" in t and "Anemia en niños pequeños" in t
    assert "60.5 %" in t and "S/ 250,000 millones" in t and "Ministerio de Economía y Finanzas. (" in t   # APA (2026-11-16)
    assert any(b.orden == "/indicadores salud" for b in r.botones)
    assert 'href="https://qillqa.test/observatorio"' in r.texto


def test_observatorio_de_un_departamento_y_sin_provincias(registro, monkeypatch):
    obs = _Observatorio()
    _grupo(monkeypatch, obs)
    t = _plano(_atiende(registro, "/observatorio Norteño", _ctx(registro)).texto)
    assert ("resumen", "Norteño") in obs.llamadas and "Norteño" in t and "puesto 2 de 2" in t
    assert "no hay fuente" in _atiende(registro, "/observatorio distritos de Provincia Uno", _ctx(registro)).texto
    # Un lugar que el Observatorio no tiene: su mensaje, tal cual.
    assert "no tiene el territorio" in _atiende(registro, "/observatorio Lejano", _ctx(registro)).texto


def test_indicadores_temas_tema_y_busqueda(registro, monkeypatch):
    obs = _Observatorio(resultados=[_item(), _item("vb2c3d4e5f6", "Anemia en gestantes")])
    _grupo(monkeypatch, obs)
    ctx = _ctx(registro)
    r = _atiende(registro, "/indicadores", ctx)
    assert "322 indicadores" in _plano(r.texto) and any(b.orden == "/indicadores fiscal" for b in r.botones)
    r = _atiende(registro, "/indicadores salud norteño", ctx)
    assert ("resumen", "norteño") in obs.llamadas and "CIFRAS DESTACADAS".lower() in _plano(r.texto).lower()
    r = _atiende(registro, "/indicadores anemia", ctx)
    assert "2 indicadores" in _plano(r.texto) and [b.orden for b in r.botones] == ["/indicador va1b2c3d4e5", "/indicador vb2c3d4e5f6"]


def test_indicador_ficha_con_fuente_fecha_y_botones(registro, monkeypatch):
    obs = _Observatorio()
    _grupo(monkeypatch, obs)
    r = _atiende(registro, "/indicador anemia", _ctx(registro, "observatorio"))
    t = _plano(r.texto)
    assert "Anemia en niños pequeños" in t and "40.5 % de niños (2025)" in t and "30/09/2025" in t
    assert "Instituto Nacional de Estadística e Informática" in t and "[Conjunto de datos]" in t and "Estudio de ejemplo" in t and "2010 a 2025" in t and "Clave: va1b2c3d4e5" in t
    assert {b.orden for b in r.botones} >= {"/serie va1b2c3d4e5", "/grafico va1b2c3d4e5", "/comparar va1b2c3d4e5 entre departamentos"}
    # Con la clave y un territorio, directo; el tema entero da sus destacadas.
    t = _plano(_atiende(registro, "/indicador va1b2c3d4e5 02", _ctx(registro)).texto)
    assert "Sureño" in t and "31.0" in t
    assert "Cifras destacadas" in _plano(_atiende(registro, "/indicador salud", _ctx(registro)).texto)


def test_indicador_ambiguo_ofrece_botones_y_sin_resultados_lo_dice(registro, monkeypatch):
    _grupo(monkeypatch, _Observatorio(resultados=[_item(), _item("vb2c3d4e5f6", "Anemia en gestantes")]))
    r = _atiende(registro, "/indicador anemia norteño", _ctx(registro))
    assert [b.orden for b in r.botones] == ["/indicador va1b2c3d4e5 01", "/indicador vb2c3d4e5f6 01"]
    _grupo(monkeypatch, _Observatorio(resultados=[]))
    assert "no tiene indicadores con «zzz»" in _atiende(registro, "/indicador zzz", _ctx(registro)).texto
    assert "Falta un dato" in _atiende(registro, "/indicador", _ctx(registro)).texto


def test_serie_con_tramo(registro, monkeypatch):
    _grupo(monkeypatch, _Observatorio())
    t = _plano(_atiende(registro, "/serie va1b2c3d4e5 desde=2020 hasta=2022", _ctx(registro)).texto)
    assert "2020" in t and "2022" in t and "2019" not in t and "2023" not in t
    t = _plano(_atiende(registro, "/serie va1b2c3d4e5 2024-2025", _ctx(registro)).texto)
    assert "2024" in t and "2023" not in t
    assert "no es un año" in _atiende(registro, "/serie va1b2c3d4e5 desde=ayer", _ctx(registro)).texto


def test_grafico_adjunta_el_png_o_dice_por_que_no(registro, monkeypatch):
    obs = _Observatorio()
    _grupo(monkeypatch, obs)
    r = _atiende(registro, "/grafico anemia", _ctx(registro))
    assert [(a.nombre, a.contenido, a.tipo) for a in r.adjuntos] == [("va1b2c3d4e5.png", PNG, "image/png")]
    assert ("grafico", "va1b2c3d4e5", "", "") in obs.llamadas
    _grupo(monkeypatch, _Observatorio(png=None))
    r = _atiende(registro, "/grafico anemia", _ctx(registro))
    assert not r.adjuntos and "No se pudo dibujar" in r.texto


def test_video_adjunta_el_mp4_con_una_linea_o_dice_por_que_no(registro, monkeypatch):
    from rimay.ordenes_extra import datos

    obs = _Observatorio()
    _grupo(monkeypatch, obs)
    r = _atiende(registro, "/video_indicador va1b2c3d4e5 01", _ctx(registro, datos.T_OBSERVATORIO))
    assert [(a.nombre, a.ruta, a.contenido, a.tipo) for a in r.adjuntos] == \
        [("va1b2c3d4e5.mp4", "/tmp/observatorio-falso.mp4", None, "video/mp4")]
    assert ("video", "va1b2c3d4e5", "01", "") in obs.llamadas
    assert _plano(r.texto).splitlines() == ["🎬 Anemia en niños pequeños · Norteño · 2010 a 2025"]
    assert not any(b.orden.startswith("/video") for b in r.botones) and "/grafico va1b2c3d4e5 01" in {b.orden for b in r.botones}
    assert _atiende(registro, "/video_indicador anemia", _ctx(registro)).adjuntos[0].nombre == "va1b2c3d4e5.mp4"
    assert set(registro.buscar_orden("video_indicador").temas) == set(datos.TEMAS)
    # «/video» es de la Mediateca (por número); con palabras, llega aquí.
    assert registro.buscar_orden("video").nombre == "medio"
    assert _atiende(registro, "/video anemia", _ctx(registro)).adjuntos[0].nombre == "va1b2c3d4e5.mp4"
    r = _atiende(registro, "/medio anemia", _ctx(registro))                 # por su nombre propio, no
    assert not getattr(r, "adjuntos", []) and "número de la foto" in (r if isinstance(r, str) else r.texto)
    # La ficha ofrece el video.
    assert "/video_indicador va1b2c3d4e5" in {b.orden for b in _atiende(registro, "/indicador va1b2c3d4e5", _ctx(registro)).botones}
    # Sin ffmpeg en el servidor.
    _grupo(monkeypatch, _Observatorio(video=None))
    r = _atiende(registro, "/video_indicador va1b2c3d4e5", _ctx(registro))
    assert not r.adjuntos and "falta ffmpeg" in r.texto
    # Una serie con menos de tres datos: ni se pide el video ni se ofrece su botón.
    corto = _Observatorio(puntos=2)
    _grupo(monkeypatch, corto)
    r = _atiende(registro, "/video_indicador va1b2c3d4e5", _ctx(registro))
    assert not r.adjuntos and "un video pide al menos 3" in r.texto
    assert not any(c[0] == "video" for c in corto.llamadas)
    assert not any(b.orden.startswith("/video") for b in _atiende(registro, "/indicador va1b2c3d4e5", _ctx(registro)).botones)
    # Un Qhawana sin actualizar lo dice, sin caerse.
    _grupo(monkeypatch, _ObservatorioViejo())
    r = _atiende(registro, "/video_indicador va1b2c3d4e5", _ctx(registro))
    t = r if isinstance(r, str) else r.texto
    assert "video de un indicador" in t.lower() and not getattr(r, "adjuntos", [])


def test_comparar_ordena_y_dice_lo_que_falta(registro, monkeypatch):
    _grupo(monkeypatch, _Observatorio())
    t = _plano(_atiende(registro, "/comparar anemia entre Sureño, Norteño y Andino", _ctx(registro)).texto)
    assert t.index("Norteño") < t.index("Sureño")                 # de mayor a menor
    assert "52.2" in t or "52.3" in t
    assert "Sin dato" in t and "Andino" in t
    t = _plano(_atiende(registro, "/comparar va1b2c3d4e5 entre departamentos", _ctx(registro)).texto)
    assert "Norteño" in t and "Sureño" in t
    assert "no hay fuente" in _atiende(registro, "/comparar anemia entre los distritos de Provincia Uno", _ctx(registro)).texto
    assert "Falta un dato" in _atiende(registro, "/comparar anemia", _ctx(registro)).texto


# --- Inversión y CUI --------------------------------------------------------------------------------------------------

def test_cui_ficha_rica_con_fuente_y_fecha(registro, monkeypatch):
    rec = _Recibidos()
    _grupo(monkeypatch, recibidos=rec)
    r = _atiende(registro, "/cui 2345678", _ctx(registro, "inversion-cui"))
    t = _plano(r.texto)
    assert "CUI 2345678" in t and "Municipalidad Distrital de Ejemplo" in t and "Distrito Alto, Provincia Uno, Norteño" in t
    assert "Monto de inversión (según el MEF): S/ 1,234,567.00" in t and "PIM del año (según el MEF): S/ 100,000.00 (2026)" in t
    assert "Avance físico" not in t                              # lo que la fuente no trae no se muestra
    assert "2026-11-02 · En ejecución" in t and "05/11/2026" in t
    assert "Pedir el expediente técnico" in t and "De otro caso" not in t
    assert "Pedido de crédito suplementario" in t
    ordenes_ = [b.orden for b in r.botones]
    assert "/cui_documentos 2345678" in ordenes_ and "/recibido 128" in ordenes_
    assert ("listar", {"identificador": "cui", "valor": "2345678"}, 3, "recientes") in rec.llamadas
    assert 'href="https://qillqa.test/recibidos?vista=casos&amp;caso=12"' in r.texto


def test_cui_sin_ficha_y_mal_escrito(registro, monkeypatch):
    _grupo(monkeypatch, recibidos=_Recibidos(casos=[]))
    t = _plano(_atiende(registro, "/cui 2345678", _ctx(registro)).texto)
    assert "No tiene ficha de caso" in t and "Pedido de crédito suplementario" in t
    assert "ni recibidos" in _atiende(registro, "/cui 7654321", _ctx(registro)).texto
    assert "siete dígitos" in _atiende(registro, "/cui 123", _ctx(registro)).texto


def test_cui_documentos(registro, monkeypatch):
    _grupo(monkeypatch, recibidos=_Recibidos())
    t = _plano(_atiende(registro, "/cui_documentos 2345678", _ctx(registro)).texto)
    assert "OFICIO 45-2026" in t and "REC-2026-00128" in t and "MEF: 2026-11-02" in t


def test_inversiones_por_lugar_entidad_y_resumen(registro, monkeypatch):
    _grupo(monkeypatch, recibidos=_Recibidos())
    ctx = _ctx(registro, "inversion-cui")
    t = _plano(_atiende(registro, "/inversiones", ctx).texto)
    assert "Proyectos" in t and "Provincia Uno" in t and "no toda la inversión" in t
    r = _atiende(registro, "/cui_distrito distrito álto", ctx)       # sin tildes ni mayúsculas
    assert "2345678" in _plano(r.texto) and "3456789" not in _plano(r.texto) and r.botones[0].orden == "/cui 2345678"
    t = _plano(_atiende(registro, "/inversiones de los distritos de la provincia de Provincia Uno", ctx).texto)
    assert "Por distrito" in t and "Distrito Alto" in t and "Distrito Bajo" in t
    t = _plano(_atiende(registro, "/cui entidad Ejemplo", ctx).texto)
    assert "2345678" in t and "3456789" in t
    t = _plano(_atiende(registro, "/inversiones pendientes", ctx).texto)
    assert "2345678" in t and "3456789" not in t
    assert "No hay fichas" in _atiende(registro, "/cui_distrito Ninguno", ctx).texto


def test_cui_buscar_usa_la_busqueda_de_la_mesa(registro, monkeypatch):
    rec = _Recibidos()
    _grupo(monkeypatch, recibidos=rec)
    t = _plano(_atiende(registro, "/cui_buscar Pistas", _ctx(registro)).texto)
    assert "3456789" in t and ("casos", {"tipo": "proyecto_inversion", "estado": "todos", "texto": "Pistas"}, 50) in rec.llamadas


# --- Presupuesto --------------------------------------------------------------------------------------------------

def test_presupuesto_ejecucion_y_documentos(registro, monkeypatch):
    rec = _Recibidos(recibidos=[_recibido(), _recibido(130, tipo_documental="ejecucion_presupuestal", asunto="Reporte de ejecución")])
    _grupo(monkeypatch, _Observatorio(), rec)
    r = _atiende(registro, "/presupuesto", _ctx(registro, "analisis-presupuestal"))
    t = _plano(r.texto)
    assert "60.5 %" in t and "Pedido de crédito suplementario" in t and "Reporte de ejecución" in t
    assert "no guarda el PIA ni el PIM" in t
    materias = {c[1]["materia"] for c in rec.llamadas if c[0] == "listar"}
    assert materias == {"presupuestal", "ejecucion_presupuestal"}
    assert all(c[1]["estado"] == "abiertas" for c in rec.llamadas if c[0] == "listar")
    assert [b.orden for b in r.botones] == ["/recibido 130", "/recibido 128"]


def test_presupuesto_de_una_entidad_en_un_anio_lista_solo_sus_documentos(registro, monkeypatch):
    obs, rec = _Observatorio(), _Recibidos()
    _grupo(monkeypatch, obs, rec)
    t = _plano(_atiende(registro, "/presupuesto Municipalidad Distrital de Ejemplo 2026", _ctx(registro)).texto)
    assert "recibidos en 2026" in t and "no por ejercicio fiscal" in t
    assert "60.5 %" not in t and "La ejecución en el Observatorio" not in t     # la foto del ejercicio en curso no sale
    filtros = [c[1] for c in rec.llamadas if c[0] == "listar"]
    assert all(x["entidad"] == "Municipalidad Distrital de Ejemplo" and x["desde"] == "2026-01-01" and x["hasta"] == "2026-12-31"
               for x in filtros)
    # Un departamento: su avance y los documentos de ese lugar.
    rec.llamadas.clear()
    t = _plano(_atiende(registro, "/presupuesto Sureño", _ctx(registro)).texto)
    assert "Sureño: 66.0 %, puesto 1 de 2" in t
    assert all(c[1].get("lugar") == "Sureño" for c in rec.llamadas if c[0] == "listar")


def test_presupuesto_de_un_departamento_filtra_por_lugar_con_anio_y_sin_el(registro, monkeypatch):
    rec = _Recibidos()
    _grupo(monkeypatch, _Observatorio(), rec)
    for pedido in ("/presupuesto Norteño", "/presupuesto Norteño 2026"):
        rec.llamadas.clear()
        _atiende(registro, pedido, _ctx(registro))
        filtros = [c[1] for c in rec.llamadas if c[0] == "listar"]
        assert filtros and all(x.get("lugar") == "Norteño" and "entidad" not in x for x in filtros), pedido


def test_presupuesto_con_el_observatorio_sin_datos_o_apagado_lista_los_documentos(registro, monkeypatch):
    class _SinDatos(_Observatorio):
        async def resumen(self, territorio=""):
            raise ValueError("El Observatorio aún no tiene datos: falta generarlos (su índice no está).")

    for observatorio, aviso in ((_SinDatos(), "aún no tiene datos"), (None, "no está disponible")):
        rec = _Recibidos()
        _grupo(monkeypatch, observatorio, rec)
        t = _plano(_atiende(registro, "/presupuesto", _ctx(registro)).texto)
        assert aviso in t and "Pedido de crédito suplementario" in t
        # Sin la foto no se sabe qué nombre es un departamento: va como entidad, y la respuesta sale igual.
        rec.llamadas.clear()
        assert "recibidos en 2026" in _plano(_atiende(registro, "/presupuesto Norteño 2026", _ctx(registro)).texto)
        assert all(c[1].get("entidad") == "Norteño" for c in rec.llamadas if c[0] == "listar")


def test_comparar_la_inversion_sin_el_lugar_pide_el_dato(registro, monkeypatch):
    _grupo(monkeypatch, _Observatorio(), _Recibidos())
    for pedido in ("/comparar la inversión de los distritos", "/comparar la inversión de la provincia"):
        t = _plano(_atiende(registro, pedido, _ctx(registro)).texto)
        assert "Falta un dato" in t and "No se pudo completar" not in t, pedido


def test_presupuesto_pendientes_y_pedidos(registro, monkeypatch):
    rec = _Recibidos()
    _grupo(monkeypatch, _Observatorio(), rec)
    _atiende(registro, "/presupuesto_pendientes", _ctx(registro))
    assert all(c[1]["estado"] == "abiertas" and c[3] == "plazo" for c in rec.llamadas if c[0] == "listar")
    rec.llamadas.clear()
    _atiende(registro, "/presupuesto_pedidos pendientes", _ctx(registro))
    assert all(c[1]["pedido"] == "todos" and c[1]["estado"] == "abiertas" for c in rec.llamadas if c[0] == "listar")


# --- frases y /buscar ---------------------------------------------------------------------------------------------

def test_frases_llevan_a_su_orden(registro, monkeypatch):
    from rimay import intenciones

    _grupo(monkeypatch, _Observatorio(), _Recibidos())
    ctx = _ctx(registro, "consultas")
    assert intenciones.a_orden("indicador de anemia en norteño", ctx) == "/indicador anemia en norteño"
    assert intenciones.a_orden("gráfico de la anemia", ctx) == "/grafico anemia"
    assert intenciones.a_orden("video del indicador pobreza ayacucho", ctx) == "/video_indicador pobreza ayacucho"
    assert intenciones.a_orden("compara la anemia entre Norteño y Sureño", ctx) == "/comparar anemia entre Norteño y Sureño"
    assert intenciones.a_orden("presupuesto de la Municipalidad Distrital de Ejemplo", ctx) == \
        "/presupuesto Municipalidad Distrital de Ejemplo"
    assert intenciones.a_orden("inversiones en Distrito Alto", ctx) == "/inversiones Distrito Alto"
    assert intenciones.a_orden("busca presupuesto de Distrito Alto", ctx) == "/buscar presupuesto de Distrito Alto"
    t = _plano(_atiende(registro, "bot, compara la inversión pública de los distritos de la provincia de Provincia Uno",
                        _ctx(registro)).texto)
    assert "Por distrito" in t and "no toda la inversión" in t
    assert intenciones.a_orden("cui 2345678", ctx) == "/cui 2345678"


def test_buscar_encuentra_indicadores_y_proyectos(registro, monkeypatch):
    _grupo(monkeypatch, _Observatorio(), _Recibidos())
    r = asyncio.run(registro.buscar_en_todo("Agua", _ctx(registro)))
    t = _plano(r.texto)
    assert "Anemia en niños pequeños" in t and "CUI 2345678" in t
    # Un buscador que no entiende la consulta no rompe /buscar.
    _grupo(monkeypatch, _Observatorio(), None)
    assert "Anemia en niños pequeños" in _plano(asyncio.run(registro.buscar_en_todo("Agua", _ctx(registro))).texto)


def test_cui_con_una_mesa_de_partes_sin_el_contrato_nuevo_da_la_ficha_breve(registro, monkeypatch):
    class _Vieja:
        def __dir__(self):
            return ["caso_por_clave"]

        async def caso_por_clave(self, tipo, valor):
            return {"id": 12, "titulo": "Agua potable", "clave": valor, "semaforo": "verde", "situacion": "Viable",
                    "situacion_fuente": "Consulta del MEF", "documentos": 2, "pendientes": 0}

    _grupo(monkeypatch, recibidos=_Vieja())
    t = _plano(_atiende(registro, "/cui 2345678", _ctx(registro)).texto)
    assert "Agua potable" in t and "Viable" in t and "Documentos del caso: 2" in t


def test_las_fuentes_no_dicen_el_procedimiento_interno():
    """2026-11-10 (Edison): «Cálculo propio sobre…» es cómo se trabajó el dato; en el chat va solo la institución."""
    from rimay.ordenes_extra import datos as d

    assert d._fuente("Cálculo propio sobre microdatos INEI (ENAHO 2024)") == "INEI (ENAHO 2024)"
    assert d._fuentes(["BCRP", "Cálculo propio sobre BCRP", "Elaboración propia con MEF", "MEF"]) == "Banco Central de Reserva del Perú, Ministerio de Economía y Finanzas"   # con su nombre (2026-11-16)


# --- crear la ficha de un CUI desde el chat (2026-11-14) ------------------------------------------------------------

def test_cui_sin_ficha_ofrece_crearla(registro, monkeypatch):
    _grupo(monkeypatch, recibidos=_Recibidos(casos=[]))
    r = _atiende(registro, "/cui 7654321", _ctx(registro))
    assert "/cui_crear 7654321" in r.texto
    assert [b.orden for b in r.botones][:1] == ["/cui_crear 7654321"]


def test_cui_crear_muestra_lo_del_mef_y_crea_con_el_si(registro, almacen, monkeypatch):
    from rimay import operaciones

    rec = _Recibidos(casos=[])
    _grupo(monkeypatch, recibidos=rec)
    ctx = _ctx(registro, "inversion-cui")
    r = _atiende(registro, "/cui_crear 7654321 Ayacucho, Huanta, Luricocha", ctx)
    t = _plano(r.texto)
    assert r.operacion and "Mejoramiento del camino" in t and "Luricocha, Huanta, Ayacucho" in t
    assert not [x for x in rec.llamadas if x[0] == "agregar" and x[3]]          # nada se escribe sin el «sí»
    r = asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert ("agregar", "casos", "7654321", True, {"departamento": "Ayacucho", "provincia": "Huanta", "distrito": "Luricocha"}, 7) in rec.llamadas
    assert "creada con los datos del MEF" in r.texto


def test_cui_crear_sin_lugar_usa_el_del_mef_y_lo_dice(registro, almacen, monkeypatch):
    _grupo(monkeypatch, recibidos=_Recibidos(casos=[]))
    r = _atiende(registro, "/cui_crear 7654321", _ctx(registro))
    assert r.operacion and "Huanta, Ayacucho" in _plano(r.texto) and "corríjalo" in _plano(r.texto)


def test_cui_crear_lo_que_ya_tiene_ficha_o_no_existe(registro, almacen, monkeypatch):
    _grupo(monkeypatch, recibidos=_Recibidos())
    r = _atiende(registro, "/cui_crear 2345678", _ctx(registro))
    assert r.operacion is None and "Ya tiene ficha" in r.texto
    r = _atiende(registro, "/cui_crear 1111111", _ctx(registro))
    assert r.operacion is None and "El MEF no tiene ese CUI" in r.texto
    assert "siete dígitos" in _atiende(registro, "/cui_crear 123", _ctx(registro)).texto


def test_lugar_escrito():
    from rimay.ordenes_extra.datos import lugar_escrito

    assert lugar_escrito("Ayacucho, Huanta") == {"departamento": "Ayacucho", "provincia": "Huanta", "distrito": ""}
    assert lugar_escrito("") == {"departamento": "", "provincia": "", "distrito": ""}
