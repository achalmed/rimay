"""De una frase a una orden, sin IA (2026-11-10, `rimay/intenciones.py`), el paso del HTML de Telegram al chat de la web
(`ordenes_formato.a_web`) y lo puro del asistente en la web (`rimay/ordenes_web.py`)."""
import asyncio

import pytest

from rimay import intenciones as it
from rimay import ordenes_formato as f


def _ctx(ordenes, **extra):
    return ordenes.Contexto(**{"cuenta": "ana", "usuario_id": 7, "rol": "asesor", **extra})


# --- cuándo una frase es para el bot (§1.6) -----------------------------------------------------------------------------

def test_solo_se_interpreta_en_consultas_o_si_se_le_habla_al_bot(registro):
    general, consultas = _ctx(registro, tema="general"), _ctx(registro, tema="consultas")
    assert not it.es_para_el_bot("qué hay hoy", general)
    assert not it.es_para_el_bot("el bot, dice Ana, está lento", general)
    assert not it.es_para_el_bot("/hoy", consultas)            # una orden no es una frase
    assert it.es_para_el_bot("qué hay hoy", consultas)
    assert it.es_para_el_bot("Bot, qué hay hoy", general)
    assert it.es_para_el_bot("  QILLQA, documentos por firmar", general)
    # Con dos puntos es un rótulo del equipo («Qillqa: mañana hay mantenimiento»), no un llamado (diseño §1.6).
    assert not it.es_para_el_bot("Qillqa: mañana hay mantenimiento de 8 a 9", general)
    assert not it.es_para_el_bot("bot: el pleno de hoy se suspendió", general)
    assert it.es_para_el_bot("@MiBot_bot qué hay hoy", general, usuario_bot="MiBot_bot")
    assert not it.es_para_el_bot("@MiBot_botón qué hay hoy", general, usuario_bot="MiBot_bot")
    assert not it.es_para_el_bot("@otro qué hay hoy", general, usuario_bot="MiBot_bot")
    assert it.es_para_el_bot("y lo de mañana?", general, responde_al_bot=True)
    assert not it.es_para_el_bot("botella, qué hay", general)


def test_plano_quita_tildes_y_conserva_la_enie():
    assert it.plano("Qué HAY mañana, Acción") == "que hay mañana, accion"
    assert len(it.plano("Ñandú")) == len("Ñandú")


# --- de la frase a la orden -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("frase, orden", [
    ("qué hay hoy", "/hoy"),
    ("¿Qué tengo pendiente?", "/mistareas"),
    ("documentos por firmar", "/porfirmar"),
    ("Estado del recibido 128", "/recibido 128"),
    ("estado del recibido n.º 128", "/recibido 128"),
    ("busca presupuesto de Huanta", "/buscar presupuesto de Huanta"),
    ("agenda de mañana", "/manana"),
    ("recibidos pendientes", "/pendientes"),
    ("ficha del documento 45", "/documento 45"),
    ("hoy", "/hoy"),
])
def test_frases_de_las_ordenes_de_siempre(registro, frase, orden):
    assert it.a_orden(frase, _ctx(registro, tema="consultas")) == orden


def test_el_llamado_al_bot_no_es_parte_del_dato(registro):
    assert it.a_orden("bot, busca agua potable", _ctx(registro)) == "/buscar agua potable"
    assert it.a_orden("@MiBot_bot, estado del recibido 7", _ctx(registro)) == "/recibido 7"


def test_el_nombre_de_una_orden_sin_barra(registro):
    assert it.a_orden("recibido 128", _ctx(registro, tema="consultas")) == "/recibido 128"


