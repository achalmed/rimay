"""Las copias del grupo de Telegram se gobiernan desde Qillqa (2026-12-07, Edison, tras el «Delete all from Qillqa» de
Telegram Desktop que se llevó todas las copias del bot): `quitar_copia` saca del grupo la copia de UN aviso sin tocarlo
en Qillqa, y `copias_telegram` dice de qué registros hay copia allá. Todo sin base (la sesión es de mentira)."""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone

from rimay import contrato, telegram as tg
from tests.test_telegram import _config_grupo, _telegram_falso

AHORA = datetime(2026, 12, 7, 15, 30, tzinfo=timezone.utc)


class _Aviso:
    """La fila de un mensaje del chat, lo justo para decidir si su copia se puede quitar."""

    def __init__(self, id=55, autor_id=None, eliminado_en=None, telegram=None):
        self.id, self.autor_id, self.eliminado_en = id, autor_id, eliminado_en
        self.telegram = telegram if telegram is not None else {"chat": "-100781", "id": 901, "hilo": 44, "adjuntos": [902]}


def _base_falsa(monkeypatch, aviso):
    """La sesión de la base, de mentira: devuelve `aviso` y anota los UPDATE que se le piden."""
    from rimay import db

    puestos = []

    class Sesion:
        async def get(self, _modelo, mid):
            return aviso if aviso is not None and int(mid) == aviso.id else None

        async def execute(self, consulta):
            puestos.append(consulta)
            return None

        async def commit(self):
            return None

    @asynccontextmanager
    async def sesion_falsa():
        yield Sesion()

    monkeypatch.setattr(db, "SesionRimay", sesion_falsa)
    return puestos


# --- lo puro: la anotación y el motivo --------------------------------------------------------------------------

def test_la_anotacion_de_quitada_no_pierde_lo_demas():
    """El indicador distingue «nunca salió» de «salió y se quitó»: por eso la anotación se conserva entera."""
    copia = {"chat": "-100781", "id": 901, "hilo": 44, "adjuntos": [902], "enviado_en": "2026-12-05T10:00:00+00:00"}
    quitada = tg.con_quitado(copia, AHORA)
    assert quitada == {**copia, "quitado_en": "2026-12-07T15:30:00+00:00"}
    assert copia.get("quitado_en") is None   # puro: no toca lo que recibe


def test_la_fecha_de_salida_se_sella_una_sola_vez():
    primera = tg.con_salida({"chat": "-100781", "id": 901}, AHORA)
    assert primera["enviado_en"] == "2026-12-07T15:30:00+00:00"
    despues = datetime(2026, 12, 8, 9, 0, tzinfo=timezone.utc)
    assert tg.con_salida(primera, despues)["enviado_en"] == primera["enviado_en"]   # editarla no la mueve


def test_cuando_no_hay_copia_que_quitar(monkeypatch):
    monkeypatch.setattr(tg.config, "telegram_chat", "-100781")
    assert tg.motivo_para_quitar(_Aviso(), {"chat": "-100781", "id": 901}) == ""
    assert "no existe" in tg.motivo_para_quitar(None, {})
    assert "una persona" in tg.motivo_para_quitar(_Aviso(autor_id=3), {"chat": "-100781", "id": 901})
    assert "ya se retiró" in tg.motivo_para_quitar(_Aviso(eliminado_en=AHORA), {"chat": "-100781", "id": 901})
    assert "no salió al grupo" in tg.motivo_para_quitar(_Aviso(), {})
    assert "ya se había quitado" in tg.motivo_para_quitar(_Aviso(), {"chat": "-100781", "id": 901, "quitado_en": "2026-12-07T00:00:00+00:00"})
    assert "otro grupo" in tg.motivo_para_quitar(_Aviso(), {"chat": "-100999", "id": 901})


# --- el grupo: borrar, y dejar una línea sobria si Telegram ya no deja ---------------------------------------------

