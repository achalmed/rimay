"""Las órdenes de Prensa y medios (2026-11-10): puras, con «piezas.v1», «medios.v2» y «agenda.v1» simulados.
Datos inventados y neutros."""
import asyncio
import importlib
import re
from datetime import date, timedelta

import tiqsi.modulo

HOY = date.today()


def _pieza(n=7, **extra):
    base = {"id": n, "clase": "noticia_nacional", "clase_texto": "Noticia nacional", "titular": "Se aprueba el presupuesto de agua",
            "bajada": "Resumen breve", "fuente": "Diario de Ejemplo", "enlace": "https://ejemplo.org/nota", "fecha": "2026-11-09",
            "ambito": "Región Uno", "temas": ["agua"], "relevancia": "alta", "accion_sugerida": "difundir",
            "estado": "registrada", "responsable_id": 3, "responsable": "Ana Pérez",
            "publicado_en": [{"medio": "Red Uno", "enlace": "https://red.example/p/1", "fecha": "2026-11-09"}],
            "origen": "chat", "creado_en": "2026-11-09T15:00:00+00:00", "cuerpo": "Texto de la noticia.",
            "cita": "Una cita breve", "actualizado_en": None,
            "exportados": [{"id": 41, "medio": "foto", "titulo": "Post del presupuesto", "fecha": "", "lugar": "",
                            "album": "", "estado": "por_revisar", "ambito": "prensa"}], "adjunto": None}
    base.update(extra)
    return base


class _Piezas:
    def __init__(self):
        self.llamadas = []
        self.cambios = []
        self.piezas = {7: _pieza(), 8: _pieza(8, clase="comunicado", clase_texto="Comunicado", titular="Comunicado uno",
                                              estado="en_trabajo", exportados=[])}

    async def listar(self, estado="", tipo="", texto="", desde="", hasta="", limite=20):
        self.llamadas.append({"estado": estado, "tipo": tipo, "texto": texto, "desde": desde, "hasta": hasta,
                              "limite": limite})
        filas = [p for p in self.piezas.values() if (not tipo or p["clase"] == tipo) and (not estado or p["estado"] == estado)]
        return {"total": len(filas) + 3, "piezas": [{k: v for k, v in p.items() if k not in ("cuerpo", "cita")} for p in filas]}

    async def ficha(self, pieza_id):
        p = self.piezas.get(int(pieza_id))
        if p is None:
            raise ValueError(f"La pieza n.º {pieza_id} no existe.")
        return dict(p)

    async def cambiar_estado(self, pieza_id, estado, usuario_id):
        self.cambios.append((pieza_id, estado, usuario_id))
        p = self.piezas[int(pieza_id)]
        p["estado"] = estado
        return dict(p)


class _PiezasViejas:
    """Un Awana anterior a las consultas del bot: solo `registrar`."""

    async def registrar(self, campos, usuario_id, origen="chat", pegado_id=None):
        return {"id": 1}


def _medio(n=12, **extra):
    base = {"id": n, "medio": "foto", "titulo": "Inauguración del puente", "nombre_original": "IMG_0012.jpg",
            "descripcion": "Vista general", "fecha": "2026-11-08T10:30:00-05:00", "lugar": "Plaza de Ejemplo",
            "etiquetas": ["obra"], "personas": [], "estado": "publica", "oficial": True, "album_id": 3, "album": "Obras",
            "ambito": "actividad", "categoria": "", "duracion": None, "bytes": 2048, "archivo": "a/b.jpg",
            "ancho": 4000, "alto": 3000, "camara": "", "favorita": False, "calificacion": 0, "vinculos": [],
            "usos": [{"tipo": "prensa", "referencia": "pieza:7"}], "subido_por": 3, "subido_en": "2026-11-08T12:00:00-05:00",
            "ruta_liviana": "", "ruta_original": ""}
    base.update(extra)
    return base


class _Medios:
    def __init__(self, fichas=None):
        self.llamadas = []
        self.fichas = fichas or {12: _medio()}

    async def buscar(self, **k):
        self.llamadas.append(("buscar", k))
        return {"total": 1, "medios": [_medio()]}

    async def ultimos(self, limite=10, tipo="", solo_oficiales=False, ambito="actividad"):
        self.llamadas.append(("ultimos", {"limite": limite, "tipo": tipo, "solo_oficiales": solo_oficiales, "ambito": ambito}))
        return {"total": 1, "medios": [_medio()]}

    async def ficha_medio(self, medio_id):
        m = self.fichas.get(int(medio_id))
        if m is None:
            raise ValueError(f"El medio n.º {medio_id} no existe o está en la papelera.")
        return dict(m)

    async def albumes(self, texto="", limite=30):
        self.llamadas.append(("albumes", {"texto": texto, "limite": limite}))
        return {"total": 1, "albumes": [{"id": 3, "nombre": "Obras", "descripcion": "Visitas de obra", "fecha": "2026-11-01",
                                         "tipo": "actividad", "portada_id": 12, "medios": 14}]}