def test_lo_ambiguo_da_opciones_y_el_tema_desempata(registro):
    @registro.orden("p_una", "prueba", "Una", frases=("estado del caso",), temas=("recibidos",))
    async def _una(_a, _c):
        return "una"

    @registro.orden("p_otra", "prueba", "Otra", frases=("estado del caso",), temas=("seguimiento",))
    async def _otra(_a, _c):
        return "otra"

    assert it.a_orden("estado del caso", _ctx(registro, tema="consultas")) == ["/p_una", "/p_otra"]
    assert it.a_orden("estado del caso", _ctx(registro, tema="seguimiento")) == "/p_otra"
    r = asyncio.run(registro.atender("estado del caso", _ctx(registro, tema="consultas")))
    assert [b.orden for b in r.botones] == ["/p_una", "/p_otra"] and r.operacion is None


def test_lo_que_no_se_entiende(registro):
    consultas = _ctx(registro, tema="consultas")
    assert it.a_orden("cuéntame un chiste", consultas) is None
    # en Consultas o con «bot,», la ayuda; contestando a un aviso del bot, nada (es conversación)
    assert "No entendí" in asyncio.run(registro.responder("cuéntame un chiste", consultas))
    assert "No entendí" in asyncio.run(registro.responder("bot, cuéntame un chiste", _ctx(registro, tema="general")))
    general = _ctx(registro, tema="general")
    assert asyncio.run(registro.atender("gracias, ya lo vi", general, responde_al_bot=True)) is None
    # y la conversación de siempre no se toca
    assert asyncio.run(registro.atender("qué hay hoy en la oficina", general)) is None


@pytest.mark.parametrize("frase", [
    "Recibido, gracias", "Recibido", "hoy no puedo", "Agenda llena hoy", "pleno suspendido", "Proyecto aprobado",
    "Evento cancelado", "Documento enviado, gracias", "norma publicada ayer", "pendientes",
    # Un sustantivo y un participio son un acuse aunque coincidan con la frase de una orden (2026-11-10).
    "Plazo vencido", "Plazos vencidos", "Denuncias recibidas", "Documentos enviados", "Reunión confirmada",
    "Tarea completada", "Oficio enviado, gracias",
])
def test_contestar_al_bot_con_un_acuse_es_conversacion(registro, frase):
    """Contestar a un mensaje del bot no basta para pedir algo: un acuse de recibo no se vuelve orden."""
    general = _ctx(registro, tema="general")
    assert not registro.es_para_el_motor(frase, general, responde_al_bot=True)
    assert asyncio.run(registro.atender(frase, general, responde_al_bot=True)) is None
    # en Consultas o con el llamado al bot, sí se mira como pedido
    assert it.a_orden(frase, _ctx(registro, tema="consultas")) == it.a_orden(frase, general)


@pytest.mark.parametrize("frase, orden", [
    ("qué hay hoy", "/hoy"),
    ("documentos por firmar", "/porfirmar"),
    ("estado del recibido 128", "/recibido 128"),
    ("recibido 128", "/recibido 128"),
    ("¿Qué tengo pendiente?", "/mistareas"),
])
def test_contestar_al_bot_con_un_pedido_entero_si_se_atiende(registro, frase, orden):
    assert it.a_orden(frase, _ctx(registro, tema="general"), estricto=True) == orden
    assert registro.es_para_el_motor(frase, _ctx(registro, tema="general"), responde_al_bot=True)


def test_una_frase_corre_la_orden_como_si_tuviera_barra(registro):
    @registro.orden("p_eco", "prueba", "Eco", ejemplo="128", frases=("eco del numero",))
    async def _eco(args, _c):
        return f"eco {args}"

    assert asyncio.run(registro.responder("bot, eco del número 33", _ctx(registro, tema="general"))) == "eco 33"


# --- el texto para la web -------------------------------------------------------------------------------------------

