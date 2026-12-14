"""rimay/ingreso.py — quién abrió la MINI APP de Qillqa dentro de Telegram (2026-12-09,
`qillqa/docs/plataforma/propuesta-mini-app-telegram.md`).

Telegram entrega a una Mini App su `initData`: una cadena de consulta con los datos de quien la abrió, firmada con
HMAC-SHA256 cuya clave se deriva del token del bot. Como el token solo lo conoce el servidor, esa firma es prueba de
identidad: nadie escribe una contraseña y Qillqa no guarda una credencial nueva.

Vive en Rimay porque el token del bot es del puente, no de Qillqa (como `telegram_activo` y `telegram`): Qillqa pide
por «conversaciones.v1» (`ingreso_telegram`) y se queda con lo suyo, emitir la sesión. Aquí no se toca la base ni la
red: todo es puro y se prueba en `tests/test_ingreso.py`.

El `hash` NO se compara con `==`: `hmac.compare_digest` no deja medir cuánto coincide por el tiempo que tarda.
"""
from __future__ import annotations

import hashlib
import hmac
import json
from urllib.parse import parse_qsl

# Un `initData` vale un minuto (2026-12-09): se canjea al abrir la Mini App, así que no necesita más, y uno copiado
# de un registro deja de servir. Qillqa lo puede alargar sin tocar código (QILLQA_TELEGRAM_SEGUNDOS_INITDATA).
SEGUNDOS_VALIDEZ = 60

# Lo que no entra en la cadena de comprobación. `hash` es la firma misma. `signature` es la firma Ed25519 que Telegram
# añadió para que un TERCERO (que no tiene el token) pueda validar; no forma parte de este HMAC. Como las dos variantes
# usan el mismo secreto, probar ambas no debilita nada y nos deja a salvo de la versión del Bot API que esté sirviendo.
FUERA_DE_LA_FIRMA = ("hash", "signature")


def cadena_de_comprobacion(pares: list[tuple[str, str]], fuera: tuple[str, ...]) -> str:
    """Los pares ordenados por clave, «clave=valor» separados por un salto de línea, sin los de `fuera` (pura)."""
    return "\n".join(f"{c}={v}" for c, v in sorted(pares) if c not in fuera)


def clave_secreta(token: str) -> bytes:
    """La clave con que Telegram firma el `initData` de este bot: HMAC («WebAppData», token) (pura)."""
    return hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()


def firma_valida(pares: list[tuple[str, str]], firma: str, token: str) -> bool:
    """Si `firma` es la de Telegram para esos pares y ese token (pura). Prueba la cadena sin `hash` y la que tampoco
    lleva `signature`: basta que una cuadre, y las dos se calculan con el mismo secreto."""
    secreto = clave_secreta(token)
    for fuera in (("hash",), FUERA_DE_LA_FIRMA):
        esperada = hmac.new(secreto, cadena_de_comprobacion(pares, fuera).encode(), hashlib.sha256).hexdigest()
        if hmac.compare_digest(esperada, firma):
            return True
    return False


def leer(init_data: str, token: str, ahora: int, validez: int = SEGUNDOS_VALIDEZ) -> dict | None:
    """Los datos de quien abrió la Mini App, o `None` si el `initData` no es de fiar (pura).

    Devuelve {telegram_id, nombre, usuario_telegram, idioma, start_param, auth_date}. `None` cuando falta la firma,
    cuando la firma no cuadra con el token, cuando `auth_date` no es un entero, cuando pasó más de `validez`
    segundos, cuando viene del futuro (más de un minuto: un reloj desajustado no es una credencial) o cuando no
    trae `user` con su `id`. Sin token, nada vale: el bot está apagado.
    """
    if not init_data or not token:
        return None
    pares = parse_qsl(init_data, keep_blank_values=True)
    campos = dict(pares)
    firma = campos.get("hash", "")
    if not firma or not firma_valida(pares, firma, token):
        return None
    try:
        emitido = int(campos.get("auth_date", ""))
    except ValueError:
        return None
    if emitido > ahora + 60 or ahora - emitido > validez:
        return None
    try:
        persona = json.loads(campos.get("user", "") or "{}")
    except json.JSONDecodeError:
        return None
    if not isinstance(persona, dict) or not persona.get("id"):
        return None
    return {
        "telegram_id": str(persona["id"]),
        "nombre": " ".join(p for p in (persona.get("first_name"), persona.get("last_name")) if p).strip(),
        "usuario_telegram": persona.get("username", "") or "",
        "idioma": persona.get("language_code", "") or "",
        # El destino viaja AQUÍ, dentro de lo firmado: `?startapp=entrada_32` del enlace directo. Por eso la Mini App
        # no necesita un «?a=» suelto en la barra de direcciones, que cualquiera podría escribir a mano.
        "start_param": campos.get("start_param", "") or "",
        "auth_date": emitido,
    }
