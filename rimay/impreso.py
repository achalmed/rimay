"""«¿Se recibió impreso?» (2026-11-11, contrato de los recibidos: «Recibidos · En físico» solo con la confirmación de una
persona). Al registrar un recibido desde el chat (Telegram con /registrar o un bloque pegado; la web con «Registrar»), si
la Mesa de Partes dice que el archivo parece escaneo (`recibidos.v1.parece_escaneo`), el chat pregunta con dos botones,
Sí y No. Sí llama a `recibidos.v1.confirmar_impreso(entrada_id, True, usuario_id)`, que lo pasa a «Recibidos · En
físico»; No, a `confirmar_impreso(…, False, …)` (que deja constancia y no cambia el tema).

- **Solo quien lo registró o un administrador**, y **una vez**: la pregunta abierta se anota (`rimay_ajustes`, clave
  `impreso_pendientes`: {entrada: {usuario_id, web}}) y se cierra al contestarla.
- **Con una Punku anterior** (sin `parece_escaneo` o sin `confirmar_impreso`) no se pregunta nada y nada falla.
- Los botones: en Telegram, `imp:<entrada>:s|n` (`telegram._pulsado_impreso`); en la web, dos atajos a la orden
  `/impreso <entrada> si|no` (`ordenes_extra/mesa.py`), que los quita del mensaje al contestarse.

El almacenamiento está detrás de `_leer` y `_guardar`: las pruebas los reemplazan por un falso en memoria.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import re

log = logging.getLogger("qillqa.telegram")

PREGUNTA = "🖨️ ¿Se recibió impreso?"
MAX_PENDIENTES = 300          # las preguntas abiertas que se recuerdan (las más viejas se olvidan)
AJUSTE = "impreso_pendientes"
_ENTRADA = re.compile(r"^entrada:(\d+)$")
_CANDADO = asyncio.Lock()


class NoProcede(Exception):
    """La pregunta no se puede contestar: ya se contestó, no es de quien pulsa o la Mesa de Partes no la admite."""


def entrada_de(entidad: str | None) -> int | None:
    """«entrada:128» → 128; otra entidad, None (pura)."""
    m = _ENTRADA.match(str(entidad or "").strip())
    return int(m.group(1)) if m else None


async def _valor(x):
    """Lo que devolvió el contrato, esperado si es una corrutina (Punku puede ofrecer la función síncrona o asíncrona)."""
    return await x if inspect.isawaitable(x) else x


def _mesa():
    from tiqsi.modulo import opcional

    return opcional("recibidos.v1")


def disponible(c=None) -> bool:
    """¿La Mesa de Partes montada trae lo que hace falta para preguntar y contestar?"""
    c = c if c is not None else _mesa()
    return c is not None and callable(getattr(c, "parece_escaneo", None)) and callable(getattr(c, "confirmar_impreso", None))


# --- el almacenamiento ---------------------------------------------------------------------------------------------

async def _leer() -> dict[str, dict]:
    from rimay.db import SesionRimay
    from rimay.modelos import AjusteRimay

    async with SesionRimay() as sesion:
        fila = await sesion.get(AjusteRimay, AJUSTE)
        return {str(k): dict(v) for k, v in ((fila.valor or {}).get("abiertas") or {}).items()} if fila else {}


async def _guardar(abiertas: dict[str, dict]) -> None:
    from rimay.db import SesionRimay
    from rimay.modelos import AjusteRimay

    if len(abiertas) > MAX_PENDIENTES:
        abiertas = dict(sorted(abiertas.items(), key=lambda kv: int(kv[0]))[-MAX_PENDIENTES:])
    async with SesionRimay() as sesion:
        fila = await sesion.get(AjusteRimay, AJUSTE)
        if fila is None:
            sesion.add(AjusteRimay(clave=AJUSTE, valor={"abiertas": abiertas}))
        else:
            fila.valor = {"abiertas": abiertas}
        await sesion.commit()


# --- preguntar y contestar ------------------------------------------------------------------------------------------

async def preguntar(entidad: str | None, usuario_id: int | None) -> int | None:
    """Tras registrar: si `entidad` es un recibido («entrada:128») y la Mesa de Partes dice que parece escaneo, anota la
    pregunta a nombre de quien lo registró y devuelve el número del recibido; si no, None. Nunca lanza."""
    n = entrada_de(entidad)
    if n is None or usuario_id is None:
        return None
    try:
        c = _mesa()
        if not disponible(c) or not await _valor(c.parece_escaneo(n)):
            return None
        async with _CANDADO:
            abiertas = await _leer()
            abiertas[str(n)] = {"usuario_id": int(usuario_id)}
            await _guardar(abiertas)
        return n
    except Exception:  # noqa: BLE001 — la pregunta es cortesía: el registro ya quedó hecho
        log.exception("Impreso: no se pudo preguntar por el recibido %s", n)
        return None


async def anotar_web(n: int, mensaje_id: int) -> None:
    """Guarda el mensaje de la web donde se pintó la pregunta (para quitarle los botones al contestarla). Nunca lanza."""
    try:
        async with _CANDADO:
            abiertas = await _leer()
            if str(n) in abiertas:
                abiertas[str(n)]["web"] = int(mensaje_id)
                await _guardar(abiertas)
    except Exception:  # noqa: BLE001
        log.exception("Impreso: no se pudo anotar el mensaje de la pregunta del recibido %s", n)


async def responder(n: int, impreso: bool, usuario_id: int | None, es_admin: bool = False) -> tuple[str, dict]:
    """Contesta la pregunta del recibido `n`: (el texto para el chat, lo que se anotó de la pregunta). Lanza `NoProcede`
    si ya se contestó (o nunca se hizo), si no es de quien contesta o si la Mesa de Partes no la admite."""
    c = _mesa()
    if not disponible(c):
        raise NoProcede("La Mesa de Partes aún no recibe esta respuesta.")
    if usuario_id is None:
        raise NoProcede("Para contestar, su Telegram debe estar vinculado a su cuenta de Qillqa.")
    async with _CANDADO:
        abiertas = await _leer()
        abierta = abiertas.get(str(n))
        if abierta is None:
            raise NoProcede(f"La pregunta del recibido N.º {n} ya se contestó.")
        if abierta.get("usuario_id") != usuario_id and not es_admin:
            raise NoProcede("Solo puede contestarla quien registró el documento (o un administrador).")
        try:
            await _valor(c.confirmar_impreso(n, bool(impreso), usuario_id))
        except ValueError as x:
            raise NoProcede(str(x) or "La Mesa de Partes no admitió la respuesta.") from None
        abiertas.pop(str(n), None)
        await _guardar(abiertas)
    texto = (f"🖨️ N.º {n}: llegó impreso. Pasa a «Recibidos · En físico»." if impreso
             else f"🖨️ N.º {n}: no llegó impreso. Se queda en su tema.")
    return texto, abierta


async def quitar_de_la_web(abierta: dict) -> None:
    """La pregunta ya contestada pierde sus botones en la web (y en cada pantalla abierta). Nunca lanza."""
    mid = (abierta or {}).get("web")
    if not mid:
        return
    try:
        from tiqsi import en_vivo as difusor

        from rimay import chat as svc
        from rimay.db import SesionRimay
        from rimay.modelos import Canal, Mensaje

        async with SesionRimay() as sesion:
            m = await sesion.get(Mensaje, int(mid))
            if m is None or not m.acciones:
                return
            m.acciones = [a for a in m.acciones if not str(a.get("texto") or "").startswith("/impreso ")]
            await sesion.commit()
            canal = await sesion.get(Canal, m.canal_id)
            if canal is not None:
                carga = svc.mensaje_dict(m, {}, (await svc.archivos_de(sesion, [m.id])).get(m.id))
                difusor.publicar(await svc.lectores_de(sesion, canal), {"tipo": "mensaje_editado", "canal_id": canal.id, "mensaje": carga})
    except Exception:  # noqa: BLE001 — los botones viejos ya no hacen nada: quitarlos es cortesía
        log.exception("Impreso: no se pudieron quitar los botones del mensaje %s", mid)


# --- los botones -------------------------------------------------------------------------------------------------

def teclado_telegram(n: int) -> dict:
    """Sí y No en Telegram (`imp:<n>:s|n`; puro)."""
    return {"inline_keyboard": [[{"text": "Sí", "callback_data": f"imp:{n}:s"}, {"text": "No", "callback_data": f"imp:{n}:n"}]]}


def acciones_web(n: int) -> list[dict]:
    """Sí y No en la web: atajos a la orden `/impreso` (puro)."""
    return [{"accion": "orden", "texto": f"/impreso {n} si", "etiqueta": "Sí"},
            {"accion": "orden", "texto": f"/impreso {n} no", "etiqueta": "No"}]


def texto_pregunta(n: int) -> str:
    return f"{PREGUNTA} (N.º {n})"
