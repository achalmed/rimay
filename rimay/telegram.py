"""rimay/telegram.py — puente con el grupo de Telegram de la entidad durante la
transición al chat propio (2026-10-12, fase 8.7; pendiente del 2026-10-06 «bot de Telegram»).

Dos sentidos, ambos opcionales por `.env` (`TELEGRAM_TOKEN`, `TELEGRAM_CHAT`, `TELEGRAM_USUARIO`):

- **Salida**: `enviar(texto)` manda un mensaje al grupo con el Bot API (lo usa la acción
  `telegram` de una regla de `reglas_evento`: «cada recibido nuevo, al grupo»).
- **Entrada**: `bucle()` lee el grupo con `getUpdates` (long polling) y lo que circula entra al
  sistema por las puertas de siempre: un PDF, Word o imagen de documento → Recibidos (la misma
  ficha automática de `POST /api/entradas/subir`); una foto o video → la Fototeca, en el álbum
  «Grupo de Telegram» (ninguna foto suelta). Registra a nombre de la cuenta `TELEGRAM_USUARIO`
  (o del primer administrador activo). El Bot API solo baja archivos de hasta 20 MB. El puntero
  de lectura vive en sus ajustes (`rimay_ajustes.telegram_offset`): un reinicio no reprocesa lo ya leído.

Nada de la entidad aquí: el token y el chat vienen del `.env`.

2026-11-07 (la Mesa de Partes como laboratorio): con `TELEGRAM_CUENTAS` («id:usuario,…») solo los remitentes de la lista
registran y consultan, y cada documento queda a nombre de SU cuenta (quién incorporó qué); lo que entra a Recibidos lleva
la vía «telegram». Las consultas son de solo lectura: `/pendientes` (las cifras de la Mesa de Partes) y `/cui <n>` (la
ficha de un proyecto), por «recibidos.v1» (`resumen`, `caso_por_clave`).

2026-11-07 (Edison: «Telegram debe funcionar como una extensión del módulo de Chat que ya existe»): cada mensaje del grupo
entra al CHAT como un mensaje del canal `telegram:<chat>` (a nombre de la cuenta autorizada, con sus archivos guardados como
los del chat), y lo que el chat hace con un mensaje se hace también aquí: reconocer un bloque pegado y registrarlo, ofrecer
cada archivo a su puerta, registrarlo si la cuenta puede. Lo que el equipo escribe en ese canal desde Qillqa sale al grupo
(`reenviar_al_grupo`, desde `api.enviar`). /buscar busca en los chats que la cuenta ve.
Es del chat (proyecto Rimay, R2 de la fase 10.2b, 2026-10-20): lo que registra lo hace Qillqa por «registro.v1»
(`clasificar`, `de_telegram`), la cuenta con que registra sale de «identidad.v1» y Qillqa le pide enviar al grupo por
«conversaciones.v1» (`telegram`). Sin «registro.v1», el puente solo envía.
"""
from __future__ import annotations

import asyncio
import html as _html
import json
import logging
import re
import sys
import tempfile
from collections import deque
from contextvars import ContextVar
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import httpx

from rimay.config import config

log = logging.getLogger("qillqa.telegram")
MAX_BYTES = 20 * 1024 * 1024

# El token viaja DENTRO de la URL del Bot API (`/bot<token>/metodo`) y httpx registra cada petición con su URL en INFO
# (Qillqa configura el registro en INFO): sin este filtro, el token quedaría en logs/api.log cada ~20 s (2026-11-09).
_TOKEN_EN_URL = re.compile(r"bot\d+:[A-Za-z0-9_-]+")


def ocultar_token(texto: str) -> str:
    """El texto con cualquier token del Bot API tapado (puro)."""
    return _TOKEN_EN_URL.sub("bot<token>", texto or "")


class _FiltroToken(logging.Filter):
    def filter(self, registro: logging.LogRecord) -> bool:
        mensaje = registro.getMessage()
        if _TOKEN_EN_URL.search(mensaje):
            registro.msg, registro.args = ocultar_token(mensaje), ()
        return True


def proteger_registro() -> None:
    """Pone el filtro en los registradores por donde pasa una URL del Bot API (idempotente)."""
    for nombre in ("httpx", "httpcore", log.name):
        registrador = logging.getLogger(nombre)
        if not any(isinstance(f, _FiltroToken) for f in registrador.filters):
            registrador.addFilter(_FiltroToken())


proteger_registro()


def activo() -> bool:
    """¿Puede ENVIAR? Basta el token (la salida dice a qué chat). Para LEER el grupo hace falta además TELEGRAM_CHAT."""
    return bool(config.telegram_token)


def lee_el_grupo() -> bool:
    """¿Arranca la entrada? Token y grupo: sin TELEGRAM_CHAT el bot leería cualquier chat, también los privados (2026-11-09)."""
    return bool(config.telegram_token and config.telegram_chat)


def _api(metodo: str) -> str:
    return f"https://api.telegram.org/bot{config.telegram_token}/{metodo}"


def _registro():
    from tiqsi.modulo import opcional

    return opcional("registro.v1")


def clasificar(nombre: str, como_foto: bool) -> str:
    r = _registro()
    return r.clasificar(nombre, como_foto) if r is not None else ""


# El tema de Telegram del mensaje que se está atendiendo (2026-11-09): las respuestas del bot caen en el mismo tema.
_HILO_ACTUAL: ContextVar[int | None] = ContextVar("telegram_hilo", default=None)
_DEL_CONTEXTO = object()


async def _mandar(metodo: str, datos: dict, archivos: dict | None = None, espera: int = 15) -> tuple[int, dict]:
    """Una llamada al Bot API → (código, cuerpo). Un 429 (demasiados mensajes) espera lo que Telegram pide y reintenta
    una vez. Nunca lanza: un fallo de red es (0, {description}). Con el bot en pausa (`control_bot`, el modo silencio del
    centro de control de Qillqa, 2026-11-14), lo que escribe en el grupo no sale: (0, {description: «bot en pausa»})."""
    from rimay import control_bot

    await control_bot.leer()
    if control_bot.callado() and control_bot.escribe(metodo):
        # La pausa, o la sincronización en «ninguno» (2026-11-21): el bot no escribe nada en el grupo.
        return 0, {"description": "bot en pausa" if control_bot.pausado() else "sin sincronización con Telegram"}
    codigo, cuerpo = await _mandar_sin_pausa(metodo, datos, archivos, espera)
    control_bot.anotar(metodo, codigo, str(cuerpo.get("description") or ""))
    return codigo, cuerpo


async def _mandar_sin_pausa(metodo: str, datos: dict, archivos: dict | None, espera: int) -> tuple[int, dict]:
    for intento in (1, 2):
        try:
            async with httpx.AsyncClient(timeout=espera) as cliente:
                r = await cliente.post(_api(metodo), data=datos, files=archivos)
            try:
                cuerpo = r.json() or {}
            except ValueError:
                cuerpo = {}
            if r.status_code == 429 and intento == 1:
                await asyncio.sleep(min(int((cuerpo.get("parameters") or {}).get("retry_after") or 5), 60))
                continue
            return r.status_code, cuerpo
        except httpx.HTTPError as e:
            return 0, {"description": ocultar_token(str(e)) or type(e).__name__}
    return 429, {}


async def enviar(texto: str, chat: str | None = None, responder_a: int | None = None, html: bool = False,
                 tema=_DEL_CONTEXTO, botones: dict | None = None) -> bool:
    """Un mensaje al grupo (o a `chat`). Falso si no hay token o Telegram no lo aceptó. Con `html`, el texto lleva el
    marcado HTML del Bot API (<b>, <i>). `tema`: el tema de Telegram (message_thread_id); por omisión, el del mensaje que
    se está atendiendo. `botones`: un reply_markup (el «Abrir en Qillqa»)."""
    return (await _enviar_detalle(texto, chat, responder_a, html, tema, botones))[0] == 200


async def _enviar_detalle(texto, chat=None, responder_a=None, html=False, tema=_DEL_CONTEXTO, botones=None,
                          vista_previa: bool = False, citar: int | None = None) -> tuple[int, dict]:
    """`vista_previa` (2026-11-14): Telegram muestra la del primer enlace del texto (la noticia que se comparte, cuyo enlace va
    al final del aviso); por omisión, sin vista previa."""
    if not activo() or not (chat or config.telegram_chat):
        return 0, {"description": "sin token o sin grupo"}
    datos = {"chat_id": chat or config.telegram_chat, "text": texto[:4000], "disable_web_page_preview": not vista_previa}
    if html:
        datos["parse_mode"] = "HTML"
    # 2026-11-10 (Edison): el bot no cita el mensaje al que contesta (ni la orden, ni el botón pulsado, ni un archivo):
    # la cita ocupa espacio y se ve mal. La respuesta va suelta en el mismo tema; `responder_a` se acepta y se ignora.
    hilo = _HILO_ACTUAL.get() if tema is _DEL_CONTEXTO else tema
    if hilo:
        datos["message_thread_id"] = hilo
    if botones:
        datos["reply_markup"] = json.dumps(botones)
    # `citar` (2026-11-15) sí cita: lo pidió una persona al volver a enviar un aviso («responder a un mensaje anterior»). Si el
    # mensaje ya no está en el grupo, sale igual, sin cita.
    if citar:
        datos["reply_parameters"] = json.dumps({"message_id": int(citar), "allow_sending_without_reply": True})
    codigo, cuerpo = await _mandar("sendMessage", datos)
    if codigo != 200:
        log.warning("Telegram no aceptó el mensaje (%s): %s", codigo, cuerpo.get("description") or "sin detalle")
    return codigo, cuerpo


async def _descargar(cliente: httpx.AsyncClient, file_id: str, nombre: str) -> Path | None:
    r = await cliente.get(_api("getFile"), params={"file_id": file_id})
    datos = r.json() if r.status_code == 200 else {}
    ruta = (datos.get("result") or {}).get("file_path")
    tam = int((datos.get("result") or {}).get("file_size") or 0)
    if not ruta or tam > MAX_BYTES:
        return None
    destino = Path(tempfile.mkdtemp(prefix="qillqa-telegram-")) / Path(nombre).name
    async with cliente.stream("GET", f"https://api.telegram.org/file/bot{config.telegram_token}/{ruta}") as resp:
        if resp.status_code != 200:
            return None
        with destino.open("wb") as fh:
            async for trozo in resp.aiter_bytes():
                fh.write(trozo)
    return destino


# LO QUE EL BOT SUBIÓ NO VUELVE A BAJAR (2026-11-21, Edison: el PDF de un recibido salía a Telegram y volvía al chat,
# ocupando el doble). Telegram da a cada archivo un `file_unique_id` que es el mismo en toda copia, reenvío o respuesta;
# el de cada archivo que sube el bot se anota con su ruta local (`rimay_ajustes.telegram_propios`, los últimos
# `MAX_PROPIOS`). Si ese archivo vuelve (alguien responde /registrar al PDF del aviso, o lo reenvía), entra al chat como
# enlace duro de su original (`chat.copiar_archivo`, sin ocupar disco), no como una descarga nueva.
CLAVE_PROPIOS = "telegram_propios"
MAX_PROPIOS = 2000
_PROPIOS: dict[str, str] = {}
_PROPIOS_LEIDOS = {"hecho": False}


def unico_de(mensaje: dict, file_id: str) -> str:
    """El `file_unique_id` del archivo `file_id` de un mensaje de Telegram (puro), o ""."""
    candidatos = [*(mensaje.get("photo") or [])]
    for clave in ("document", "video", "audio", "voice", "video_note", "animation"):
        if mensaje.get(clave):
            candidatos.append(mensaje[clave])
    return next((str(c.get("file_unique_id") or "") for c in candidatos if c.get("file_id") == file_id), "")


def unicos_subidos(resultado: dict) -> list[str]:
    """Los `file_unique_id` de lo que Telegram guardó al subir (puro): todos los tamaños de una foto, el documento o el
    video. Una foto vuelve en cualquiera de sus tamaños, así que se anotan todos."""
    salida = [str(p.get("file_unique_id")) for p in resultado.get("photo") or [] if p.get("file_unique_id")]
    for clave in ("document", "video", "animation"):
        if (resultado.get(clave) or {}).get("file_unique_id"):
            salida.append(str(resultado[clave]["file_unique_id"]))
    return salida


def recortar_propios(propios: dict[str, str], maximo: int = MAX_PROPIOS) -> dict[str, str]:
    """Los últimos `maximo` (puro: el orden de inserción es el de llegada)."""
    return dict(list(propios.items())[-maximo:]) if len(propios) > maximo else dict(propios)


async def _leer_propios() -> dict[str, str]:
    if not _PROPIOS_LEIDOS["hecho"]:
        try:
            from rimay.db import SesionRimay
            from rimay.modelos import AjusteRimay

            async with SesionRimay() as sesion:
                fila = await sesion.get(AjusteRimay, CLAVE_PROPIOS)
            _PROPIOS.update({str(k): str(v) for k, v in dict((fila.valor if fila else None) or {}).items()})
            _PROPIOS_LEIDOS["hecho"] = True
        except Exception:  # noqa: BLE001 — sin la base (pruebas), lo de este proceso
            pass
    return _PROPIOS


async def anotar_propio(resultado: dict, ruta) -> None:
    """Anota lo que el bot acaba de subir (`resultado` del Bot API) con su ruta local. Nunca falla."""
    unicos = unicos_subidos(resultado or {})
    if not unicos or not ruta:
        return
    propios = await _leer_propios()
    for u in unicos:
        propios.pop(u, None)
        propios[u] = str(ruta)
    vigentes = recortar_propios(propios)
    propios.clear()
    propios.update(vigentes)
    await _guardar_propios(vigentes)


async def _guardar_propios(vigentes: dict[str, str]) -> None:
    try:
        from rimay.db import SesionRimay
        from rimay.modelos import AjusteRimay

        async with SesionRimay() as sesion:
            fila = await sesion.get(AjusteRimay, CLAVE_PROPIOS)
            if fila:
                fila.valor = dict(vigentes)
            else:
                sesion.add(AjusteRimay(clave=CLAVE_PROPIOS, valor=dict(vigentes)))
            await sesion.commit()
    except Exception:  # noqa: BLE001 — si no se pudo anotar, a lo sumo se baja otra vez (como antes)
        log.debug("Telegram: no se pudo anotar lo subido.", exc_info=True)


async def _al_chat(cliente: httpx.AsyncClient, mensaje: dict, file_id: str, nombre: str) -> tuple[str, str, int] | None:
    """Un archivo del grupo, guardado como los del chat → (ruta relativa, sha256, bytes) o None si no se pudo. Si es uno
    que el bot subió y su original sigue en el disco, se enlaza (sin descargar ni ocupar disco); si no, se baja."""
    from rimay import chat as svc

    unico = unico_de(mensaje, file_id)
    original = (await _leer_propios()).get(unico) if unico else None
    if original and Path(original).is_file():
        hecho = svc.copiar_archivo(original, nombre)
        if hecho is not None:
            log.info("Telegram: %s es un archivo que subió el bot; entra al chat enlazado a su original.", Path(nombre).name)
            return hecho
    ruta = await _descargar(cliente, file_id, nombre)
    return svc.guardar_archivo(ruta, nombre) if ruta is not None else None


def cuentas_autorizadas(texto: str) -> dict[str, str]:
    """«123456789:ana, 987654321:luis» → {"123456789": "ana", …} (puro). Lo que no tiene la forma id:usuario se ignora."""
    salida = {}
    for parte in (texto or "").split(","):
        tid, _, usuario = parte.strip().partition(":")
        if tid.strip().lstrip("-").isdigit() and usuario.strip():
            salida[tid.strip()] = usuario.strip()
    return salida


def citas_por_tema(texto: str) -> dict[str, list[tuple[str, str]]]:
    """«borradores:ana|Ana, documentos-listos:luis|Luis» → {"borradores": [("ana", "Ana")], …} (puro). Sin «|Nombre», el
    usuario es el nombre visible; lo que no tiene la forma clave:usuario se ignora."""
    salida: dict[str, list[tuple[str, str]]] = {}
    for parte in (texto or "").split(","):
        clave, _, quien_ = parte.strip().partition(":")
        usuario, _, nombre = quien_.strip().partition("|")
        if clave.strip() and usuario.strip():
            salida.setdefault(clave.strip(), []).append((usuario.strip(), nombre.strip() or usuario.strip()))
    return salida


def linea_de_citas(clave_tema: str, citar: str, cuentas: str) -> str:
    """La línea que cita en Telegram a quien atiende ese tema (pura): un enlace tg://user por persona, que Telegram
    notifica aunque no tenga @usuario. Solo cita a quien está en TELEGRAM_CUENTAS; si nadie, ""."""
    por_usuario = {u: tid for tid, u in cuentas_autorizadas(cuentas).items()}
    enlaces = [f'<a href="tg://user?id={por_usuario[u]}">{_html.escape(n, quote=False)}</a>'
               for u, n in citas_por_tema(citar).get(clave_tema or "", []) if u in por_usuario]
    return ("👤 " + ", ".join(enlaces)) if enlaces else ""


def quien(remitente_id: str, mapa: dict[str, str]) -> tuple[bool, str | None]:
    """(¿puede registrar y consultar?, el usuario de Qillqa a cuyo nombre queda) para un remitente (puro). Sin lista de
    autorizados vale el grupo entero, a nombre de la cuenta del puente (None); con lista, solo los que están en ella."""
    if not mapa:
        return True, None
    usuario = mapa.get(str(remitente_id))
    return usuario is not None, usuario


# Las órdenes del bot, la bienvenida y la ayuda viven en `rimay/ordenes.py` y `rimay/ordenes_modulos.py` (2026-11-09: una
# por consulta de cada módulo de Qillqa); el menú «/» de Telegram sale de allí.


async def registrar_ordenes() -> bool:
    """El menú «/» del bot en Telegram, en español (setMyCommands): el completo para el chat privado con el bot (alcance
    por defecto) y el corto de `ordenes.menu_grupo()` para el grupo (alcance de ese chat, que manda sobre el otro).
    Falso si Telegram no aceptó alguno; no detiene nada."""
    if not activo():
        return False
    import json

    try:
        async with httpx.AsyncClient(timeout=15) as cliente:
            from rimay import ordenes, ordenes_extra

            ordenes_extra.cargar()   # las de cada módulo y las de cada grupo de `rimay/ordenes_extra/`
            menus = (("completo", ordenes.menu(), None),
                     ("del grupo", ordenes.menu_grupo(), {"type": "chat", "chat_id": config.telegram_chat}))
            bien = True
            for nombre, lista, alcance in menus:
                datos = {"commands": json.dumps(lista, ensure_ascii=False)}
                if alcance:
                    datos["scope"] = json.dumps(alcance)
                r = await cliente.post(_api("setMyCommands"), data=datos)
                if r.status_code != 200:
                    bien = False
                    log.warning("Telegram no aceptó el menú %s de órdenes (%s): %s", nombre, r.status_code, descripcion(r) or "sin detalle")
        return bien
    except httpx.HTTPError as e:
        log.warning("Telegram: no se pudo registrar el menú de órdenes: %s", ocultar_token(str(e)) or type(e).__name__)
        return False


def enlace_de_la_mini_app(bot: str, app: str) -> str:
    """El enlace que abre la Mini App por su pantalla de inicio (puro): `t.me/<bot>/<app>`, el de «Abrir en Qillqa» sin
    `startapp`. Vacío sin bot o sin Mini App declarada."""
    return f"https://t.me/{bot}/{app}" if bot and app else ""


def boton_de_menu(bot: str, app: str) -> dict | None:
    """El botón que Telegram pone JUNTO AL CAMPO DE TEXTO, a la izquierda (puro): abre la Mini App por su propio enlace
    `t.me/<bot>/<app>`, el mismo de «Abrir en Qillqa», así que no hay otra dirección que mantener. None sin Mini App
    declarada. No es un botón de mensaje (2026-11-10 y 2026-12-07 siguen en pie): es del chat, y Telegram solo lo ofrece
    en el CHAT PRIVADO con el bot; en un grupo ese sitio no lo ocupa ningún bot (Bot API, `setChatMenuButton`)."""
    enlace = enlace_de_la_mini_app(bot, app)
    return {"type": "web_app", "text": "Qillqa", "web_app": {"url": enlace}} if enlace else None


async def poner_boton_de_menu() -> bool:
    """Deja el botón de menú del chat privado como dice `TELEGRAM_MINI_APP` (2026-12-09, Edison al probar la Mini App:
    «el botón debe estar aquí, el botón de inicio»). Declarada: el botón «Qillqa», que la abre. Sin declarar: si quedó
    un botón de Mini App de antes, vuelve al menú «/» de siempre, y si no, no se toca nada. Verdadero si el botón quedó
    como corresponde; nunca lanza ni detiene el arranque."""
    if not activo():
        return False
    import json

    app = config.telegram_mini_app.strip()
    boton = boton_de_menu(await _nombre_del_bot(), app) if app else None   # sin Mini App no hace falta el getMe
    if boton is None:
        codigo, cuerpo = await _mandar_sin_pausa("getChatMenuButton", {}, None, 15)
        if codigo != 200 or (cuerpo.get("result") or {}).get("type") != "web_app":
            return codigo == 200
        codigo, cuerpo = await _mandar_sin_pausa("setChatMenuButton", {}, None, 15)   # sin botón: el de por defecto
        if codigo == 200:
            log.info("Telegram: el chat privado con el bot volvió al menú de órdenes (ya no hay Mini App declarada).")
    else:
        codigo, cuerpo = await _mandar_sin_pausa("setChatMenuButton", {"menu_button": json.dumps(boton)}, None, 15)
        if codigo == 200:
            log.info("Telegram: el chat privado con el bot tiene el botón «Qillqa», que abre la Mini App.")
    if codigo != 200:
        log.warning("Telegram no aceptó el botón de menú (%s): %s", codigo, cuerpo.get("description") or "sin detalle")
    return codigo == 200


# --- el acceso anclado (2026-12-09, Edison: «Sí, ancla el mensaje») -------------------------------------------------
# En un GRUPO Telegram no da botón de menú a ningún bot: la entrada fija a la Mini App es un mensaje ANCLADO en el
# General, con el enlace escrito (sin botón de mensaje: 2026-11-10 y 2026-12-07 siguen en pie). Lo gobierna la misma
# variable que el botón del chat privado, `TELEGRAM_MINI_APP`: declarada, el mensaje está; retirada, se quita.
CLAVE_ACCESO = "telegram_acceso"
ACCESO_RETIRADO = "Qillqa ya no se abre desde este mensaje."


