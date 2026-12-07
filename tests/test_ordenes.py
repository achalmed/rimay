"""Las órdenes del bot y su forma (2026-11-09): puras, sin base ni red; los contratos se simulan."""
import asyncio

from rimay import ordenes_formato as f


def test_el_formato_escapa_y_no_muestra_campos_vacios():
    assert f.campo("Remitente", "A & <B>") == "• <b>Remitente:</b> A &amp; &lt;B&gt;"
    assert f.campo("Plazo", "") == "" and f.cifra("Vencidos", 0) == "• <b>Vencidos:</b> 0"
    assert f.encabezado("📥", "Mesa de partes", "hoy") == "📥 <b>MESA DE PARTES</b>\n<i>hoy</i>"
    assert f.armar("a", "", "b") == "a\n\nb"
    assert f.seccion("Vacía", ["", ""]) == ""
    assert f.elemento(1, "N.º 12", "Plazo: 12/11", "Huanta") == "1. <b>N.º 12</b> · Huanta\n    <i>Plazo: 12/11</i>"


def test_partir_un_mensaje_largo_entre_bloques():
    bloques = ["x" * 1000 for _ in range(9)]
    partes = f.partir("\n\n".join(bloques), 3900)
    assert len(partes) == 3 and all(len(p) <= 3900 for p in partes) and "".join(partes).count("x") == 9000


def test_fechas_en_hora_de_lima():
    assert f.fecha("2026-11-09T15:42:00+00:00", con_hora=True) == "09/11/2026, 10:42 h"
    assert f.fecha("2026-11-09") == "09/11/2026" and f.fecha("") == "" and f.fecha("sin fecha") == "sin fecha"


# --- las órdenes, contra contratos simulados ---------------------------------------------------------------------------

import re

import pytest

from rimay import ordenes, ordenes_modulos  # noqa: F401 — registra las órdenes


class _Contratos:
    """Sustituye `tiqsi.modulo.opcional`: devuelve el objeto simulado de cada contrato."""

    def __init__(self, **por_nombre):
        self.por_nombre = por_nombre

    def __call__(self, nombre):
        return self.por_nombre.get(nombre.replace(".", "_"))


def _con(monkeypatch, **contratos):
    import tiqsi.modulo

    monkeypatch.setattr(tiqsi.modulo, "opcional", _Contratos(**contratos))


def _corre(texto, ctx=None):
    return asyncio.run(ordenes.responder(texto, ctx or ordenes.Contexto(cuenta="ana", usuario_id=7)))


def _sin_etiquetas(html):
    return re.sub(r"<[^>]+>", "", html)


class _Async:
    """Un contrato simulado: cada función dada es una función async que devuelve lo dado. Lo que no se le dio no lo
    tiene (`AttributeError`), como el contrato real de un módulo de antes: así una orden nueva que mira si el módulo
    montado ya trae una función toma el mismo camino que con ese módulo."""

    def __init__(self, **respuestas):
        self.respuestas, self.llamadas = respuestas, []

    def __getattr__(self, nombre):
        if nombre.startswith("__") or nombre not in self.__dict__.get("respuestas", {}):
            raise AttributeError(nombre)

        async def fn(*a, **k):
            self.llamadas.append((nombre, a, k))
            r = self.respuestas[nombre]
            return r(*a, **k) if callable(r) else r
        return fn


def test_cada_orden_tiene_modulo_y_nombre_valido():
    nombres = [o.nombre for o in ordenes.REGISTRO]
    assert len(nombres) == len(set(nombres)) and all(re.fullmatch(r"[a-z0-9_]{1,32}", n) for n in nombres)
    assert all(o.modulo in ordenes.MODULOS for o in ordenes.REGISTRO)
    assert list(ordenes.MODULOS)[-1] == "ayuda" and list(ordenes.MODULOS)[0] == "mesa"