class _Agenda:
    def __init__(self):
        self.llamadas = []

    async def agenda_entre(self, desde, hasta, tipo=None):
        self.llamadas.append((desde, hasta, tipo))
        return [{"id": 57, "titulo": "Entrevista en Radio Ejemplo", "tipo": "medio", "inicio": f"{HOY.isoformat()}T09:00:00-05:00",
                 "todo_el_dia": False, "lugar": "Estudio", "modalidad": "presencial", "responsable": "Ana Pérez"}]


def _grupo(monkeypatch, piezas=None, medios=None, agenda=None):
    contratos = {"piezas.v1": piezas, "medios.v2": medios, "agenda.v1": agenda}
    monkeypatch.setattr(tiqsi.modulo, "opcional", lambda nombre: contratos.get(nombre))
    importlib.reload(importlib.import_module("rimay.ordenes_extra.prensa"))


def _ctx(registro, tema="", rol="asesor", usuario_id=7):
    return registro.Contexto(cuenta="ana", usuario_id=usuario_id, rol=rol, tema=tema, base="https://qillqa.example")


def _correr(registro, texto, ctx):
    return asyncio.run(registro.atender(texto, ctx))


# --- piezas --------------------------------------------------------------------------------------------------------

def test_piezas_usa_el_tema_como_filtro(registro, monkeypatch):
    p = _Piezas()
    _grupo(monkeypatch, piezas=p)
    r = _correr(registro, "/piezas", _ctx(registro, "noticias-nacionales"))
    assert [x["tipo"] for x in p.llamadas] == ["noticia_nacional"]
    assert "NOTICIAS NACIONALES" in r.texto and "Se aprueba el presupuesto" in r.texto
    assert [b.orden for b in r.botones] == ["/pieza 7"]
    assert "/prensa?ver=noticias" in r.texto


def test_piezas_pendientes_en_notas_y_comunicados(registro, monkeypatch):
    p = _Piezas()
    _grupo(monkeypatch, piezas=p)
    r = _correr(registro, "/piezas pendientes", _ctx(registro, "prensa"))
    pedidos = {(x["estado"], x["tipo"]) for x in p.llamadas}
    assert pedidos == {("registrada", "nota_de_prensa"), ("registrada", "comunicado"),
                       ("en_trabajo", "nota_de_prensa"), ("en_trabajo", "comunicado")}
    assert "Comunicado uno" in r.texto and "NOTAS Y COMUNICADOS" in r.texto


def test_la_clase_dicha_manda_sobre_el_tema_y_los_filtros_viajan(registro, monkeypatch):
    p = _Piezas()
    _grupo(monkeypatch, piezas=p)
    _correr(registro, "/piezas comunicados estado=publicada desde=01/11/2026 hasta=2026-11-09", _ctx(registro, "noticias"))
    assert p.llamadas == [{"estado": "publicada", "tipo": "comunicado", "texto": "", "desde": "2026-11-01",
                           "hasta": "2026-11-09", "limite": 10}]
    p.llamadas.clear()
    _correr(registro, "/piezas en trabajo sobre el agua", _ctx(registro))
    assert p.llamadas[0]["estado"] == "en_trabajo" and p.llamadas[0]["tipo"] == "" and p.llamadas[0]["texto"] == "agua"


def test_noticias_fuera_de_un_tema_trae_las_tres_clases_y_el_periodo(registro, monkeypatch):
    p = _Piezas()
    _grupo(monkeypatch, piezas=p)
    r = _correr(registro, "/noticias semana", _ctx(registro, "general"))
    assert [x["tipo"] for x in p.llamadas] == ["noticia_local", "noticia_nacional", "noticia_internacional"]
    assert all(x["desde"] == (HOY - timedelta(days=6)).isoformat() and x["hasta"] == HOY.isoformat() for x in p.llamadas)
    assert "últimos 7 días" in r.texto
    p.llamadas.clear()
    _correr(registro, "/noticias", _ctx(registro, "noticias-internacionales"))
    assert [x["tipo"] for x in p.llamadas] == ["noticia_internacional"]
    p.llamadas.clear()
    _correr(registro, "/noticias_locales", _ctx(registro, "noticias-nacionales"))
    assert [x["tipo"] for x in p.llamadas] == ["noticia_local"]


