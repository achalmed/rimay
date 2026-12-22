"""Sincronía de Qillqa con el grupo de Telegram (2026-11-09, Edison: fusionar temas sin perder nada, avisos con sus
archivos, el usuario de Qillqa como firma, edición en los dos sentidos y el bot SOLO en los temas autorizados)."""
import asyncio
import json
from types import SimpleNamespace as N

from rimay import chat as svc
from rimay import telegram as tg
from tests.test_telegram import _config_grupo, _mapa_en_memoria, _telegram_falso, _tema


def _canal(**k):
    base = dict(id=1, clase="tema", visibilidad="equipo", archivado=False, entidad="", clave="", en_telegram=True, nombre="X")
    return N(**{**base, **k})


def test_el_bot_nunca_ve_directos_grupos_notas_ni_temas_apagados():
    assert tg.es_tema_publico(_canal())
    assert not tg.es_tema_publico(_canal(clase="directo"))                 # un directo o «Mis notas»
    assert not tg.es_tema_publico(_canal(clase="grupo"))
    assert not tg.es_tema_publico(_canal(visibilidad="privado"))
    assert not tg.es_tema_publico(_canal(archivado=True))
    assert not tg.es_tema_publico(_canal(en_telegram=False))               # apagado para Telegram
    assert not tg.es_tema_publico(_canal(entidad="telegram:-100"))


def test_buscar_desde_el_bot_solo_en_temas_del_equipo(monkeypatch):
    """/buscar del bot: ni directos ni «Mis notas» (antes buscaba en todo lo que la persona ve)."""
    vistos = []

    async def canales_de(_s, _u):
        return [{"id": 1, "clase": "tema", "visibilidad": "equipo", "archivado": False},
                {"id": 2, "clase": "directo", "visibilidad": "privado", "archivado": False},
                {"id": 3, "clase": "grupo", "visibilidad": "privado", "archivado": False}]

    class Sesion:
        async def execute(self, q):
            vistos.append(q.compile().params)
            return N(scalars=lambda: N(all=lambda: []))

    monkeypatch.setattr(svc, "canales_de", canales_de)
    asyncio.run(svc.buscar(Sesion(), N(id=1, rol="asesor"), "oficio", solo_publicos=True))
    assert [v for k, v in vistos[0].items() if k.startswith("canal_id")] == [[1]]
    vistos.clear()
    asyncio.run(svc.buscar(Sesion(), N(id=1, rol="asesor"), "oficio"))          # en la web, sus chats personales
    assert [v for k, v in vistos[0].items() if k.startswith("canal_id")] == [[2]]  # los grupos, en pausa (2026-11-23)
    vistos.clear()
    monkeypatch.setattr(svc.config, "chat_grupos_en_pausa", False)
    asyncio.run(svc.buscar(Sesion(), N(id=1, rol="asesor"), "oficio"))          # sin la pausa, todo lo suyo
    assert [v for k, v in vistos[0].items() if k.startswith("canal_id")] == [[1, 2, 3]]


def test_puede_fusionar():
    a, b = _canal(id=1, clave="noticias"), _canal(id=2, clave="prensa")
    assert svc.puede_fusionar(a, b) == ""
    assert svc.puede_fusionar(a, a)
    assert svc.puede_fusionar(_canal(id=3, clave="general"), b)            # el General no se disuelve
    assert svc.puede_fusionar(a, _canal(id=4, clase="directo"))
    assert svc.puede_fusionar(a, _canal(id=5, visibilidad="privado"))
    assert svc.puede_fusionar(a, _canal(id=6, archivado=True))


def test_la_firma_es_el_usuario_y_el_texto_va_escapado():
    assert tg.linea_persona("eachalma", "a <b> & c") == "<b>eachalma</b>: a &lt;b&gt; &amp; c"
    assert tg.linea_persona("eachalma", "", ["acta.pdf"]) == "<b>eachalma</b>\n<i>📎 En Qillqa: acta.pdf</i>"


def test_adjuntables(tmp_path):
    pdf, foto = tmp_path / "r.pdf", tmp_path / "f.png"
    pdf.write_bytes(b"%PDF"); foto.write_bytes(b"png")
    r = tg.adjuntables([{"nombre": "Oficio.pdf", "ruta": str(pdf)}, {"nombre": "x", "ruta": str(pdf)},
                        {"nombre": "falta.pdf", "ruta": str(tmp_path / "no")}, {"nombre": "Ficha.png", "ruta": str(foto)}])
    assert [(n, m) for _, n, m in r] == [("Oficio.pdf", "sendDocument"), ("Ficha.png", "sendPhoto")]


