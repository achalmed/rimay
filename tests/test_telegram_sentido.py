"""El interruptor de la sincronización con Telegram (2026-11-21, Edison: el PDF de un recibido salía a Telegram y volvía al
chat, y el disco se llena): en qué sentido viaja el chat y si viajan los archivos. Todo con Telegram falso: nada sale."""
import asyncio
from pathlib import Path
from types import SimpleNamespace as N

import pytest

from rimay import control_bot as cb
from rimay import telegram as tg
from tests.test_herramientas import _procesar_en_tema
from tests.test_telegram import _config_grupo, _mapa_en_memoria, _telegram_falso, _tema


# --- el ajuste, puro ------------------------------------------------------------------------------------------------

def test_de_fabrica_solo_de_qillqa_a_telegram_sin_archivos():
    # Desde el 2026-11-23 (Edison): lo escrito en Telegram ya no entra al chat de Qillqa; los avisos siguen saliendo.
    s = cb.sincronizacion({})
    assert s["sentido"] == "salida" and s["archivos"] is False and s["pegados"] is False
    assert cb.sale({}) and not cb.entra({}) and not cb.con_archivos({}) and not cb.callado({}) and not cb.con_pegados({})


def test_un_sentido_raro_vuelve_al_de_fabrica():
    assert cb.sincronizacion({"sincronizacion": {"sentido": "todo", "archivos": "sí"}}) == {
        "sentido": "salida", "archivos": True, "pegados": False, "borrar": False, "por": "", "en": ""}
    assert cb.sincronizacion({"sincronizacion": "basura"})["sentido"] == "salida"
    # Lo que alguien eligió en el centro del bot se respeta: el de fábrica rige solo sin ajuste.
    assert cb.sincronizacion({"sincronizacion": {"sentido": "ambos", "archivos": False}})["sentido"] == "ambos"


def test_los_pegados_se_conservan_y_no_salen_sin_salida():
    v = cb.con_sincronizacion({}, "ambos", False, "edison", pegados=True)
    assert cb.con_pegados(v)
    assert cb.con_pegados(cb.con_sincronizacion(v, "salida", True, "edison"))   # sin darlos, se conservan
    assert not cb.con_pegados(cb.con_sincronizacion(v, "entrada", False, "edison"))   # sin salida no hay por dónde
    assert not cb.con_pegados(cb.con_sincronizacion(v, "ambos", False, "edison", pegados=False))


@pytest.mark.parametrize("sentido,sale,entra", [("ninguno", False, False), ("salida", True, False),
                                                ("entrada", False, True), ("ambos", True, True)])
def test_cada_sentido(sentido, sale, entra):
    v = cb.con_sincronizacion({}, sentido, True, "edison")
    assert (cb.sale(v), cb.entra(v)) == (sale, entra)
    assert cb.callado(v) is (sentido == "ninguno")
    assert v["sincronizacion"]["por"] == "edison" and v["sincronizacion"]["en"]
    # «ninguno» no deja archivos encendidos (no hay por dónde viajen).
    assert cb.con_archivos(v) is (sentido != "ninguno")


def test_el_sentido_se_valida_y_no_toca_lo_demas():
    with pytest.raises(ValueError):
        cb.con_sincronizacion({}, "arriba", False, "edison")
    v = cb.con_sincronizacion(cb.con_pausa({}, True, "ana"), "salida", False, "edison")
    assert v["pausado"] and v["pausado_por"] == "ana" and v["sincronizacion"]["sentido"] == "salida"
    assert cb.callado(v)   # la pausa sigue mandando


# --- la salida -------------------------------------------------------------------------------------------------------

def _aviso(monkeypatch, tmp_path):
    _config_grupo(monkeypatch)
    tg._FORO.clear()
    _mapa_en_memoria(monkeypatch, {"5": 44})
    pdf = tmp_path / "e.pdf"
    pdf.write_bytes(b"%PDF")
    llamadas = _telegram_falso(monkeypatch, {"getChat": [(200, {"result": {"is_forum": True}})],
                                             "sendMessage": [(200, {"ok": True, "result": {"message_id": 900}})],
                                             "sendDocument": [(200, {"ok": True, "result": {"message_id": 901, "document": {"file_id": "F9"}}})]})

    async def guardar(_mid, _copia):
        return None
    monkeypatch.setattr(tg, "guardar_copia", guardar)
    tg._SUBIDOS.clear()
    ok = asyncio.run(tg.difundir_sistema(_tema(), "📥 *NUEVO*", "entrada:3", [], {"firma": "Mesa de Partes"}, 77,
                                         [{"nombre": "REC202600001_OF-1.pdf", "ruta": str(pdf)}]))
    return ok, llamadas