def test_la_copia_sale_del_grupo_con_sus_archivos(monkeypatch, fijar_sincronizacion):
    """Y NO depende de «Borrar también en Telegram» (apagado en producción): es una orden puntual de una persona sobre
    un mensaje concreto, no la sincronización automática de lo que se borra en el chat."""
    fijar_sincronizacion("salida", False, borrar=False)
    _config_grupo(monkeypatch)
    aviso = _Aviso()
    puestos = _base_falsa(monkeypatch, aviso)
    llamadas = _telegram_falso(monkeypatch, {"deleteMessage": [(200, {"ok": True})] * 2})

    assert asyncio.run(tg.quitar_copia(55)) == {"quitado": True, "motivo": "La copia salió del grupo; el aviso sigue en Qillqa."}
    # Los archivos del aviso primero, el mensaje después; nada de editar.
    assert [(m, d["message_id"]) for m, d in llamadas] == [("deleteMessage", 902), ("deleteMessage", 901)]
    assert len(puestos) == 1 and puestos[0].compile().params["telegram"]["quitado_en"].startswith("20")


def test_lo_de_mas_de_48_horas_queda_en_una_linea_sobria(monkeypatch):
    _config_grupo(monkeypatch)
    puestos = _base_falsa(monkeypatch, _Aviso(telegram={"chat": "-100781", "id": 901, "hilo": 44, "adjuntos": []}))
    llamadas = _telegram_falso(monkeypatch, {"deleteMessage": [(400, {"description": "message can't be deleted"})]})

    salida = asyncio.run(tg.quitar_copia(55))
    assert salida["quitado"] and "48 horas" in salida["motivo"]
    assert [m for m, _ in llamadas] == ["deleteMessage", "editMessageText"]
    assert llamadas[-1][1]["text"] == tg.LINEA_COPIA_QUITADA
    assert llamadas[-1][1]["reply_markup"] == '{"inline_keyboard": []}'   # sin botones: ya no se abre nada
    assert len(puestos) == 1   # la copia queda anotada igual: dejó de ser un aviso allá


def test_si_telegram_la_rechaza_no_se_anota_nada(monkeypatch):
    """El bot ya no está en el grupo: la copia sigue como estaba y la orden se puede repetir."""
    _config_grupo(monkeypatch)
    puestos = _base_falsa(monkeypatch, _Aviso(telegram={"chat": "-100781", "id": 901, "adjuntos": []}))
    _telegram_falso(monkeypatch, {"deleteMessage": [(403, {"description": "bot was kicked from the supergroup chat"})],
                                  "editMessageText": [(403, {"description": "bot was kicked from the supergroup chat"})]})

    salida = asyncio.run(tg.quitar_copia(55))
    assert salida["quitado"] is False and "rechazó" in salida["motivo"]
    assert puestos == []


def test_con_el_bot_en_pausa_la_copia_no_se_toca(monkeypatch, fijar_sincronizacion):
    """En pausa el bot no escribe en el grupo: borrar sí lo dejaría Telegram, pero la línea de respaldo no saldría."""
    import time

    from rimay import control_bot

    _config_grupo(monkeypatch)
    monkeypatch.setitem(control_bot._COPIA, "valor", {"pausado": True, "sincronizacion": {"sentido": "ambos", "archivos": True}})
    monkeypatch.setitem(control_bot._COPIA, "leido", time.monotonic() + 3600)
    puestos = _base_falsa(monkeypatch, _Aviso())
    llamadas = _telegram_falso(monkeypatch, {})

    salida = asyncio.run(tg.quitar_copia(55))
    assert salida == {"quitado": False, "motivo": "El bot está en pausa: la copia sigue en el grupo. Quítele la pausa y repita."}
    assert llamadas == [] and puestos == []


def test_sin_token_no_hay_a_quien_pedirlo(monkeypatch):
    monkeypatch.setattr(tg.config, "telegram_token", "")
    assert asyncio.run(tg.quitar_copia(55)) == {"quitado": False,
                                                "motivo": "El puente con Telegram está apagado: no hay a qué grupo pedirlo."}