def test_la_bienvenida_es_institucional_y_lista_los_modulos():
    t = _corre("/start")
    assert t.startswith("🏛️ <b>QILLQA · ASISTENTE DE LA ENTIDAD</b>") and "¡Bienvenido!" in t and "\n/hoy\n/manana\n" in t
    assert "Este grupo es un canal del chat" not in t
    for clave, (_e, nombre, _p) in ordenes.MODULOS.items():
        if clave != "ayuda":
            assert f"<b>{nombre}</b>\n/" in t, nombre
    assert len(t) < 4000
    detalle = _corre("/ayuda agenda")
    assert "/hoy" in detalle and "/dia 12/11" in detalle and "<b>AGENDA</b>" in detalle
    assert "No conozco el módulo" in _corre("/ayuda cocina")


def test_pendientes_ordenado_con_cifras_y_plazos(monkeypatch):
    _con(monkeypatch, recibidos_v1=_Async(resumen={"nuevas": 4, "en_atencion": 1, "vencidas": 0, "por_vencer": 2, "acciones_pendientes": 3,
                                                   "proximos": [{"id": 128, "remitente": "Municipalidad <Huanta>", "plazo": "2099-01-01"}]}))
    t = _corre("/pendientes@qillqa_bot")
    assert t.startswith("📥 <b>MESA DE PARTES · POR ATENDER</b>")
    # Las cifras, alineadas en columna (2026-11-09): etiquetas a la izquierda, números a la derecha.
    tabla = t[t.index("<pre>") + 5:t.index("</pre>")].splitlines()
    assert tabla[0].startswith("🆕 Nuevos") and tabla[0].endswith(" 4") and len({len(x) for x in tabla}) == 1
    assert "<code>128</code>  Municipalidad &lt;Huanta&gt;" in t and "🟢 vence en" in t


def test_una_orden_sin_su_dato_explica_con_un_ejemplo():
    t = _corre("/recibido")
    assert "Falta un dato" in t and "<code>/recibido 128</code>" in t
    assert "<code>/cui 2345678</code>" in _corre("/cui 12")


def test_modulo_apagado_y_fallo_no_rompen(monkeypatch):
    _con(monkeypatch)
    assert "no está disponible" in _corre("/pendientes")

    def explota():
        raise RuntimeError("base caída")
    _con(monkeypatch, recibidos_v1=_Async(resumen=lambda: explota()))
    assert "No se pudo completar la consulta" in _corre("/pendientes")


def test_documento_privado_no_sale(monkeypatch):
    docs = _Async(por_numero={"id": 9, "numero": "OFICIO N° 245-2026", "estado": "ENVIADO", "asunto": "Pedido"}, publicos=set(),
                  destinatarios_de={})
    _con(monkeypatch, documentos_v1=docs)
    assert "No encontré un documento con el número 245" in _corre("/documento 245")
    docs.respuestas["publicos"] = {9}
    docs.respuestas["destinatarios_de"] = {"destinatarios": ["Juan Pérez — Gerente"], "institucion": "MINSA", "copias": []}
    t = _corre("/documento 245")
    assert "<b>OFICIO N° 245-2026</b>" in t and "📤 Enviado" in t and "👤 Juan Pérez — Gerente" in t


def test_agenda_de_hoy_por_hora_con_su_detalle(monkeypatch):
    agenda = _Async(agenda_entre=[{"id": 1, "titulo": "Sesión del Pleno", "tipo": "pleno", "estado": "confirmado",
                                   "inicio": "2026-11-12T15:00:00+00:00", "fin": "2026-11-12T18:00:00+00:00", "todo_el_dia": False,
                                   "lugar": "Hemiciclo", "responsable": "Ana", "repeticion": "Cada semana: jue"}])
    _con(monkeypatch, agenda_v1=agenda)
    t = _corre("/dia 12/11/2026")
    assert "Jueves 12/11/2026 · 1 actividad" in t
    assert "<code>10:00</code>  🏛️ <b>Sesión del Pleno</b>" in t and "hasta 13:00 · 📍 Hemiciclo · 🙋 Ana · 🔁 Cada semana: jue" in t
    assert agenda.llamadas[0][1][:2] == ("2026-11-12", "2026-11-12")
    assert "Falta un dato" in _corre("/dia cuando sea")   # «mañana» ya es una fecha válida