def test_solo_mensajes_el_aviso_igual_sube_su_pdf(monkeypatch, tmp_path, fijar_sincronizacion):
    # 2026-11-23, Edison: «tiene que mandar el archivo aquí, no en Qillqa». El ajuste de archivos es del chat.
    fijar_sincronizacion()   # la de fábrica: solo salida, sin archivos
    ok, llamadas = _aviso(monkeypatch, tmp_path)
    metodos = [m for m, _ in llamadas]
    assert ok and "sendDocument" in metodos
    assert not any("En Qillqa:" in str(d.get("text") or d.get("caption") or "") for _, d in llamadas)


def test_con_archivos_el_aviso_sube_su_pdf(monkeypatch, tmp_path, fijar_sincronizacion):
    fijar_sincronizacion("ambos", True)
    ok, llamadas = _aviso(monkeypatch, tmp_path)
    assert ok and "sendDocument" in [m for m, _ in llamadas]


@pytest.mark.parametrize("sentido", ["ninguno", "entrada"])
def test_sin_salida_no_sale_ningun_aviso(monkeypatch, tmp_path, fijar_sincronizacion, sentido):
    fijar_sincronizacion(sentido, True)
    ok, llamadas = _aviso(monkeypatch, tmp_path)
    assert not ok and not [m for m, _ in llamadas if cb.escribe(m)]


def test_sin_salida_la_copia_de_una_persona_no_se_encola(monkeypatch, fijar_sincronizacion):
    fijar_sincronizacion("entrada", True)
    lanzadas = []
    monkeypatch.setattr(tg, "en_segundo_plano", lanzadas.append)
    asyncio.run(tg.encolar("persona", N(id=1), 5, {"texto": "hola", "usuario": "ana"}))
    assert lanzadas == []


def test_solo_mensajes_una_persona_sale_con_el_archivo_nombrado(monkeypatch, tmp_path, fijar_sincronizacion):
    from rimay import chat as svc

    fijar_sincronizacion("salida", False)
    pdf = tmp_path / "o.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    monkeypatch.setattr(svc, "ruta_archivo", {"chat/o.pdf": pdf}.get)
    monkeypatch.setattr(tg.config, "telegram_token", "123:abc")
    llamadas = _telegram_falso(monkeypatch, {"sendMessage": [(200, {"ok": True, "result": {"message_id": 5}})]})
    ok = asyncio.run(tg.reenviar_al_grupo(N(entidad="telegram:-100123"), "va el oficio", "ana",
                                          [{"nombre": "oficio.pdf", "archivo": "chat/o.pdf"}]))
    assert ok and [m for m, _ in llamadas] == ["sendMessage"]
    assert "En Qillqa: oficio.pdf" in llamadas[0][1]["text"]


def test_ninguno_calla_toda_escritura_y_deja_contestar_botones(monkeypatch, fijar_sincronizacion):
    fijar_sincronizacion("ninguno")
    salieron = []

    async def sin_red(metodo, datos, archivos, espera):
        salieron.append(metodo)
        return 200, {"ok": True}
    monkeypatch.setattr(tg, "_mandar_sin_pausa", sin_red)
    codigo, cuerpo = asyncio.run(tg._mandar("sendMessage", {"text": "x"}))
    assert codigo == 0 and "sin sincronización" in cuerpo["description"] and salieron == []
    asyncio.run(tg._mandar("answerCallbackQuery", {"callback_query_id": "1"}))
    assert salieron == ["answerCallbackQuery"]


def test_sin_salida_los_temas_del_grupo_no_se_tocan(fijar_sincronizacion):
    fijar_sincronizacion("entrada", False)
    assert asyncio.run(tg.sincronizar_temas()) == 0


# --- la entrada ------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("sentido", ["ninguno", "salida"])
def test_sin_entrada_nada_del_grupo_entra(monkeypatch, fijar_sincronizacion, sentido):
    fijar_sincronizacion(sentido, True)
    tocados = []

    async def no(*a, **k):
        tocados.append(a)
    for nombre in ("_procesar", "editado_en_telegram", "reaccionado"):
        monkeypatch.setattr(tg, nombre, no)
    contestados = []

    async def contestar(consulta, texto="", alerta=False):
        contestados.append(texto)
    monkeypatch.setattr(tg, "_contestar", contestar)
    for u in ({"message": {"text": "hola"}}, {"edited_message": {"text": "x"}}, {"message_reaction": {}}):
        asyncio.run(tg._atender(None, u, None))
    asyncio.run(tg._atender(None, {"callback_query": {"id": "9", "data": "op:1"}}, None))
    assert tocados == [] and contestados and "apagada" in contestados[0]


