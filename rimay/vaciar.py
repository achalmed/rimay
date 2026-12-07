"""VACIAR UN TEMA, CON VUELTA ATRÁS (2026-11-23, Edison: «una opción para vaciar un chat»).

Solo el administrador. Vaciar marca como eliminados (`mensajes.eliminado_en`) todos los mensajes vigentes del tema, de las
personas y del sistema, en un LOTE que se anota en el ajuste `chat_vaciados` ({"lotes": [{id, canal_id, canal, ids,
archivos, por, en, vence}]}). Durante `PLAZO_DIAS` el lote se puede restaurar entero: los mensajes vuelven tal cual (sus
archivos nunca se tocaron). Pasado el plazo, el lote sale del ajuste y los mensajes quedan eliminados como cualquier otro
(«Datos y almacenamiento» de Qillqa decide después qué archivos ya no usa nadie).

Telegram no se toca, salvo que la sincronización tenga «Borrar también en Telegram» (`control_bot.borra_en_telegram`,
apagado de fábrica): vaciar es algo que inicia una persona, como borrar un mensaje. Lo puro (`lote_nuevo`, `vigentes`) lo
prueba tests/test_vaciar.py.
"""
from __future__ import annotations

import logging
import re
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from rimay.modelos import AjusteRimay, Canal, Mensaje, MensajeArchivo

log = logging.getLogger("qillqa.chat")

CLAVE = "chat_vaciados"
PLAZO_DIAS = 30


def lote_nuevo(canal_id: int, canal: str, ids: list[int], archivos: int, por: str, ahora: datetime) -> dict:
    """El lote de un vaciado (puro)."""
    return {"id": secrets.token_hex(6), "canal_id": int(canal_id), "canal": canal or "", "ids": sorted(int(i) for i in ids),
            "archivos": int(archivos), "por": por or "", "en": ahora.isoformat(),
            "vence": (ahora + timedelta(days=PLAZO_DIAS)).isoformat()}


def vigentes(lotes: list[dict] | None, ahora: datetime) -> list[dict]:
    """Los lotes que aún se pueden restaurar, del más nuevo al más viejo (puro)."""
    def vale(lote: dict) -> bool:
        try:
            return datetime.fromisoformat(str(lote.get("vence"))) > ahora
        except ValueError:
            return False
    return sorted((dict(x) for x in lotes or [] if vale(x)), key=lambda x: str(x.get("en")), reverse=True)


def resumen(lote: dict) -> dict:
    """Lo que la pantalla muestra de un lote (sin la lista de ids)."""
    return {k: lote.get(k) for k in ("id", "canal_id", "canal", "archivos", "por", "en", "vence")} | {"mensajes": len(lote.get("ids") or [])}


async def _lotes(sesion: AsyncSession) -> tuple[AjusteRimay | None, list[dict]]:
    fila = await sesion.get(AjusteRimay, CLAVE)
    return fila, list((fila.valor or {}).get("lotes") or []) if fila else []


async def _guardar(sesion: AsyncSession, fila: AjusteRimay | None, lotes: list[dict]) -> None:
    if fila is None:
        sesion.add(AjusteRimay(clave=CLAVE, valor={"lotes": lotes}))
    else:
        fila.valor = {"lotes": lotes}


async def vista_previa(sesion: AsyncSession, canal: Canal) -> dict:
    """Cuántos mensajes y archivos se ocultarían al vaciar el tema, sin tocar nada."""
    vigentes_ = select(Mensaje.id).where(Mensaje.canal_id == canal.id, Mensaje.eliminado_en.is_(None))
    n = (await sesion.execute(select(func.count()).select_from(vigentes_.subquery()))).scalar_one()
    a = (await sesion.execute(select(func.count(MensajeArchivo.id)).where(MensajeArchivo.mensaje_id.in_(vigentes_)))).scalar_one()
    from rimay import control_bot

    return {"canal_id": canal.id, "canal": canal.nombre or "", "mensajes": int(n or 0), "archivos": int(a or 0),
            "plazo_dias": PLAZO_DIAS, "borra_en_telegram": control_bot.borra_en_telegram(await control_bot.leer())}