def texto_del_acceso(enlace: str) -> str:
    """El mensaje anclado, en el HTML del Bot API (puro). La primera línea es la que Telegram enseña en la barra de lo
    anclado; el enlace lleva su vista previa, que es de Telegram y trae con qué abrir la Mini App de un toque."""
    return f'<b>Qillqa en Telegram</b>\nSe abre aquí mismo, sin contraseña: <a href="{enlace}">Abrir Qillqa</a>'


def _dice(cuerpo: dict, frase: str) -> bool:
    return frase in str(cuerpo.get("description") or "").lower()


async def _leer_acceso(sesion) -> int | None:
    """El id del mensaje anclado que el puente publicó en el grupo configurado; None si no hay o era de otro grupo."""
    from rimay.modelos import AjusteRimay

    fila = await sesion.get(AjusteRimay, CLAVE_ACCESO)
    valor = dict(fila.valor or {}) if fila else {}
    return int(valor["mensaje"]) if valor.get("mensaje") and valor.get("chat") == str(config.telegram_chat) else None


async def _guardar_acceso(sesion, mensaje: int | None) -> None:
    from rimay.modelos import AjusteRimay

    valor = {"chat": str(config.telegram_chat), "mensaje": int(mensaje)} if mensaje else {}
    fila = await sesion.get(AjusteRimay, CLAVE_ACCESO)
    if fila:
        fila.valor = valor
    else:
        sesion.add(AjusteRimay(clave=CLAVE_ACCESO, valor=valor))
    await sesion.commit()


async def _retirar_acceso(mensaje: int) -> bool:
    """Quita del grupo el mensaje anclado: lo desancla y lo borra; si Telegram ya no deja borrarlo, queda desanclado y
    reducido a una línea que no promete nada. Verdadero si ya no ofrece el enlace."""
    await _mandar("unpinChatMessage", {"chat_id": config.telegram_chat, "message_id": mensaje})
    codigo, cuerpo = await _mandar("deleteMessage", {"chat_id": config.telegram_chat, "message_id": mensaje})
    if codigo == 200 or _dice(cuerpo, "not found"):
        return True
    codigo, cuerpo = await _mandar("editMessageText", {"chat_id": config.telegram_chat, "message_id": mensaje,
                                                       "text": ACCESO_RETIRADO, "disable_web_page_preview": True})
    return codigo == 200 or _dice(cuerpo, "not modified") or _dice(cuerpo, "not found")


async def anclar_acceso() -> bool:
    """Deja el mensaje anclado del grupo como dice `TELEGRAM_MINI_APP`. Declarada: lo publica en el General y lo ancla
    sin notificar, UNA vez; en cada arranque solo comprueba que siga ahí y con el texto de hoy (un `editMessageText`: si
    nada cambió Telegram responde «not modified» y no pasa nada), y lo vuelve a publicar si alguien lo borró. Si alguien
    lo DESANCLÓ, así se queda: anclarlo otra vez metería un «fijó un mensaje» en el grupo a cada reinicio, y quien lo
    quitó manda. Sin declarar: si el puente publicó uno, lo retira; si no, no llama a Telegram. Con el bot en pausa no
    decide nada. Verdadero si quedó como corresponde; nunca lanza ni detiene el arranque."""
    if not activo() or not config.telegram_chat:
        return False
    from rimay.db import SesionRimay

    chat = config.telegram_chat
    app = config.telegram_mini_app.strip()
    async with SesionRimay() as sesion:
        mensaje = await _leer_acceso(sesion)
        if not app:
            if mensaje is None:
                return True
            if not await _retirar_acceso(mensaje):
                return False
            await _guardar_acceso(sesion, None)
            log.info("Telegram: se retiró del grupo el mensaje anclado de Qillqa (ya no hay Mini App declarada).")
            return True
        enlace = enlace_de_la_mini_app(await _nombre_del_bot(), app)
        if not enlace:
            return False
        texto = texto_del_acceso(enlace)
        if mensaje is not None:
            codigo, cuerpo = await _mandar("editMessageText", {"chat_id": chat, "message_id": mensaje, "text": texto,
                                                               "parse_mode": "HTML", "disable_web_page_preview": False})
            if codigo == 200 or _dice(cuerpo, "not modified"):
                return True
            if not _dice(cuerpo, "not found"):   # la pausa, la red o un permiso: no se publica otro encima
                log.warning("Telegram no dejó revisar el mensaje anclado de Qillqa (%s): %s", codigo,
                            cuerpo.get("description") or "sin detalle")
                return False
        codigo, cuerpo = await _enviar_detalle(texto, html=True, tema=None, vista_previa=True)
        nuevo = (cuerpo.get("result") or {}).get("message_id") if codigo == 200 else None
        if not nuevo:
            return False
        await _guardar_acceso(sesion, nuevo)   # antes de anclar: si el anclado falla, no se publica otro en el siguiente arranque
        codigo, cuerpo = await _mandar("pinChatMessage", {"chat_id": chat, "message_id": nuevo, "disable_notification": True})
        if codigo != 200:
            log.warning("Telegram publicó el acceso a Qillqa pero no lo ancló (%s): %s. Puede anclarlo a mano quien administra.",
                        codigo, cuerpo.get("description") or "sin detalle")
            return False
        log.info("Telegram: el grupo tiene anclado el mensaje que abre Qillqa.")
        return True


async def _usuario_por_nombre(usuario: str) -> int | None:
    from tiqsi.modulo import opcional

    identidad = opcional("identidad.v1")
    cuentas = [c for c in (await identidad.cuentas() if identidad is not None else []) if c["activo"]]
    return next((c["id"] for c in cuentas if c["usuario"] == usuario), None)


# Las respuestas del asistente que siguen a la vista (2026-11-10): contestar a una de ellas es hablarle a él. Vive en la
# memoria del proceso: tras un reinicio se le habla con «bot,» o con una orden.
_DEL_ASISTENTE: deque[int] = deque(maxlen=400)
_NOMBRE_BOT: dict[str, str] = {}


def _clave_del_bot() -> str:
    return (config.telegram_token or "").partition(":")[0]


def nombre_del_bot() -> str:
    """El usuario del bot en Telegram (sin «@») si ya se averiguó; no llama a Telegram."""
    return _NOMBRE_BOT.get(_clave_del_bot(), "")


async def _nombre_del_bot() -> str:
    """El usuario del bot (getMe, una vez por proceso): para reconocer un mensaje que empieza con «@bot»."""
    clave = _clave_del_bot()
    if clave and clave not in _NOMBRE_BOT:
        codigo, cuerpo = await _mandar("getMe", {})
        if codigo == 200:
            _NOMBRE_BOT[clave] = str((cuerpo.get("result") or {}).get("username") or "")
    return _NOMBRE_BOT.get(clave, "")


def contesta_al_asistente(mensaje: dict | None) -> bool:
    """¿El mensaje contesta a una respuesta del asistente? (puro). En un grupo con temas, todo mensaje de un tema «responde»
    al mensaje de servicio que creó el tema: eso no cuenta; un aviso del sistema, tampoco (contestarle es conversar)."""
    r = (mensaje or {}).get("reply_to_message") or {}
    if not r or r.get("forum_topic_created") or r.get("message_id") == (mensaje or {}).get("message_thread_id"):
        return False
    return bool((r.get("from") or {}).get("is_bot")) and r.get("message_id") in _DEL_ASISTENTE


def _situar(ctx, canal) -> None:
    """El lugar de la conversación en el contexto de una orden: su canal, su tema y su sección."""
    if canal is None:
        return
    ctx.canal_id = getattr(canal, "id", None)
    ctx.tema = (getattr(canal, "clave", "") or "") if getattr(canal, "clase", "") == "tema" else ""
    ctx.seccion = seccion_de(canal) or ""


def _identificar(ctx, cuenta: str | None, autor) -> None:
    ctx.cuenta = cuenta
    if autor is not None:
        ctx.usuario_id, ctx.rol = autor.id, autor.rol or ""


NO_AUTORIZADO = "Este número de Telegram no está habilitado para consultar Qillqa."


async def _comando(texto: str, autorizado: bool, chat_id: str, mensaje_id, cuenta: str | None = None, *,
                   canal=None, hilo: int | None = None, mensaje: dict | None = None, sesion=None) -> bool:
    """Lo que es para el asistente (2026-11-10: el motor de `rimay/ordenes.py`, el mismo de la web): una orden «/» o, en
    el tema Consultas o dirigida a él («bot, …», contestando a una respuesta suya), una frase. Responde según el tema
    (`canal`) y la cuenta de quien pregunta, en HTML, en varios mensajes si es largo, con sus botones y sus archivos.
    → si se atendió: entonces el mensaje no entra al chat."""
    from rimay import herramientas, ordenes, ordenes_extra, ordenes_formato as fmt

    ordenes_extra.cargar()
    t = (texto or "").strip()
    if not t:
        return False
    es_orden = t.startswith("/")
    if es_orden and ordenes.buscar_orden(t.partition(" ")[0]) is None:
        return False
    if not es_orden and ((canal is not None and herramientas.es_tema(canal)) or (mensaje and adjuntos_de(mensaje))):
        return False   # en un tema de Herramientas es para la herramienta; con un archivo, es un mensaje del chat
    if es_orden and canal is not None and herramientas.es_tema(canal) and mensaje and adjuntos_de(mensaje):
        # Un archivo con la leyenda «/pdf_comprimir» en un tema de Tools (2026-11-10): el archivo entra al tema y la
        # herramienta lee la leyenda (entiende «/pdf_comprimir a 2 MB»), como en la web; si no, la orden correría sobre
        # el pedido anterior de la persona.
        return False
    responde = contesta_al_asistente(mensaje)
    # El mensaje del asistente al que contesta: si pedía los datos de una orden (formulario guiado), esto los trae.
    responde_a = ((mensaje or {}).get("reply_to_message") or {}).get("message_id") if responde else None
    usuario_bot = await _nombre_del_bot() if t.startswith("@") else nombre_del_bot()
    # La cuenta ya se sabe (TELEGRAM_CUENTAS): sirve para reconocer a quien contesta su propio formulario.
    ctx = ordenes.Contexto(origen="telegram", base=(config.qillqa_url_publica or "").rstrip("/"),
                           cuenta=cuenta if autorizado else None)
    _situar(ctx, canal)
    if not es_orden and not ordenes.es_para_el_motor(t, ctx, responde_al_bot=responde, usuario_bot=usuario_bot,
                                                     responde_a=responde_a):
        return False
    if not autorizado:
        await enviar(fmt.armar("🔒 <b>Consulta no autorizada</b>",
                               f"{NO_AUTORIZADO} Pida al administrador que lo vincule a su cuenta."),
                     chat_id, responder_a=mensaje_id, html=True)
        return True
    if canal is None and not hilo and sesion is not None:
        try:   # el General del grupo es el General de Qillqa
            if await es_foro():
                from rimay import chat as svc

                _situar(ctx, await svc.canal_por_clave(sesion, "general"))
        except Exception:  # noqa: BLE001 — sin el lugar, la orden responde igual
            log.exception("Telegram: no se pudo situar una orden en el General")
    _identificar(ctx, cuenta, await _autor(cuenta) if cuenta else None)
    respuesta = await ordenes.atender(t, ctx, responde_al_bot=responde, usuario_bot=usuario_bot, responde_a=responde_a)
    if respuesta is None:
        if not es_orden:
            return False
        respuesta = ordenes.Respuesta(fmt.error("No entendí la orden."))
    await _pintar(respuesta, chat_id, mensaje_id)
    return True


# --- pintar una respuesta del asistente en el grupo (2026-11-10) --------------------------------------------------------

MAX_DATO_BOTON = 64   # bytes de `callback_data` que admite Telegram


def teclado_de(respuesta) -> dict | None:
    """El teclado en línea de una respuesta del asistente (puro): «Confirmar» y «Cancelar» de una operación pendiente
    (`op:<id>:s` y `op:<id>:n`) y, de dos en dos, los atajos a otras órdenes (`or:<orden>`). El atajo que no cabe en lo
    que Telegram admite no se pinta."""
    filas: list[list[dict]] = []
    if respuesta.operacion:
        filas.append([{"text": "✅ Confirmar", "callback_data": f"op:{respuesta.operacion}:s"},
                      {"text": "✖ Cancelar", "callback_data": f"op:{respuesta.operacion}:n"}])
    atajos: list[dict] = []
    for b in respuesta.botones or []:
        dato = "or:" + (b.orden or "").strip()
        if len(dato.encode("utf-8")) > MAX_DATO_BOTON:
            log.warning("Telegram: un botón de %s bytes no cabe en un teclado; no se pinta.", len(dato.encode("utf-8")))
            continue
        atajos.append({"text": (b.etiqueta or "").strip()[:40] or "Abrir", "callback_data": dato})
    filas += [atajos[i:i + 2] for i in range(0, len(atajos), 2)]
    return {"inline_keyboard": filas} if filas else None


def _sin_marcado(texto: str) -> str:
    """Una respuesta sin sus etiquetas HTML: lo que sale si Telegram rechaza el marcado."""
    return _html.unescape(re.sub(r"<[^>]+>", "", texto))


def _metodo_de(nombre: str, tam: int) -> str:
    ext = Path(nombre).suffix.lower()
    return "sendPhoto" if ext in _FOTOS and tam <= MAX_FOTO else "sendVideo" if ext in _VIDEOS else "sendDocument"


async def _subir_adjunto(adjunto, chat_id: str, hilo: int | None, responder_a=None) -> bool:
    """Un archivo de la respuesta, al mismo tema: por su ruta (ni se mueve ni se borra) o por su contenido (pasa por un
    temporal que se borra al terminar). Falso si no existe, pesa más de 50 MB o Telegram no lo aceptó."""
    nombre = Path(adjunto.nombre or "archivo").name or "archivo"
    try:
        if adjunto.contenido is not None:
            if len(adjunto.contenido) > MAX_SUBIDA:
                return False
            with tempfile.TemporaryDirectory(prefix="qillqa-orden-") as carpeta:
                ruta = Path(carpeta) / nombre
                ruta.write_bytes(adjunto.contenido)
                huella = _huella(ruta)
                subido = await enviar_archivo(ruta, nombre, _metodo_de(nombre, len(adjunto.contenido)), chat_id,
                                              tema=hilo, responder_a=responder_a)
                _SUBIDOS.pop(huella, None)   # el temporal no vuelve: no hay nada que recordar
                return subido is not None
        ruta = Path(adjunto.ruta) if adjunto.ruta else None
        if ruta is None or not ruta.is_file() or ruta.stat().st_size > MAX_SUBIDA:
            return False
        return await enviar_archivo(ruta, nombre, _metodo_de(nombre, ruta.stat().st_size), chat_id, tema=hilo,
                                    responder_a=responder_a) is not None
    except OSError as e:
        log.warning("Telegram: no se pudo adjuntar %s: %s", nombre, type(e).__name__)
        return False


async def _pintar(respuesta, chat_id: str, responder_a=None, ya_cerradas: tuple = ()) -> list[int]:
    """Una respuesta del asistente, en el grupo: su texto (en varios mensajes si es largo), sus botones bajo el último, sus
    archivos y, si cerró operaciones, los mensajes de estas sin sus botones. → los ids de los mensajes que salieron."""
    from rimay import operaciones, ordenes_formato as fmt

    hilo = _HILO_ACTUAL.get()
    teclado = teclado_de(respuesta)
    texto = (respuesta.texto or "").strip()
    partes = fmt.partir(texto) if texto else (["Elija una opción."] if teclado else [])
    enviados: list[int] = []
    con_teclado: int | None = None
    for i, parte in enumerate(partes):
        botones = teclado if i == len(partes) - 1 else None
        codigo, cuerpo = await _enviar_detalle(parte, chat_id, responder_a, True, botones=botones)
        if codigo == 400:   # Telegram no aceptó el marcado: sale el texto llano, que es mejor que nada
            codigo, cuerpo = await _enviar_detalle(_sin_marcado(parte), chat_id, responder_a, False, botones=botones)
        mid = (cuerpo.get("result") or {}).get("message_id") if codigo == 200 else None
        if mid:
            enviados.append(int(mid))
            _DEL_ASISTENTE.append(int(mid))
            if botones:
                con_teclado = int(mid)
    if respuesta.formulario:
        from rimay import ordenes

        for mid in enviados:
            ordenes.ubicar_formulario(respuesta.formulario, "telegram", mid)
    if respuesta.operacion:
        if con_teclado is None:
            log.warning("Telegram: la confirmación de la operación %s no salió al grupo; vencerá sola.", respuesta.operacion)
        else:
            await operaciones.anotar_mensaje(respuesta.operacion, {"origen": "telegram", "chat": str(chat_id),
                                                                   "id": con_teclado, "hilo": hilo})
    fallidos = [a.nombre for a in respuesta.adjuntos or [] if not await _subir_adjunto(a, chat_id, hilo, responder_a)]
    if fallidos:
        await enviar("No se pudo adjuntar: " + ", ".join(fallidos) + ".", chat_id, responder_a=responder_a)
    for op_id in respuesta.cerradas or []:
        if op_id not in ya_cerradas:
            await operaciones.quitar_botones(op_id)
    return enviados


async def _usuario_bot() -> int | None:
    """La cuenta con que registra el puente: TELEGRAM_USUARIO o el primer administrador activo («identidad.v1»)."""
    from tiqsi.modulo import opcional

    identidad = opcional("identidad.v1")
    cuentas = [c for c in (await identidad.cuentas() if identidad is not None else []) if c["activo"]]
    if config.telegram_usuario:
        u = next((c for c in cuentas if c["usuario"] == config.telegram_usuario), None)
        if u:
            return u["id"]
    return next((c["id"] for c in cuentas if c["rol"] == "administrador"), None)


ENTIDAD_CANAL = "telegram"


SIN_ARCHIVOS = ("Los archivos de Telegram no se guardan en Qillqa (lo decide el administrador en el centro del bot): "
                "súbalo desde Qillqa.")


def texto_entrante(remitente: str, texto: str, cuenta: str | None, adjuntos: list[str]) -> str:
    """Lo que entra al canal del chat por un mensaje de Telegram (puro): el texto tal cual si lo escribe una cuenta de
    Qillqa (su nombre ya es el autor); con el nombre de Telegram delante si no es una cuenta; y los archivos nombrados
    cuando el mensaje no trae texto."""
    cuerpo = (texto or "").strip()
    if not cuerpo and adjuntos:
        cuerpo = "Envió " + ", ".join(adjuntos)
    return cuerpo if cuenta else f"{remitente} (Telegram): {cuerpo}"


async def _autor(cuenta: str | None):
    """La cuenta de Qillqa como autor del mensaje del chat (lo que `chat.publicar` necesita), o None (el sistema firma)."""
    from types import SimpleNamespace

    from tiqsi.modulo import opcional

    if not cuenta:
        return None
    identidad = opcional("identidad.v1")
    for c in (await identidad.cuentas() if identidad is not None else []):
        if c.get("activo") and c.get("usuario") == cuenta:
            return SimpleNamespace(id=c["id"], rol=c.get("rol", ""), nombre_completo=c.get("nombre_completo") or cuenta, nombre_usuario=cuenta)
    return None


async def _canal_telegram(sesion, chat_id: str, titulo: str):
    """El canal temático del grupo de Telegram (uno por chat), que nace al primer mensaje."""
    from rimay import chat as svc

    return await svc.canal_de_entidad(sesion, f"{ENTIDAD_CANAL}:{chat_id}", f"Telegram · {titulo or 'grupo de la entidad'}"[:120], None, "general")


_OTROS_AVISADOS: set[str] = set()


def _avisar_otro_grupo(chat: dict) -> None:
    """Un mensaje de un grupo que no es TELEGRAM_CHAT se ignora, pero se anota UNA vez con su id y su nombre (2026-11-09):
    al pasar el bot de un grupo de prueba al de la entidad, `scripts/telegram.sh comprobar` lo lee del registro."""
    cid = str(chat.get("id", ""))
    if chat.get("type") in ("group", "supergroup") and cid and cid not in _OTROS_AVISADOS:
        _OTROS_AVISADOS.add(cid)
        log.info("Telegram: mensaje del grupo «%s» (%s), que no es TELEGRAM_CHAT; se ignora.", chat.get("title") or "", cid)


async def _procesar(sesion, mensaje: dict, cliente: httpx.AsyncClient) -> None:
    """Un mensaje del grupo entra al CHAT de Qillqa como un mensaje más (2026-11-07; Edison: «Telegram debe funcionar como
    una extensión del módulo de Chat que ya existe… no un bot limitado a recibir archivos y consultar CUI»): se publica
    en el canal del grupo a nombre de la cuenta autorizada (o del sistema con el nombre de Telegram), con sus archivos
    guardados como los del chat; lo que el chat ya hace con un mensaje se hace también aquí: reconocer un bloque pegado y
    ofrecer «Registrar», ofrecer con cada archivo su puerta (Mesa de Partes o Mediateca) y, si la cuenta está autorizada,
    registrar el documento en la Mesa de Partes de una vez y contarlo en el grupo. Los comandos (/pendientes, /cui,
    /buscar, /ayuda) responden en el grupo y también quedan en el canal."""
    from rimay import chat as svc

    chat_id = str((mensaje.get("chat") or {}).get("id", ""))
    if not config.telegram_chat or chat_id != str(config.telegram_chat):
        _avisar_otro_grupo(mensaje.get("chat") or {})
        return   # solo el grupo del .env; nada de chats privados ni de otros grupos
    hilo = mensaje.get("message_thread_id") if mensaje.get("is_topic_message") else None
    marca = _HILO_ACTUAL.set(hilo)
    try:
        await _procesar_en(sesion, mensaje, cliente, chat_id, hilo)
    finally:
        _HILO_ACTUAL.reset(marca)