def test_a_web_pasa_el_html_de_telegram_a_texto():
    html = ('📥 <b>MESA DE PARTES</b>\n<i>hoy</i>\n• <b>Remitente:</b> A &amp; B &lt;C&gt;\n'
            '<a href="https://q.ejemplo.test/r/128">Abrir el 128</a> · <a href="https://x.test">https://x.test</a>\n'
            '<code>/ayuda mesa</code><br><pre>bloque</pre>  \n<u>raro</u>')
    assert f.a_web(html) == ("📥 *MESA DE PARTES*\nhoy\n• *Remitente:* A & B <C>\n"
                             "Abrir el 128: https://q.ejemplo.test/r/128 · https://x.test\n/ayuda mesa\nbloque\nraro")
    assert f.a_web("<b>  dos\nlíneas </b>") == "*dos*\n*líneas*"
    assert f.a_web("<b></b>vacío") == "vacío" and f.a_web("") == ""
    assert f.a_web('<a href="">sin url</a>') == "sin url"


def test_la_confirmacion_dice_que_nada_cambia_aun():
    texto = f.confirmacion("Asignar el recibido <b>128</b>.")
    assert "Confirme el cambio" in texto and "<b>128</b>" in texto and "10 minutos" in texto


# --- el asistente en la web, lo puro -----------------------------------------------------------------------------------

def test_las_acciones_de_una_respuesta(registro):
    from rimay import ordenes_web as w

    r = registro.Respuesta("x", botones=[registro.Boton("Ver el 128 con un nombre largo de más", "/recibido 128"),
                                         registro.Boton("", "/nada")], operacion=12)
    assert w.acciones_de(r) == [
        {"accion": "operacion", "operacion": 12, "decision": "s", "etiqueta": "Confirmar"},
        {"accion": "operacion", "operacion": 12, "decision": "n", "etiqueta": "Cancelar"},
        {"accion": "orden", "texto": "/recibido 128", "etiqueta": "Ver el 128 con un nombre "[:24]},
    ]
    assert w.sin_operacion(w.acciones_de(r), 12) == [w.acciones_de(r)[2]]
    assert w.texto_de(registro.Respuesta("<b>Hola</b> &amp; adiós")) == "*Hola* & adiós"
    assert w.texto_de(registro.Respuesta("", botones=[registro.Boton("a", "/hoy")])) == w.SIN_TEXTO


def test_que_es_para_el_asistente_en_la_web(registro):
    from rimay import ordenes_web as w

    general, consultas = _ctx(registro, tema="general"), _ctx(registro, tema="consultas")
    assert w.es_para_el_asistente("/ayuda", general)
    assert w.es_para_el_asistente("/ayuda", general, de_herramientas=True)       # una orden, también en Tools
    # Una orden que no existe también es para el asistente (2026-11-12): contesta «No conozco esa orden». Una ruta o un
    # tema de Herramientas, no.
    assert w.es_para_el_asistente("/no_existe_esta", general)
    assert not w.es_para_el_asistente("/no_existe_esta", general, de_herramientas=True)
    assert not w.es_para_el_asistente("/home/ana/informe.pdf", general)
    assert not w.es_para_el_asistente("qué hay hoy", general)                     # conversación
    assert w.es_para_el_asistente("qué hay hoy", consultas)
    assert w.es_para_el_asistente("bot, qué hay hoy", general)
    assert not w.es_para_el_asistente("bot, comprime esto", general, de_herramientas=True)
    assert not w.es_para_el_asistente("/ayuda", general, con_archivos=True)       # con archivos, es un mensaje
    assert not w.es_para_el_asistente("", consultas)


def test_el_contexto_de_la_web_sale_de_la_sesion_y_del_canal(registro):
    from types import SimpleNamespace as N

    from rimay import ordenes_web as w

    usuario = N(id=7, rol="asesor", nombre_usuario="ana")
    tema = N(id=4, clase="tema", clave="recibidos", categoria="")
    ctx = w.contexto_de(usuario, tema, base="https://q.ejemplo.test/")
    assert (ctx.cuenta, ctx.usuario_id, ctx.rol, ctx.origen, ctx.canal_id, ctx.tema) == ("ana", 7, "asesor", "web", 4, "recibidos")
    assert ctx.base == "https://q.ejemplo.test" and ctx.seccion
    directo = w.contexto_de(usuario, N(id=9, clase="directo", clave="", categoria=""), base="")
    assert directo.tema == "" and directo.canal_id == 9 and not directo.privado and not ctx.privado
    assert w.contexto_de(usuario, N(id=10, clase="directo", clave="u:7-u:7", categoria=""), base="").privado   # Mis notas
    assert w.contexto_de(usuario, None, base="").canal_id is None