def test_mis_tareas_pide_la_cuenta(monkeypatch):
    assert "debe estar vinculado" in _corre("/mistareas", ordenes.Contexto())
    tareas = _Async(tareas_de=[{"id": 3, "titulo": "Responder al MEF", "estado": "por_hacer", "prioridad": "alta",
                                "vence_en": "2026-11-01T05:00:00+00:00", "con_hora": False, "vencida": True}])
    _con(monkeypatch, tareas_v1=tareas)
    t = _corre("/mistareas")
    assert "<pre>" not in t and "🔴 <b>Vencidas</b>  <i>(1)</i>\n• 🟠 Responder al MEF" in t and "venció hace" in t   # un grupo: sin tabla
    assert tareas.llamadas[0][1][0] == 7


def test_las_respuestas_largas_se_parten_y_todo_va_escapado(monkeypatch):
    lista = [{"id": i, "codigo": f"R-{i}", "titulo": "<script>" * 3, "estado": "Rendida", "comisionado": "Ana"} for i in range(40)]
    _con(monkeypatch, identidad_v1=_Async(cuenta={"rol": "administrador"}), rendiciones_v1=_Async(visibles=lista))
    t = _corre("/rendiciones")
    assert "<script>" not in t and "&lt;script&gt;" in t and "Se muestran 15 de 40" in t


def test_buscar_en_el_chat_no_cuenta_las_consultas_al_asistente_ni_sus_respuestas(monkeypatch):
    """En la web la orden y la respuesta quedan en el tema: «/buscar riego» no debe hallarse a sí mismo ni a las respuestas
    del asistente de antes, y no deben tapar lo conversado (prueba aislada del 2026-11-10)."""
    import rimay.db
    from rimay import chat as svc
    from rimay import ordenes_web

    asistente = {"firma": ordenes_web.FIRMA, "estilo": "mensaje"}
    hallados = [
        {"id": 9, "canal_id": 81, "autor_id": 1, "autor": "Ana", "texto": "/buscar riego", "creado_en": None},
        {"id": 8, "canal_id": 2, "autor_id": None, "texto": "📥 *MESA DE PARTES* riego", "tarjeta": asistente, "creado_en": None},
        {"id": 7, "canal_id": 1, "autor_id": 1, "autor": "Ana", "texto": "bot, recibidos de riego", "creado_en": None},
        {"id": 6, "canal_id": 1, "autor_id": 2, "autor": "Rosa", "texto": "Mañana vemos el riego de Huanta", "creado_en": None},
        {"id": 5, "canal_id": 2, "autor_id": None, "texto": "📌 NUEVO DOCUMENTO RECIBIDO · Oficio 12 riego", "tarjeta": {}, "creado_en": None},
    ]
    pedido = {}

    async def _buscar(_s, _autor, q, limite, solo_publicos=False):
        pedido.update(q=q, limite=limite, solo_publicos=solo_publicos)
        return hallados

    class _Canal:
        def __init__(self, i, nombre):
            self.id, self.nombre = i, nombre

    class _Sesion:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *_):
            return False

        async def execute(self, _q):
            class _R:
                def scalars(self):
                    return [_Canal(1, "General"), _Canal(2, "Recibidos")]
            return _R()

    async def _autor(_ctx):
        return object()

    monkeypatch.setattr(svc, "buscar", _buscar)
    monkeypatch.setattr(rimay.db, "SesionRimay", _Sesion)
    monkeypatch.setattr(ordenes_modulos, "_autor_del_chat", _autor)
    filas = asyncio.run(ordenes_modulos._buscar_en_el_chat("riego", ordenes.Contexto(cuenta="ana", usuario_id=1, rol="asesor")))
    texto = "\n".join(linea for linea, _ in filas)
    assert len(filas) == 2 and "Huanta" in texto and "NUEVO DOCUMENTO RECIBIDO" in texto
    assert "/buscar" not in texto and "MESA DE PARTES" not in texto and "bot," not in texto
    assert pedido["limite"] > 5 and pedido["solo_publicos"] is True   # pide de más para que el filtro no deje menos de 5