def test_un_filtro_mal_escrito_lo_rechaza_awana_con_su_mensaje(registro, monkeypatch):
    class _Estricto(_Piezas):
        async def listar(self, estado="", **k):
            if estado not in ("", "registrada", "en_trabajo", "publicada", "archivada"):
                raise ValueError(f"No conozco el estado «{estado}». Los que hay: registrada, en_trabajo, publicada, archivada.")
            return await super().listar(estado=estado, **k)

    _grupo(monkeypatch, piezas=_Estricto())
    r = _correr(registro, "/piezas estado=aprobada", _ctx(registro))
    assert r.texto.startswith("⚠️") and "aprobada" in r.texto


def test_ficha_de_pieza(registro, monkeypatch):
    _grupo(monkeypatch, piezas=_Piezas())
    r = _correr(registro, "/pieza 7", _ctx(registro))
    for parte in ("Se aprueba el presupuesto de agua", "Registrada", "Diario de Ejemplo", "Ana Pérez",
                  "Red Uno", "Post del presupuesto", 'href="https://ejemplo.org/nota"'):
        assert parte in r.texto, parte
    assert [b.orden for b in r.botones] == ["/medio 41", "/pieza_estado 7 en_trabajo"]
    assert "no existe" in _correr(registro, "/pieza 99", _ctx(registro)).texto
    assert "Falta un dato" in _correr(registro, "/pieza", _ctx(registro)).texto
    # Los alias del catálogo llevan a la misma ficha.
    assert "Se aprueba" in _correr(registro, "/noticia_nacional 7", _ctx(registro)).texto
    assert "Se aprueba" in _correr(registro, "/diseno 7", _ctx(registro)).texto


def test_pieza_estado_pide_confirmacion_y_aplica(registro, almacen, monkeypatch):
    from rimay import operaciones

    p = _Piezas()
    _grupo(monkeypatch, piezas=p)
    ctx = _ctx(registro, "prensa")
    r = _correr(registro, "/pieza_estado 7 en trabajo", ctx)
    assert r.operacion and p.cambios == []                      # nada se escribe sin el «sí»
    assert "Registrada" in r.texto and "En trabajo" in r.texto
    hecho = asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert p.cambios == [(7, "en_trabajo", 7)]
    assert "quedó" in hecho.texto and "En trabajo" in hecho.texto


def test_pieza_estado_publicada_dice_que_no_publica(registro, almacen, monkeypatch):
    _grupo(monkeypatch, piezas=_Piezas())
    r = _correr(registro, "/pieza_estado 8 publicada", _ctx(registro))
    assert r.operacion and "no publica nada" in r.texto


def test_pieza_estado_que_no_procede(registro, almacen, monkeypatch):
    p = _Piezas()
    _grupo(monkeypatch, piezas=p)
    ctx = _ctx(registro)
    r = _correr(registro, "/pieza_estado 7 registrada", ctx)
    assert r.operacion is None and "ya está" in r.texto
    r = _correr(registro, "/pieza_estado 7 aprobada", ctx)
    assert r.operacion is None and "No conozco el estado" in r.texto
    r = _correr(registro, "/pieza_estado 7", ctx)
    assert r.operacion is None and "Falta un dato" in r.texto
    r = _correr(registro, "/pieza_estado 7 publicar", ctx)    # el verbo no vale: no se publica desde el chat
    assert r.operacion is None and "No conozco el estado" in r.texto
    assert p.cambios == []


def test_pieza_estado_sin_permiso(registro, almacen, monkeypatch):
    p = _Piezas()
    _grupo(monkeypatch, piezas=p)
    assert "Sin permiso" in _correr(registro, "/pieza_estado 7 archivada", _ctx(registro, rol="invitado")).texto
    assert "Sin permiso" in _correr(registro, "/pieza_estado 7 archivada", _ctx(registro, usuario_id=None)).texto
    assert p.cambios == []


def test_con_awana_apagado_o_viejo(registro, almacen, monkeypatch):
    _grupo(monkeypatch, piezas=None)
    assert "no está disponible" in _correr(registro, "/piezas", _ctx(registro)).texto
    assert "no está disponible" in _correr(registro, "/pieza_estado 7 archivada", _ctx(registro)).texto
    _grupo(monkeypatch, piezas=_PiezasViejas())
    t = _correr(registro, "/noticias", _ctx(registro)).texto
    assert "no está disponible todavía" in t and "próxima actualización" in t and "No se pudo completar" not in t