async def _procesar_en(sesion, mensaje: dict, cliente: httpx.AsyncClient, chat_id: str, hilo: int | None) -> None:
    from rimay import chat as svc

    de = mensaje.get("from") or {}
    remitente = " ".join(x for x in (de.get("first_name"), de.get("last_name")) if x) or de.get("username") or "alguien"
    autorizado, cuenta = quien(str(de.get("id", "")), cuentas_autorizadas(config.telegram_cuentas))
    texto = mensaje.get("text") or mensaje.get("caption") or ""
    if await orden_de_temas(texto, cuenta if autorizado else None, hilo, mensaje):
        return
    # Nada entra solo (2026-11-10, Edison: «no todas las imágenes o videos del chat se van a subir a la Mediateca; solo
    # cuando lo pida expresamente», y lo mismo con los documentos): una foto o un video, con /mediateca; un documento a
    # la Mesa de Partes, con /registrar. En la leyenda del archivo o respondiendo a él.
    pedido = pedido_de_archivo(texto)
    expreso = bool(pedido)
    if pedido and not adjuntos_de(mensaje):
        await _archivo_de_la_respuesta(mensaje, cliente, autorizado, cuenta, pedido)
        return
    # El lugar se averigua antes (2026-11-10): el asistente responde según el tema donde se le habla.
    situado = bool(hilo and texto.strip())
    canal = await _canal_de_hilo(sesion, hilo) if situado else None
    if not expreso and await _comando(texto, autorizado, chat_id, mensaje.get("message_id"), cuenta, canal=canal, hilo=hilo,
                                      mensaje=mensaje, sesion=sesion):
        return
    adjuntos = adjuntos_de(mensaje)
    if not texto.strip() and not adjuntos:
        return
    # En un tema de Telegram que es un tema de Qillqa, el mensaje entra a ESE tema; en el General, al canal del grupo.
    if hilo and not situado:
        canal = await _canal_de_hilo(sesion, hilo)
    if canal is None and not hilo and await es_foro():
        canal = await svc.canal_por_clave(sesion, "general")   # el General del grupo es el General de Qillqa (2026-11-09)
    canal = canal or await _canal_telegram(sesion, chat_id, (mensaje.get("chat") or {}).get("title") or "")
    from rimay import herramientas

    de_herramientas = herramientas.es_tema(canal)
    # 1. Los archivos, guardados como los del chat (la misma carpeta, el mismo sha).
    archivos: list[dict] = []
    rutas: list[tuple[dict, bool]] = []
    from rimay import control_bot

    bajar = control_bot.con_archivos()
    for file_id, nombre, como_foto, tam_declarado in adjuntos:
        if not bajar:   # solo mensajes (2026-11-21): el archivo se nombra en el texto y se queda en Telegram
            archivos.append({"nombre": nombre, "archivo": "", "bytes": 0, "sha256": "", "no_bajo": True, "apagado": True})
            continue
        hecho = await _al_chat(cliente, mensaje, file_id, nombre) if tam_declarado <= MAX_BYTES else None
        if hecho is None:
            archivos.append({"nombre": nombre, "archivo": "", "bytes": 0, "sha256": "", "no_bajo": True,
                             "grande": tam_declarado > MAX_BYTES})
            continue
        rel, sha, tam = hecho
        a = {"nombre": nombre, "archivo": rel, "bytes": tam, "sha256": sha}
        archivos.append(a)
        if como_foto is not None:   # el audio y la nota de voz se quedan en el chat (no van a la Mesa de Partes)
            rutas.append((a, como_foto))
    # 2. El mensaje, en el canal del grupo, con su autor.
    autor = await _autor(cuenta) if autorizado else None
    cuerpo = texto_entrante(remitente, texto, cuenta if autor else None, [a["nombre"] for a in archivos])
    m = await svc.publicar(sesion, canal, autor=autor, texto=cuerpo, archivos=[a for a in archivos if a.get("archivo")],
                           tarjeta=None if autor else {"firma": f"{remitente} (Telegram)"})
    # De dónde vino (2026-11-09): si alguien lo edita en Telegram, el de Qillqa se pone igual (`editado_en_telegram`).
    m.telegram = {"chat": chat_id, "id": mensaje.get("message_id"), "hilo": hilo, "origen": "telegram"}
    await sesion.commit()
    if de_herramientas:
        await _a_la_herramienta(canal, m.id, mensaje, texto, archivos, autorizado)
        return
    registro = _registro()
    respuestas: list[str] = []
    registrados: list[str] = []   # las entidades registradas: «¿Se recibió impreso?» si parecen escaneo
    # 3. Lo que el chat hace con un mensaje: reconocer un bloque pegado y ofrecer registrarlo.
    r = registro.reconocer_mensaje(m.texto or "", m.id, any(not f for _, f in rutas)) if registro is not None else None
    if r is not None:
        await svc.publicar(sesion, canal, autor=None, texto=r["texto"], acciones=r["acciones"])
        await sesion.commit()
        if autor is not None:
            try:
                hecho = await registro.registrar(m.texto or "", [{"nombre": a["nombre"], "ruta": str(svc.ruta_archivo(a["archivo"]))} for a in archivos if a.get("archivo")],
                                                 autor.id, m.id, canal.nombre)
                respuestas.append(hecho["texto"])
                registrados.append(hecho.get("entidad") or "")
                await svc.publicar(sesion, canal, autor=None, texto=f"{autor.nombre_completo}: {hecho['texto']}",
                                   entidad=hecho["entidad"] if svc.entidad_valida(hecho["entidad"]) else "")
                await sesion.commit()
            except ValueError as e:
                respuestas.append(str(e))
    # 4. Cada archivo entra por su puerta (documento → Mesa de Partes, foto o video → Mediateca) si la cuenta puede.
    for a, como_foto in rutas:
        if registro is None:
            break
        if not autorizado or autor is None:
            respuestas.append(f"{a['nombre']}: quedó en el chat; no registro archivos de este número de Telegram.")
            continue
        clase = clasificar(a["nombre"], como_foto)
        if not clase or clase != pedido:
            continue   # se queda en el chat: a la Mediateca solo con /mediateca, a la Mesa de Partes solo con /registrar
        try:
            hecho = await registro.archivo(str(svc.ruta_archivo(a["archivo"])), a["nombre"], autor.id, m.texto or "", None)
            respuestas.append(hecho["texto"])
            registrados.append(hecho.get("entidad") or "")
            await svc.publicar(sesion, canal, autor=None, texto=f"{autor.nombre_completo}: {hecho['texto']}",
                               entidad=hecho["entidad"] if svc.entidad_valida(hecho["entidad"]) else "")
            await sesion.commit()
        except Exception as e:  # noqa: BLE001
            log.exception("Telegram: no se pudo registrar %s", a["nombre"])
            respuestas.append(f"{a['nombre']}: no se pudo registrar ({type(e).__name__}).")
    if expreso and any(a.get("apagado") for a in archivos):
        respuestas.append(SIN_ARCHIVOS)
    for a in archivos:
        if a.get("no_bajo") and not a.get("apagado"):
            respuestas.append(f"{a['nombre']}: no se pudo bajar (¿pesa más de 20 MB?).")
    if respuestas:
        await enviar(" ".join(respuestas), chat_id, responder_a=mensaje.get("message_id"))
    if autor is not None:
        await _preguntar_impreso(registrados, autor.id, chat_id)


async def _preguntar_impreso(entidades: list[str], usuario_id: int, chat_id: str | None = None) -> None:
    """«¿Se recibió impreso?» con Sí y No por cada recibido que la Mesa de Partes ve como escaneo (`rimay/impreso.py`)."""
    from rimay import impreso

    for entidad in dict.fromkeys(x for x in entidades if x):
        n = await impreso.preguntar(entidad, usuario_id)
        if n is not None:
            await enviar(impreso.texto_pregunta(n), chat_id, botones=impreso.teclado_telegram(n))


_MEDIATECA = re.compile(r"(?:^|\s)/mediateca(?:@\w+)?(?:\s|$)", re.IGNORECASE)
_REGISTRAR = re.compile(r"(?:^|\s)/registrar(?:@\w+)?(?:\s|$)", re.IGNORECASE)


def pide_mediateca(texto: str) -> bool:
    """¿Pide el mensaje guardar en la Mediateca? (/mediateca en el texto o la leyenda; puro)."""
    return bool(_MEDIATECA.search(texto or ""))


def pedido_de_archivo(texto: str) -> str:
    """Qué pide el mensaje para sus archivos: «foto» (/mediateca), «recibido» (/registrar) o "" (nada; puro)."""
    if pide_mediateca(texto):
        return "foto"
    return "recibido" if _REGISTRAR.search(texto or "") else ""


async def _archivo_de_la_respuesta(mensaje: dict, cliente, autorizado: bool, cuenta, pedido: str) -> None:
    """/mediateca o /registrar respondiendo a un archivo: entra a la Mediateca o a la Mesa de Partes a nombre de quien lo
    pide. Solo lo que corresponde: una foto o un video a la Mediateca, un documento a la Mesa de Partes."""
    from rimay import chat as svc

    original = mensaje.get("reply_to_message") or {}
    medios = [x for x in adjuntos_de(original) if x[2] is not None and clasificar(x[1], x[2]) == pedido]
    responder = mensaje.get("message_id")
    if not medios:
        await enviar("Para guardar en la Mediateca, responda con /mediateca a la foto o al video (o escríbalo en su leyenda)."
                     if pedido == "foto" else
                     "Para registrar en la Mesa de Partes, responda con /registrar al documento (o escríbalo en su leyenda).",
                     responder_a=responder)
        return
    from rimay import control_bot

    if not control_bot.con_archivos():
        await enviar(SIN_ARCHIVOS, responder_a=responder)
        return
    autor = await _autor(cuenta) if autorizado else None
    registro = _registro()
    if autor is None or registro is None:
        await enviar("Este número de Telegram no está habilitado para registrar archivos.", responder_a=responder)
        return
    respuestas, registrados = [], []
    for file_id, nombre, _foto, tam in medios:
        hecho = await _al_chat(cliente, original, file_id, nombre) if tam <= MAX_BYTES else None
        if hecho is None:
            respuestas.append(f"{nombre}: no se pudo bajar (¿pesa más de 20 MB?).")
            continue
        rel, _sha, _tam = hecho
        try:
            hecho = await registro.archivo(str(svc.ruta_archivo(rel)), nombre, autor.id, original.get("caption") or "", None)
            respuestas.append(hecho["texto"])
            if pedido == "recibido":
                registrados.append(hecho.get("entidad") or "")
        except Exception as e:  # noqa: BLE001
            log.exception("Telegram: no se pudo guardar %s en la Mediateca", nombre)
            respuestas.append(f"{nombre}: no se pudo guardar ({type(e).__name__}).")
    await enviar(" ".join(respuestas), responder_a=responder)
    await _preguntar_impreso(registrados, autor.id)


def adjuntos_de(mensaje: dict) -> list[tuple[str, str, bool | None, int]]:
    """Los archivos de un mensaje de Telegram (puro): [(file_id, nombre, como_foto, bytes que declara)]. `como_foto` None:
    un audio, una nota de voz o un video redondo, que se quedan en el chat (2026-11-09: para transcribirlos)."""
    mid = mensaje.get("message_id")
    salida: list[tuple[str, str, bool | None, int]] = []
    if mensaje.get("document"):
        d = mensaje["document"]
        salida.append((d["file_id"], d.get("file_name") or f"documento-{d['file_id'][:8]}.pdf", False, int(d.get("file_size") or 0)))
    if mensaje.get("photo"):
        mayor = max(mensaje["photo"], key=lambda p: p.get("file_size") or 0)
        salida.append((mayor["file_id"], f"telegram-{mid}.jpg", True, int(mayor.get("file_size") or 0)))
    if mensaje.get("video"):
        v = mensaje["video"]
        salida.append((v["file_id"], v.get("file_name") or f"telegram-{mid}.mp4", True, int(v.get("file_size") or 0)))
    if mensaje.get("audio"):
        a = mensaje["audio"]
        ext = {"audio/mpeg": ".mp3", "audio/mp4": ".m4a", "audio/x-m4a": ".m4a", "audio/ogg": ".ogg", "audio/wav": ".wav",
               "audio/x-wav": ".wav", "audio/flac": ".flac", "audio/aac": ".aac"}.get(a.get("mime_type") or "", ".mp3")
        salida.append((a["file_id"], a.get("file_name") or f"audio-{mid}{ext}", None, int(a.get("file_size") or 0)))
    if mensaje.get("voice"):
        v = mensaje["voice"]   # Telegram graba en OGG/Opus; con el nombre de las notas de voz del chat
        salida.append((v["file_id"], f"nota-de-voz-telegram-{mid}.ogg", None, int(v.get("file_size") or 0)))
    if mensaje.get("video_note"):
        v = mensaje["video_note"]
        salida.append((v["file_id"], f"video-redondo-{mid}.mp4", None, int(v.get("file_size") or 0)))
    return salida


async def _a_la_herramienta(canal, mensaje_id: int, mensaje: dict, texto: str, archivos: list[dict], autorizado: bool) -> None:
    """En un tema de Herramientas (2026-11-09) lo que llega no se registra en la Mesa de Partes ni en la Mediateca, ni se
    busca un bloque pegado: va a la herramienta, en segundo plano (el bucle de getUpdates no espera). Lo que no bajó (el
    Bot API solo baja hasta 20 MB) se dice claro."""
    from rimay import herramientas

    respuestas = []
    if any(a.get("apagado") for a in archivos):
        respuestas.append(SIN_ARCHIVOS)
    for a in archivos:
        if a.get("no_bajo") and not a.get("apagado"):
            respuestas.append(f"{a['nombre']}: el bot de Telegram solo puede bajar archivos de hasta 20 MB. Súbalo desde "
                              f"Qillqa, en este mismo tema (hasta 50 MB)." if a.get("grande")
                              else f"{a['nombre']}: no se pudo bajar de Telegram; vuelva a mandarlo.")
    bajados = [a["nombre"] for a in archivos if a.get("archivo")]
    if not autorizado:   # lo suyo queda en el chat; la herramienta, no (ni contestar a un menú con la palabra)
        if bajados or herramientas.enlaces_de(texto):
            respuestas.append("Este número de Telegram no está habilitado para usar las herramientas.")
    elif bajados or not respuestas:
        if mensaje.get("media_group_id"):
            herramientas.agrupar(canal, str(mensaje["media_group_id"]), mensaje_id, texto, bajados)
        else:
            herramientas.lanzar(herramientas.atender(canal, [mensaje_id], texto, bajados))
    if respuestas:
        await enviar(" ".join(respuestas), str(config.telegram_chat), responder_a=mensaje.get("message_id"))


# Lo que el Bot API deja subir (2026-11-09): 50 MB por archivo; una foto, 10 MB (si no, va como documento).
MAX_SUBIDA = 50 * 1024 * 1024
MAX_FOTO = 10 * 1024 * 1024
_FOTOS = (".jpg", ".jpeg", ".png", ".webp")
_VIDEOS = (".mp4", ".mov", ".m4v")


def repartir(archivos: list[dict], ruta_de) -> tuple[list[tuple[Path, str, str]], list[str]]:
    """Qué adjuntos del chat suben al grupo y cuáles solo se nombran (puro salvo `ruta_de`, que resuelve la ruta del
    archivo del chat o None). → ([(ruta, nombre, método del Bot API)], [nombres]). Una referencia a algo del sistema (un
    recibido, un documento) no es un archivo: se nombra; lo que pasa de 50 MB, también."""
    subir, nombrar = [], []
    for a in archivos or []:
        nombre = a.get("nombre") or "archivo"
        ruta = ruta_de(a.get("archivo") or "") if a.get("archivo") else None
        if ruta is None or not Path(ruta).is_file() or Path(ruta).stat().st_size > MAX_SUBIDA:
            nombrar.append(nombre)
            continue
        ext, tam = Path(nombre).suffix.lower(), Path(ruta).stat().st_size
        metodo = "sendPhoto" if ext in _FOTOS and tam <= MAX_FOTO else "sendVideo" if ext in _VIDEOS else "sendDocument"
        subir.append((Path(ruta), nombre, metodo))
    return subir, nombrar


async def enviar_archivo(ruta: Path, nombre: str, metodo: str, chat: str, leyenda: str = "", tema: int | None = None,
                         responder_a: int | None = None, html: bool = False) -> int | None:
    """Sube un archivo al grupo (sendDocument, sendPhoto o sendVideo), en `tema` si se da, suelto (sin citar
    ningún mensaje). → el id del mensaje en Telegram, o None si no hay token o Telegram no lo aceptó. Lo ya subido no se vuelve a
    subir: Telegram lo recuerda por su `file_id` (`_SUBIDOS`, por ruta, tamaño y fecha)."""
    if not activo():
        return None
    campo = {"sendPhoto": "photo", "sendVideo": "video"}.get(metodo, "document")
    datos = {"chat_id": chat, "caption": leyenda if html else leyenda[:1000]}
    if html:
        datos["parse_mode"] = "HTML"
    if tema:
        datos["message_thread_id"] = tema
    # Sin cita, como `_enviar_detalle` (2026-11-10, Edison): `responder_a` se acepta y se ignora.
    huella = _huella(ruta)
    try:
        if huella in _SUBIDOS:
            codigo, cuerpo = await _mandar(metodo, {**datos, campo: _SUBIDOS[huella]}, espera=60)
        else:
            with Path(ruta).open("rb") as fh:
                codigo, cuerpo = await _mandar(metodo, datos, {campo: (Path(nombre).name, fh)}, espera=120)
    except OSError as e:
        log.warning("Telegram: no se pudo leer %s: %s", nombre, type(e).__name__)
        return None
    if codigo != 200:
        log.warning("Telegram no aceptó %s (%s): %s", nombre, codigo, cuerpo.get("description") or "sin detalle")
        return None
    r = cuerpo.get("result") or {}
    fid = _file_id(r)
    if fid and huella:
        _SUBIDOS[huella] = fid
    await anotar_propio(r, ruta)
    return r.get("message_id")


_SUBIDOS: dict[tuple, str] = {}


def _huella(ruta) -> tuple | None:
    try:
        st = Path(ruta).stat()
        return (str(ruta), st.st_size, int(st.st_mtime))
    except OSError:
        return None


def _file_id(resultado: dict) -> str | None:
    """El file_id de lo que Telegram guardó (la foto más grande, el documento o el video)."""
    if resultado.get("photo"):
        return max(resultado["photo"], key=lambda p: p.get("file_size") or 0).get("file_id")
    for clave in ("document", "video"):
        if resultado.get(clave):
            return resultado[clave].get("file_id")
    return None


def linea_persona(usuario: str, texto: str, nombrar: list[str] | None = None) -> str:
    """Lo que una persona escribió en Qillqa, como sale al grupo (puro; 2026-11-09, Edison: «debería mostrar el usuario de
    Qillqa, por ejemplo eachalma, en lugar del nombre completo, que ocupa demasiado espacio»): el usuario en negrita y el
    texto escapado; lo que no sube (una referencia, lo de más de 50 MB), nombrado al final."""
    cuerpo = f"<b>{_html.escape(usuario or 'alguien', quote=False)}</b>"
    if (texto or "").strip():
        cuerpo += f": {_html.escape(texto.strip(), quote=False)}"
    if nombrar:
        cuerpo += "\n<i>📎 En Qillqa: " + _html.escape(", ".join(nombrar), quote=False) + "</i>"
    return cuerpo


async def _destino_de(canal) -> tuple[str, int | None] | None:
    """(chat, tema) del grupo al que sale lo de `canal`, o None si no sale (un directo, «Mis notas», un grupo, un tema
    privado, archivado o apagado para Telegram: nunca)."""
    entidad = getattr(canal, "entidad", "") or ""
    if not activo():
        return None
    if entidad.startswith(f"{ENTIDAD_CANAL}:"):
        return entidad.split(":", 1)[1], None
    if lee_el_grupo() and es_tema_publico(canal) and await es_foro():
        hilo = await tema_de(canal)
        return (str(config.telegram_chat), hilo) if hilo or es_general(canal) else None
    return None


async def reenviar_al_grupo(canal, texto: str, usuario: str, archivos: list[dict] | None = None,
                            mensaje_id: int | None = None) -> bool:
    """Lo que una persona escribe en Qillqa sale al grupo de Telegram (el otro sentido, 2026-11-07): lo del canal
    `telegram:<chat>`, a su grupo; desde el 2026-11-09, lo de un tema abierto del chat, a su tema de Telegram (si el grupo
    tiene temas), firmado con el USUARIO de Qillqa. Los archivos del chat SUBEN (con «usuario: nombre» de leyenda); lo que
    no es un archivo (una referencia) o pasa de 50 MB se nombra. Dónde quedó cada copia se anota en el mensaje
    (`mensajes.telegram`), para editarla o borrarla cuando la persona la edite o la borre en Qillqa."""
    from rimay import chat as svc

    from rimay import control_bot

    if not control_bot.sale(await control_bot.leer()):
        return False   # la salida a Telegram está apagada (2026-11-21): queda solo en Qillqa
    destino = await _destino_de(canal)
    if destino is None:
        return False
    chat, hilo = destino
    subir, nombrar = repartir(archivos or [], svc.ruta_archivo)
    if subir and not control_bot.con_archivos():
        # Solo mensajes (2026-11-21): los archivos se nombran y se quedan en Qillqa; nada se sube dos veces.
        nombrar, subir = [*nombrar, *(nombre for _r, nombre, _m in subir)], []
    ok, copia = True, {"chat": str(chat), "hilo": hilo, "adjuntos": []}
    if (texto or "").strip() or nombrar:
        codigo, r = await _enviar_detalle(linea_persona(usuario, texto, nombrar), chat, html=True, tema=hilo)
        ok = codigo == 200
        copia["id"] = (r.get("result") or {}).get("message_id") if ok else None
    for ruta, nombre, metodo in subir:
        nuevo = await enviar_archivo(ruta, nombre, metodo, chat, f"{usuario}: {nombre}", hilo)
        ok = bool(nuevo) and ok
        if nuevo:
            copia["adjuntos"].append(nuevo)
    if mensaje_id and (copia.get("id") or copia["adjuntos"]):
        if not copia.get("id"):
            copia["id"] = copia["adjuntos"].pop(0)
        await guardar_copia(mensaje_id, copia)
    return ok


async def editar_copia_persona(canal, usuario: str, texto: str, copia: dict) -> bool:
    """La persona editó su mensaje en Qillqa: su copia del grupo, igual (2026-11-09, sincronía en los dos sentidos)."""
    from rimay import control_bot

    if not control_bot.sale(await control_bot.leer()):
        return False
    if str(copia.get("chat")) not in (str(config.telegram_chat), (getattr(canal, "entidad", "") or "").split(":", 1)[-1]) \
            or not copia.get("id") or copia.get("origen") == "telegram":
        return False
    codigo, r = await _mandar("editMessageText", {"chat_id": copia["chat"], "message_id": copia["id"], "parse_mode": "HTML",
                                                  "text": linea_persona(usuario, texto) + " <i>(editado)</i>",
                                                  "disable_web_page_preview": True})
    return codigo == 200 or "not modified" in str(r.get("description", "")).lower()