def test_un_mensaje_de_persona_no_se_quita_por_aqui(monkeypatch):
    _config_grupo(monkeypatch)
    puestos = _base_falsa(monkeypatch, _Aviso(autor_id=3))
    llamadas = _telegram_falso(monkeypatch, {})
    salida = asyncio.run(tg.quitar_copia(55))
    assert salida["quitado"] is False and "una persona" in salida["motivo"]
    assert llamadas == [] and puestos == []


# --- el indicador: de qué registros hay copia en el grupo ----------------------------------------------------------

def test_la_ficha_del_indicador_cuenta_si_salio_y_si_se_quito():
    nacio = datetime(2026, 12, 5, 9, 0, tzinfo=timezone.utc)
    viva = contrato.ficha_copia("entrada:12", 55, 4, "Mesa de Partes",
                                {"chat": "-100781", "id": 901, "enviado_en": "2026-12-05T09:00:01+00:00"}, nacio)
    assert viva == {"entidad": "entrada:12", "mensaje_id": 55, "canal_id": 4, "tema": "Mesa de Partes",
                    "copia_id": 901, "enviado_en": "2026-12-05T09:00:01+00:00", "quitado_en": None}
    # Las copias de antes del 2026-12-07 no llevan sello: vale cuándo nació el aviso (el mismo instante).
    vieja = contrato.ficha_copia("doc:3", 56, 5, "Documentos", {"chat": "-100781", "id": 902}, nacio)
    assert vieja["enviado_en"] == "2026-12-05T09:00:00+00:00" and vieja["quitado_en"] is None
    quitada = contrato.ficha_copia("evento:233", 57, 6, "Agenda",
                                   {"id": 903, "quitado_en": "2026-12-07T15:30:00+00:00"}, nacio)
    assert quitada["copia_id"] == 903 and quitada["quitado_en"] == "2026-12-07T15:30:00+00:00"


def test_todas_las_entidades_en_una_sola_consulta(monkeypatch):
    """Qillqa pinta el indicador en listas de decenas de filas: una consulta para toda la lista, no una por entidad."""
    nacio = datetime(2026, 12, 5, 9, 0, tzinfo=timezone.utc)
    consultas = []
    filas = [("entrada:12", 55, 4, {"chat": "-100781", "id": 901}, nacio, "Mesa de Partes"),
             ("evento:233", 57, 6, {"chat": "-100781", "id": 903, "quitado_en": "2026-12-07T15:30:00+00:00"}, nacio, "Agenda")]

    class Resultado:
        def all(self):
            return filas

    class Sesion:
        async def execute(self, consulta):
            consultas.append(consulta)
            return Resultado()

    @asynccontextmanager
    async def sesion_falsa():
        yield Sesion()

    monkeypatch.setattr(contrato, "SesionRimay", sesion_falsa)
    salida = asyncio.run(contrato.copias_telegram(["entrada:12", "doc:3", "evento:233", "entrada:12", " "]))

    assert len(consultas) == 1
    # Las entidades repetidas y las vacías no se preguntan dos veces ni de más.
    assert consultas[0].compile().params["entidad_1"] == ["entrada:12", "doc:3", "evento:233"]
    assert [(f["entidad"], f["copia_id"], f["tema"]) for f in salida] == [("entrada:12", 901, "Mesa de Partes"),
                                                                          ("evento:233", 903, "Agenda")]
    assert salida[1]["quitado_en"] == "2026-12-07T15:30:00+00:00"


def test_sin_entidades_no_se_pregunta_a_la_base(monkeypatch):
    def nada():
        raise AssertionError("no debió abrir sesión")

    monkeypatch.setattr(contrato, "SesionRimay", nada)
    assert asyncio.run(contrato.copias_telegram([])) == []
    assert asyncio.run(contrato.copias_telegram(["", "  "])) == []