def test_al_confirmar_vale_el_lugar_de_la_peticion(registro, monkeypatch):
    """El botón «Confirmar» de la web llegaba sin lugar: una orden confirmada en «Mis notas» respondía como en un tema
    compartido (2026-11-12, la prueba en vivo de /contacto_agregar). Ahora el contexto es el de la conversación de la
    operación; privado solo si es «Mis notas» de quien confirma."""
    from types import SimpleNamespace as N

    import rimay.db
    from rimay import api, operaciones, ordenes_web as w

    operaciones_guardadas = {12: {"canal_id": 10}, 13: {"canal_id": 4}, 14: {"canal_id": None}, 15: {"canal_id": 77}}
    canales = {10: N(id=10, clase="directo", clave="u:7-u:7", categoria=""),
               4: N(id=4, clase="tema", clave="directorio", categoria="")}

    async def leer(op_id):
        if op_id == 66:
            raise RuntimeError("base caída")
        return operaciones_guardadas.get(op_id)

    class Sesion:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def get(self, _modelo, ident):
            return canales.get(ident)

    monkeypatch.setattr(operaciones, "_leer", leer)
    monkeypatch.setattr(rimay.db, "SesionRimay", Sesion)
    ana = N(id=7, rol="asesor", nombre_usuario="ana")
    ctx = asyncio.run(w.contexto_de_operacion(ana, 12, base=""))
    assert ctx.privado and ctx.canal_id == 10 and ctx.usuario_id == 7 and ctx.origen == "web"
    # Un administrador que confirma la de otra persona no la lee como suya: no es privado para él.
    assert not asyncio.run(w.contexto_de_operacion(N(id=1, rol="administrador", nombre_usuario="zoila"), 12, base="")).privado
    tema = asyncio.run(w.contexto_de_operacion(ana, 13, base=""))
    assert not tema.privado and (tema.canal_id, tema.tema) == (4, "directorio")
    for sin_lugar in (14, 15, 99, 66):   # sin canal, canal borrado, operación que no existe, base caída
        c = asyncio.run(w.contexto_de_operacion(ana, sin_lugar, base=""))
        assert c.canal_id is None and not c.privado, sin_lugar

    vistos = []

    async def resolver(op_id, decision, ctx):
        vistos.append((op_id, ctx.privado, ctx.canal_id))
        return "✅ Hecho."

    monkeypatch.setattr(w, "resolver", resolver)
    assert asyncio.run(api.resolver_operacion(12, api.Decision(decision="s"), ana))["ok"]
    assert vistos == [(12, True, 10)]