async def vaciar(sesion: AsyncSession, canal: Canal, por: str) -> tuple[dict, list[Mensaje]]:
    """Vacía el tema en un lote restaurable. Hace commit. → (resumen del lote, los mensajes que se ocultaron)."""
    ahora = datetime.now(timezone.utc)
    mensajes = list((await sesion.execute(select(Mensaje).where(
        Mensaje.canal_id == canal.id, Mensaje.eliminado_en.is_(None)).order_by(Mensaje.id))).scalars())
    if not mensajes:
        raise ValueError("El tema ya está vacío.")
    archivos = (await sesion.execute(select(func.count(MensajeArchivo.id)).where(
        MensajeArchivo.mensaje_id.in_([m.id for m in mensajes])))).scalar_one()
    lote = lote_nuevo(canal.id, canal.nombre or "", [m.id for m in mensajes], int(archivos or 0), por, ahora)
    for m in mensajes:
        m.eliminado_en = ahora
    fila, lotes = await _lotes(sesion)
    await _guardar(sesion, fila, [*vigentes(lotes, ahora), lote])
    await sesion.commit()
    log.info("Chat: %s vació «%s» (%s mensajes; se puede restaurar hasta el %s).", por, canal.nombre, len(mensajes), lote["vence"][:10])
    return resumen(lote), mensajes


async def lotes_vigentes(sesion: AsyncSession) -> list[dict]:
    _fila, lotes = await _lotes(sesion)
    return [resumen(x) for x in vigentes(lotes, datetime.now(timezone.utc))]


async def restaurar(sesion: AsyncSession, lote_id: str) -> dict:
    """Devuelve los mensajes de un lote vigente (solo los que siguen eliminados con la misma marca del vaciado). Hace
    commit. → {canal_id, mensajes}. LookupError si el lote no existe o venció."""
    ahora = datetime.now(timezone.utc)
    fila, lotes = await _lotes(sesion)
    lote = next((x for x in vigentes(lotes, ahora) if x.get("id") == lote_id), None)
    if lote is None:
        raise LookupError("El vaciado no existe o ya venció su plazo.")
    marca = datetime.fromisoformat(lote["en"])
    filas = list((await sesion.execute(select(Mensaje).where(Mensaje.id.in_(lote["ids"]), Mensaje.eliminado_en == marca))).scalars())
    for m in filas:
        m.eliminado_en = None
    await _guardar(sesion, fila, [x for x in vigentes(lotes, ahora) if x.get("id") != lote_id])
    await sesion.commit()
    log.info("Chat: se restauró el vaciado de «%s» (%s mensajes).", lote.get("canal"), len(filas))
    return {"canal_id": lote["canal_id"], "mensajes": len(filas)}


# --- los archivos del chat que ya nadie nombra («Datos y almacenamiento» de Qillqa, 2026-11-23) -----------------------

CARPETA_MES = re.compile(r"^\d{4}-\d{2}$")


def huerfanos(en_disco: dict[str, int], referenciados: set[str]) -> list[dict]:
    """[{ruta, bytes}] de los archivos de `chat/AAAA-MM/` que ningún mensaje nombra (puro). Solo esas carpetas: lo demás
    de `chat/` (los perfiles) no es de los mensajes."""
    salida = []
    for ruta, peso in sorted(en_disco.items()):
        partes = ruta.split("/")
        if len(partes) < 3 or partes[0] != "chat" or not CARPETA_MES.match(partes[1]):
            continue
        if ruta not in referenciados:
            salida.append({"ruta": ruta, "bytes": int(peso)})
    return salida


def _en_disco(raiz) -> dict[str, int]:
    import os

    base = raiz / "chat"
    salida: dict[str, int] = {}
    if not base.is_dir():
        return salida
    for actual, _dirs, archivos in os.walk(base):
        for nombre in archivos:
            ruta = os.path.join(actual, nombre)
            try:
                if os.path.islink(ruta):
                    continue
                salida[os.path.relpath(ruta, raiz)] = os.path.getsize(ruta)
            except OSError:
                continue
    return salida