def test_entrevistas_suma_la_agenda_de_medios(registro, monkeypatch):
    p, a = _Piezas(), _Agenda()
    _grupo(monkeypatch, piezas=p, agenda=a)
    r = _correr(registro, "/entrevistas", _ctx(registro, "prensa-medios"))
    assert {x["tipo"] for x in p.llamadas} == {"entrevista", "agenda_de_medios"}
    assert a.llamadas == [(HOY.isoformat(), (HOY + timedelta(days=30)).isoformat(), "medio")]
    assert "Entrevista en Radio Ejemplo" in r.texto and "/evento 57" in [b.orden for b in r.botones]
    # Sin Agenda, la lista sale igual.
    _grupo(monkeypatch, piezas=_Piezas(), agenda=None)
    r = _correr(registro, "/agenda_medios", _ctx(registro, "prensa-medios"))
    assert "ENTREVISTAS Y AGENDA DE MEDIOS" in r.texto and "En la Agenda" not in r.texto


def test_disenos_en_su_tema_muestra_lo_exportado(registro, monkeypatch):
    m = _Medios()
    _grupo(monkeypatch, piezas=_Piezas(), medios=m)
    r = _correr(registro, "/disenos", _ctx(registro, "prensa-disenos"))
    assert ("ultimos", {"limite": 5, "tipo": "foto", "solo_oficiales": False, "ambito": "prensa"}) in m.llamadas
    assert "Diseños exportados" in r.texto


# --- Mediateca -------------------------------------------------------------------------------------------------

def test_fotos_por_tema_y_por_texto(registro, monkeypatch):
    m = _Medios()
    _grupo(monkeypatch, medios=m)
    r = _correr(registro, "/fotos", _ctx(registro, "fotos-oficiales"))
    assert m.llamadas[-1] == ("ultimos", {"limite": 10, "tipo": "foto", "solo_oficiales": True, "ambito": "actividad"})
    assert "Inauguración del puente" in r.texto and [b.orden for b in r.botones] == ["/medio 12"]
    _correr(registro, "/fotos de la inauguración lugar=Plaza de Ejemplo", _ctx(registro, "fotos"))
    nombre, k = m.llamadas[-1]
    assert nombre == "buscar" and k["texto"] == "inauguración" and k["lugar"] == "Plaza de Ejemplo"
    assert k["tipo"] == "foto" and k["solo_oficiales"] is False and k["ambito"] == "actividad"
    _correr(registro, "/media_oficial puente", _ctx(registro))
    assert m.llamadas[-1][1]["solo_oficiales"] is True and m.llamadas[-1][1]["tipo"] == ""


def test_videos_editados_en_prensa_videos(registro, monkeypatch):
    m = _Medios()
    _grupo(monkeypatch, medios=m)
    r = _correr(registro, "/videos", _ctx(registro, "prensa-videos"))
    assert m.llamadas[-1] == ("ultimos", {"limite": 10, "tipo": "video", "solo_oficiales": False, "ambito": "prensa"})
    assert "VIDEOS EDITADOS" in r.texto


def test_albumes_y_un_album(registro, monkeypatch):
    m = _Medios()
    _grupo(monkeypatch, medios=m)
    r = _correr(registro, "/albumes", _ctx(registro, "fotos"))
    assert "Obras" in r.texto and "14 medios" in r.texto and r.botones[0].orden == "/fotos album=3"
    _correr(registro, "/album 3", _ctx(registro))
    nombre, k = m.llamadas[-1]
    assert nombre == "buscar" and k["album"] == "3" and k["tipo"] == ""


def test_medio_adjunta_la_version_liviana(registro, monkeypatch, tmp_path):
    liviana, original = tmp_path / "vista.jpg", tmp_path / "IMG_0012.jpg"
    liviana.write_bytes(b"jpg")
    original.write_bytes(b"original")
    m = _Medios({12: _medio(ruta_liviana=str(liviana), ruta_original=str(original))})
    _grupo(monkeypatch, medios=m)
    r = _correr(registro, "/medio 12", _ctx(registro))
    assert [a.ruta for a in r.adjuntos] == [str(liviana)] and r.adjuntos[0].tipo == "image/jpeg"
    assert "Plaza de Ejemplo" in r.texto and "oficial" in r.texto
    assert "/medio 12 original" in [b.orden for b in r.botones]
    r = _correr(registro, "/foto 12 original", _ctx(registro))
    assert [a.ruta for a in r.adjuntos] == [str(original)] and r.adjuntos[0].nombre == "IMG_0012.jpg"