async def borrar_copia_persona(copia: dict) -> int:
    """La persona borró su mensaje en Qillqa: su copia (y sus archivos) salen del grupo; lo de más de 48 horas, que
    Telegram no deja borrar, queda como «Mensaje eliminado en Qillqa». Solo con «Borrar también en Telegram» (2026-11-23):
    de fábrica, el grupo conserva lo que recibió."""
    from rimay import control_bot

    if copia.get("origen") == "telegram" or not copia.get("id"):
        return 0
    if not control_bot.borra_en_telegram(await control_bot.leer()):
        return 0
    borradas = 0
    for mid in [copia["id"], *(copia.get("adjuntos") or [])]:
        codigo, _ = await _mandar("deleteMessage", {"chat_id": copia["chat"], "message_id": mid})
        if codigo == 200:
            borradas += 1
        elif mid == copia["id"]:
            campo, metodo = ("caption", "editMessageCaption") if copia.get("leyenda") else ("text", "editMessageText")
            await _mandar(metodo, {"chat_id": copia["chat"], "message_id": mid, "parse_mode": "HTML",
                                   campo: "<i>🗑 Mensaje eliminado en Qillqa.</i>"})
        await asyncio.sleep(0.3)
    return borradas


async def editado_en_telegram(mensaje: dict) -> bool:
    """Alguien editó en Telegram un mensaje que entró al chat (`edited_message`): el de Qillqa, igual, y en vivo.
    Telegram no avisa a los bots de lo que se BORRA allá: eso queda en Qillqa."""
    from sqlalchemy import select

    from rimay import chat as svc
    from rimay.db import SesionRimay
    from rimay.modelos import Canal, Mensaje
    from tiqsi import en_vivo as difusor

    chat_id = str((mensaje.get("chat") or {}).get("id", ""))
    if chat_id != str(config.telegram_chat or "") or not mensaje.get("message_id"):
        return False
    texto = (mensaje.get("text") or mensaje.get("caption") or "").strip()
    if not texto:
        return False
    async with SesionRimay() as sesion:
        m = (await sesion.execute(select(Mensaje).where(
            Mensaje.telegram["chat"].astext == chat_id, Mensaje.telegram["id"].astext == str(mensaje["message_id"]),
            Mensaje.telegram["origen"].astext == "telegram", Mensaje.eliminado_en.is_(None)).limit(1))).scalar_one_or_none()
        if m is None:
            return False
        de = mensaje.get("from") or {}
        remitente = " ".join(x for x in (de.get("first_name"), de.get("last_name")) if x) or de.get("username") or "alguien"
        _, cuenta = quien(str(de.get("id", "")), cuentas_autorizadas(config.telegram_cuentas))
        m.texto = texto_entrante(remitente, texto, cuenta if m.autor_id else None, [])
        m.editado_en = datetime.now(timezone.utc)
        await sesion.commit()
        c = await sesion.get(Canal, m.canal_id)
        autores = await svc.nombres_usuarios(sesion, {m.autor_id} if m.autor_id else set())
        archivos = await svc.archivos_de(sesion, [m.id])
        difusor.publicar(await svc.lectores_de(sesion, c), {"tipo": "mensaje_editado", "canal_id": c.id,
                                                             "mensaje": svc.mensaje_dict(m, autores, archivos.get(m.id))})
    return True


# --- los temas del chat en Telegram (2026-11-09, Edison: «las capacidades del bot deben ser las mismas que las de los
# mensajes automáticos que hace el sistema en la web»): un tema de Telegram por cada tema abierto del chat, creado al
# primer mensaje; cada aviso del sistema va al suyo, con el botón «Abrir en Qillqa». Sin temas en el grupo, los avisos
# van al hilo principal con el nombre de su tema delante. El mapa (tema de Qillqa → tema de Telegram) vive en los
# ajustes del chat (`telegram_temas`) y se rehace si cambia el grupo.

def es_general(canal) -> bool:
    """El tema General de Qillqa es el General del grupo de Telegram (2026-11-09, Edison: «tenemos dos General, solo
    debe ser uno»): sin tema propio allá; lo que se escribe en el General de Telegram entra al General de Qillqa."""
    return getattr(canal, "clave", "") == "general"


# El ícono de cada sección en los temas del grupo (2026-11-09, Edison: «en Telegram no tenemos el agrupamiento de los
# temas… con números, colores o emojis»): Telegram no tiene secciones ni deja ordenar los temas (van por actividad), así
# que cada tema lleva el ícono de su sección. Solo valen los emojis de `getForumTopicIconStickers`.
ICONO_SECCION: dict[str, tuple[str, ...]] = {
    "Equipo": ("💬", "🗣"), "Mesa de Partes": ("📁", "🗂"), "Documentos": ("📝",), "Agenda": ("📆",), "Legislativo": ("🏛",),
    "Inteligencia Legislativa": ("🔎", "📚", "💡"), "Presupuesto y datos": ("📈", "💰"), "Representación": ("🗣", "📣"),
    "Prensa y medios": ("📰", "📺"), "Herramientas": ("🛠", "🤖", "💻"),
}
ICONO_OTROS = "💡"
_ICONOS: dict[str, str] = {}


async def iconos_de_tema() -> dict[str, str]:
    """Emoji → id del emoji personalizado que Telegram deja usar de ícono de tema (se pide una vez)."""
    if not _ICONOS:
        codigo, r = await _mandar("getForumTopicIconStickers", {})
        if codigo == 200:
            for s in r.get("result") or []:
                if s.get("emoji") and s.get("custom_emoji_id"):
                    _ICONOS[s["emoji"].replace("\ufe0f", "")] = s["custom_emoji_id"]
    return _ICONOS


def seccion_de(canal) -> str:
    from rimay.chat import seccion_de as seccion

    return seccion(canal)


async def icono_de(canal) -> str | None:
    """El ícono de la sección del tema: el primero de sus candidatos que Telegram deja usar (o el de «otros»)."""
    disponibles = await iconos_de_tema()
    for emoji in (*ICONO_SECCION.get(seccion_de(canal), ()), ICONO_OTROS):
        if emoji.replace("\ufe0f", "") in disponibles:
            return disponibles[emoji.replace("\ufe0f", "")]
    return None


def es_tema_publico(canal) -> bool:
    """Solo los temas abiertos al equipo salen al grupo: nada de directos, grupos, temas privados, archivados ni los que se
    apagaron para Telegram (`canales.en_telegram`) (puro). Es la ÚNICA puerta del bot a un canal, en los dos sentidos
    (2026-11-09, Edison: «el bot no debe tener acceso, bajo ninguna circunstancia, a los chats directos ni a mis notas»)."""
    return (getattr(canal, "clase", "") == "tema" and getattr(canal, "visibilidad", "") == "equipo"
            and not getattr(canal, "archivado", False) and getattr(canal, "en_telegram", True) is not False
            and not (getattr(canal, "entidad", "") or "").startswith(f"{ENTIDAD_CANAL}:"))


_NEGRITA = re.compile(r"\*([^*\n]+)\*")
# La _cursiva_ de WhatsApp y Telegram (2026-11-14, Edison: la fuente en APA, con el título en cursiva): sin espacio
# junto a los guiones bajos y sin letra pegada por fuera, así `qillqa_prueba` o una dirección no la abren.
_CURSIVA = re.compile(r"(^|[^\w_])_(?=\S)([^_\n]*?\S)_(?![\w_])")


def formato_html(texto: str) -> str:
    """El texto del sistema (con las *negritas* y la _cursiva_ de WhatsApp y Telegram) en el HTML del Bot API, sin nada
    que lo rompa (puro)."""
    return _CURSIVA.sub(r"\1<i>\2</i>", _NEGRITA.sub(r"<b>\1</b>", _html.escape(texto or "", quote=False)))


COPIA_DIRECTA = 256      # lo que el botón nativo de Telegram copia (copy_text)


def texto_plano(texto: str) -> str:
    """El texto del aviso como se lee, sin los *asteriscos* de las negritas ni los _guiones_ de la cursiva (puro)."""
    return _CURSIVA.sub(r"\1\2", _NEGRITA.sub(r"\1", texto or ""))


# El `startapp` de un enlace directo de Telegram solo admite letras, cifras, «_» y «-», hasta 64 caracteres, así que
# la entidad viaja con «_» donde lleva «:» («entrada:32» → «entrada_32»); del otro lado lo deshace
# `servicios/mini_app.py` de Qillqa. Lo que no quepa en esa forma se abre en la web, como siempre.
_LARGO_STARTAPP = 64


def startapp_de(entidad: str) -> str:
    """La entidad en la forma que admite un enlace directo de Telegram, o '' si no cabe en ella (pura)."""
    valor = (entidad or "").replace(":", "_")
    if not valor or len(valor) > _LARGO_STARTAPP or not valor.replace("_", "").replace("-", "").isalnum():
        return ""
    return valor


def enlace_de_entidad(entidad: str, base: str, bot: str = "", app: str = "") -> str | None:
    """Con qué dirección se abre una entidad de Qillqa desde Telegram (pura).

    Con la MINI APP declarada (el nombre del bot y el nombre corto de la app en @BotFather, 2026-12-09), el enlace
    directo `t.me/<bot>/<app>?startapp=…`: Qillqa se abre DENTRO de Telegram y ya identificado, sin salir al
    navegador ni pedir contraseña. Sin ella, o cuando la entidad no cabe en un `startapp`, la web de siempre
    (`<base>/ir?a=…`). Sigue siendo un ENLACE en el texto del mensaje: no se añaden botones (2026-11-10 y 2026-12-07).
    """
    destino = startapp_de(entidad)
    if bot and app and destino:
        return f"https://t.me/{bot}/{app}?startapp={destino}"
    return f"{base}/ir?a={quote(str(entidad), safe=':')}" if entidad else None


def _url_de(accion: dict, entidad: str, base: str) -> str | None:
    if str(accion.get("ruta") or "").startswith("/"):
        return base + str(accion["ruta"])
    destino = accion.get("entidad") or entidad
    # Una ruta suelta (`/documentos/12`) no cabe en un `startapp`: esas siguen abriendo la web.
    return enlace_de_entidad(str(destino), base, nombre_del_bot(), config.telegram_mini_app) if destino else None


# Sin botones en los avisos del grupo (2026-11-10, Edison: «los botones de Abrir y Copiar también hay que desactivar»):
# en el celular ocupaban espacio. Los botones del asistente (confirmar, elegir una herramienta) no son estos y siguen.
BOTONES_EN_AVISOS = False


def botones_tarjeta(acciones: list[dict] | None, entidad: str = "", texto: str = "", mensaje_id: int | None = None,
                    base: str | None = None) -> dict | None:
    """Los botones de la tarjeta del sistema, como en la web (puro; 2026-11-09, Edison: «igual al del sistema Qillqa…
    su botón de Copiar… y Abrir con el enlace a Qillqa»): uno por acción que abre algo («Abrir», con su ruta o la de su
    entidad, que resuelve la página `/ir` de la web) y «Copiar», que copia SOLO EL TEXTO, sin asteriscos (2026-11-09, Edison:
    «solo debe copiar el texto del mensaje»): el botón nativo, que admite 256 caracteres; un aviso más largo no lo lleva,
    porque Telegram ya lo copia entero y limpio al mantenerlo presionado («Copiar texto»), y lo que se copia suelto (el
    número del documento, el registro, el expediente) va en el aviso con un toque (`formato_aviso`)."""
    if not BOTONES_EN_AVISOS:
        return None   # 2026-11-10 (Edison): los avisos van sin «Abrir» ni «Copiar»
    base = (config.qillqa_url_publica if base is None else base).rstrip("/")
    fila = []
    if base.startswith(("http://", "https://")):
        for a in acciones or []:
            url = _url_de(a, entidad, base) if (a.get("ruta") or a.get("entidad")) else None
            if url:
                fila.append({"text": str(a.get("texto") or "Abrir")[:40], "url": url})
        if not fila and entidad:
            fila.append({"text": "Abrir", "url": _url_de({}, entidad, base)})
    texto = texto_plano(texto).strip()
    if texto and len(texto) <= COPIA_DIRECTA:
        fila.append({"text": "Copiar", "copy_text": {"text": texto}})
    return {"inline_keyboard": [fila]} if fila else None


def boton_abrir(acciones: list[dict] | None, entidad: str = "", base: str | None = None) -> dict | None:
    """Solo el botón «Abrir» (lo que no es una tarjeta del sistema)."""
    return botones_tarjeta(acciones, entidad, "", None, base)


async def _copiar(consulta: dict) -> None:
    """«Copiar» de los avisos largos que salieron antes del 2026-11-09 (respondía con un bloque del texto con asteriscos, que
    Edison no quería): ahora solo dice cómo copiarlo, que es como Telegram lo copia limpio."""
    await _mandar("answerCallbackQuery", {"callback_query_id": consulta.get("id"),
                                          "text": "Mantenga presionado el aviso y elija «Copiar texto».", "show_alert": False})


async def _contestar(consulta: dict, texto: str = "", alerta: bool = False) -> None:
    """Cierra el «cargando» de un botón, con un aviso breve si hay algo que decir."""
    datos: dict = {"callback_query_id": consulta.get("id")}
    if texto:
        datos.update({"text": texto[:190], "show_alert": alerta})
    await _mandar("answerCallbackQuery", datos)


async def _sin_teclado(chat, mensaje_id) -> None:
    """Quita los botones de un mensaje del bot (ya no hacen nada)."""
    if chat and mensaje_id:
        await _mandar("editMessageReplyMarkup", {"chat_id": chat, "message_id": mensaje_id,
                                                 "reply_markup": json.dumps({"inline_keyboard": []})})


async def _canal_del_lugar(hilo: int | None):
    """El canal de Qillqa del lugar donde se pulsó un botón: el tema del hilo o, sin hilo, el General. No crea canales y
    nunca lanza (None si no se pudo saber)."""
    from rimay import chat as svc
    from rimay.db import SesionRimay

    try:
        async with SesionRimay() as sesion:
            if hilo:
                return await _canal_de_hilo(sesion, hilo)
            return await svc.canal_por_clave(sesion, "general") if await es_foro() else None
    except Exception:  # noqa: BLE001 — sin el lugar, la orden responde igual
        log.exception("Telegram: no se pudo saber el tema de un botón")
        return None


async def _pulsado_operacion(consulta: dict, dato: str, chat_id: str, mensaje: dict) -> None:
    """«Confirmar» o «Cancelar» de una operación pendiente (`op:<id>:s|n`): solo quien la pidió (o un administrador)."""
    from rimay import operaciones, ordenes, ordenes_extra

    ordenes_extra.cargar()
    partes = dato.split(":")
    if len(partes) != 3 or not partes[1].isdigit() or partes[2] not in ("s", "n"):
        await _contestar(consulta, "No entendí ese botón.")
        return
    op_id, decision = int(partes[1]), partes[2]
    de = consulta.get("from") or {}
    autorizado, cuenta = quien(str(de.get("id", "")), cuentas_autorizadas(config.telegram_cuentas))
    autor = await _autor(cuenta) if autorizado and cuenta else None
    if autor is None:
        await _contestar(consulta, operaciones.AJENA, alerta=True)
        return
    ctx = ordenes.Contexto(origen="telegram", base=(config.qillqa_url_publica or "").rstrip("/"))
    _identificar(ctx, cuenta, autor)
    try:
        respuesta = await operaciones.resolver(op_id, decision, ctx)
    except operaciones.NoProcede as e:
        await _contestar(consulta, e.mensaje, alerta=True)
        if e.quitar_botones:
            await _sin_teclado(chat_id, mensaje.get("message_id"))
        return
    await _contestar(consulta, "" if decision == "s" else "Cancelado.")
    await _sin_teclado(chat_id, mensaje.get("message_id"))
    await _pintar(respuesta, chat_id, mensaje.get("message_id"), ya_cerradas=(op_id,))


async def _pulsado_orden(consulta: dict, texto: str, chat_id: str, mensaje: dict, hilo: int | None) -> None:
    """Un atajo a otra orden (`or:<orden>`): corre como quien lo pulsó, en el tema donde está el botón."""
    from rimay import ordenes, ordenes_extra

    ordenes_extra.cargar()
    de = consulta.get("from") or {}
    autorizado, cuenta = quien(str(de.get("id", "")), cuentas_autorizadas(config.telegram_cuentas))
    if not autorizado:
        await _contestar(consulta, NO_AUTORIZADO, alerta=True)
        return
    texto = texto.strip()
    ctx = ordenes.Contexto(origen="telegram", base=(config.qillqa_url_publica or "").rstrip("/"))
    _situar(ctx, await _canal_del_lugar(hilo))
    if not texto.startswith("/") or not ordenes.es_para_el_motor(texto, ctx):
        await _contestar(consulta, "Esa opción ya no está disponible.")
        return
    _identificar(ctx, cuenta, await _autor(cuenta) if cuenta else None)
    await _contestar(consulta)
    respuesta = await ordenes.atender(texto, ctx)
    if respuesta is not None:
        await _pintar(respuesta, chat_id, mensaje.get("message_id"))


async def _pulsado_asistente(consulta: dict, dato: str) -> None:
    mensaje = consulta.get("message") or {}
    chat_id = str((mensaje.get("chat") or {}).get("id", ""))
    if not config.telegram_chat or chat_id != str(config.telegram_chat):
        await _contestar(consulta, "No entendí ese botón.")   # solo el grupo del .env
        return
    hilo = mensaje.get("message_thread_id") if mensaje.get("is_topic_message") else None
    marca = _HILO_ACTUAL.set(hilo)
    try:
        if dato.startswith("op:"):
            await _pulsado_operacion(consulta, dato, chat_id, mensaje)
        else:
            await _pulsado_orden(consulta, dato[3:], chat_id, mensaje, hilo)
    except Exception:  # noqa: BLE001 — un botón roto no detiene el puente
        log.exception("Telegram: falló un botón del asistente")
        await _contestar(consulta, "No se pudo completar. Inténtelo de nuevo en un momento.", alerta=True)
    finally:
        _HILO_ACTUAL.reset(marca)


_IMPRESO = re.compile(r"^imp:(\d{1,9}):([sn])$")


async def _pulsado_impreso(consulta: dict, dato: str) -> None:
    """Sí o No a «¿Se recibió impreso?» (`imp:<recibido>:s|n`, `rimay/impreso.py`): solo quien lo registró o un
    administrador, una vez. El mensaje de la pregunta queda con la respuesta y sin botones."""
    from rimay import impreso

    mensaje = consulta.get("message") or {}
    chat_id = str((mensaje.get("chat") or {}).get("id", ""))
    m = _IMPRESO.match(dato)
    if not config.telegram_chat or chat_id != str(config.telegram_chat) or m is None:
        await _contestar(consulta, "No entendí ese botón.")
        return
    n, si = int(m.group(1)), m.group(2) == "s"
    de = consulta.get("from") or {}
    autorizado, cuenta = quien(str(de.get("id", "")), cuentas_autorizadas(config.telegram_cuentas))
    autor = await _autor(cuenta) if autorizado and cuenta else None
    if autor is None:
        await _contestar(consulta, "Solo puede contestarla quien registró el documento.", alerta=True)
        return
    try:
        texto, _abierta = await impreso.responder(n, si, autor.id, (autor.rol or "") == "administrador")
    except impreso.NoProcede as x:
        await _contestar(consulta, str(x), alerta=True)
        if "ya se contestó" in str(x):
            await _sin_teclado(chat_id, mensaje.get("message_id"))
        return
    except Exception:  # noqa: BLE001 — un botón roto no detiene el puente
        log.exception("Telegram: falló la respuesta a «¿Se recibió impreso?» del recibido %s", n)
        await _contestar(consulta, "No se pudo completar. Inténtelo de nuevo en un momento.", alerta=True)
        return
    await _contestar(consulta)
    codigo, _ = await _mandar("editMessageText", {"chat_id": chat_id, "message_id": mensaje.get("message_id"),
                                                  "text": f"{texto} (contestó {autor.nombre_completo})"[:4000],
                                                  "reply_markup": json.dumps({"inline_keyboard": []})})
    if codigo != 200:
        await _sin_teclado(chat_id, mensaje.get("message_id"))


async def _pulsado(consulta: dict) -> None:
    """Un botón del bot: los del menú de Herramientas (`hz:`) van a su herramienta; «Confirmar» y «Cancelar» de una
    operación (`op:`) y los atajos a otra orden (`or:`), al asistente; Sí o No a «¿Se recibió impreso?» (`imp:`); los
    demás, como antes (`_copiar`)."""
    dato = str(consulta.get("data") or "")
    if dato.startswith("hz:"):
        from rimay import herramientas

        await herramientas.al_pulsar(consulta)
    elif dato.startswith("imp:"):
        await _pulsado_impreso(consulta, dato)
    elif dato.startswith(("op:", "or:")):
        await _pulsado_asistente(consulta, dato)
    else:
        await _copiar(consulta)


_FORO: dict[str, bool] = {}
_CANDADO_TEMAS = asyncio.Lock()
_CANDADO_ENVIO = asyncio.Lock()
_PENDIENTES: set[asyncio.Task] = set()


async def es_foro() -> bool:
    """¿El grupo tiene temas? (getChat, una vez por proceso)."""
    chat = str(config.telegram_chat or "")
    if chat not in _FORO:
        codigo, cuerpo = await _mandar("getChat", {"chat_id": chat})
        if codigo != 200:
            return False
        _FORO[chat] = bool((cuerpo.get("result") or {}).get("is_forum"))
    return _FORO[chat]


async def _leer_extra(sesion) -> dict:
    """{adoptados: [hilos], alias: {hilo: canal_id}} del mapa del grupo (2026-11-09): lo que el bot no creó. Y
    `sincronizado` ({canal_id: huella}, 2026-11-10): cómo quedó cada tema en el grupo la última vez que se le puso al día."""
    from rimay.modelos import AjusteRimay

    fila = await sesion.get(AjusteRimay, "telegram_temas")
    valor = dict(fila.valor or {}) if fila else {}
    if valor.get("chat") != str(config.telegram_chat):
        return {"adoptados": [], "alias": {}, "sincronizado": {}}
    return {"adoptados": [int(x) for x in valor.get("adoptados") or []], "alias": {str(k): int(v) for k, v in (valor.get("alias") or {}).items()},
            "sincronizado": {str(k): str(v) for k, v in (valor.get("sincronizado") or {}).items()}}