async def archivos_huerfanos() -> dict:
    """{raiz, total, huerfanos: [{ruta, bytes}]}: los archivos subidos al chat que ya ningún mensaje nombra (ni vigente ni
    eliminado: lo eliminado se puede restaurar), ni el bot recuerda como subidos por él. Solo lee."""
    import asyncio

    from rimay import telegram as tg
    from rimay.config import raiz
    from rimay.db import SesionRimay

    base = raiz().resolve()
    async with SesionRimay() as sesion:
        nombrados = {str(a) for a in (await sesion.execute(select(MensajeArchivo.archivo).where(MensajeArchivo.archivo != ""))).scalars()}
        propios = await tg._leer_propios() if hasattr(tg, "_leer_propios") else {}
    for ruta in (propios or {}).values():
        try:
            nombrados.add(str(Path(ruta).resolve().relative_to(base)))
        except (ValueError, OSError):
            continue
    disco = await asyncio.to_thread(_en_disco, base)
    lista = huerfanos(disco, nombrados)
    for x in lista:   # la fecha y por qué, para la lista de «Archivos sin uso» (2026-11-23)
        try:
            x["fecha"] = datetime.fromtimestamp((base / x["ruta"]).stat().st_mtime, timezone.utc).isoformat()
        except OSError:
            x["fecha"] = None
        x.update(certeza="alta", motivo="Subido al chat y ningún mensaje lo nombra (ni uno eliminado)")
    return {"raiz": str(base), "total": sum(disco.values()), "huerfanos": lista}


# --- los adjuntos viejos o pesados de mensajes que siguen (2026-11-23, Edison: «borrar archivos del chat aunque el mensaje
# exista») -----------------------------------------------------------------------------------------------------------
# El mensaje queda; su archivo se aparta a la papelera de «Datos y almacenamiento» de Qillqa y el adjunto se marca
# `referencia = "eliminado:<lote>"`: la web lo muestra como «archivo eliminado» y no lo pide. La ruta (`archivo`) se
# conserva para devolverlo si se restaura el lote. Telegram no se toca.

MARCA_ELIMINADO = "eliminado:"


async def adjuntos_viejos(dias: int = 90, min_bytes: int = 0, limite: int = 2000) -> dict:
    """{raiz, adjuntos: [{id, ruta, nombre, bytes, fecha, canal, certeza, motivo}]}: los archivos de mensajes de hace más de
    `dias` días y de al menos `min_bytes`, del más pesado al más liviano. Solo lee."""
    from datetime import timedelta

    from rimay.config import raiz
    from rimay.db import SesionRimay

    limite_fecha = datetime.now(timezone.utc) - timedelta(days=max(0, int(dias)))
    async with SesionRimay() as sesion:
        filas = (await sesion.execute(
            select(MensajeArchivo, Mensaje.creado_en, Canal.nombre).join(Mensaje, Mensaje.id == MensajeArchivo.mensaje_id)
            .join(Canal, Canal.id == Mensaje.canal_id)
            .where(MensajeArchivo.archivo != "", MensajeArchivo.referencia.notlike(f"{MARCA_ELIMINADO}%"),
                   Mensaje.creado_en < limite_fecha, MensajeArchivo.bytes >= max(0, int(min_bytes)))
            .order_by(MensajeArchivo.bytes.desc()).limit(limite))).all()
    base = raiz().resolve()
    adjuntos = []
    for a, creado, canal in filas:
        if not (base / a.archivo).is_file():
            continue
        adjuntos.append({"id": a.id, "ruta": a.archivo, "nombre": a.nombre or Path(a.archivo).name, "bytes": int(a.bytes or 0),
                         "fecha": creado.isoformat() if creado else None, "canal": canal or "", "certeza": "alta",
                         "motivo": f"Adjunto de hace más de {dias} días en «{canal}»; el mensaje queda con «archivo eliminado»"})
    return {"raiz": str(base), "adjuntos": adjuntos}


async def quitar_adjuntos(ids: list[int], lote: str) -> int:
    """Marca los adjuntos como eliminados (su archivo ya se apartó). → cuántos."""
    from rimay.db import SesionRimay

    async with SesionRimay() as sesion:
        filas = list((await sesion.execute(select(MensajeArchivo).where(MensajeArchivo.id.in_([int(i) for i in ids]),
                                                                         MensajeArchivo.archivo != ""))).scalars())
        for a in filas:
            a.referencia = f"{MARCA_ELIMINADO}{lote}"[:80]
        await sesion.commit()
    return len(filas)


async def devolver_adjuntos(ids: list[int]) -> int:
    """Su archivo volvió de la papelera: el adjunto se ve otra vez. → cuántos."""
    from rimay.db import SesionRimay

    async with SesionRimay() as sesion:
        filas = list((await sesion.execute(select(MensajeArchivo).where(MensajeArchivo.id.in_([int(i) for i in ids]),
                                                                         MensajeArchivo.referencia.like(f"{MARCA_ELIMINADO}%")))).scalars())
        for a in filas:
            a.referencia = ""
        await sesion.commit()
    return len(filas)
