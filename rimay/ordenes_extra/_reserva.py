"""Lo reservado en el chat (revisión del 2026-11-10): una sola regla para todos los grupos de órdenes.

**Qué lugar es privado.** Solo el que el motor marca así de forma explícita: `Contexto.privado`, que hoy pone «Mis notas»
de la web (`ordenes_web.contexto_de`). Nunca se deduce de `canal_id` en None: en Telegram eso es el General del grupo,
un tema que no está ligado a un canal de Qillqa o un grupo que no es foro, y todo eso lo lee el grupo entero, también
quien no tiene cuenta. El bot de Telegram no atiende chats privados (`telegram.py` los descarta).

**Qué recibido es reservado.** Lo que trae datos de una persona: la atención ciudadana (entró por la mesa virtual o es
una solicitud), las denuncias (materia de denuncia, fiscalización o informe de control; la misma regla con que Punku
los reparte a sus temas, `punku/contrato.py::tema_de_muestra`) y lo que firma una persona que no es una institución
(`remitente_persona_id` sin `remitente_institucion_id`). En un lugar compartido, de un recibido reservado:

- el remitente sale solo si es una institución y no entró por la mesa virtual (una entidad que denuncia no es un dato
  personal); si no, «reservado»;
- el resumen, las notas y los archivos no salen nunca (tampoco en el CSV);
- el texto libre de una búsqueda se compara solo con su asunto, su documento y su registro, nunca con el remitente ni
  con el resumen (un nombre no debe listar lo que esa persona presentó), y un filtro por remitente no lo trae.

Una fila de una lista (la de la analítica de Punku) no dice si su remitente es una persona o una institución: de una
fila reservada, el remitente no sale nunca en un lugar compartido.
"""

from __future__ import annotations

import csv
import io

MATERIAS_DENUNCIA = ("denuncia", "fiscalizacion", "informe_control")
RESERVADO = "reservado en el chat (véalo en Qillqa)"
# Las columnas del CSV de la analítica (`punku/api_analitica.py::COLUMNAS_REGISTROS`) con datos de quien escribe.
COLUMNAS_PERSONALES = ("Remitente", "Cargo", "Resumen")


def privado(ctx) -> bool:
    """¿Solo lo lee quien pregunta? Únicamente si el motor lo marcó (`ctx.privado`)."""
    return bool(getattr(ctx, "privado", False))


def es_atencion(x: dict) -> bool:
    return x.get("via") == "mesa_virtual" or x.get("clase") == "solicitud"


def es_denuncia(x: dict) -> bool:
    return (x.get("tipo_documental") or "") in MATERIAS_DENUNCIA


def _de_una_persona(x: dict) -> bool:
    return bool(x.get("remitente_persona_id")) and not x.get("remitente_institucion_id")


def es_reservado(x: dict) -> bool:
    """¿El recibido trae datos de una persona (ciudadanía, denuncia o un remitente que no es una institución)?"""
    return es_atencion(x) or es_denuncia(x) or _de_una_persona(x)


def _de_una_institucion(x: dict) -> bool:
    return bool(x.get("remitente_institucion_id")) and x.get("via") != "mesa_virtual"


def ve_remitente(x: dict, ctx=None) -> bool:
    """¿Se puede mostrar aquí quién lo envió? Sin contexto, se trata como un lugar compartido."""
    return privado(ctx) or not es_reservado(x) or _de_una_institucion(x)


def ve_contenido(x: dict, ctx=None) -> bool:
    """¿Se pueden mostrar aquí su resumen, sus notas y sus archivos?"""
    return privado(ctx) or not es_reservado(x)


def remitente(x: dict, ctx=None, clave: str = "remitente") -> str:
    """El remitente (o la `entidad` de una fila), o «reservado…» si no se puede mostrar aquí; "" si no tiene."""
    valor = x.get(clave) or ""
    if not valor:
        return ""
    return str(valor) if ve_remitente(x, ctx) else RESERVADO


def _plano(texto) -> str:
    import unicodedata

    t = "".join(c if c in "ñÑ" else unicodedata.normalize("NFD", c)[0] for c in str(texto or "")).lower()
    return " ".join(t.split())


def casa_sin_lo_personal(x: dict, texto: str) -> bool:
    """¿El asunto, el documento o el registro traen todas las palabras de `texto`? (nunca el remitente ni el resumen)."""
    donde = _plano(" ".join(str(x.get(c) or "") for c in ("asunto", "documento", "registro")))
    return all(p in donde for p in _plano(texto).split())


def filtrar_filas(filas: list[dict], filtros: dict, ctx) -> list[dict]:
    """Las filas de una lista que se pueden mostrar aquí con esos filtros (Punku busca el texto también en el remitente
    y en el resumen, y `entidad` en el remitente): en un lugar compartido, una reservada solo si el texto buscado está
    en su asunto, su documento o su registro, y con un filtro por remitente, solo si su remitente se puede mostrar."""
    if privado(ctx):
        return filas
    texto, por_remitente = (filtros or {}).get("texto"), (filtros or {}).get("entidad")
    return [x for x in filas
            if (not texto or ve_contenido(x, ctx) or casa_sin_lo_personal(x, texto))
            and (not por_remitente or ve_remitente(x, ctx))]


def busca_por_persona(filtros: dict, ctx) -> bool:
    """¿La lista busca por texto libre o por remitente en un lugar compartido? Entonces hay que filtrarla aquí."""
    return not privado(ctx) and bool((filtros or {}).get("texto") or (filtros or {}).get("entidad"))


def csv_sin_lo_personal(columnas: list[str], filas: list[list], reservadas: list[bool] | None) -> bytes:
    """El CSV de la analítica (con BOM y punto y coma, el que abre bien Excel en español) con las celdas de
    `COLUMNAS_PERSONALES` vacías en las filas reservadas; con `reservadas` en None, vacías en todas."""
    quitar = [i for i, c in enumerate(columnas) if c in COLUMNAS_PERSONALES]
    salida = io.StringIO()
    w = csv.writer(salida, delimiter=";")
    w.writerow(columnas)
    for k, fila in enumerate(filas):
        fila = list(fila)
        if reservadas is None or reservadas[k]:
            for i in quitar:
                if i < len(fila):
                    fila[i] = ""
        w.writerow(fila)
    return ("﻿" + salida.getvalue()).encode("utf-8")