async def _guardar_extra(sesion, extra: dict) -> None:
    from rimay.modelos import AjusteRimay

    fila = await sesion.get(AjusteRimay, "telegram_temas")
    valor = dict(fila.valor or {}) if fila else {"chat": str(config.telegram_chat), "temas": {}}
    valor.update({"adoptados": sorted(set(extra.get("adoptados") or [])), "alias": extra.get("alias") or {}})
    if fila:
        fila.valor = valor
    else:
        sesion.add(AjusteRimay(clave="telegram_temas", valor=valor))
    await sesion.commit()


async def _leer_temas(sesion) -> dict[str, int]:
    from rimay.modelos import AjusteRimay

    fila = await sesion.get(AjusteRimay, "telegram_temas")
    valor = dict(fila.valor or {}) if fila else {}
    return {str(k): int(v) for k, v in (valor.get("temas") or {}).items()} if valor.get("chat") == str(config.telegram_chat) else {}


async def temas_del_grupo() -> dict[str, int]:
    """El mapa tema de Qillqa → tema de Telegram del grupo configurado: {id del canal (texto): id del hilo}. Solo lee
    (no llama a Telegram ni escribe); vacío si el mapa guardado es de otro grupo o no hay grupo. Para /admin_topics y
    quien necesite saber qué temas ya tienen hilo, sin tocar las funciones internas (2026-11-10)."""
    from rimay.db import SesionRimay

    if not config.telegram_chat:
        return {}
    async with SesionRimay() as sesion:
        return await _leer_temas(sesion)


async def _guardar_temas(sesion, temas: dict[str, int]) -> None:
    from rimay.modelos import AjusteRimay

    fila = await sesion.get(AjusteRimay, "telegram_temas")
    previo = dict(fila.valor or {}) if fila else {}
    mismo_grupo = previo.get("chat") == str(config.telegram_chat)
    valor = {**({k: previo[k] for k in ("adoptados", "alias", "crear", "presentados") if k in previo} if mismo_grupo
                else {"crear": False}),   # un grupo nuevo empieza en adopción (`puede_crear_temas`)
             "chat": str(config.telegram_chat), "temas": temas}
    if mismo_grupo and previo.get("sincronizado"):   # la huella de un tema que ya no está no se guarda
        valor["sincronizado"] = {str(k): v for k, v in previo["sincronizado"].items() if str(k) in {str(t) for t in temas}}
    if fila:
        fila.valor = valor
    else:
        sesion.add(AjusteRimay(clave="telegram_temas", valor=valor))
    await sesion.commit()


async def _guardar_huellas(sesion, huellas: dict[str, str]) -> None:
    """Recuerda cómo quedó cada tema en el grupo (2026-11-10): al arrancar, a Telegram solo se le manda lo que cambió."""
    from rimay.modelos import AjusteRimay

    fila = await sesion.get(AjusteRimay, "telegram_temas")
    if fila is None or (fila.valor or {}).get("chat") != str(config.telegram_chat):
        return
    valor = dict(fila.valor)
    vivos = {str(k) for k in (valor.get("temas") or {})}
    valor["sincronizado"] = {k: v for k, v in {**(valor.get("sincronizado") or {}), **huellas}.items() if k in vivos}
    fila.valor = valor
    await sesion.commit()


async def _canal_de_hilo(sesion, hilo: int):
    """El tema de Qillqa de un tema de Telegram (o None: el General, o uno que no es de Qillqa)."""
    from rimay.modelos import Canal

    for cid, h in (await _leer_temas(sesion)).items():
        if h == hilo:
            c = await sesion.get(Canal, int(cid))
            return c if c is not None and es_tema_publico(c) else None
    alias = (await _leer_extra(sesion))["alias"].get(str(hilo))
    if alias:
        c = await sesion.get(Canal, alias)
        return c if c is not None and es_tema_publico(c) else None
    return None


async def _ajuste_del_grupo(sesion) -> dict:
    """El valor guardado del mapa si es del grupo configurado; si no, {} (un grupo nuevo)."""
    from rimay.modelos import AjusteRimay

    fila = await sesion.get(AjusteRimay, "telegram_temas")
    valor = dict(fila.valor or {}) if fila else {}
    return valor if valor.get("chat") == str(config.telegram_chat) else {}


async def puede_crear_temas(sesion) -> bool:
    """¿Puede el bot crear temas en el grupo? (2026-11-10, Edison: pasar al grupo de la entidad «sin perder ni eliminar
    información»). Un grupo NUEVO empieza en ADOPCIÓN: el bot no crea ningún tema, para no duplicar los que el grupo ya
    tiene; quien administra adopta cada uno con /vincular y, al terminar, /temas crear crea los que falten y abre la
    creación. El grupo de siempre (mapa guardado sin la marca) sigue creando como antes."""
    valor = await _ajuste_del_grupo(sesion)
    return bool(valor.get("crear", True)) if valor else False


async def _marcar(sesion, **cambios) -> None:
    """Guarda en el mapa del grupo configurado las marcas `crear` y `presentados` (lo crea si hace falta)."""
    from rimay.modelos import AjusteRimay

    fila = await sesion.get(AjusteRimay, "telegram_temas")
    valor = await _ajuste_del_grupo(sesion) or {"chat": str(config.telegram_chat), "temas": {}, "crear": False}
    valor.update(cambios)
    if fila:
        fila.valor = valor
    else:
        sesion.add(AjusteRimay(clave="telegram_temas", valor=valor))
    await sesion.commit()


_AVISADOS_ADOPCION: set[str] = set()


async def tema_de(canal, rehacer: bool = False) -> int | None:
    """El tema de Telegram de un tema de Qillqa; lo crea (createForumTopic) la primera vez. None si el grupo no tiene
    temas o el bot no puede crearlos (lo dice el registro y `comprobar`)."""
    from rimay.db import SesionRimay

    if es_general(canal):
        return None   # el General del grupo
    async with _CANDADO_TEMAS:
        async with SesionRimay() as sesion:
            temas = await _leer_temas(sesion)
            if str(canal.id) in temas and not rehacer:
                return temas[str(canal.id)]
            if not await puede_crear_temas(sesion):
                if str(canal.id) not in _AVISADOS_ADOPCION:
                    _AVISADOS_ADOPCION.add(str(canal.id))
                    log.info("Telegram: grupo en adopción; no se crea el tema «%s» (/vincular dentro del tema que ya "
                             "existe, o /temas crear al terminar).", canal.nombre)
                return None
            datos = {"chat_id": config.telegram_chat, "name": (canal.nombre or "Tema")[:128]}
            icono = await icono_de(canal)
            if icono:
                datos["icon_custom_emoji_id"] = icono
            codigo, cuerpo = await _mandar("createForumTopic", datos)
            if codigo != 200:
                log.warning("Telegram: no se pudo crear el tema «%s» (%s): %s", canal.nombre, codigo, cuerpo.get("description") or "sin detalle")
                return None
            temas[str(canal.id)] = int((cuerpo.get("result") or {}).get("message_thread_id"))
            await _guardar_temas(sesion, temas)
            log.info("Telegram: tema «%s» creado en el grupo.", canal.nombre)
            return temas[str(canal.id)]


async def difundir_sistema(canal, texto: str, entidad: str = "", acciones: list[dict] | None = None,
                           tarjeta: dict | None = None, mensaje_id: int | None = None, adjuntos: list[dict] | None = None,
                           como_documento: bool = False, citar: int | None = None) -> bool:
    """Un aviso del sistema de un tema abierto, a su tema de Telegram (o, sin temas, al hilo principal), como la tarjeta
    de la web: arriba quien lo firma («Mesa de Partes», «Agenda»…; sin temas, al menos el nombre del tema), el texto
    con sus negritas, y los botones «Abrir» y «Copiar». Uno a la vez y con un respiro (Telegram limita ~20 por minuto en un
    grupo). Si alguien borró el tema en Telegram, se vuelve a crear.

    `adjuntos` [{nombre, ruta}] (2026-11-09, Edison: «los mensajes deberían enviarse junto con sus archivos»): los archivos
    de la cosa (el PDF de un recibido y sus anexos, el documento firmado, la ficha de una actividad) suben DEBAJO del
    aviso, como respuesta a él; sus ids quedan en la copia para que salgan con él cuando el aviso pase de tema. `como_documento` (los resultados de
    las Herramientas): una foto sube como archivo, sin que Telegram la recomprima."""
    from rimay import control_bot

    if not lee_el_grupo() or not es_tema_publico(canal) or not (texto or "").strip():
        return False
    if not control_bot.sale(await control_bot.leer()):
        return False   # la salida a Telegram está apagada (2026-11-21): el aviso queda solo en Qillqa
    # Los archivos del aviso SUBEN siempre que el aviso sale (2026-11-23, Edison, ante «📎 En Qillqa: OF-0247….png» en
    # «Por firmar y enviar»: «tiene que mandar el archivo aquí, no en Qillqa»). El ajuste de archivos de la sincronización
    # (2026-11-21) es del chat: lo que una persona adjunta y lo que entra del grupo. Lo que el bot sube no vuelve a bajar.
    async with _CANDADO_ENVIO:
        foro = await es_foro()
        hilo = await tema_de(canal) if foro else None
        if foro and not hilo and not es_general(canal):
            return False   # sin su tema (en adopción, o el bot no puede crearlo): no se tira al General; queda en Qillqa
        cuerpo = cuerpo_aviso(canal, texto, tarjeta, con_tema=bool(hilo) or (foro and es_general(canal)))
        # A quién le toca, citado (2026-11-12, Edison: «En revisión» a quien revisa, «Por firmar y enviar» a quien firma).
        if citas := linea_de_citas(getattr(canal, "clave", "") or "", config.telegram_citar, config.telegram_cuentas):
            cuerpo = f"{cuerpo}\n{citas}"
            if (getattr(canal, "clave", "") or "") in TEMAS_QUE_APRUEBAN and (tarjeta or {}).get("estado") == "EN_REVISION":
                cuerpo = f"{cuerpo}\n<i>{INDICACION_APROBAR}</i>"
        botones = botones_tarjeta(acciones, entidad, texto, mensaje_id)
        # EL AVISO Y SU ARCHIVO, UN SOLO MENSAJE (2026-11-10, Edison: el PDF de un aviso quedaba pegado al aviso siguiente y
        # parecía suyo): el aviso va como leyenda del archivo (o del último de un álbum). Si el texto no cabe en una
        # leyenda, como antes: el aviso y debajo sus archivos.
        archivos = adjuntables(adjuntos, como_documento)
        if archivos and not botones and not citar and len(texto_plano(cuerpo)) <= LEYENDA_MAX:
            hecho = await _aviso_con_archivos(archivos, cuerpo, hilo)
            if hecho:
                aviso, ids = hecho
                if mensaje_id:
                    await guardar_copia(mensaje_id, {"chat": str(config.telegram_chat), "id": aviso, "hilo": hilo, "adjuntos": ids,
                                                     "leyenda": True, "fuente": [{"nombre": a.get("nombre", ""), "ruta": a.get("ruta", "")}
                                                                                 for a in adjuntos or []]})
                await asyncio.sleep(1)
                return True
        previa = bool((tarjeta or {}).get("vista_previa"))   # la noticia: la vista previa de su enlace (2026-11-14)
        codigo, r = await _enviar_detalle(cuerpo, html=True, tema=hilo, botones=botones, vista_previa=previa, citar=citar)
        if codigo == 400 and hilo and "thread" in str(r.get("description", "")).lower():
            hilo = await tema_de(canal, rehacer=True)
            codigo, r = await _enviar_detalle(cuerpo, html=True, tema=hilo, botones=botones, vista_previa=previa, citar=citar)
        if codigo == 400 and botones:   # un enlace que Telegram no acepta (p. ej. un nombre local): sin botón
            codigo, r = await _enviar_detalle(cuerpo, html=True, tema=hilo, vista_previa=previa, citar=citar)
        aviso = (r.get("result") or {}).get("message_id") if codigo == 200 else None
        ids: list[int] = []
        for ruta, nombre, metodo in (adjuntables(adjuntos, como_documento) if aviso else []):
            # Como documentos sueltos del tema, no como respuesta al aviso (2026-11-09, Edison: «deben ser como documentos
            # normales, sin responder el mensaje principal»).
            nuevo = await enviar_archivo(ruta, nombre, metodo, str(config.telegram_chat), "", hilo)
            if nuevo:
                ids.append(nuevo)
            await asyncio.sleep(0.5)
        if aviso and mensaje_id:
            await guardar_copia(mensaje_id, {"chat": str(config.telegram_chat), "id": aviso, "hilo": hilo, "adjuntos": ids,
                                             "fuente": [{"nombre": a.get("nombre", ""), "ruta": a.get("ruta", "")} for a in adjuntos or []]})
        await asyncio.sleep(1)
        return codigo == 200


def copia_citable(mensaje) -> int | None:
    """El id de la copia en el grupo de Telegram del mensaje que se cita (`mensajes.telegram`), o None (puro)."""
    copia = dict(getattr(mensaje, "telegram", None) or {}) if mensaje is not None else {}
    try:
        return int(copia["id"]) if copia.get("id") and str(copia.get("chat") or "") == str(config.telegram_chat) else None
    except (TypeError, ValueError):
        return None


MAX_ADJUNTOS = 6   # un aviso con más archivos sube los primeros; los demás se abren en Qillqa
LEYENDA_MAX = 1000   # Telegram admite 1024 caracteres de leyenda (sin contar el marcado)


async def _aviso_con_archivos(archivos: list[tuple[Path, str, str]], cuerpo: str, hilo: int | None) -> tuple[int, list[int]] | None:
    """Sube los archivos de un aviso con el aviso como leyenda: uno solo, con su leyenda; varios, en un álbum con la
    leyenda en el último. Fotos y documentos juntos (la imagen de un documento y su PDF, 2026-11-12): Telegram no los
    mezcla en un álbum; primero los documentos, sin leyenda, y al final las fotos con ella (como en un álbum, el texto
    cierra el grupo). → (id del mensaje con la leyenda, ids de los demás) o None si Telegram no lo aceptó."""
    fotos = [a for a in archivos if a[2] == "sendPhoto"]
    if fotos and len(fotos) < len(archivos):
        antes = await _subir_archivos([a for a in archivos if a[2] != "sendPhoto"], "", hilo)
        hecho = await _subir_archivos(fotos, cuerpo, hilo)
        previos = [*antes[1], antes[0]] if antes else []
        if not hecho:
            for mid in previos:   # sin el aviso, los documentos sueltos no se dejan
                await _mandar("deleteMessage", {"chat_id": str(config.telegram_chat), "message_id": mid})
            return None
        return hecho[0], [*previos, *hecho[1]]
    return await _subir_archivos(archivos, cuerpo, hilo)


async def _subir_archivos(archivos: list[tuple[Path, str, str]], cuerpo: str, hilo: int | None) -> tuple[int, list[int]] | None:
    chat = str(config.telegram_chat)
    if len(archivos) == 1:
        ruta, nombre, metodo = archivos[0]
        mid = await enviar_archivo(ruta, nombre, metodo, chat, cuerpo, hilo, html=True)
        return (mid, []) if mid else None
    fotos = all(m == "sendPhoto" for _, _, m in archivos)
    medios, abiertos = [], {}
    try:
        for i, (ruta, nombre, _m) in enumerate(archivos):
            item = {"type": "photo" if fotos else "document", "media": f"attach://a{i}"}
            if i == len(archivos) - 1 and cuerpo:
                item.update({"caption": cuerpo, "parse_mode": "HTML"})
            medios.append(item)
            abiertos[f"a{i}"] = (Path(nombre).name, Path(ruta).open("rb"))
        datos = {"chat_id": chat, "media": json.dumps(medios, ensure_ascii=False)}
        if hilo:
            datos["message_thread_id"] = hilo
        codigo, r = await _mandar("sendMediaGroup", datos, abiertos, espera=180)
    except OSError as e:
        log.warning("Telegram: no se pudo leer un archivo del aviso: %s", type(e).__name__)
        return None
    finally:
        for _n, fh in abiertos.values():
            fh.close()
    if codigo != 200:
        log.warning("Telegram no aceptó el álbum del aviso (%s): %s", codigo, r.get("description") or "sin detalle")
        return None
    for (ruta, _n, _m), subido in zip(archivos, r.get("result") or []):
        await anotar_propio(subido, ruta)
    ids = [m.get("message_id") for m in r.get("result") or [] if m.get("message_id")]
    return (ids[-1], ids[:-1]) if ids else None


def adjuntables(adjuntos: list[dict] | None, como_documento: bool = False) -> list[tuple[Path, str, str]]:
    """Qué archivos de un aviso del sistema suben (puro salvo el disco): los que existen, pesan ≤ 50 MB y no se repiten,
    hasta `MAX_ADJUNTOS`. → [(ruta, nombre, método)]."""
    vistos, salida = set(), []
    for a in adjuntos or []:
        ruta = Path(str(a.get("ruta") or ""))
        if not str(a.get("ruta") or "") or str(ruta) in vistos or not ruta.is_file() or ruta.stat().st_size > MAX_SUBIDA:
            continue
        vistos.add(str(ruta))
        nombre = a.get("nombre") or ruta.name
        ext, tam = ruta.suffix.lower(), ruta.stat().st_size
        salida.append((ruta, nombre, "sendPhoto" if ext in _FOTOS and tam <= MAX_FOTO and not como_documento else "sendDocument"))
    return salida[:MAX_ADJUNTOS]


async def reemplazar_adjuntos(copia: dict, adjuntos: list[dict], mensaje_id: int) -> None:
    """Los archivos de debajo de un aviso, por los vigentes: se borran los de antes y suben los nuevos como respuesta."""
    from rimay import control_bot

    if not control_bot.sale(await control_bot.leer()):
        return   # sin salida: lo que ya está en el grupo se deja, y nada nuevo sube (los de un aviso, siempre; 2026-11-23)
    async with _CANDADO_ENVIO:
        for viejo in copia.get("adjuntos") or []:
            await _mandar("deleteMessage", {"chat_id": copia["chat"], "message_id": viejo})
        ids = []
        for ruta, nombre, metodo in adjuntables(adjuntos):
            nuevo = await enviar_archivo(ruta, nombre, metodo, str(copia["chat"]), "", copia.get("hilo"))
            if nuevo:
                ids.append(nuevo)
    await guardar_copia(mensaje_id, {**copia, "adjuntos": ids,
                                     "fuente": [{"nombre": a.get("nombre", ""), "ruta": a.get("ruta", "")} for a in adjuntos]})


async def mover_copia(copia: dict, canal, texto: str, entidad: str, acciones: list[dict], tarjeta: dict, mensaje_id: int,
                      adjuntos: list[dict] | None = None, publicar: bool = True) -> bool:
    """El aviso pasó de tema en Qillqa: su copia sale del tema viejo y se publica en el nuevo, con sus archivos: los que
    manda quien lo mueve (`adjuntos`, los vigentes de la cosa) o, sin ellos, los de la copia.
    Un aviso que nunca estuvo en ESTE grupo (de antes del bot, o del grupo de prueba) no se publica al moverlo
    (2026-11-12, Edison: un recibido de octubre reapareció como nuevo; «no vuelvas a enviar»)."""
    from rimay import control_bot

    if not copia.get("id") or str(copia.get("chat")) != str(config.telegram_chat or ""):
        return False
    if not control_bot.sale(await control_bot.leer()):
        return False   # sin salida (2026-11-21): la copia vieja se deja donde está
    await retirar_copias([copia], getattr(canal, "nombre", "") or "")
    if not publicar or not es_tema_publico(canal):
        return False   # sin `publicar` (2026-12-16): de otro día, llega en su día, no hoy
    return await difundir_sistema(canal, texto, entidad, acciones, tarjeta, mensaje_id,
                                  list(adjuntos if adjuntos is not None else copia.get("fuente") or []))


# LOS AVISOS, CON SANGRÍA (2026-11-09, Edison, con un aviso corregido a mano: «fíjate en los espacios y sangrías… esta mejora
# debe aplicarse para todos»): el cargo de una persona va debajo de su nombre, alineado con él; lo que es un texto largo
# (el asunto literal, el contenido, el detalle) va en un bloque con sangría, que Telegram mantiene al partir las líneas.
_ETIQUETA_CON_CARGO = re.compile(r"^(\S{1,3} )\*([^*\n]{1,30}):\* (.+?) — (.+)$")
_CABECERA_DE_BLOQUE = re.compile(r"^\S{1,3} [A-ZÁÉÍÓÚÑ ]{3,30}:$")
# Solo donde «A — B» es una persona o entidad y su cargo (en «Acción requerida: Ninguna — solo conocimiento» es otra cosa).
ETIQUETAS_DE_PERSONA = {"remitente", "para", "propone", "proponente", "destinatario", "dirigido a", "de", "solicitante", "firma"}
# El espacio duro: Telegram no lo recorta ni lo junta, y mide lo mismo (~¼ de eme) en toda fuente; el espacio de cifra
# (U+2007) que se usó primero midió un espacio común en el cliente de Edison y quedó corto a la mitad (2026-11-09).
SANGRIA = "\u00a0"
# LO QUE SE COPIA CON UN TOQUE (2026-11-09, Edison: «en Telegram podemos poner una sección para copiar directamente del
# chat; aprovecharla donde se requiera copiar un código o un número»): en Telegram, el texto en <code> se copia al tocarlo.
# El número del documento (para citarlo en la respuesta), el registro STD, el expediente, a qué responde y con qué se
# respondió, el oficio de un pedido y el CUI de un proyecto.
ETIQUETAS_COPIABLES = {"registro std", "expediente", "expediente en la entidad", "responde a", "respondido con", "oficio",
                       "cui", "código", "codigo", "n.°"}
_ETIQUETA_COPIABLE = re.compile(r"^(\S{1,3} )\*([^*\n]{1,30}):\* (N\.° )?(.+)$")
_DOCUMENTO_COPIABLE = re.compile(r"^(📄|📑) \*([^*\n]*\d[^*\n]*)\*$")


def _copiable(valor: str) -> str:
    """«*Oficio N° 12*» o «2430252» → el valor en negrita (puro). Antes iba en <code> para copiarlo con un toque; en el
    celular se veía como código, así que va en negrita (2026-11-10, Edison: «desactivar esa función de copiar y solo poner
    en negrita»)."""
    return f"<b>{_html.escape(valor.strip('*').strip(), quote=False)}</b>"
# El cargo empieza donde empieza la ETIQUETA, debajo de «Remitente», no del nombre (2026-11-09, Edison, con una línea roja
# en la captura: «algunos cargos son largos y queda poco espacio»): la sangría mide solo el emoji y su espacio, lo mismo en
# toda etiqueta (medido en su captura: 7 espacios duros).
SANGRIA_CARGO = 7