def test_la_api_traduce_por_que_no_procede(monkeypatch):
    """POST /api/chat/operaciones/{id}: el cliente quita los botones con 404, 409 y 410; con 403 los deja."""
    from types import SimpleNamespace as N

    from fastapi import HTTPException

    from rimay import api, operaciones, ordenes_web

    motivo = {"valor": None}

    async def resolver(op_id, decision, ctx):
        if motivo["valor"]:
            raise operaciones.NoProcede("No procede.", motivo["valor"])
        assert (op_id, decision, ctx.usuario_id, ctx.origen) == (12, "s", 7, "web")
        return "✅ Hecho."

    quitados = []

    async def quitar_botones(op_id):
        quitados.append(op_id)

    monkeypatch.setattr(ordenes_web, "resolver", resolver)
    monkeypatch.setattr(operaciones, "quitar_botones", quitar_botones)
    ana = N(id=7, rol="asesor", nombre_usuario="ana")
    assert asyncio.run(api.resolver_operacion(12, api.Decision(decision="s"), ana)) == {"ok": True, "texto": "✅ Hecho."}
    for clave, codigo in (("no_existe", 404), ("ya_resuelta", 409), ("vencida", 410), ("ajena", 403)):
        motivo["valor"] = clave
        quitados.clear()
        with pytest.raises(HTTPException) as e:
            asyncio.run(api.resolver_operacion(12, api.Decision(decision="s"), ana))
        assert e.value.status_code == codigo and e.value.detail == "No procede."
        # Los botones guardados se quitan (en todas las pantallas y al recargar), salvo si es ajena: quien la pidió aún puede
        # confirmarla (prueba aislada del 2026-11-10: la vencida conservaba «Confirmar» y «Cancelar»).
        assert quitados == ([] if clave == "ajena" else [12]), clave
    with pytest.raises(HTTPException) as e:
        asyncio.run(api.resolver_operacion(12, api.Decision(decision="s"), N(id=9, rol="invitado", nombre_usuario="x")))
    assert e.value.status_code == 403
    with pytest.raises(Exception):
        api.Decision(decision="quizá")


@pytest.fixture
def chat_falso(monkeypatch):
    """La base del chat, en memoria: lo publicado y lo editado."""
    from contextlib import asynccontextmanager
    from types import SimpleNamespace as N

    from rimay import chat as svc
    from rimay import db

    estado = {"publicados": [], "difundidos": [], "mensajes": {}}
    canal = N(id=4, clase="tema", clave="recibidos", nombre="Recibidos", categoria="", visibilidad="equipo")

    class Sesion:
        async def get(self, modelo, i):
            return canal if modelo.__name__ == "Canal" and i == 4 else estado["mensajes"].get(i) if modelo.__name__ == "Mensaje" else None

        async def commit(self):
            pass

        async def refresh(self, _m):
            pass

    @asynccontextmanager
    async def sesion():
        yield Sesion()

    async def publicar(_s, c, **datos):
        m = N(id=88 + len(estado["publicados"]), canal_id=c.id, **{k: datos.get(k) for k in ("texto", "acciones", "padre_id")})
        estado["publicados"].append((c.id, datos))
        estado["mensajes"][m.id] = m
        return m

    async def archivos_de(_s, _ids):
        return {}

    async def lectores_de(_s, _c):
        return {7}

    import tiqsi.en_vivo as difusor

    monkeypatch.setattr(db, "SesionRimay", sesion)
    monkeypatch.setattr(svc, "publicar", publicar)
    monkeypatch.setattr(svc, "archivos_de", archivos_de)
    monkeypatch.setattr(svc, "lectores_de", lectores_de)
    monkeypatch.setattr(svc, "mensaje_dict", lambda m, _a, _b=None: {"id": m.id, "acciones": list(m.acciones or [])})
    monkeypatch.setattr(difusor, "publicar", lambda lectores, carga: estado["difundidos"].append(carga))
    return estado


def test_la_web_publica_la_confirmacion_y_al_resolverla_quita_los_botones(registro, almacen, chat_falso):
    from rimay import ordenes_web as w

    aplicadas = []

    async def aplicar(datos, _c):
        aplicadas.append(datos)
        return "✅ <b>Hecho</b>."

    @registro.orden("p_web", "prueba", "Cambia", escribe=True, aplicar=aplicar, menu=False)
    async def _m(_a, _c):
        return registro.Confirmar("Cambiar el <b>128</b>.", {"n": 128})

    ctx = _ctx(registro, origen="web", canal_id=4, tema="recibidos")
    asyncio.run(w.atender_en_canal(4, "/p_web", ctx, padre_id=None))
    canal_id, datos = chat_falso["publicados"][0]
    assert canal_id == 4 and datos["autor"] is None and datos["tarjeta"] == {"estilo": "mensaje", "firma": "Asistente"}
    assert datos["alertar"] is False                     # la respuesta no suena ni manda push a los demás del canal
    assert "*128*" in datos["texto"] and "<b>" not in datos["texto"]
    assert [a["decision"] for a in datos["acciones"]] == ["s", "n"] and almacen.filas[1]["mensaje"]["mensaje_id"] == 88

    texto = asyncio.run(w.resolver(1, "s", _ctx(registro, origen="web")))
    assert texto == "✅ *Hecho*." and aplicadas == [{"n": 128}]
    assert chat_falso["mensajes"][88].acciones == []                       # el de la confirmación, sin botones
    assert any(c["tipo"] == "mensaje_editado" and c["mensaje"]["id"] == 88 for c in chat_falso["difundidos"])
    assert chat_falso["publicados"][1][1]["texto"] == "✅ *Hecho*."          # el resultado, en el mismo tema
    assert chat_falso["publicados"][1][1]["alertar"] is False


