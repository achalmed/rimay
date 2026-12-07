"""Las operaciones pedidas al asistente desde el chat (2026-11-10): lo que una orden que escribe deja a la espera del «sí»
de quien la pidió, y la auditoría de lo que se hizo, se canceló, venció, se rechazó o falló (tabla `operaciones_chat`).

El camino de un cambio:

1. `ordenes.atender` corre `manejar`, que valida sin escribir y devuelve `Confirmar`; el motor llama a `pendiente()` y
   contesta con el resumen y el número de la operación.
2. Telegram o la web pintan «Confirmar» y «Cancelar» y anotan dónde quedó ese mensaje (`anotar_mensaje`).
3. Al pulsar, `resolver()` toma la operación de forma atómica (dos pulsaciones a la vez: solo una la toma), vuelve a
   comprobar el permiso y corre `aplicar`. Devuelve la respuesta que se publica en el tema.

Reglas: solo la confirma quien la pidió o un administrador; vence a los 10 minutos; un invitado nunca confirma. Lo que no
es una resolución (ya no existe, ya se resolvió, venció, no es suya) sale como `NoProcede`, que quien llama traduce: la
API a 404, 409, 410 o 403, y Telegram al aviso del botón.

El almacenamiento está detrás de funciones pequeñas (`_crear`, `_leer`, `_tomar`, `_cerrar`, `_listar`, `_vencer`): las
pruebas las reemplazan por un falso en memoria.
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timedelta, timezone

from rimay import ordenes_formato as f

log = logging.getLogger("qillqa.telegram")

VENCE = timedelta(minutes=10)
ESTADOS = ("pendiente", "hecha", "cancelada", "vencida", "rechazada", "fallida")
MAX_TEXTO = 400              # lo que se guarda de un resultado o de un error

AJENA = "Solo puede confirmarla quien la pidió."
_YA = {
    "hecha": "Esa operación ya se aplicó.",
    "cancelada": "Esa operación ya se canceló.",
    "vencida": "Esa confirmación ya venció. Pida la orden de nuevo.",
    "rechazada": "Esa operación se rechazó.",
    "fallida": "Esa operación ya se intentó y falló. Pida la orden de nuevo.",
}


class NoProcede(Exception):
    """La operación no se puede resolver, y por qué: `motivo` es «no_existe», «ya_resuelta», «vencida» o «ajena».

    `quitar_botones` dice si el mensaje de confirmación debe perder sus botones (todo menos «ajena»: ahí quien la pidió
    todavía puede confirmarla)."""

    def __init__(self, mensaje: str, motivo: str):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.motivo = motivo

    @property
    def quitar_botones(self) -> bool:
        return self.motivo != "ajena"


def _ahora() -> datetime:
    return datetime.now(timezone.utc)


def _breve(texto) -> str:
    return f.corto(f.a_web(str(texto or "")), MAX_TEXTO)


# --- el almacenamiento (lo único que toca la base) --------------------------------------------------------------------

_CAMPOS = ("id", "orden", "argumentos", "datos", "resumen", "estado", "usuario_id", "cuenta", "rol", "origen", "canal_id",
           "tema", "resultado", "error", "mensaje", "creada_en", "resuelta_en", "resuelta_por")


def _a_dict(op) -> dict:
    return {c: getattr(op, c) for c in _CAMPOS}


def _sql_tomar(op_id: int, valores: dict):
    """La sentencia que toma una operación pendiente: quien llega segundo no encuentra la fila."""
    from sqlalchemy import update

    from rimay.modelos import OperacionChat

    return (update(OperacionChat).where(OperacionChat.id == op_id, OperacionChat.estado == "pendiente")
            .values(**valores).returning(OperacionChat.id))


async def _crear(valores: dict) -> int:
    from rimay import db
    from rimay.modelos import OperacionChat

    async with db.SesionRimay() as s:
        op = OperacionChat(**valores)
        s.add(op)
        await s.commit()
        return op.id


async def _leer(op_id: int) -> dict | None:
    from rimay import db
    from rimay.modelos import OperacionChat

    async with db.SesionRimay() as s:
        op = await s.get(OperacionChat, op_id)
        return None if op is None else _a_dict(op)


async def _tomar(op_id: int, valores: dict) -> bool:
    """Pasa una operación PENDIENTE a otro estado, de forma atómica. False si otro ya la había tomado."""
    from rimay import db

    async with db.SesionRimay() as s:
        tomada = (await s.execute(_sql_tomar(op_id, valores))).scalar_one_or_none()
        await s.commit()
        return tomada is not None


async def _cerrar(op_id: int, valores: dict) -> None:
    """Escribe el final de una operación ya tomada (o dónde quedó su mensaje)."""
    from sqlalchemy import update

    from rimay import db
    from rimay.modelos import OperacionChat

    async with db.SesionRimay() as s:
        await s.execute(update(OperacionChat).where(OperacionChat.id == op_id).values(**valores))
        await s.commit()


async def _listar(limite: int, usuario_id: int | None = None, estado: str | None = None) -> list[dict]:
    from sqlalchemy import select

    from rimay import db
    from rimay.modelos import OperacionChat

    q = select(OperacionChat).order_by(OperacionChat.id.desc()).limit(limite)
    if usuario_id is not None:
        q = q.where(OperacionChat.usuario_id == usuario_id)
    if estado is not None:
        q = q.where(OperacionChat.estado == estado)
    async with db.SesionRimay() as s:
        return [_a_dict(op) for op in (await s.scalars(q)).all()]


async def _vencer(antes_de: datetime) -> list[int]:
    """Marca vencidas las pendientes creadas antes de una hora. Devuelve sus números."""
    from sqlalchemy import update

    from rimay import db
    from rimay.modelos import OperacionChat

    async with db.SesionRimay() as s:
        ids = (await s.scalars(
            update(OperacionChat).where(OperacionChat.estado == "pendiente", OperacionChat.creada_en < antes_de)
            .values(estado="vencida", resuelta_en=_ahora(), error="Venció sin confirmarse.").returning(OperacionChat.id))).all()
        await s.commit()
        return list(ids)


async def vencer_y_limpiar(ahora: datetime | None = None) -> list[int]:
    """Marca vencidas las pendientes de más de `VENCE` y les quita «Confirmar» y «Cancelar» (2026-11-12: antes, una
    confirmación que nadie pulsaba conservaba sus botones, que ya no hacían nada). → sus números."""
    ids = await _vencer((ahora or _ahora()) - VENCE)
    for i in ids:
        await quitar_botones(i)
    return ids


async def vigilar_vencidas(cada: float = 60) -> None:
    """Tarea de fondo del manifiesto: cada minuto, `vencer_y_limpiar`. Un fallo se anota y la vuelta siguiente reintenta."""
    while True:
        await asyncio.sleep(cada)
        try:
            await vencer_y_limpiar()
        except Exception:  # noqa: BLE001
            log.exception("Operaciones: no se pudieron vencer las pendientes")


# --- lo que usan el motor, Telegram y la API ----------------------------------------------------------------------------

def _de(ctx) -> dict:
    """Quién y dónde, como columnas."""
    return {"usuario_id": ctx.usuario_id, "cuenta": (ctx.cuenta or "")[:80], "rol": (ctx.rol or "")[:20],
            "origen": (ctx.origen or "")[:10], "canal_id": ctx.canal_id, "tema": (ctx.tema or "")[:80]}


async def pendiente(orden: str, datos: dict, resumen: str, ctx, args: str = "") -> int:
    """Registra una operación a la espera de confirmación. Devuelve su número."""
    json.dumps(datos)   # lo que no cabe en JSON no se puede guardar: que falle aquí, antes de pintar botones
    return await _crear({"orden": orden[:40], "argumentos": (args or "")[:2000], "datos": dict(datos or {}),
                         "resumen": resumen or "", "estado": "pendiente", "creada_en": _ahora(), **_de(ctx)})


async def registrar_rechazo(orden: str, args: str, motivo: str, ctx) -> None:
    """Deja constancia de una orden que no se dejó correr (sin permiso, módulo apagado). Nunca lanza."""
    try:
        ahora = _ahora()
        await _crear({"orden": orden[:40], "argumentos": (args or "")[:2000], "datos": {}, "resumen": "",
                      "estado": "rechazada", "error": _breve(motivo), "creada_en": ahora, "resuelta_en": ahora, **_de(ctx)})
    except Exception:  # noqa: BLE001 — la auditoría no tumba la respuesta
        log.exception("Operaciones: no se pudo registrar el rechazo de /%s", orden)


async def ultimas(limite: int = 20, usuario_id: int | None = None) -> list[dict]:
    """Las últimas operaciones, de la más reciente a la más antigua (todas, o las de una cuenta)."""
    try:
        await _vencer(_ahora() - VENCE)
    except Exception:  # noqa: BLE001 — poner al día las vencidas es cortesía de la lista
        log.exception("Operaciones: no se pudieron marcar las vencidas")
    return await _listar(max(1, min(int(limite), 200)), usuario_id)


async def cancelar_detalle(ctx) -> dict[str, list[int]]:
    """Cierra TODO lo que esta persona tiene pendiente de confirmar, en cualquier tema, en la web o en Telegram (2026-11-12:
    antes, solo las 20 últimas). → {"canceladas": [...], "vencidas": [...]}: lo que ya había vencido se marca así y no se
    cuenta como cancelado."""
    salida: dict[str, list[int]] = {"canceladas": [], "vencidas": []}
    if ctx.usuario_id is None:
        return salida
    ahora = _ahora()
    for op in await _listar(10_000, ctx.usuario_id, "pendiente"):
        vencida = ahora - op["creada_en"] > VENCE
        valores = {"estado": "vencida" if vencida else "cancelada", "resuelta_en": ahora, "resuelta_por": ctx.usuario_id}
        if await _tomar(op["id"], valores):
            salida["vencidas" if vencida else "canceladas"].append(op["id"])
    return salida


async def cancelar_de(ctx) -> list[int]:
    """Cancela las operaciones que esta persona tiene pendientes. Devuelve sus números (también las ya vencidas)."""
    d = await cancelar_detalle(ctx)
    return d["canceladas"] + d["vencidas"]


async def anotar_mensaje(op_id: int, donde: dict) -> None:
    """Guarda dónde se pintó la confirmación de una operación. Nunca lanza."""
    try:
        await _cerrar(op_id, {"mensaje": dict(donde)})
    except Exception:  # noqa: BLE001
        log.exception("Operaciones: no se pudo anotar el mensaje de la operación %s", op_id)


async def resolver(op_id: int, decision: str, ctx):
    """Confirma («s») o cancela («n») una operación pendiente y devuelve la `Respuesta` que se publica.

    Lanza `NoProcede` si no existe, ya se resolvió, venció o no es de quien la quiere resolver. Un fallo al aplicar no
    lanza: queda anotado y la respuesta lo dice.
    """
    from rimay import ordenes

    if decision not in ("s", "n"):
        raise ValueError("La decisión es «s» (confirmar) o «n» (cancelar).")
    op = await _leer(op_id)
    if op is None:
        raise NoProcede("Esa operación ya no existe.", "no_existe")
    if op["estado"] != "pendiente":
        raise NoProcede(_YA.get(op["estado"], "Esa operación ya no está pendiente."), "ya_resuelta")
    if ctx.usuario_id is None or ctx.rol == "invitado" or (op["usuario_id"] != ctx.usuario_id and not ctx.es_admin):
        raise NoProcede(AJENA, "ajena")
    if ctx.canal_id is None:
        # Quien confirma desde un botón no trae el lugar: vale el de la petición.
        ctx.canal_id, ctx.tema = op.get("canal_id"), ctx.tema or op.get("tema") or ""
    ahora = _ahora()
    final = {"resuelta_en": ahora, "resuelta_por": ctx.usuario_id}
    ya_tomada = NoProcede("Esa operación ya no está pendiente.", "ya_resuelta")

    if ahora - op["creada_en"] > VENCE:
        await _tomar(op_id, {**final, "estado": "vencida", "error": "Venció sin confirmarse."})
        raise NoProcede("La confirmación venció (pasaron más de 10 minutos). Pida la orden de nuevo.", "vencida")

    if decision == "n":
        if not await _tomar(op_id, {**final, "estado": "cancelada"}):
            raise ya_tomada
        return ordenes.Respuesta(f"✖️ Operación cancelada: /{f.e(op['orden'])}. No se hizo ningún cambio.", cerradas=[op_id])

    # El registro completo, aunque nada lo haya cargado aún en este proceso (una API recién reiniciada, sin Telegram):
    # si no, una orden de un grupo de `ordenes_extra` pasaría por «ya no existe».
    from rimay import control_bot, ordenes_extra

    ordenes_extra.cargar()
    await control_bot.leer()
    o = ordenes.buscar_orden(op["orden"])
    if o is None or o.aplicar is None:
        if not await _tomar(op_id, {**final, "estado": "fallida", "error": "La orden ya no existe."}):
            raise ya_tomada
        return ordenes.Respuesta(f.error("Esa orden ya no está disponible. No se hizo ningún cambio."), cerradas=[op_id])
    motivo = ordenes.sin_permiso(o, ctx)
    if motivo:
        if not await _tomar(op_id, {**final, "estado": "rechazada", "error": _breve(motivo)}):
            raise ya_tomada
        return ordenes.Respuesta(f.armar("🔒 <b>Sin permiso</b>", f.e(motivo)), cerradas=[op_id])

    # Se toma antes de aplicar, y como «fallida»: si el proceso se corta a medias, no queda una pendiente que otro
    # pueda volver a confirmar ni una «hecha» que no se hizo.
    if not await _tomar(op_id, {**final, "estado": "fallida", "error": "Se interrumpió al aplicar."}):
        raise ya_tomada
    try:
        r = await o.aplicar(dict(op["datos"] or {}), ctx)
    except (ordenes.ModuloAusente, ordenes.FuncionAusente) as x:
        await _final(op_id, "fallida", error=f"{x} no está disponible.")
        return ordenes.Respuesta(f.nada(f"{x.aviso()} No se hizo ningún cambio."), cerradas=[op_id])
    except (ValueError, PermissionError) as x:
        texto = str(x) or "No se pudo aplicar el cambio."
        await _final(op_id, "rechazada", error=texto)
        return ordenes.Respuesta(f.error(texto), cerradas=[op_id])
    except Exception as x:  # noqa: BLE001 — un módulo roto no tumba el chat
        log.exception("Operaciones: /%s falló al aplicar (operación %s)", o.nombre, op_id)
        await _final(op_id, "fallida", error=type(x).__name__)
        return ordenes.Respuesta(
            f.error("No se pudo aplicar el cambio. Revise en Qillqa si quedó hecho antes de pedirlo de nuevo; "
                    "si sigue, avise al administrador."), cerradas=[op_id])
    resp = ordenes._a_respuesta(r if r else "✅ Hecho.")
    await _final(op_id, "hecha", resultado=resp.texto)
    resp.cerradas = [*resp.cerradas, op_id]
    return resp


async def _final(op_id: int, estado: str, *, resultado: str = "", error: str = "") -> None:
    """El desenlace de una operación ya tomada. No lanza: el cambio ya ocurrió (o no) y la respuesta debe salir."""
    try:
        await _cerrar(op_id, {"estado": estado, "resultado": _breve(resultado), "error": _breve(error)})
    except Exception:  # noqa: BLE001
        log.exception("Operaciones: no se pudo anotar el final de la operación %s (%s)", op_id, estado)


async def quitar_botones(op_id: int) -> None:
    """Quita «Confirmar» y «Cancelar» del mensaje donde se pintó la operación, esté en Telegram o en la web. Nunca lanza."""
    try:
        op = await _leer(op_id)
        donde = (op or {}).get("mensaje") or {}
        if donde.get("origen") == "telegram" and donde.get("chat") and donde.get("id"):
            from rimay import telegram

            await telegram._mandar("editMessageReplyMarkup", {
                "chat_id": donde["chat"], "message_id": donde["id"], "reply_markup": json.dumps({"inline_keyboard": []})})
        elif donde.get("origen") == "web" and donde.get("mensaje_id"):
            from rimay import ordenes_web

            await ordenes_web.quitar_acciones(int(donde["mensaje_id"]), op_id)
    except Exception:  # noqa: BLE001 — los botones viejos ya no hacen nada: quitarlos es cortesía
        log.exception("Operaciones: no se pudieron quitar los botones de la operación %s", op_id)