def test_el_aviso_sube_sus_archivos_debajo_y_los_anota(monkeypatch, tmp_path):
    _config_grupo(monkeypatch)
    tg._FORO.clear()
    _mapa_en_memoria(monkeypatch, {"5": 44})
    pdf = tmp_path / "e.pdf"
    pdf.write_bytes(b"%PDF")
    llamadas = _telegram_falso(monkeypatch, {"getChat": [(200, {"result": {"is_forum": True}})],
                                             "sendMessage": [(200, {"ok": True, "result": {"message_id": 900}})],
                                             "sendDocument": [(200, {"ok": True, "result": {"message_id": 901, "document": {"file_id": "F9"}}})]})
    anotadas = []

    async def guardar(mid, copia):
        anotadas.append(copia)
    monkeypatch.setattr(tg, "guardar_copia", guardar)
    tg._SUBIDOS.clear()
    assert asyncio.run(tg.difundir_sistema(_tema(), "📥 *NUEVO*", "entrada:3", [], {"firma": "Mesa de Partes"}, 77,
                                           [{"nombre": "Oficio.pdf", "ruta": str(pdf)}]))
    doc = next(d for m, d in llamadas if m == "sendDocument")
    assert doc["message_thread_id"] == 44 and "reply_parameters" not in doc          # suelto, no como respuesta
    # 2026-11-10 (Edison: el PDF de un aviso parecía del siguiente): un solo mensaje, el archivo con el aviso de leyenda.
    assert "sendMessage" not in [m for m, _ in llamadas] and "NUEVO" in doc["caption"] and doc["parse_mode"] == "HTML"
    assert anotadas[0]["id"] == 901 and anotadas[0]["adjuntos"] == [] and anotadas[0]["leyenda"] is True
    assert anotadas[0]["fuente"][0]["nombre"] == "Oficio.pdf"
    # La segunda vez (el aviso pasó de tema) no se vuelve a subir: va su file_id.
    llamadas.clear()
    asyncio.run(tg.difundir_sistema(_tema(), "📥 *NUEVO*", "entrada:3", [], {}, 78, [{"nombre": "Oficio.pdf", "ruta": str(pdf)}]))
    assert next(d for m, d in llamadas if m == "sendDocument")["document"] == "F9"


def test_un_aviso_con_varios_archivos_va_en_un_album_con_la_leyenda_al_final(monkeypatch, tmp_path):
    _config_grupo(monkeypatch)
    tg._FORO.clear()
    _mapa_en_memoria(monkeypatch, {"5": 44})
    a, b = tmp_path / "a.pdf", tmp_path / "b.pdf"
    a.write_bytes(b"%PDF"); b.write_bytes(b"%PDF")
    llamadas = _telegram_falso(monkeypatch, {"getChat": [(200, {"result": {"is_forum": True}})],
                                             "sendMediaGroup": [(200, {"ok": True, "result": [{"message_id": 31}, {"message_id": 32}]})]})
    anotadas = []

    async def guardar(mid, copia):
        anotadas.append(copia)
    monkeypatch.setattr(tg, "guardar_copia", guardar)
    assert asyncio.run(tg.difundir_sistema(_tema(), "📥 *NUEVO*", "entrada:3", [], {}, 77,
                                           [{"nombre": "A.pdf", "ruta": str(a)}, {"nombre": "B.pdf", "ruta": str(b)}]))
    medios = json.loads(next(d for m, d in llamadas if m == "sendMediaGroup")["media"])
    assert [x.get("caption") is not None for x in medios] == [False, True] and medios[0]["type"] == "document"
    assert anotadas[0]["id"] == 32 and anotadas[0]["adjuntos"] == [31] and anotadas[0]["leyenda"] is True


def test_retirar_una_leyenda_que_no_se_puede_borrar_edita_la_leyenda(monkeypatch):
    _config_grupo(monkeypatch)
    llamadas = _telegram_falso(monkeypatch, {"deleteMessage": [(400, {"description": "can't be deleted"})]})
    asyncio.run(tg.retirar_copias([{"chat": "-100781", "id": 10, "adjuntos": [], "leyenda": True}], "Enviados"))
    assert ("editMessageCaption" in [m for m, _ in llamadas]) and "editMessageText" not in [m for m, _ in llamadas]