def formato_aviso(texto: str) -> str:
    """El texto de un aviso del sistema en el HTML del Bot API, con sus sangrías (puro)."""
    salida: list[str] = []
    en_bloque = False
    for linea in (texto or "").split("\n"):
        if en_bloque and not linea.strip():
            salida[-1] += "</blockquote>"
            en_bloque = False
        m = _ETIQUETA_CON_CARGO.match(linea)
        if m and not en_bloque and m.group(2).strip().lower() in ETIQUETAS_DE_PERSONA:
            emoji, etiqueta, nombre, cargo = m.groups()
            # El cargo, en la línea siguiente y sin sangría (2026-11-10, Edison: «en el celular no se ve tan bien»).
            salida.append(f"{_html.escape(emoji, quote=False)}<b>{_html.escape(etiqueta, quote=False)}:</b> {formato_html(nombre)}\n"
                          f"{formato_html(cargo)}")
            continue
        d = _DOCUMENTO_COPIABLE.match(linea) if not en_bloque else None
        if d:
            salida.append(f"{d.group(1)} {_copiable('*' + d.group(2) + '*')}")
            continue
        c = _ETIQUETA_COPIABLE.match(linea) if not en_bloque else None
        if c and c.group(2).strip().lower() in ETIQUETAS_COPIABLES:
            emoji, etiqueta, prefijo, valor = c.groups()
            salida.append(f"{_html.escape(emoji, quote=False)}<b>{_html.escape(etiqueta, quote=False)}:</b> "
                          f"{_html.escape(prefijo or '', quote=False)}{_copiable(valor)}")
            continue
        if _CABECERA_DE_BLOQUE.match(linea.strip()) and not en_bloque:
            salida.append(formato_html(linea))
            salida.append("<blockquote>")
            en_bloque = True
            continue
        if en_bloque and salida[-1] == "<blockquote>":
            salida[-1] += formato_html(linea)
        else:
            salida.append(formato_html(linea))
    if en_bloque:
        salida[-1] += "</blockquote>"
    return "\n".join(salida).replace("<blockquote>\n", "<blockquote>")


def cuerpo_aviso(canal, texto: str, tarjeta: dict | None, con_tema: bool) -> str:
    """El aviso en HTML: arriba quien lo firma (sin temas en el grupo, al menos el nombre del tema) y el texto."""
    cuerpo = formato_aviso(texto)
    firma = str((tarjeta or {}).get("firma") or "") or ("" if con_tema else (canal.nombre or ""))
    # «Qillqa» arriba repite el nombre del bot, que Telegram ya muestra (2026-11-09, Edison): sin esa firma.
    firma = "" if firma.strip().casefold() == "qillqa" else firma
    return f"<b>{_html.escape(firma, quote=False)}</b>\n{cuerpo}" if firma else cuerpo


async def guardar_copia(mensaje_id: int, copia: dict) -> None:
    """Anota en el mensaje de Qillqa dónde quedó su copia en Telegram (para borrarla o editarla después). Desde el
    2026-12-07 sella además CUÁNDO salió (`enviado_en`, solo la primera vez: editarla o reemplazar sus archivos vuelve a
    pasar por aquí y la fecha de salida no cambia); el indicador de Qillqa la muestra en la ficha del registro."""
    if not copia.get("id"):
        return
    from sqlalchemy import update

    from rimay.db import SesionRimay
    from rimay.modelos import Mensaje

    async with SesionRimay() as sesion:
        await sesion.execute(update(Mensaje).where(Mensaje.id == mensaje_id).values(telegram=con_salida(copia)))
        await sesion.commit()


async def _sacar_del_grupo(copia: dict, linea: str) -> tuple[bool, bool, str]:
    """Saca del grupo una copia de un aviso del SISTEMA: borra primero sus archivos y después el mensaje; lo que Telegram
    ya no deja borrar (pasadas 48 horas y el bot sin ser administrador del grupo) queda reducido a `linea`, sin botones.
    → (si el mensaje se borró, si quedó reducido a `linea`, lo que dijo Telegram cuando no se pudo ni lo uno ni lo otro).
    Lo comparten `retirar_copias` (la limpieza del sistema sobre sus propios avisos) y `quitar_copia` (la orden puntual
    de una persona desde la ficha, 2026-12-07); la copia de una PERSONA tiene su propio camino
    (`borrar_copia_persona`), que borra el mensaje antes que sus archivos. No toma el candado de envío: lo toma quien llama."""
    for adjunto in copia.get("adjuntos") or []:   # los archivos que subieron con el aviso, primero
        await _mandar("deleteMessage", {"chat_id": config.telegram_chat, "message_id": adjunto})
    codigo, cuerpo = await _mandar("deleteMessage", {"chat_id": config.telegram_chat, "message_id": copia["id"]})
    if codigo == 200:
        return True, False, ""
    campo, metodo = ("caption", "editMessageCaption") if copia.get("leyenda") else ("text", "editMessageText")
    editado, respuesta = await _mandar(metodo, {"chat_id": config.telegram_chat, "message_id": copia["id"], campo: linea,
                                                "reply_markup": json.dumps({"inline_keyboard": []})})
    if editado == 200:
        return False, True, ""
    return False, False, str(respuesta.get("description") or cuerpo.get("description") or "")


async def retirar_copias(copias: list[dict], destino: str = "") -> int:
    """Borra en el grupo las copias de avisos que se retiraron en Qillqa (pasaron de tema, o la cosa salió del tablero).
    Telegram no deja borrar lo de más de 48 horas: entonces la copia se reduce a una línea («↪️ Pasó a «Enviados».»),
    sin botones. Es la limpieza del propio sistema sobre SUS avisos (reemplazo, cambio de tema, salir del tablero): no
    depende de «Borrar también en Telegram», que es para lo que borra una persona (2026-11-23). → cuántas se borraron."""
    borradas = 0
    async with _CANDADO_ENVIO:
        for c in copias:
            if str(c.get("chat")) != str(config.telegram_chat) or not c.get("id"):
                continue
            borrada, _, _ = await _sacar_del_grupo(c, f"↪️ Pasó a «{destino}»." if destino else "↪️ Ya no está vigente.")
            borradas += int(borrada)
            await asyncio.sleep(0.4)
    return borradas


# --- quitar del grupo la copia de UN aviso, desde la ficha del registro (2026-12-07) -------------------------------
# El 2026-12-07 una secretaria quiso borrar un aviso del bot desde Telegram Desktop y marcó «Delete all from Qillqa»: se
# fueron todas las copias del bot, de todos los temas. Decisión de Edison: lo que Qillqa manda a Telegram se gobierna
# desde Qillqa, no desde el cliente de Telegram. `quitar_copia` es esa orden puntual —una persona, un mensaje— y por eso
# NO depende de «Borrar también en Telegram» (`control_bot.borra_en_telegram`, apagado en producción), que gobierna la
# sincronización automática de lo que una persona borra en el chat. El aviso sigue vivo en Qillqa: solo deja de verse allá.

LINEA_COPIA_QUITADA = "🚫 Copia retirada desde Qillqa. El aviso sigue ahí."


def con_salida(copia: dict, ahora: datetime | None = None) -> dict:
    """La copia con la fecha en que salió al grupo, si aún no la tenía (puro): lo ya sellado no se vuelve a sellar."""
    c = dict(copia or {})
    if not c.get("enviado_en"):
        c["enviado_en"] = (ahora or datetime.now(timezone.utc)).isoformat()
    return c


def con_quitado(copia: dict, ahora: datetime | None = None) -> dict:
    """La copia anotada como quitada del grupo, SIN perder nada de lo demás (puro). El indicador necesita distinguir
    «nunca salió» (sin `id`) de «salió y se quitó» (con `id` y `quitado_en`): por eso no se vacía la anotación."""
    return {**dict(copia or {}), "quitado_en": (ahora or datetime.now(timezone.utc)).isoformat()}


def motivo_para_quitar(mensaje, copia: dict) -> str:
    """Por qué NO se puede quitar la copia de `mensaje` (una frase en español para la persona), o "" si se puede (puro).
    `mensaje` es la fila del chat (o None si no existe); `copia`, su anotación de Telegram."""
    if mensaje is None:
        return "El mensaje no existe."
    if getattr(mensaje, "autor_id", None) is not None:
        return "Este mensaje lo escribió una persona: solo se quitan las copias de los avisos del sistema."
    if getattr(mensaje, "eliminado_en", None) is not None:
        return "El aviso ya se retiró en Qillqa: su copia sale del grupo con él."
    if not (copia or {}).get("id"):
        return "El aviso no salió al grupo de Telegram: no hay copia que quitar."
    if (copia or {}).get("quitado_en"):
        return "La copia ya se había quitado del grupo."
    if str((copia or {}).get("chat")) != str(config.telegram_chat or ""):
        return "La copia está en otro grupo de Telegram, no en el de la entidad."
    return ""


async def quitar_copia(mensaje_id: int) -> dict:
    """Quita del grupo de Telegram la copia del aviso `mensaje_id` SIN tocarlo en Qillqa (el aviso sigue vivo en el chat;
    solo desaparece del grupo) → {quitado, motivo}. `quitado` es verdadero cuando la copia dejó de ser un aviso allá:
    borrada, o reducida a una línea sobria si Telegram ya no deja borrarla. `motivo` cuenta en una frase qué pasó. La
    copia queda anotada con `quitado_en` (2026-12-07)."""
    from sqlalchemy import update

    from rimay import control_bot
    from rimay.db import SesionRimay
    from rimay.modelos import Mensaje

    if not activo():
        return {"quitado": False, "motivo": "El puente con Telegram está apagado: no hay a qué grupo pedirlo."}
    await control_bot.leer()   # el ajuste vigente, como lo lee cada llamada al Bot API (`_mandar`)
    if control_bot.callado():
        # En pausa el bot no escribe en el grupo: borrar sí lo dejaría Telegram, pero la línea de respaldo no saldría y
        # la copia quedaría a medias. La orden espera a que se le quite la pausa.
        return {"quitado": False, "motivo": "El bot está en pausa: la copia sigue en el grupo. Quítele la pausa y repita."
                if control_bot.pausado() else "La sincronización con Telegram está en «ninguno»: la copia sigue en el grupo."}
    async with SesionRimay() as sesion:
        m = await sesion.get(Mensaje, int(mensaje_id))
        copia = dict((m.telegram or {}) if m is not None else {})
        motivo = motivo_para_quitar(m, copia)
        if motivo:
            return {"quitado": False, "motivo": motivo}
        async with _CANDADO_ENVIO:
            borrada, reducida, dijo = await _sacar_del_grupo(copia, LINEA_COPIA_QUITADA)
        if not borrada and not reducida:
            # Telegram no la borró NI aceptó dejar la línea (el bot ya no está en el grupo, el grupo cambió): la copia
            # sigue como estaba y no se anota nada, para que la orden se pueda repetir tal cual.
            return {"quitado": False, "motivo": f"Telegram rechazó quitar la copia ({dijo}): el aviso sigue en el grupo."}
        await sesion.execute(update(Mensaje).where(Mensaje.id == m.id).values(telegram=con_quitado(copia)))
        await sesion.commit()
    log.info("copia de Telegram quitada desde Qillqa: mensaje %s%s", mensaje_id, "" if borrada else " (reducida a una línea)")
    return {"quitado": True, "motivo": "La copia salió del grupo; el aviso sigue en Qillqa." if borrada else
            "Telegram ya no deja borrar un mensaje de más de 48 horas: la copia quedó reducida a una línea en el grupo."}


async def editar_copia(canal, texto: str, entidad: str, acciones: list[dict], tarjeta: dict, mensaje_id: int, copia: dict,
                       adjuntos: list[dict] | None = None) -> bool:
    """El aviso se puso al día en Qillqa (otra hora, otro estado del trámite): su copia en Telegram, igual; y si sus
    archivos cambiaron (la ficha de una actividad con otra hora), los de debajo se cambian por los nuevos."""
    from rimay import control_bot

    if not control_bot.sale(await control_bot.leer()):
        return False
    cambian = adjuntos is not None and copia.get("id") and sorted(a.get("ruta", "") for a in adjuntos) != sorted(
        a.get("ruta", "") for a in copia.get("fuente") or [])
    if copia.get("leyenda"):
        return await _editar_leyenda(canal, texto, tarjeta, mensaje_id, copia, adjuntos if cambian else None)
    if cambian:
        en_segundo_plano(reemplazar_adjuntos(copia, adjuntos, mensaje_id))
    if str(copia.get("chat")) != str(config.telegram_chat) or not copia.get("id") or not (texto or "").strip():
        return False
    async with _CANDADO_ENVIO:
        datos = {"chat_id": config.telegram_chat, "message_id": copia["id"], "parse_mode": "HTML",
                 "text": cuerpo_aviso(canal, texto, tarjeta, con_tema=bool(copia.get("hilo")) or es_general(canal)),
                 "disable_web_page_preview": not (tarjeta or {}).get("vista_previa")}
        botones = botones_tarjeta(acciones, entidad, texto, mensaje_id)
        if botones:
            datos["reply_markup"] = json.dumps(botones)
        codigo, r = await _mandar("editMessageText", datos)
        await asyncio.sleep(0.4)
        return codigo == 200 or "not modified" in str(r.get("description", "")).lower()


async def _editar_leyenda(canal, texto: str, tarjeta: dict, mensaje_id: int, copia: dict, nuevos: list[dict] | None) -> bool:
    """El aviso que va como leyenda de su archivo, puesto al día: la leyenda, y si su único archivo cambió (la ficha de
    una actividad con otra hora), el archivo con ella (editMessageMedia). En un álbum cambia solo la leyenda."""
    if str(copia.get("chat")) != str(config.telegram_chat) or not copia.get("id") or not (texto or "").strip():
        return False
    cuerpo = cuerpo_aviso(canal, texto, tarjeta, con_tema=bool(copia.get("hilo")) or es_general(canal))
    async with _CANDADO_ENVIO:
        archivos = adjuntables(nuevos) if nuevos is not None else []   # los de un aviso suben siempre (2026-11-23)
        if len(archivos) == 1 and not copia.get("adjuntos"):
            ruta, nombre, metodo = archivos[0]
            medio = {"type": "photo" if metodo == "sendPhoto" else "document", "media": "attach://a0",
                     "caption": cuerpo, "parse_mode": "HTML"}
            try:
                with Path(ruta).open("rb") as fh:
                    codigo, r = await _mandar("editMessageMedia", {"chat_id": config.telegram_chat, "message_id": copia["id"],
                                                                   "media": json.dumps(medio, ensure_ascii=False)},
                                              {"a0": (Path(nombre).name, fh)}, espera=120)
            except OSError:
                codigo, r = 0, {}
            if codigo == 200:
                await anotar_propio((r or {}).get("result") or {}, ruta)
                await guardar_copia(mensaje_id, {**copia, "fuente": [{"nombre": a.get("nombre", ""), "ruta": a.get("ruta", "")}
                                                                     for a in nuevos]})
                return True
        codigo, r = await _mandar("editMessageCaption", {"chat_id": config.telegram_chat, "message_id": copia["id"],
                                                         "caption": cuerpo, "parse_mode": "HTML"})
        await asyncio.sleep(0.4)
        return codigo == 200 or "not modified" in str(r.get("description", "")).lower()


# Lo último que se le dijo a Telegram de cada tema (nombre, ícono): un cambio de un tema no vuelve a editar los otros 55,
# que Telegram rechaza con TOPIC_NOT_MODIFIED y que, en ráfaga, lo hacen frenar (429; 2026-11-10, el cambio a «Tools ·»).
_SINCRONIZADO: dict[str, str] = {}
SIN_ICONO = "|sin-icono"


def _huella_de_tema(canal, hilo) -> str:
    """Lo que el grupo muestra de un tema (puro): su hilo, su nombre y los íconos candidatos de su sección. Si es la misma
    de la última vez, no hay nada que mandarle a Telegram."""
    return "|".join((str(hilo), (getattr(canal, "nombre", "") or "Tema")[:128], ",".join(ICONO_SECCION.get(seccion_de(canal), ()))))


async def sincronizar_temas(solo: int | None = None) -> int:
    """Al arrancar (2026-11-09): cada tema de Telegram con el nombre y el ícono de sección de su tema de Qillqa; el de un
    tema archivado y el que se creó para el General de Qillqa (ahora es el General del grupo) se BORRAN del grupo con sus
    mensajes (son copias: el original queda en Qillqa) y salen del mapa. → cuántos se tocaron.

    Solo se le manda a Telegram lo que cambió (2026-11-10): la huella de cada tema ya puesto al día se guarda con el mapa
    (`sincronizado`), así un reinicio sin cambios no edita ningún tema ni deja «tema editado» en el grupo: la única
    llamada es `getChat` (una vez por proceso, `es_foro`), que dice si el grupo tiene temas antes de leer la base. Con
    `solo` (el id de un canal), mira ese tema y ningún otro."""
    from rimay import control_bot

    if not control_bot.sale(await control_bot.leer()):
        return 0   # sin salida (2026-11-21): los temas del grupo no se tocan
    if not lee_el_grupo() or not await es_foro():
        return 0
    from rimay.db import SesionRimay
    from rimay.modelos import Canal

    async with SesionRimay() as sesion:
        temas = await _leer_temas(sesion)
        a_ver = {k: v for k, v in temas.items() if solo is None or k == str(solo)}
        extra = await _leer_extra(sesion) if a_ver else {}
        canales = {str(c.id): c for c in [await sesion.get(Canal, int(cid)) for cid in a_ver] if c is not None}
    adoptados = set(extra.get("adoptados") or [])
    # Sin «Borrar también en Telegram» (2026-11-23, de fábrica), un tema archivado o apagado se CIERRA en el grupo, como uno
    # adoptado: sus mensajes quedan.
    cerrar_siempre = not control_bot.borra_en_telegram(await control_bot.leer())
    guardadas = extra.get("sincronizado") or {}
    pendientes: list[tuple[str, int, object, str]] = []   # (canal, hilo, tema, huella); sin huella = sale del grupo
    for cid, hilo in a_ver.items():
        c = canales.get(cid)
        if c is None:
            continue
        if c.archivado or es_general(c) or getattr(c, "en_telegram", True) is False:
            pendientes.append((cid, hilo, c, ""))
            continue
        huella = _huella_de_tema(c, hilo)
        if huella not in (guardadas.get(cid), _SINCRONIZADO.get(cid)):
            pendientes.append((cid, hilo, c, huella))
    if not pendientes:
        return 0
    tocados = 0
    quitar: list[str] = []
    nuevas: dict[str, str] = {}
    async with _CANDADO_ENVIO:
        for cid, hilo, c, huella in pendientes:
            if not huella:
                if hilo in adoptados or cerrar_siempre:
                    # Lo creó una persona y tiene su historia (2026-11-09, el grupo de la entidad): se CIERRA, nunca se borra.
                    codigo, r = await _mandar("closeForumTopic", {"chat_id": config.telegram_chat, "message_thread_id": hilo})
                    if codigo == 200 or "not_modified" in str(r.get("description", "")).lower():
                        quitar.append(cid)
                        log.info("Telegram: tema «%s» cerrado en el grupo (adoptado: su historia queda).", c.nombre)
                    continue
                codigo, r = await _mandar("deleteForumTopic", {"chat_id": config.telegram_chat, "message_thread_id": hilo})
                if codigo == 200 or "not found" in str(r.get("description", "")).lower():
                    quitar.append(cid)
                    log.info("Telegram: tema «%s» borrado del grupo (%s).", c.nombre,
                             "archivado" if c.archivado else "es el General" if es_general(c) else "apagado para Telegram")
            else:
                datos = {"chat_id": config.telegram_chat, "message_thread_id": hilo, "name": (c.nombre or "Tema")[:128]}
                icono = await icono_de(c)
                if icono:
                    datos["icon_custom_emoji_id"] = icono
                codigo, r = await _mandar("editForumTopic", datos)
                if codigo == 200 or "not_modified" in str(r.get("description", "")).lower():
                    _SINCRONIZADO[cid] = huella
                    # Sin ícono (Telegram no dio su lista) la huella se guarda distinta: el próximo arranque lo reintenta.
                    nuevas[cid] = huella if icono else huella + SIN_ICONO
            if codigo == 200:
                tocados += 1
            await asyncio.sleep(0.4)
    if quitar or nuevas:
        async with SesionRimay() as sesion:
            if quitar:
                await _guardar_temas(sesion, {k: v for k, v in temas.items() if k not in quitar})
            if nuevas:
                try:
                    await _guardar_huellas(sesion, {k: v for k, v in nuevas.items() if k not in quitar})
                except Exception as e:  # noqa: BLE001 — sin la huella, el próximo arranque repite la puesta al día
                    log.warning("Telegram: no se pudo recordar lo sincronizado (%s).", type(e).__name__)
    return tocados


async def cerrar_tema_fusionado(origen, destino) -> bool:
    """Un tema se fusionó en otro (2026-11-09): su tema de Telegram NO se borra (su historia queda para leer); se le
    deja una última línea, se renombra «Origen → Destino» y se CIERRA (nadie escribe más ahí), y sale del mapa: lo nuevo
    va al tema del destino."""
    if not lee_el_grupo() or not await es_foro():
        return False
    from rimay.db import SesionRimay

    async with SesionRimay() as sesion:
        temas = await _leer_temas(sesion)
        hilo = temas.pop(str(origen.id), None)
        await _guardar_temas(sesion, temas)
    if not hilo:
        return False
    async with _CANDADO_ENVIO:
        await _enviar_detalle(f"📦 Este tema se unió a <b>{_html.escape(destino.nombre or '', quote=False)}</b>. Lo nuevo "
                              "llega allá; aquí queda la historia para consultarla.", html=True, tema=hilo)
        nombre = f"{origen.nombre} → {destino.nombre}"[:128]
        await _mandar("editForumTopic", {"chat_id": config.telegram_chat, "message_thread_id": hilo, "name": nombre})
        codigo, _ = await _mandar("closeForumTopic", {"chat_id": config.telegram_chat, "message_thread_id": hilo})
    log.info("Telegram: tema «%s» cerrado en el grupo (se fusionó en «%s»).", origen.nombre, destino.nombre)
    return codigo == 200