def test_medio_reservado_no_se_adjunta(registro, monkeypatch, tmp_path):
    liviana = tmp_path / "vista.jpg"
    liviana.write_bytes(b"jpg")
    _grupo(monkeypatch, medios=_Medios({12: _medio(estado="reservada", oficial=False, ruta_liviana=str(liviana))}))
    r = _correr(registro, "/medio 12", _ctx(registro))
    assert r.adjuntos == [] and "reservada" in r.texto


def test_video_pesado_va_con_su_portada(registro, monkeypatch, tmp_path):
    portada, video = tmp_path / "portada.jpg", tmp_path / "clip.mp4"
    portada.write_bytes(b"jpg")
    video.write_bytes(b"x" * 64)
    _grupo(monkeypatch, medios=_Medios({5: _medio(5, medio="video", nombre_original="clip.mp4", duracion=75,
                                                    ruta_liviana=str(portada), ruta_original=str(video))}))
    # `_grupo` recarga el grupo (vuelve el tope de fábrica): el tope de prueba va después.
    monkeypatch.setattr(importlib.import_module("rimay.ordenes_extra.prensa"), "MAX_ADJUNTO", 10)
    r = _correr(registro, "/video 5", _ctx(registro))
    assert [a.ruta for a in r.adjuntos] == [str(portada)] and "va su portada" in r.texto and "1:15" in r.texto


def test_video_liviano_va_entero(registro, monkeypatch, tmp_path):
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"x" * 64)
    _grupo(monkeypatch, medios=_Medios({5: _medio(5, medio="video", nombre_original="clip.mp4", ruta_original=str(video))}))
    r = _correr(registro, "/medio 5", _ctx(registro))
    assert [a.ruta for a in r.adjuntos] == [str(video)] and r.adjuntos[0].tipo == "video/mp4"


def test_medio_sin_archivo_y_sin_mediateca(registro, monkeypatch):
    _grupo(monkeypatch, medios=_Medios())
    r = _correr(registro, "/medio 12", _ctx(registro))
    assert r.adjuntos == [] and "no está en el disco" in r.texto
    assert "no existe" in _correr(registro, "/medio 99", _ctx(registro)).texto
    _grupo(monkeypatch, medios=None)
    assert "no está disponible" in _correr(registro, "/fotos", _ctx(registro)).texto


# --- buscar, frases, ayuda y nombres ------------------------------------------------------------------------------

def test_buscar_reparte_a_prensa_y_mediateca(registro, monkeypatch):
    _grupo(monkeypatch, piezas=_Piezas(), medios=_Medios())
    r = asyncio.run(registro.buscar_en_todo("agua", _ctx(registro)))
    assert "Se aprueba el presupuesto" in r.texto and "Inauguración del puente" in r.texto
    assert {"/pieza 7", "/medio 12"} <= {b.orden for b in r.botones}


def test_frases_inequivocas(registro, almacen, monkeypatch):
    p = _Piezas()
    _grupo(monkeypatch, piezas=p, medios=_Medios())
    ctx = _ctx(registro, "consultas")
    _correr(registro, "noticias nacionales", ctx)
    assert [x["tipo"] for x in p.llamadas] == ["noticia_nacional"]
    r = _correr(registro, "bot, pasa la pieza 7 a en trabajo", _ctx(registro, "prensa"))
    assert r.operacion and p.cambios == []
    r = _correr(registro, "fotos oficiales", ctx)
    assert "OFICIALES" in r.texto
    # Conversación normal en un tema de prensa: no es para el bot.
    assert _correr(registro, "las noticias de hoy están flojas", _ctx(registro, "noticias")) is None


def test_ayuda_del_tema(registro, monkeypatch):
    _grupo(monkeypatch, piezas=_Piezas(), medios=_Medios())
    texto = _correr(registro, "/ayuda", _ctx(registro, "prensa")).texto
    assert "/piezas" in texto and "/notas" in texto and "/pieza_estado" in texto
    texto = _correr(registro, "/ayuda", _ctx(registro, "fotos-oficiales")).texto
    assert "/fotos_oficiales" in texto and "/medio" in texto
    assert "Mediateca" in _correr(registro, "/ayuda fotos", _ctx(registro)).texto