def test_retirar_borra_tambien_los_archivos(monkeypatch):
    _config_grupo(monkeypatch)
    llamadas = _telegram_falso(monkeypatch, {})
    asyncio.run(tg.retirar_copias([{"chat": "-100781", "id": 10, "adjuntos": [11, 12]}]))
    assert [d["message_id"] for m, d in llamadas if m == "deleteMessage"] == [11, 12, 10]


def test_editar_y_borrar_la_copia_de_una_persona(monkeypatch):
    _config_grupo(monkeypatch)
    llamadas = _telegram_falso(monkeypatch, {"deleteMessage": [(200, {"ok": True}), (400, {"description": "can't be deleted"})]})
    copia = {"chat": "-100781", "id": 20, "adjuntos": [21]}
    assert asyncio.run(tg.editar_copia_persona(_tema(), "eachalma", "corregido", copia))
    assert llamadas[0] == ("editMessageText", {"chat_id": "-100781", "message_id": 20, "parse_mode": "HTML",
                                               "text": "<b>eachalma</b>: corregido <i>(editado)</i>", "disable_web_page_preview": True})
    llamadas.clear()
    assert asyncio.run(tg.borrar_copia_persona(copia)) == 1
    assert [m for m, _ in llamadas] == ["deleteMessage", "deleteMessage"]
    # Lo que vino DE Telegram no se edita ni se borra allá desde aquí.
    assert not asyncio.run(tg.editar_copia_persona(_tema(), "x", "y", {**copia, "origen": "telegram"}))
    assert asyncio.run(tg.borrar_copia_persona({**copia, "origen": "telegram"})) == 0


def test_mover_la_copia_al_tema_nuevo(monkeypatch):
    _config_grupo(monkeypatch)
    tg._FORO.clear()
    _mapa_en_memoria(monkeypatch, {"5": 44, "6": 66})
    hechos = []

    async def retirar(copias, destino=""):
        hechos.append(("retirar", copias[0]["id"], destino))
        return 1

    async def difundir(canal, texto, entidad, acciones, tarjeta, mid, adjuntos):
        hechos.append(("difundir", canal.id, adjuntos))
        return True
    monkeypatch.setattr(tg, "retirar_copias", retirar)
    monkeypatch.setattr(tg, "difundir_sistema", difundir)
    pleno = _tema(id=6, nombre="Pleno")
    assert asyncio.run(tg.mover_copia({"chat": "-100781", "id": 30, "fuente": [{"nombre": "f.png", "ruta": "/x"}]}, pleno,
                                      "🏛️ *PLENO*", "evento:4", [], {}, 9))
    assert hechos == [("retirar", 30, "Pleno"), ("difundir", 6, [{"nombre": "f.png", "ruta": "/x"}])]


def test_fusionar_copia_los_integrantes_con_todas_sus_columnas_obligatorias():
    """2026-11-09, prueba en vivo: la fusión dio 500 con integrantes (ultimo_recibido_id es NOT NULL sin valor por omisión)."""
    import inspect
    from rimay.modelos import CanalMiembro

    fuente = inspect.getsource(svc.fusionar)
    obligatorias = [c.name for c in CanalMiembro.__table__.columns if not c.nullable and c.name not in ("id", "canal_id")]
    assert all(c in fuente for c in obligatorias), obligatorias


# --- 2026-11-09: adoptar los temas de un grupo que ya existe ---------------------------------------------------------


def _mapa(monkeypatch, temas, extra):
    from contextlib import asynccontextmanager

    from rimay import db

    estado = {"temas": dict(temas), "extra": {"adoptados": list(extra.get("adoptados", [])), "alias": dict(extra.get("alias", {}))}}

    @asynccontextmanager
    async def sesion_falsa():
        yield None

    async def leer(_s):
        return dict(estado["temas"])

    async def guardar(_s, t):
        estado["temas"] = dict(t)

    async def leer_extra(_s):
        return {"adoptados": list(estado["extra"]["adoptados"]), "alias": dict(estado["extra"]["alias"])}

    async def guardar_extra(_s, e):
        estado["extra"] = {"adoptados": list(e["adoptados"]), "alias": dict(e["alias"])}

    monkeypatch.setattr(db, "SesionRimay", sesion_falsa)
    monkeypatch.setattr(tg, "_leer_temas", leer)
    monkeypatch.setattr(tg, "_guardar_temas", guardar)
    monkeypatch.setattr(tg, "_leer_extra", leer_extra)
    monkeypatch.setattr(tg, "_guardar_extra", guardar_extra)
    return estado