def test_en_la_web_el_formulario_se_contesta_en_su_hilo(registro, almacen, chat_falso):
    """«/p_tarea» solo en la web: el asistente pide el dato; quien la pidió responde en el hilo de ese mensaje (o lo
    cita) y sale la confirmación, en ese hilo."""
    from rimay import ordenes_formato as fmt
    from rimay import ordenes_web as w

    async def aplicar(_d, _c):
        return "✅ Hecho."

    @registro.orden("p_tarea", "prueba", "Crea", ejemplo="Revisar", escribe=True, aplicar=aplicar, menu=False)
    async def _m(args, _c):
        return registro.Confirmar(f"Crear «{fmt.e(args)}».", {"t": args}) if args else fmt.uso("/p_tarea", "Revisar", "Diga qué.")

    ctx = _ctx(registro, origen="web", canal_id=4, tema="tareas")
    asyncio.run(w.atender_en_canal(4, "/p_tarea", ctx))
    pide = chat_falso["publicados"][0][1]
    assert "Responda a este mensaje" in pide["texto"] and pide["acciones"] == []
    assert not w.es_para_el_asistente("Llamar al gremio", ctx)                          # sin responderle: conversación
    assert w.es_para_el_asistente("Llamar al gremio", ctx, responde_a=88)
    asyncio.run(w.atender_en_canal(4, "Llamar al gremio", ctx, padre_id=88, responde_a=88))
    confirma = chat_falso["publicados"][1][1]
    assert "Crear «Llamar al gremio»" in confirma["texto"] and confirma["padre_id"] == 88
    assert [a["decision"] for a in confirma["acciones"]] == ["s", "n"]


def test_una_orden_rota_en_la_web_avisa_y_no_lanza(registro, almacen, chat_falso, monkeypatch):
    from rimay import ordenes, ordenes_web as w

    async def roto(*_a, **_k):
        raise RuntimeError("se cayó")

    monkeypatch.setattr(ordenes, "atender", roto)
    asyncio.run(w.atender_en_canal(4, "/hoy", _ctx(registro, origen="web", canal_id=4)))
    assert "No se pudo completar" in chat_falso["publicados"][0][1]["texto"]


@pytest.mark.parametrize("frase, orden", [
    ("¿plazos vencidos?", "/vencimientos"),
    ("ver denuncias recibidas", "/denuncias"),
    ("recibidos del Congreso", "/recibidos Congreso"),
])
def test_el_mismo_participio_en_un_pedido_si_vale(registro, frase, orden):
    """Con una pregunta o un verbo de pedir, o si el participio es el nombre de lo que se pide, es un pedido."""
    assert it.a_orden(frase, _ctx(registro, tema="recibidos"), estricto=True) == orden


def test_bot_que_tareas_tengo(registro):
    """Una frase común que no casaba (2026-11-12)."""
    from rimay import ordenes, ordenes_extra

    ordenes_extra.cargar()
    assert it.a_orden("bot, ¿qué tareas tengo?", _ctx(ordenes, tema="general")) == "/mistareas"