def test_nombres_validos_para_telegram_y_sin_choques(registro, monkeypatch):
    _grupo(monkeypatch, piezas=_Piezas(), medios=_Medios())
    propias = [o for o in registro.REGISTRO if o.modulo in ("prensa", "mediateca")]
    assert len([o for o in propias if o.menu]) <= 8
    vistos = {}
    for o in registro.REGISTRO:
        for n in (o.nombre, *o.alias):
            if o in propias:
                assert re.fullmatch(r"[a-z0-9_]{1,32}", n), n
            assert n not in vistos or vistos[n] == o.nombre, f"{n}: {vistos.get(n)} y {o.nombre}"
            vistos[n] = o.nombre
    validos = set(importlib.import_module("rimay.chat").ORDEN_TEMAS)
    assert all(set(o.temas) <= validos for o in propias)
    assert all(not o.escribe or not o.menu for o in propias)


# --- revisión del 2026-11-10 -------------------------------------------------------------------------------------

def test_medio_a_una_cuenta_sin_vincular_va_sin_archivo_ni_personas(registro, monkeypatch, tmp_path):
    liviana = tmp_path / "v.jpg"
    liviana.write_bytes(b"jpg")
    m = _Medios({12: _medio(estado="por_revisar", oficial=False, personas=["Persona Uno"], ruta_liviana=str(liviana),
                            ruta_original=str(liviana))})
    _grupo(monkeypatch, medios=m)
    r = _correr(registro, "/medio 12", _ctx(registro, "fotos", rol="", usuario_id=None))
    assert r.adjuntos == [] and "vinculado" in r.texto and "Persona Uno" not in r.texto
    assert "/medio 12 original" not in [b.orden for b in r.botones]
    r = _correr(registro, "/foto 12 original", _ctx(registro, "fotos", rol="", usuario_id=None))
    assert r.adjuntos == []
    # Con la cuenta vinculada, sí.
    r = _correr(registro, "/medio 12", _ctx(registro, "fotos"))
    assert [a.ruta for a in r.adjuntos] == [str(liviana)] and "Persona Uno" in r.texto


def test_frases_largas_en_respuesta_al_bot_son_conversacion(registro, monkeypatch):
    _grupo(monkeypatch, piezas=_Piezas(), medios=_Medios())
    intenciones = importlib.import_module("rimay.intenciones")
    ctx = _ctx(registro, "general")
    for texto in ("Foto de grupo mañana a las 9, todos presentes", "fotos del cumple de Ana, qué lindas",
                  "pasa la pieza 7 a Juan para que la revise", "fotos de la visita de ayer al mercado central"):
        assert intenciones.a_orden(texto, ctx, estricto=True) is None, texto
    assert intenciones.a_orden("fotos de la inauguración", ctx, estricto=True) == "/fotos la inauguración"
    assert intenciones.a_orden("pasa la pieza 7 a publicada", ctx, estricto=True) == "/pieza_estado 7 a publicada"
    assert intenciones.a_orden("marca la pieza 8 en trabajo", ctx, estricto=True) == "/pieza_estado 8 en trabajo"


def test_un_titular_que_empieza_como_un_filtro_se_busca_entero(registro, monkeypatch):
    p = _Piezas()
    _grupo(monkeypatch, piezas=p)
    for pedido, texto in (("nueva ley de agua", "nueva ley de agua"), ("publicado el decreto", "publicado el decreto"),
                          ("abiertas convocatorias", "abiertas convocatorias"), ("local de votación", "local de votación")):
        p.llamadas.clear()
        _correr(registro, f"/piezas {pedido}", _ctx(registro))
        assert p.llamadas == [{"estado": "", "tipo": "", "texto": texto, "desde": "", "hasta": "", "limite": 10}], pedido
    # Con una palabra de unión o una coma, el comienzo sí es filtro.
    p.llamadas.clear()
    _correr(registro, "/piezas publicadas, agua", _ctx(registro))
    assert p.llamadas[0]["estado"] == "publicada" and p.llamadas[0]["texto"] == "agua"
    p.llamadas.clear()
    _correr(registro, "/piezas locales de Huanta", _ctx(registro))
    assert p.llamadas[0]["tipo"] == "noticia_local" and p.llamadas[0]["texto"] == "Huanta"
    p.llamadas.clear()
    _correr(registro, "/piezas nueva ley estado=registrada", _ctx(registro))
    assert p.llamadas[0]["estado"] == "registrada" and p.llamadas[0]["texto"] == "nueva ley"
