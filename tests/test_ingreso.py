"""Quién abrió la Mini App: la firma del `initData` de Telegram (2026-12-09, rimay/ingreso.py).

Todo es puro: se arma un `initData` firmado con un token de juguete y se comprueba qué acepta y qué no.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from urllib.parse import urlencode

from rimay import ingreso

TOKEN = "123456:token-de-juguete"
AHORA = 1_765_000_000


def _firmar(campos: dict, token: str = TOKEN, fuera: tuple = ("hash",)) -> str:
    """Un `initData` como el que manda Telegram: los campos más su `hash`."""
    cadena = "\n".join(f"{c}={v}" for c, v in sorted(campos.items()) if c not in fuera)
    firma = hmac.new(ingreso.clave_secreta(token), cadena.encode(), hashlib.sha256).hexdigest()
    return urlencode({**campos, "hash": firma})


def _campos(**extra) -> dict:
    base = {"auth_date": str(AHORA), "query_id": "AAA",
            "user": json.dumps({"id": 987654321, "first_name": "Ana", "last_name": "Quispe", "username": "anaq"})}
    base.update(extra)
    return base


def test_un_initdata_firmado_se_lee():
    d = ingreso.leer(_firmar(_campos()), TOKEN, AHORA)
    assert d is not None
    assert d["telegram_id"] == "987654321" and d["nombre"] == "Ana Quispe" and d["usuario_telegram"] == "anaq"


def test_el_destino_viaja_dentro_de_lo_firmado():
    """`?startapp=entrada_32` del enlace directo llega como `start_param`, ya autenticado."""
    d = ingreso.leer(_firmar(_campos(start_param="entrada_32")), TOKEN, AHORA)
    assert d is not None and d["start_param"] == "entrada_32"


def test_otro_token_no_vale():
    """La firma es del bot: con el token de otro bot (o uno cambiado), no se entra."""
    assert ingreso.leer(_firmar(_campos()), "999:otro-token", AHORA) is None


def test_un_campo_cambiado_invalida_la_firma():
    """Suplantar a alguien editando el `user` rompe el hash: es el punto de todo esto."""
    datos = _firmar(_campos())
    suplantado = datos.replace("987654321", "111111111")
    assert suplantado != datos
    assert ingreso.leer(suplantado, TOKEN, AHORA) is None


def test_sin_firma_no_vale():
    assert ingreso.leer(urlencode(_campos()), TOKEN, AHORA) is None


def test_initdata_viejo_no_vale():
    """Uno copiado de un registro deja de servir al minuto."""
    datos = _firmar(_campos())
    assert ingreso.leer(datos, TOKEN, AHORA + 59) is not None
    assert ingreso.leer(datos, TOKEN, AHORA + 61) is None


def test_initdata_del_futuro_no_vale():
    """Un reloj desajustado no es una credencial; se tolera un minuto de deriva."""
    datos = _firmar(_campos())
    assert ingreso.leer(datos, TOKEN, AHORA - 30) is not None
    assert ingreso.leer(datos, TOKEN, AHORA - 120) is None


def test_la_validez_se_puede_alargar():
    datos = _firmar(_campos())
    assert ingreso.leer(datos, TOKEN, AHORA + 300, validez=600) is not None


def test_sin_token_nada_vale():
    """El bot apagado no deja entrar a nadie, aunque la cadena venga bien formada."""
    assert ingreso.leer(_firmar(_campos()), "", AHORA) is None


def test_sin_usuario_no_vale():
    """La firma puede estar bien y no decir quién es: no se emite sesión a nadie."""
    campos = {"auth_date": str(AHORA), "query_id": "AAA"}
    assert ingreso.leer(_firmar(campos), TOKEN, AHORA) is None
    assert ingreso.leer(_firmar({**campos, "user": '{"first_name": "Ana"}'}), TOKEN, AHORA) is None


def test_user_que_no_es_json_no_tumba_nada():
    assert ingreso.leer(_firmar({"auth_date": str(AHORA), "user": "{roto"}), TOKEN, AHORA) is None


def test_auth_date_que_no_es_numero_no_tumba_nada():
    assert ingreso.leer(_firmar(_campos(auth_date="ayer")), TOKEN, AHORA) is None


def test_tambien_vale_la_firma_que_excluye_signature():
    """Bot API nuevo: `signature` (la firma para terceros) no entra en este HMAC. Las dos variantes se aceptan,
    porque ambas se calculan con el mismo secreto del bot."""
    campos = _campos(signature="ed25519-de-telegram")
    assert ingreso.leer(_firmar(campos, fuera=ingreso.FUERA_DE_LA_FIRMA), TOKEN, AHORA) is not None
    assert ingreso.leer(_firmar(campos), TOKEN, AHORA) is not None


def test_initdata_vacio():
    assert ingreso.leer("", TOKEN, AHORA) is None


# --- con qué dirección se abre Qillqa desde Telegram (el enlace directo, 2026-12-09) ---------------------------


def test_sin_mini_app_declarada_se_abre_la_web_de_siempre():
    from rimay.telegram import enlace_de_entidad

    assert enlace_de_entidad("entrada:32", "https://laptop.ts.net") == "https://laptop.ts.net/ir?a=entrada:32"


def test_con_la_mini_app_declarada_se_abre_dentro_de_telegram():
    from rimay.telegram import enlace_de_entidad

    url = enlace_de_entidad("entrada:32", "https://laptop.ts.net", "qillqabot", "app")
    assert url == "https://t.me/qillqabot/app?startapp=entrada_32"


def test_falta_el_nombre_del_bot_o_de_la_app_y_se_cae_a_la_web():
    """Al arrancar, el nombre del bot puede no estar averiguado todavía: el enlace sigue sirviendo."""
    from rimay.telegram import enlace_de_entidad

    assert "t.me" not in (enlace_de_entidad("entrada:32", "https://x.ts.net", "", "app") or "")
    assert "t.me" not in (enlace_de_entidad("entrada:32", "https://x.ts.net", "qillqabot", "") or "")


def test_lo_que_no_cabe_en_un_startapp_se_abre_en_la_web():
    """Telegram solo admite letras, cifras, «_» y «-», hasta 64 caracteres."""
    from rimay.telegram import enlace_de_entidad, startapp_de

    assert startapp_de("entrada:32") == "entrada_32"
    assert startapp_de("doc:2026/128") == ""        # la barra no cabe
    assert startapp_de("x" * 70) == ""              # ni algo tan largo
    assert startapp_de("") == ""
    url = enlace_de_entidad("doc:2026/128", "https://x.ts.net", "qillqabot", "app")
    assert url is not None and url.startswith("https://x.ts.net/ir?a=")


def test_sin_entidad_no_hay_enlace():
    from rimay.telegram import enlace_de_entidad

    assert enlace_de_entidad("", "https://x.ts.net", "qillqabot", "app") is None