def test_vincular_adopta_el_tema_y_cierra_el_que_habia_creado_el_bot(monkeypatch):
    _config_grupo(monkeypatch)
    tg._ICONOS.clear(); tg._ICONOS["📆"] = "E1"
    estado = _mapa(monkeypatch, {"4": 70}, {})
    llamadas = _telegram_falso(monkeypatch, {})
    agenda = _canal(id=4, clave="agenda", nombre="Agenda", categoria="Agenda")
    texto = asyncio.run(tg.vincular(None, agenda, 900))
    assert "ahora es <b>Agenda</b>" in texto
    assert estado["temas"] == {"4": 900} and 900 in estado["extra"]["adoptados"] and estado["extra"]["alias"] == {"70": 4}
    ren = [d for m, d in llamadas if m == "editForumTopic"]
    assert ren[0] == {"chat_id": "-100781", "message_thread_id": 900, "name": "Agenda", "icon_custom_emoji_id": "E1"}
    assert ("closeForumTopic", 70) in [(m, d.get("message_thread_id")) for m, d in llamadas]
    assert not [m for m, _ in llamadas if m == "deleteForumTopic"]


def test_fusionar_cierra_con_su_historia_y_deja_un_alias(monkeypatch):
    _config_grupo(monkeypatch)
    estado = _mapa(monkeypatch, {"1": 5}, {})
    llamadas = _telegram_falso(monkeypatch, {})
    general = _canal(id=9, clave="coordinacion", nombre="Coordinación del equipo")
    texto = asyncio.run(tg.fusionar_hilo(None, general, 333, "CHAT GENERAL"))
    assert "queda cerrado con su historia" in texto
    assert estado["extra"]["alias"] == {"333": 9} and 333 in estado["extra"]["adoptados"]
    nombres = [d.get("name") for m, d in llamadas if m == "editForumTopic"]
    assert nombres == ["CHAT GENERAL → Coordinación del equipo"]
    assert [m for m, _ in llamadas].count("closeForumTopic") == 1 and "deleteForumTopic" not in [m for m, _ in llamadas]


def test_un_tema_adoptado_se_cierra_nunca_se_borra(monkeypatch):
    _config_grupo(monkeypatch)
    tg._FORO.clear()
    from contextlib import asynccontextmanager

    from rimay import db

    canales = {3: _canal(id=3, clave="denuncias", nombre="Denuncias", archivado=True), 4: _canal(id=4, clave="x", nombre="X", archivado=True)}

    class Sesion:
        async def get(self, _m, cid):
            return canales.get(int(cid))

    @asynccontextmanager
    async def sesion_falsa():
        yield Sesion()

    guardado = {}

    async def leer(_s):
        return {"3": 800, "4": 801}

    async def leer_extra(_s):
        return {"adoptados": [800], "alias": {}}

    async def guardar(_s, t):
        guardado["temas"] = t

    monkeypatch.setattr(db, "SesionRimay", sesion_falsa)
    monkeypatch.setattr(tg, "_leer_temas", leer)
    monkeypatch.setattr(tg, "_leer_extra", leer_extra)
    monkeypatch.setattr(tg, "_guardar_temas", guardar)
    llamadas = _telegram_falso(monkeypatch, {"getChat": [(200, {"result": {"is_forum": True}})]})
    asyncio.run(tg.sincronizar_temas())
    hechos = [(m, d.get("message_thread_id")) for m, d in llamadas if m in ("closeForumTopic", "deleteForumTopic")]
    assert ("closeForumTopic", 800) in hechos and ("deleteForumTopic", 800) not in hechos   # el adoptado: cerrado
    assert ("deleteForumTopic", 801) in hechos                                               # el que creó el bot: borrado
    assert guardado["temas"] == {}


def test_el_icono_toma_el_primer_candidato_disponible(monkeypatch):
    tg._ICONOS.clear()
    tg._ICONOS.update({"🤖": "R", "💡": "L"})
    assert asyncio.run(tg.icono_de(_canal(clave="herramientas-pdf"))) == "R"           # 🛠 no está: 🤖
    assert asyncio.run(tg.icono_de(_canal(clave="sin-seccion"))) == "L"                # otros: 💡
    tg._ICONOS.clear()