# --- adoptar los temas de un grupo que ya existe (2026-11-09, Edison: «la mayor cantidad posible adoptar lo que existe y
# actualizar el nombre y los íconos, para no lidiar con fusionar… esa información no se debe perder») -------------------
# Telegram no deja a un bot listar los temas ni leer su historia, ni mover mensajes de un tema a otro. Por eso se adopta
# DESDE el tema: quien administra escribe ahí `/vincular <tema>` y ese tema pasa a ser el de Qillqa (nombre e ícono de
# Qillqa; su historia, intacta). `/fusionar <tema>` cierra un tema que sobra con su historia y lo que aún se escriba en él
# entra al tema de Qillqa. `/temas` lista los temas de Qillqa con su clave. Un tema adoptado no se borra jamás.

ORDENES_DE_TEMAS = ("/vincular", "/fusionar", "/temas", "/presentar")


def nombre_del_tema(mensaje: dict) -> str:
    """El nombre del tema de Telegram en que se escribió (el mensaje de su creación viaja como `reply_to_message`)."""
    r = mensaje.get("reply_to_message") or {}
    return str((r.get("forum_topic_created") or {}).get("name") or "")


async def canal_por_texto(sesion, texto: str):
    """El tema de Qillqa que nombra `texto`: por su clave o por su nombre (sin tildes ni mayúsculas). None si ninguno o varios."""
    from sqlalchemy import select

    from rimay import chat as svc
    from rimay.modelos import Canal

    buscado = svc.slug(texto)
    if not buscado:
        return None
    temas = [c for c in (await sesion.execute(select(Canal).where(Canal.clase == "tema", Canal.archivado.is_(False)))).scalars()
             if es_tema_publico(c)]
    exactos = [c for c in temas if c.clave == texto.strip() or svc.slug(c.clave) == buscado or svc.slug(c.nombre) == buscado]
    if len(exactos) == 1:
        return exactos[0]
    parecidos = [c for c in temas if buscado in svc.slug(c.nombre)]
    return parecidos[0] if len(parecidos) == 1 else None


async def orden_de_temas(texto: str, cuenta: str | None, hilo: int | None, mensaje: dict) -> bool:
    """`/vincular`, `/fusionar` y `/temas` (solo el administrador de Qillqa). → si era una de ellas."""
    from rimay import chat as svc
    from rimay.db import SesionRimay
    from rimay.modelos import Canal
    from sqlalchemy import select

    orden, _, arg = (texto or "").strip().partition(" ")
    orden = orden.lower().split("@")[0]
    if orden not in ORDENES_DE_TEMAS:
        return False
    responder = mensaje.get("message_id")
    autor = await _autor(cuenta) if cuenta else None
    if autor is None or autor.rol != "administrador":
        await enviar("🔒 Solo el administrador de Qillqa ordena los temas del grupo.", responder_a=responder)
        return True
    async with SesionRimay() as sesion:
        if orden == "/temas" and arg.strip().lower() in ("crear", "pendientes"):
            hecho = await (crear_los_que_faltan(sesion) if arg.strip().lower() == "crear" else temas_pendientes(sesion))
            for parte in __import__("rimay.ordenes_formato", fromlist=["partir"]).partir(hecho):
                await enviar(parte, responder_a=responder, html=True)
            return True
        if orden == "/presentar":
            hecho = await presentar(sesion, hilo, todos=arg.strip().lower() == "todos")
            if hecho:
                await enviar(hecho, responder_a=responder, html=True, tema=hilo)
            return True
        if orden == "/temas":
            temas = [c for c in (await sesion.execute(select(Canal).where(Canal.clase == "tema", Canal.archivado.is_(False)))).scalars()
                     if es_tema_publico(c)]
            por_seccion: dict[str, list[str]] = {}
            for c in sorted(temas, key=lambda c: (svc.ORDEN_TEMAS.index(c.clave) if c.clave in svc.ORDEN_TEMAS else 999, c.nombre)):
                por_seccion.setdefault(seccion_de(c) or "Otros temas", []).append(f"• {_html.escape(c.nombre, quote=False)} · <code>{_html.escape(c.clave or str(c.id), quote=False)}</code>")
            cuerpo = "\n\n".join(f"<b>{_html.escape(s_, quote=False)}</b>\n" + "\n".join(l) for s_, l in por_seccion.items())
            for parte in __import__("rimay.ordenes_formato", fromlist=["partir"]).partir("🗂 <b>TEMAS DE QILLQA</b>\n<i>/vincular &lt;clave&gt; dentro de un tema lo adopta; /fusionar &lt;clave&gt; lo cierra y lo une.</i>\n\n" + cuerpo):
                await enviar(parte, responder_a=responder, html=True)
            return True
        if not hilo:
            await enviar("Escriba la orden DENTRO del tema de Telegram que quiere vincular o fusionar (no en el General).", responder_a=responder)
            return True
        canal = await canal_por_texto(sesion, arg)
        if canal is None or es_general(canal):
            await enviar(f"No encuentro un solo tema de Qillqa llamado «{arg.strip()}». Escriba /temas para ver las claves.", responder_a=responder)
            return True
        if orden == "/vincular":
            hecho = await vincular(sesion, canal, hilo)
        else:
            hecho = await fusionar_hilo(sesion, canal, hilo, nombre_del_tema(mensaje))
    await enviar(hecho, responder_a=responder, html=True)
    return True


async def _publicos(sesion) -> list:
    from rimay import chat as svc
    from rimay.modelos import Canal
    from sqlalchemy import select

    temas = [c for c in (await sesion.execute(select(Canal).where(Canal.clase == "tema", Canal.archivado.is_(False)))).scalars()
             if es_tema_publico(c) and not es_general(c) and getattr(c, "en_telegram", True) is not False]
    return sorted(temas, key=lambda c: (svc.ORDEN_TEMAS.index(c.clave) if c.clave in svc.ORDEN_TEMAS else 999, c.nombre))


async def temas_pendientes(sesion) -> str:
    """Los temas de Qillqa que aún no tienen tema en este grupo (para la adopción)."""
    mapa = await _leer_temas(sesion)
    faltan = [c for c in await _publicos(sesion) if str(c.id) not in mapa]
    estado = "abierta: el bot crea los que falten" if await puede_crear_temas(sesion) else \
        "en adopción: el bot no crea temas"
    if not faltan:
        return f"✅ Todos los temas de Qillqa ya tienen su tema en este grupo.\n<i>Creación {estado}.</i>"
    lineas = [f"• {_html.escape(c.nombre, quote=False)} · <code>{_html.escape(c.clave or str(c.id), quote=False)}</code>" for c in faltan]
    return (f"🗂 <b>SIN TEMA EN ESTE GRUPO</b>\n<i>{len(faltan)} · creación {estado}</i>\n\n" + "\n".join(lineas)
            + "\n\n<i>Si el grupo ya tiene un tema para uno: /vincular &lt;clave&gt; dentro de ese tema. "
              "Los demás los crea /temas crear.</i>")


async def crear_los_que_faltan(sesion) -> str:
    """Abre la creación de temas en el grupo y crea, uno a uno, los temas de Qillqa que aún no tienen el suyo. Nunca
    toca ni borra los que ya existen."""
    await _marcar(sesion, crear=True)
    mapa = await _leer_temas(sesion)
    faltan = [c for c in await _publicos(sesion) if str(c.id) not in mapa]
    creados = []
    for c in faltan:
        if await tema_de(c):
            creados.append(c.nombre)
        await asyncio.sleep(1)
    return (f"✅ Creación de temas abierta. Creados {len(creados)} de {len(faltan)} que faltaban."
            + ("\n" + "\n".join(f"• {_html.escape(n, quote=False)}" for n in creados) if creados else ""))


def presentacion(canal) -> str:
    """El mensaje de inicio de un tema: qué es y lo principal que el bot hace ahí. Breve."""
    from rimay import ordenes, ordenes_extra

    ordenes_extra.cargar()
    propias = [o for o in ordenes.del_tema(canal.clave or "") if o.permiso != "administrador" and o.nombre not in ("menu", "start")]
    principales = ([o for o in propias if o.menu] or propias)[:6]
    lineas = [f"/{o.nombre} · {_html.escape(o.descripcion, quote=False)}" for o in principales]
    partes = [f"🧭 <b>{_html.escape((canal.nombre or '').upper(), quote=False)}</b>"]
    if (canal.descripcion or "").strip():
        partes.append(f"<i>{_html.escape(canal.descripcion.strip(), quote=False)}</i>")
    if lineas:
        partes.append("<b>Aquí puede pedir</b>\n" + "\n".join(lineas))
    partes.append("<i>Todo lo de este tema: /ayuda</i>")
    return "\n\n".join(partes)


async def presentar(sesion, hilo: int | None, todos: bool = False) -> str:
    """El mensaje de inicio (2026-11-10, Edison: «ingresar con un mensaje de inicio de cada tema»). Dentro de un tema, el
    de ese tema; con «todos», uno en cada tema del grupo que aún no lo tuvo (una sola vez por tema: se recuerda en
    `presentados`). Nunca se repite solo ni al arrancar."""
    from rimay.modelos import Canal

    mapa = await _leer_temas(sesion)
    ya = set(str(x) for x in (await _ajuste_del_grupo(sesion)).get("presentados") or [])
    if not todos:
        canal = await _canal_de_hilo(sesion, hilo) if hilo else None
        if canal is None:
            return "Escriba /presentar dentro de un tema vinculado a Qillqa (o /presentar todos)."
        await _enviar_detalle(presentacion(canal), html=True, tema=hilo)
        await _marcar(sesion, presentados=sorted(ya | {str(canal.id)}))
        return ""
    hechos = []
    for cid, h in mapa.items():
        if cid in ya:
            continue
        canal = await sesion.get(Canal, int(cid))
        if canal is None or not es_tema_publico(canal) or es_general(canal):
            continue
        async with _CANDADO_ENVIO:
            codigo, _ = await _enviar_detalle(presentacion(canal), html=True, tema=h)
        if codigo == 200:
            hechos.append(cid)
            await _marcar(sesion, presentados=sorted(ya | set(hechos)))
        await asyncio.sleep(3)   # Telegram limita ~20 mensajes por minuto en un grupo
    return f"✅ Mensaje de inicio publicado en {len(hechos)} temas." + (" Los demás ya lo tenían." if ya else "")


async def vincular(sesion, canal, hilo: int) -> str:
    """Este tema de Telegram pasa a ser el de `canal`: se renombra con el nombre de Qillqa y su ícono, y su historia queda.
    El tema que el bot había creado antes para `canal` (si había otro) se cierra con lo suyo y sigue llevando a `canal`."""
    temas, extra = await _leer_temas(sesion), await _leer_extra(sesion)
    anterior = temas.get(str(canal.id))
    for cid, h in list(temas.items()):
        if h == hilo:
            temas.pop(cid)          # estaba vinculado a otro tema de Qillqa
    temas[str(canal.id)] = hilo
    extra["alias"].pop(str(hilo), None)
    extra["adoptados"] = sorted(set(extra["adoptados"]) | {hilo})
    if anterior and anterior != hilo:
        extra["alias"][str(anterior)] = canal.id
    await _guardar_temas(sesion, temas)
    await _guardar_extra(sesion, extra)
    async with _CANDADO_ENVIO:
        datos = {"chat_id": config.telegram_chat, "message_thread_id": hilo, "name": (canal.nombre or "Tema")[:128]}
        icono = await icono_de(canal)
        if icono:
            datos["icon_custom_emoji_id"] = icono
        codigo, r = await _mandar("editForumTopic", datos)
        if anterior and anterior != hilo:
            await _enviar_detalle(f"📦 Este tema pasó a otro: <b>{_html.escape(canal.nombre or '', quote=False)}</b>. Aquí queda lo anterior.",
                                  html=True, tema=anterior)
            await _mandar("editForumTopic", {"chat_id": config.telegram_chat, "message_thread_id": anterior,
                                             "name": f"{canal.nombre} (anterior)"[:128]})
            await _mandar("closeForumTopic", {"chat_id": config.telegram_chat, "message_thread_id": anterior})
    log.info("Telegram: tema %s del grupo vinculado a «%s».", hilo, canal.nombre)
    aviso = "" if codigo == 200 or "not_modified" in str(r.get("description", "")).lower() else \
        f"\n⚠️ No pude renombrarlo ({_html.escape(str(r.get('description') or codigo), quote=False)}): ¿el bot puede gestionar temas?"
    return (f"✅ Este tema ahora es <b>{_html.escape(canal.nombre or '', quote=False)}</b> de Qillqa. Lo que se escriba aquí entra a "
            f"ese tema y sus avisos llegan aquí. La historia de este tema sigue completa.{aviso}")


async def fusionar_hilo(sesion, canal, hilo: int, nombre_viejo: str = "") -> str:
    """Este tema de Telegram se une a `canal`: queda con su historia, renombrado «Viejo → Nuevo» y CERRADO; lo que aún se
    escriba en él (quien administra puede) entra a `canal`. No se borra nada."""
    temas, extra = await _leer_temas(sesion), await _leer_extra(sesion)
    if temas.get(str(canal.id)) == hilo:
        return "Este tema ya es el principal de ese tema de Qillqa: no se fusiona consigo mismo."
    for cid, h in list(temas.items()):
        if h == hilo:
            temas.pop(cid)
    extra["alias"][str(hilo)] = canal.id
    extra["adoptados"] = sorted(set(extra["adoptados"]) | {hilo})
    await _guardar_temas(sesion, temas)
    await _guardar_extra(sesion, extra)
    async with _CANDADO_ENVIO:
        await _enviar_detalle(f"📦 Este tema se unió a <b>{_html.escape(canal.nombre or '', quote=False)}</b>. Lo nuevo va allá; aquí queda "
                              "toda la historia para consultarla.", html=True, tema=hilo)
        nombre = f"{nombre_viejo or 'Tema anterior'} → {canal.nombre}"[:128]
        await _mandar("editForumTopic", {"chat_id": config.telegram_chat, "message_thread_id": hilo, "name": nombre})
        codigo, r = await _mandar("closeForumTopic", {"chat_id": config.telegram_chat, "message_thread_id": hilo})
    log.info("Telegram: tema %s del grupo fusionado en «%s» (cerrado, con su historia).", hilo, canal.nombre)
    return (f"✅ Fusionado en <b>{_html.escape(canal.nombre or '', quote=False)}</b>: este tema queda cerrado con su historia completa."
            + ("" if codigo == 200 else f"\n⚠️ No pude cerrarlo ({_html.escape(str(r.get('description') or codigo), quote=False)})."))


def en_segundo_plano(corrutina) -> None:
    """Lanza un envío a Telegram sin hacer esperar al chat (y sin que un fallo allá lo toque)."""
    async def _seguro():
        try:
            await corrutina
        except Exception:  # noqa: BLE001
            log.exception("Telegram: falló un envío en segundo plano")
    tarea = asyncio.get_running_loop().create_task(_seguro())
    _PENDIENTES.add(tarea)
    tarea.add_done_callback(_PENDIENTES.discard)


# --- Las copias que publican, en una cola que sobrevive al reinicio (2026-11-12, hueco I) -------------------------------
# Antes cada copia era solo una tarea de asyncio: si la API se reiniciaba con envíos en curso, se perdían.
DURABLES = ("persona", "sistema", "retiro")
MAX_INTENTOS_COPIA = 3
VIGENCIA_H = 24
_ARRANQUE = datetime.now(timezone.utc)


async def encolar(operacion: str, canal, mensaje_id: int, datos: dict) -> None:
    """Como `en_segundo_plano`, pero la copia queda anotada en la base de Rimay (`rimay_telegram_pendientes`) hasta que
    sale; si la API se reinicia antes, `reanudar_pendientes` la reintenta al arrancar el puente. `operacion`: «persona»
    (`reenviar_al_grupo`: texto, usuario, archivos) o «sistema» (`difundir_sistema`: texto, entidad, acciones, tarjeta,
    adjuntos); `datos`, sus argumentos en JSON. Si no se puede anotar, se lanza igual, como antes."""
    from rimay.db import SesionRimay
    from rimay.modelos import CopiaPendiente

    from rimay import control_bot

    if operacion not in DURABLES:
        raise ValueError(f"Operación de Telegram desconocida: {operacion}")
    control = await control_bot.leer()
    if control.get("pausado"):
        # El modo silencio (2026-11-14): la copia no se anota ni se intenta; al reanudar no se suelta de golpe.
        log.info("Telegram: bot en pausa; el mensaje %s queda solo en el chat.", mensaje_id)
        return
    if not control_bot.sale(control):
        # La salida apagada (2026-11-21): tampoco se acumula para soltarla después.
        log.info("Telegram: la salida al grupo está apagada; el mensaje %s queda solo en el chat.", mensaje_id)
        return
    pid = None
    try:
        async with SesionRimay() as sesion:
            p = CopiaPendiente(operacion=operacion, mensaje_id=int(mensaje_id), canal_id=int(canal.id), datos=dict(datos))
            sesion.add(p)
            await sesion.commit()
            pid = p.id
    except Exception:  # noqa: BLE001
        log.warning("Telegram: no se pudo anotar la copia del mensaje %s; sale sin cola.", mensaje_id, exc_info=True)
    en_segundo_plano(_copia_al_grupo(pid, operacion, canal, int(mensaje_id), dict(datos)))


async def _copia_al_grupo(pid: int | None, operacion: str, canal, mensaje_id: int, datos: dict) -> bool:
    """Hace la copia. Si salió, deja la cola; si no (Telegram la rechazó, la red, un archivo que no subió), queda con un
    intento más, para el próximo arranque. Si la API se apaga a mitad (la tarea se cancela), queda tal cual."""
    ok = False
    try:
        if operacion == "retiro":
            ok = await _retirar_anotada(mensaje_id, datos)
        elif operacion == "persona":
            ok = await reenviar_al_grupo(canal, str(datos.get("texto") or ""), str(datos.get("usuario") or ""),
                                         list(datos.get("archivos") or []), mensaje_id)
        else:
            ok = await difundir_sistema(canal, str(datos.get("texto") or ""), str(datos.get("entidad") or ""),
                                        list(datos.get("acciones") or []), dict(datos.get("tarjeta") or {}), mensaje_id,
                                        list(datos.get("adjuntos") or []), **({"citar": datos["citar"]} if datos.get("citar") else {}))
    finally:
        if pid is not None and not asyncio.current_task().cancelling():
            await _cerrar_pendiente(pid, bool(ok))
    return bool(ok)


async def _cerrar_pendiente(pid: int, salio: bool) -> None:
    from sqlalchemy import delete, update

    from rimay.db import SesionRimay
    from rimay.modelos import CopiaPendiente

    try:
        async with SesionRimay() as sesion:
            if salio:
                await sesion.execute(delete(CopiaPendiente).where(CopiaPendiente.id == pid))
            else:
                await sesion.execute(update(CopiaPendiente).where(CopiaPendiente.id == pid)
                                     .values(intentos=CopiaPendiente.intentos + 1))
            await sesion.commit()
    except Exception:  # noqa: BLE001
        log.warning("Telegram: no se pudo cerrar la copia pendiente %s.", pid, exc_info=True)


def que_hacer_con(p, mensaje, canal, ahora: datetime) -> str:
    """Qué hace el arranque con una copia pendiente: «reintentar», o por qué sale de la cola sin enviarse: «enviada» (el
    mensaje ya anota su copia: no se repite), «vencida» (más de `VIGENCIA_H` horas o `MAX_INTENTOS_COPIA` intentos), «sin_mensaje»
    (se borró o se eliminó) o «sin_canal» (no existe o se archivó). Pura.

    Un «retiro» (la copia de un aviso que se retiró en Qillqa, 2026-12-16) se reintenta mientras el aviso siga retirado y
    su copia no se haya quitado: «hecha» si ya se quitó, «restaurado» si el aviso volvió (deshacer un vaciado)."""
    if getattr(p, "operacion", "") == "retiro":
        if mensaje is None:
            return "sin_mensaje"
        if not getattr(mensaje, "eliminado_en", None):
            return "restaurado"
        if (getattr(mensaje, "telegram", None) or {}).get("quitado_en"):
            return "hecha"
        creado = p.creado_en if p.creado_en.tzinfo else p.creado_en.replace(tzinfo=timezone.utc)
        if p.intentos >= MAX_INTENTOS_COPIA or (ahora - creado).total_seconds() > VIGENCIA_H * 3600:
            return "vencida"
        return "reintentar"
    if mensaje is None or getattr(mensaje, "eliminado_en", None):
        return "sin_mensaje"
    if (getattr(mensaje, "telegram", None) or {}).get("id"):
        return "enviada"
    creado = p.creado_en if p.creado_en.tzinfo else p.creado_en.replace(tzinfo=timezone.utc)
    if p.intentos >= MAX_INTENTOS_COPIA or (ahora - creado).total_seconds() > VIGENCIA_H * 3600:
        return "vencida"
    if canal is None or getattr(canal, "archivado", False):
        return "sin_canal"
    return "reintentar"


async def anotar_retiros(sesion, mensajes: list, destino: str = "") -> list[tuple[int, int, dict]]:
    """Anota en la cola durable el retiro de la copia de cada aviso, en la sesión de quien lo retira (sin commit: entra
    con el `eliminado_en`, o no entra). → [(id de la cola, id del mensaje, datos)] para `retirar_anotados`."""
    from rimay.modelos import CopiaPendiente

    filas = []
    for m in mensajes:
        copia = dict(m.telegram or {})
        if not copia.get("id") or str(copia.get("chat")) != str(config.telegram_chat or ""):
            continue
        p = CopiaPendiente(operacion="retiro", mensaje_id=int(m.id), canal_id=int(m.canal_id),
                           datos={"copia": copia, "destino": destino or ""})
        sesion.add(p)
        filas.append(p)
    if filas:
        await sesion.flush()
    return [(int(p.id), int(p.mensaje_id), dict(p.datos)) for p in filas]


async def retirar_anotados(retiros: list[tuple[int, int, dict]]) -> int:
    """Hace los retiros anotados por `anotar_retiros`, uno a uno; cada uno deja la cola solo si la copia salió del
    grupo. → cuántos salieron."""
    hechos = 0
    for pid, mid, datos in retiros:
        hechos += int(await _copia_al_grupo(pid, "retiro", None, mid, datos))
    return hechos