def test_solo_mensajes_el_archivo_de_telegram_no_baja(monkeypatch, tmp_path, fijar_sincronizacion):
    fijar_sincronizacion("ambos", False)
    bajadas = []

    async def descargar(*a):
        bajadas.append(a)
    mensaje = {"message_id": 8, "from": {"id": 111, "first_name": "Ana"}, "caption": "/registrar",
               "document": {"file_id": "D", "file_name": "informe.pdf", "file_size": 8}}
    hechos, _atendidos, enviados = _procesar_en_tema(monkeypatch, tmp_path, "recibidos", mensaje)
    assert "archivo" not in hechos                     # no se registró nada en la Mesa de Partes
    assert any(tg.SIN_ARCHIVOS in d.get("text", "") for _m, d in enviados)   # y se le dice por qué


def test_solo_mensajes_un_archivo_suelto_entra_nombrado_sin_avisar(monkeypatch, tmp_path, fijar_sincronizacion):
    fijar_sincronizacion("ambos", False)
    mensaje = {"message_id": 8, "from": {"id": 111, "first_name": "Ana"},
               "photo": [{"file_id": "P", "file_unique_id": "U", "file_size": 8}]}
    hechos, _atendidos, enviados = _procesar_en_tema(monkeypatch, tmp_path, "general", mensaje)
    assert "archivo" not in hechos and not enviados    # sin /registrar ni /mediateca no se insiste en el grupo


# --- lo que el bot subió no vuelve a bajar -------------------------------------------------------------------------

def test_unicos_de_lo_subido_y_de_lo_que_llega():
    subido = {"photo": [{"file_id": "a", "file_unique_id": "U1"}, {"file_id": "b", "file_unique_id": "U2"}],
              "document": {"file_id": "c", "file_unique_id": "U3"}}
    assert tg.unicos_subidos(subido) == ["U1", "U2", "U3"]
    assert tg.unico_de({"document": {"file_id": "X", "file_unique_id": "UX"}}, "X") == "UX"
    assert tg.unico_de({"photo": [{"file_id": "p1", "file_unique_id": "P1"}, {"file_id": "p2", "file_unique_id": "P2"}]}, "p2") == "P2"
    assert tg.unico_de({"document": {"file_id": "X"}}, "Y") == ""
    assert list(tg.recortar_propios({str(i): "r" for i in range(5)}, 3)) == ["2", "3", "4"]


def test_lo_que_subio_el_bot_vuelve_enlazado_sin_descargarse(monkeypatch, tmp_path):
    from rimay import chat as svc
    from rimay import config as cfg

    monkeypatch.setattr(cfg.config, "rimay_dir", str(tmp_path / "raiz"))
    original = tmp_path / "REC202600001.pdf"
    original.write_bytes(b"%PDF-1.4 original")
    asyncio.run(tg.anotar_propio({"message_id": 1, "document": {"file_id": "F", "file_unique_id": "UQ"}}, original))

    async def descargar(*_a):
        raise AssertionError("no debía bajar de Telegram")
    monkeypatch.setattr(tg, "_descargar", descargar)
    hecho = asyncio.run(tg._al_chat(None, {"document": {"file_id": "F2", "file_unique_id": "UQ"}}, "F2", "REC202600001.pdf"))
    assert hecho is not None
    rel, _sha, tam = hecho
    destino = svc.ruta_archivo(rel)
    assert destino.read_bytes() == original.read_bytes() and tam == original.stat().st_size
    assert destino.stat().st_ino == original.stat().st_ino   # el mismo archivo: no ocupa disco
    assert Path(rel).parts[0] == "chat"


def test_el_contrato_ofrece_la_sincronizacion(monkeypatch):
    from rimay import contrato

    assert "bot_sincronizacion" in dir(contrato.CONVERSACIONES_V1)
    guardado = {}

    async def leer(forzar=False):
        return cb.limpio({})

    async def guardar(valor):
        guardado.update(valor)
        return cb.limpio(valor)
    monkeypatch.setattr(cb, "leer", leer)
    monkeypatch.setattr(cb, "guardar", guardar)
    s = asyncio.run(contrato.bot_sincronizacion("salida", True, "edison"))
    assert s["sentido"] == "salida" and s["archivos"] is True and s["por"] == "edison"
    with pytest.raises(ValueError):
        asyncio.run(contrato.bot_sincronizacion("arriba", False, "edison"))


def test_lo_pegado_y_reconocido_no_sale_tal_cual():
    # 2026-11-23 (Edison: «reenviar solo lo escrito por las personas, no lo automático»): el bloque de un prompt, al
    # registrarse, ya sale como aviso del sistema en su tema; tal cual, el grupo lo veía dos veces.
    assert cb.sale_lo_escrito(False, {}) is True
    assert cb.sale_lo_escrito(True, {}) is False
    assert cb.sale_lo_escrito(True, cb.con_sincronizacion({}, "salida", False, "edison", pegados=True)) is True