def test_secciones_de_la_estructura():
    assert svc.seccion_de(_canal(clave="comision:salud", categoria="")) == "Legislativo"
    assert svc.seccion_de(_canal(clave="respuestas-pedidos", categoria="")) == "Documentos"
    assert set(svc.CATEGORIA_FABRICA.values()) <= set(svc.CATEGORIAS)
    claves = [c["clave"] for c in svc.FABRICA] + [c["clave"] for c in svc.temas_propios()]
    assert len(claves) == len(set(claves))                                              # ningún tema repetido
    assert all(c in svc.ORDEN_TEMAS for c in claves)


def test_los_avisos_con_sangria():
    """2026-11-09, Edison: el cargo debajo del nombre y los textos largos en un bloque con sangría, en todos los avisos."""
    t = tg.formato_aviso("📄 *OF-1*\n🏛️ *Remitente:* Ana Quispe — Gerente General\n\n📝 ASUNTO:\n\"Pedido de <información>\"\n\n"
                         "🔍 CONTENIDO:\n- Uno.\n- Dos.\n\n✅ *ACCIÓN REQUERIDA:* Ninguna — solo conocimiento.")
    # El cargo, en la línea siguiente y sin sangría (2026-11-10, Edison: «en el celular no se ve tan bien»).
    assert "🏛️ <b>Remitente:</b> Ana Quispe\nGerente General" in t
    assert "📝 ASUNTO:\n<blockquote>\"Pedido de &lt;información&gt;\"</blockquote>" in t
    assert "🔍 CONTENIDO:\n<blockquote>- Uno.\n- Dos.</blockquote>" in t
    assert "<b>ACCIÓN REQUERIDA:</b> Ninguna — solo conocimiento." in t       # no es una persona: no se parte
    assert tg.formato_aviso("🔍 DETALLE:\n- Al final") == "🔍 DETALLE:\n<blockquote>- Al final</blockquote>"


def test_los_archivos_del_aviso_no_responden_al_aviso(monkeypatch, tmp_path):
    _config_grupo(monkeypatch)
    tg._FORO.clear()
    _mapa_en_memoria(monkeypatch, {"5": 44})
    pdf = tmp_path / "e.pdf"
    pdf.write_bytes(b"%PDF")
    llamadas = _telegram_falso(monkeypatch, {"getChat": [(200, {"result": {"is_forum": True}})],
                                             "sendMessage": [(200, {"ok": True, "result": {"message_id": 900}})],
                                             "sendDocument": [(200, {"ok": True, "result": {"message_id": 901, "document": {"file_id": "F"}}})]})

    async def guardar(mid, copia):
        pass
    monkeypatch.setattr(tg, "guardar_copia", guardar)
    tg._SUBIDOS.clear()
    asyncio.run(tg.difundir_sistema(_tema(), "📥 *NUEVO*", "entrada:3", [], {}, 77, [{"nombre": "O.pdf", "ruta": str(pdf)}]))
    doc = next(d for m, d in llamadas if m == "sendDocument")
    assert "reply_parameters" not in doc and doc["message_thread_id"] == 44


def test_mover_sin_publicar_solo_retira_la_copia(monkeypatch):
    """2026-12-16: la actividad de otro día deja el tema viejo sin hacer ruido; llega en su día."""
    from rimay import control_bot

    hechos = []

    async def leer():
        return {}

    async def retirar(copias, destino=""):
        hechos.append(("retirar", copias[0]["id"]))
        return 1

    async def difundir(*a):
        hechos.append(("difundir",))
        return True
    monkeypatch.setattr(tg.config, "telegram_chat", "-100781")
    monkeypatch.setattr(control_bot, "leer", leer)
    monkeypatch.setattr(control_bot, "sale", lambda _a: True)
    monkeypatch.setattr(tg, "retirar_copias", retirar)
    monkeypatch.setattr(tg, "difundir_sistema", difundir)
    assert asyncio.run(tg.mover_copia({"chat": "-100781", "id": 30}, _tema(id=6, nombre="Semana"), "x", "evento:4", [], {}, 9,
                                      None, publicar=False)) is False
    assert hechos == [("retirar", 30)]