async def _retirar_anotada(mensaje_id: int, datos: dict) -> bool:
    """Saca del grupo la copia anotada de un aviso retirado y la marca con `quitado_en` en el mensaje (así el arranque no
    la repite). Verdadero si ya no queda como aviso allá: borrada, reducida a una línea o nada que quitar."""
    from sqlalchemy import update

    from rimay.db import SesionRimay
    from rimay.modelos import Mensaje

    copia = dict(datos.get("copia") or {})
    if not copia.get("id") or str(copia.get("chat")) != str(config.telegram_chat or ""):
        return True
    destino = str(datos.get("destino") or "")
    async with _CANDADO_ENVIO:
        borrada, reducida, _ = await _sacar_del_grupo(copia, f"↪️ Pasó a «{destino}»." if destino else "↪️ Ya no está vigente.")
        await asyncio.sleep(0.4)
    if not (borrada or reducida):
        return False
    try:
        async with SesionRimay() as sesion:
            await sesion.execute(update(Mensaje).where(Mensaje.id == int(mensaje_id)).values(telegram=con_quitado(copia)))
            await sesion.commit()
    except Exception:  # noqa: BLE001 — la copia ya salió; sin la marca, el arranque solo la intentaría otra vez
        log.warning("Telegram: no se pudo marcar como quitada la copia del mensaje %s.", mensaje_id, exc_info=True)
    return True


async def reanudar_pendientes() -> dict[str, int]:
    """Al arrancar el puente: las copias que el reinicio dejó en la cola (anotadas antes de este arranque) se reintentan
    una a una, sin repetir las ya enviadas; las demás salen de la cola con su motivo en el registro. → {motivo: cuántas}."""
    from sqlalchemy import delete, select

    from rimay.db import SesionRimay
    from rimay.modelos import Canal, CopiaPendiente, Mensaje

    cuenta: dict[str, int] = {}
    async with SesionRimay() as sesion:
        filas = (await sesion.execute(select(CopiaPendiente).where(CopiaPendiente.creado_en < _ARRANQUE)
                                      .order_by(CopiaPendiente.id))).scalars().all()
        plan = []
        for p in filas:
            m = await sesion.get(Mensaje, p.mensaje_id)
            c = await sesion.get(Canal, p.canal_id)
            que = que_hacer_con(p, m, c, datetime.now(timezone.utc))
            cuenta[que] = cuenta.get(que, 0) + 1
            if que == "reintentar":
                plan.append((p.id, p.operacion, c, p.mensaje_id, dict(p.datos or {})))
            else:
                await sesion.execute(delete(CopiaPendiente).where(CopiaPendiente.id == p.id))
        await sesion.commit()
    for pid, operacion, c, mid, datos in plan:
        try:
            await _copia_al_grupo(pid, operacion, c, mid, datos)
        except Exception:  # noqa: BLE001
            log.exception("Telegram: falló el reintento de la copia del mensaje %s", mid)
        await asyncio.sleep(1)
    if filas:
        log.info("Telegram: copias pendientes del arranque anterior: %s.", cuenta)
    return cuenta


async def _leer_offset(sesion) -> int:
    from rimay.modelos import AjusteRimay

    fila = await sesion.get(AjusteRimay, "telegram_offset")
    return int((fila.valor or {}).get("offset", 0)) if fila else 0


async def _guardar_offset(sesion, offset: int) -> None:
    from rimay.modelos import AjusteRimay

    fila = await sesion.get(AjusteRimay, "telegram_offset")
    if fila:
        fila.valor = {"offset": offset}
    else:
        sesion.add(AjusteRimay(clave="telegram_offset", valor={"offset": offset}))
    await sesion.commit()


def descripcion(respuesta: httpx.Response) -> str:
    """Lo que Telegram dice de un error (su campo `description`), sin el token (puro)."""
    try:
        return ocultar_token(str((respuesta.json() or {}).get("description") or ""))
    except ValueError:
        return ""


ESPERA_TRAS_ERROR = 60

# Lo que el puente ya atendió (2026-11-10): un corte a mitad de un lote no vuelve a meter al chat lo que ya entró.
_VISTAS: deque[int] = deque(maxlen=2000)   # `update_id` atendidos por este proceso (si su desplazamiento no se guardó)
_FALLOS: dict[int, int] = {}               # intentos fallidos de una actualización
MAX_INTENTOS = 3                           # a la tercera se salta: una sola no detiene el puente


async def _ya_entro(sesion, mensaje: dict) -> bool:
    """¿Este mensaje del grupo ya está en el chat? Se mira en el primer lote tras arrancar (si el proceso se cortó
    después de guardarlo y antes de anotar el desplazamiento, Telegram lo entrega otra vez) y en cada reintento de una
    actualización que falló después de guardar su mensaje. Nunca lanza."""
    try:
        from sqlalchemy import select

        from rimay.modelos import Mensaje

        chat, mid = (mensaje.get("chat") or {}).get("id"), mensaje.get("message_id")
        if chat is None or mid is None:
            return False
        return (await sesion.scalar(select(Mensaje.id).where(
            Mensaje.telegram["origen"].astext == "telegram", Mensaje.telegram["id"].astext == str(mid),
            Mensaje.telegram["chat"].astext == str(chat)).limit(1))) is not None
    except Exception:  # noqa: BLE001 — sin la respuesta, se procesa (como antes)
        return False


async def _atender(sesion, u: dict, cliente) -> None:
    """Una actualización de Telegram, a quien le toca. Con la entrada apagada (2026-11-21) nada del grupo entra a Qillqa:
    ni mensajes, ni ediciones, ni reacciones; un botón se contesta para que no quede cargando."""
    from rimay import control_bot

    if not control_bot.entra(await control_bot.leer()):
        if u.get("callback_query"):
            await _contestar(u["callback_query"], "La entrada desde Telegram está apagada en Qillqa.")
        return
    if u.get("message"):
        await _procesar(sesion, u["message"], cliente)
    elif u.get("edited_message"):
        await editado_en_telegram(u["edited_message"])
    elif u.get("callback_query"):
        await _pulsado(u["callback_query"])
    elif u.get("message_reaction"):
        await reaccionado(u["message_reaction"])


# --- aprobar con una reacción (2026-11-12, Edison: «cuando se requiere aprobación, solo el responsable puede reaccionar
# con un emoji como signo de aprobación»; eligió «Aprobar y numerar») -------------------------------------------------
# Vale solo en el aviso de un documento EN REVISIÓN, en un tema con quien lo atiende citado (TELEGRAM_CITAR), y solo la
# reacción de esa persona: aprueba y numera por «documentos.v1».aprobar_y_numerar (el mismo camino de la web).
EMOJIS_APRUEBAN = {"👍", "👌", "💯", "🫡"}
TEMAS_QUE_APRUEBAN = {"borradores"}
INDICACION_APROBAR = "👍 Reaccione para aprobar y numerar."


def aprueba(nuevas: list[dict], antes: list[dict]) -> bool:
    """¿La reacción es un emoji de aprobación recién puesto? (pura)"""
    puestas = {r.get("emoji") for r in nuevas or [] if r.get("type") == "emoji"}
    previas = {r.get("emoji") for r in antes or [] if r.get("type") == "emoji"}
    return bool((puestas - previas) & EMOJIS_APRUEBAN)


def puede_aprobar(clave_tema: str, usuario: str | None) -> bool:
    """¿Esa cuenta de Qillqa atiende ese tema y el tema aprueba con reacción? (pura)"""
    return bool(usuario) and clave_tema in TEMAS_QUE_APRUEBAN and usuario in {
        u for u, _ in citas_por_tema(config.telegram_citar).get(clave_tema, [])}


async def reaccionado(r: dict) -> bool:
    """Una reacción en el grupo: si es de quien revisa, con 👍, en el aviso de un documento en revisión, lo aprueba y
    numera, y lo dice en el tema en una línea. Lo demás se ignora en silencio. → si aprobó."""
    from sqlalchemy import select
    from tiqsi.modulo import opcional

    from rimay.db import SesionRimay
    from rimay.modelos import Canal, Mensaje

    chat = str((r.get("chat") or {}).get("id", ""))
    if chat != str(config.telegram_chat or "") or not aprueba(r.get("new_reaction"), r.get("old_reaction")):
        return False
    usuario = cuentas_autorizadas(config.telegram_cuentas).get(str((r.get("user") or {}).get("id", "")))
    async with SesionRimay() as sesion:
        fila = (await sesion.execute(select(Mensaje, Canal).join(Canal, Canal.id == Mensaje.canal_id).where(
            Mensaje.telegram["chat"].astext == chat, Mensaje.telegram["id"].astext == str(r.get("message_id")),
            Mensaje.eliminado_en.is_(None)).limit(1))).first()
    if fila is None:
        return False
    m, canal = fila
    doc = re.match(r"^doc:(\d+)$", m.entidad or "")
    if not doc or not puede_aprobar(canal.clave or "", usuario):
        return False
    autor = await _autor(usuario)
    documentos = opcional("documentos.v1")
    if autor is None or documentos is None or not hasattr(documentos, "aprobar_y_numerar"):
        return False
    hilo = (m.telegram or {}).get("hilo")
    try:
        hecho = (await documentos.aprobar_y_numerar(int(doc.group(1)), autor.id)).get("hecho") or {}
    except (ValueError, PermissionError) as e:
        await _enviar_detalle(f"⚠️ No se aprobó: {_html.escape(str(e), quote=False)}", html=True, tema=hilo)
        return False
    await _enviar_detalle(f"✅ Aprobado y numerado: <b>{_html.escape(str(hecho.get('numero') or ''), quote=False)}</b>",
                          html=True, tema=hilo)
    return True


async def _una(sesion, u: dict, cliente, recien: bool) -> None:
    """Atiende una actualización una sola vez. Lanza (para reintentar todo en 30 s) las dos primeras veces que falla; a
    la tercera la deja atrás con un aviso en el registro."""
    uid = int(u["update_id"])
    if uid in _VISTAS:
        return
    # Tras arrancar, o al reintentar una que falló: si su mensaje ya se guardó (el fallo vino después, al reconocerlo o
    # registrarlo), no entra otra vez al chat ni se registra dos veces; lo que quedó a medias se deja.
    if (recien or uid in _FALLOS) and u.get("message") and await _ya_entro(sesion, u["message"]):
        log.info("Puente de Telegram: la actualización %s ya había entrado al chat; no se repite.", uid)
    else:
        try:
            await _atender(sesion, u, cliente)
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001
            _FALLOS[uid] = _FALLOS.get(uid, 0) + 1
            if _FALLOS[uid] < MAX_INTENTOS:
                raise
            log.warning("Puente de Telegram: la actualización %s falló %s veces (%s); se deja atrás.", uid, _FALLOS[uid],
                        ocultar_token(str(e)) or type(e).__name__)
            try:
                await sesion.rollback()
            except Exception:  # noqa: BLE001
                pass
    _FALLOS.pop(uid, None)
    _VISTAS.append(uid)


async def bucle(espera: int = 20) -> None:
    """Long polling del Bot API (lo lanza el manifiesto). Arranca solo con TELEGRAM_TOKEN y TELEGRAM_CHAT; un fallo no
    detiene la API. Si Telegram responde con error (401 token que no vale, 409 un webhook puesto u otra instancia leyendo
    el mismo bot), lo dice UNA vez en el registro y reintenta cada minuto, sin martillar (2026-11-09)."""
    from rimay.db import SesionRimay

    if not config.telegram_token:
        return
    if not config.telegram_chat:
        log.warning("Puente de Telegram: hay TELEGRAM_TOKEN pero falta TELEGRAM_CHAT; solo se envía. "
                    "El id del grupo lo da «scripts/telegram.sh comprobar» de Qillqa.")
        return
    await asyncio.sleep(15)
    log.info("Puente de Telegram activo (entrada solo a pedido: /registrar → Recibidos, /mediateca → Mediateca).")
    await registrar_ordenes()
    await poner_boton_de_menu()
    try:
        await anclar_acceso()
    except Exception:  # noqa: BLE001 — la entrada anclada no detiene el puente
        log.exception("Telegram: no se pudo poner al día el mensaje anclado de Qillqa")
    try:
        tocados = await sincronizar_temas()
        if tocados:
            log.info("Telegram: %s temas del grupo al día con los nombres de Qillqa.", tocados)
    except Exception:  # noqa: BLE001 — un nombre viejo allá no detiene el puente
        log.exception("Telegram: no se pudieron poner al día los nombres de los temas")
    try:   # lo que un reinicio dejó sin copiar al grupo (2026-11-12, hueco I)
        await reanudar_pendientes()
    except Exception:  # noqa: BLE001
        log.exception("Telegram: no se pudieron reanudar las copias pendientes")
    ultimo_error: int | None = None
    recien = True   # hasta atender el primer lote: ahí puede venir lo que un corte dejó a medias
    while True:
        try:
            async with SesionRimay() as sesion:
                offset = await _leer_offset(sesion)
                async with httpx.AsyncClient(timeout=espera + 10) as cliente:
                    r = await cliente.get(_api("getUpdates"), params={"offset": offset, "timeout": espera, "allowed_updates": '["message","edited_message","callback_query","message_reaction"]'})
                    if r.status_code != 200:
                        if r.status_code != ultimo_error:
                            log.warning("Puente de Telegram: getUpdates respondió %s (%s); reintento cada minuto.",
                                        r.status_code, descripcion(r) or "sin detalle")
                            ultimo_error = r.status_code
                        await asyncio.sleep(ESPERA_TRAS_ERROR)
                        continue
                    if ultimo_error is not None:
                        log.info("Puente de Telegram: de vuelta tras el error %s.", ultimo_error)
                        ultimo_error = None
                    actualizaciones = (r.json() or {}).get("result", [])
                    for u in actualizaciones:
                        await _una(sesion, u, cliente, recien)
                        # El desplazamiento se guarda por actualización (2026-11-10): un corte a mitad del lote no
                        # hace que Telegram entregue otra vez lo que ya se atendió.
                        offset = max(offset, int(u["update_id"]) + 1)
                        await _guardar_offset(sesion, offset)
                    if actualizaciones:
                        recien = False
        except asyncio.CancelledError:
            raise
        except Exception as e:  # noqa: BLE001
            log.warning("Puente de Telegram: %s", ocultar_token(str(e)) or type(e).__name__)
            await asyncio.sleep(30)


# --- la comprobación (2026-11-09): ¿el bot está conectado?, sin mostrar el token ----------------------------------
# `python -m rimay.telegram comprobar` (en Qillqa, `scripts/telegram.sh comprobar`, que carga su .env). Solo LEE del Bot
# API (getMe, getWebhookInfo, getChat, getChatMember y, sin TELEGRAM_CHAT, getUpdates sin confirmar nada). Salida como
# la del doctor: 0 conectado · 1 conectado con avisos · 2 fallo · 3 apagado (sin token).

async def _llamar(cliente: httpx.AsyncClient, metodo: str, **params) -> tuple[int, dict]:
    try:
        r = await cliente.get(_api(metodo), params=params or None)
    except httpx.HTTPError as e:
        return 0, {"description": ocultar_token(str(e)) or type(e).__name__}
    try:
        return r.status_code, r.json() or {}
    except ValueError:
        return r.status_code, {}


async def datos_comprobacion(cliente: httpx.AsyncClient | None = None) -> dict:
    """Lo que Telegram dice del bot, de su webhook y del grupo del .env (o de los grupos que le escribieron)."""
    datos: dict = {"token": bool(config.telegram_token), "chat": str(config.telegram_chat or ""),
                   "usuario": config.telegram_usuario or "", "url_publica": config.qillqa_url_publica or "",
                   "cuentas": len(cuentas_autorizadas(config.telegram_cuentas)),
                   "cuentas_mal": sum(1 for p in (config.telegram_cuentas or "").split(",") if p.strip())
                   - len(cuentas_autorizadas(config.telegram_cuentas))}
    if not datos["token"]:
        return datos
    propio = cliente is None
    cliente = cliente or httpx.AsyncClient(timeout=15)
    try:
        datos["yo"] = await _llamar(cliente, "getMe")
        if datos["yo"][0] != 200:
            return datos
        datos["webhook"] = await _llamar(cliente, "getWebhookInfo")
        if datos["chat"]:
            datos["grupo"] = await _llamar(cliente, "getChat", chat_id=datos["chat"])
            bot_id = (datos["yo"][1].get("result") or {}).get("id")
            if datos["grupo"][0] == 200 and bot_id:
                datos["miembro"] = await _llamar(cliente, "getChatMember", chat_id=datos["chat"], user_id=bot_id)
        elif not (datos["webhook"][1].get("result") or {}).get("url"):
            # Sin offset no se confirma nada: el puente leerá lo mismo después.
            datos["recientes"] = await _llamar(cliente, "getUpdates", timeout=0, limit=100,
                                               allowed_updates='["message","my_chat_member"]')
    finally:
        if propio:
            await cliente.aclose()
    return datos


def _grupos_vistos(actualizaciones: list[dict]) -> dict[str, str]:
    vistos: dict[str, str] = {}
    for u in actualizaciones:
        chat = ((u.get("message") or u.get("my_chat_member") or {}).get("chat")) or {}
        if chat.get("type") in ("group", "supergroup") and chat.get("id") is not None:
            vistos[str(chat["id"])] = chat.get("title") or ""
    return vistos


def informe(datos: dict) -> tuple[int, list[str]]:
    """(código de salida, líneas) de la comprobación (puro). Nunca muestra el token."""
    if not datos.get("token"):
        return 3, ["Telegram: apagado (falta TELEGRAM_TOKEN en el .env). El bot no arranca."]
    codigo_yo, yo = datos.get("yo") or (0, {})
    if codigo_yo != 200:
        if codigo_yo == 401:
            return 2, ["Telegram: el token no vale (401). Copiarlo de nuevo desde @BotFather (/token) al .env."]
        return 2, [f"Telegram: no responde ({yo.get('description') or codigo_yo or 'sin red'})."]
    bot = yo.get("result") or {}
    avisos, fallos = [], []
    lineas = [f"Bot @{bot.get('username', '?')} ({bot.get('first_name', '')}): el token vale."]
    if bot.get("can_read_all_group_messages"):
        lineas.append("Lee todos los mensajes del grupo (privacidad desactivada).")
    else:
        avisos.append("La privacidad del bot está activada: en el grupo solo verá las órdenes, no los documentos ni los "
                      "mensajes. En @BotFather: /setprivacy → el bot → Disable (o hacerlo administrador del grupo).")
    url = ((datos.get("webhook") or (0, {}))[1].get("result") or {}).get("url") or ""
    if url:
        fallos.append("Hay un webhook puesto: con él, el sondeo del puente no recibe nada. Quitarlo con deleteWebhook "
                      "(o desde @BotFather) y volver a comprobar.")
    if not datos.get("chat"):
        vistos = _grupos_vistos(((datos.get("recientes") or (0, {}))[1]).get("result") or [])
        fallos.append("Falta TELEGRAM_CHAT: el bot solo envía, no lee ningún grupo.")
        if vistos:
            lineas.append("Grupos que le escribieron hace poco (poner el id en TELEGRAM_CHAT):")
            lineas += [f"  {i}  {t}" for i, t in vistos.items()]
        else:
            lineas.append("Para saber el id: añadir el bot al grupo, escribir ahí /ayuda y volver a comprobar.")
    else:
        codigo_g, grupo = datos.get("grupo") or (0, {})
        if codigo_g != 200:
            nuevo = (grupo.get("parameters") or {}).get("migrate_to_chat_id")
            if nuevo:
                fallos.append(f"El grupo pasó a supergrupo: su id ahora es {nuevo}; ponerlo en TELEGRAM_CHAT.")
            else:
                fallos.append(f"El grupo de TELEGRAM_CHAT no se encuentra ({grupo.get('description') or codigo_g}): "
                              "¿el bot está en el grupo?, ¿el id lleva el «-» (y el «-100» de un supergrupo)?")
        else:
            g = grupo.get("result") or {}
            estado = (((datos.get("miembro") or (0, {}))[1]).get("result") or {}).get("status", "")
            lineas.append(f"Grupo «{g.get('title', '')}» ({g.get('type', '')}): el bot es "
                          f"{ {'administrator': 'administrador', 'member': 'miembro', 'creator': 'creador'}.get(estado, estado or '?') }.")
            miembro = ((datos.get("miembro") or (0, {}))[1]).get("result") or {}
            if g.get("is_forum"):
                if estado == "creator" or miembro.get("can_manage_topics"):
                    lineas.append("Temas: el bot crea en el grupo un tema por cada tema abierto del chat.")
                else:
                    avisos.append("El grupo tiene temas, pero el bot no puede crearlos: en el grupo, administradores → el bot → "
                                  "activar «Gestionar temas».")
            else:
                lineas.append("El grupo no tiene temas: los avisos llegan al hilo principal con el nombre de su tema delante "
                              "(para un tema por cada uno, activar «Temas» en la configuración del grupo).")
            if estado in ("left", "kicked", "restricted"):
                fallos.append("El bot no puede escribir en el grupo: volver a añadirlo.")
            elif estado != "administrator" and not bot.get("can_read_all_group_messages"):
                avisos.append("Sin privacidad desactivada ni ser administrador, el bot no ve los documentos del grupo.")
    url = datos.get("url_publica") or ""
    if not url:
        avisos.append("Sin QILLQA_URL_PUBLICA en el .env, los avisos salen sin el botón «Abrir en Qillqa».")
    elif not url.startswith("https://"):
        avisos.append("QILLQA_URL_PUBLICA no empieza con https://: Telegram puede rechazar el botón «Abrir en Qillqa» "
                      "(el aviso sale igual, sin botón). Usar el enlace público (Tailscale Funnel).")
    if datos.get("cuentas"):
        lineas.append(f"Remitentes autorizados: {datos['cuentas']} (TELEGRAM_CUENTAS).")
    else:
        avisos.append("Sin TELEGRAM_CUENTAS: todo el grupo registra documentos, a nombre de la cuenta del puente.")
    if datos.get("cuentas_mal"):
        avisos.append(f"{datos['cuentas_mal']} entrada(s) de TELEGRAM_CUENTAS sin la forma id:usuario; se ignoran.")
    if not datos.get("usuario"):
        lineas.append("Cuenta del puente: el primer administrador activo (TELEGRAM_USUARIO vacío).")
    codigo = 2 if fallos else 1 if avisos else 0
    lineas += [f"✗ {x}" for x in fallos] + [f"! {x}" for x in avisos]
    lineas.append({0: "Conectado.", 1: "Conectado, con avisos.", 2: "No está listo."}[codigo])
    return codigo, [ocultar_token(x) for x in lineas]


def _principal(argv: list[str]) -> int:
    if argv[:1] != ["comprobar"]:
        print("Uso: python -m rimay.telegram comprobar", file=sys.stderr)
        return 2
    codigo, lineas = informe(asyncio.run(datos_comprobacion()))
    print("\n".join(lineas))
    return codigo


if __name__ == "__main__":
    sys.exit(_principal(sys.argv[1:]))
