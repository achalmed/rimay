"""Cómo se nombra un documento de Gestión documental en el chat, en un solo lugar (2026-11-13).

Lo usan el grupo de Documentos (`documentos.py`: la ficha, las órdenes que escriben) y `/abrir` (`general.py`). Un
documento se nombra por su número («245», «OF 245», «oficio 245-2026») o por su id en Qillqa («#88»). El número solo no
basta para saber cuál es: se repite entre series y años, así que se buscan todos los que lo llevan y, si son varios,
quien llama los ofrece. Qué se ve (solo lo público, o también los borradores de quien pregunta) lo decide quien llama
con `vista`.

Empieza con «_»: `ordenes_extra.cargar()` no lo carga como grupo de órdenes.
"""

from __future__ import annotations

import logging
import re

from rimay.intenciones import plano
from rimay.ordenes import ModuloAusente, contrato

log = logging.getLogger("qillqa.telegram")

DOCS = "Gestión documental"
TOPE_LISTAR = 1000            # el tope de `documentos.v1.listar`

_ID = re.compile(r"\s*(?:#|id\s*)(\d+)\s*$", re.I)
_SIN_NUMERO = re.compile(r"\b(?:n\s*[.°º]+|nro\.?|numero)\s*", re.I)
_NUMERO = re.compile(r"(\d+)(?:\s*[-/]\s*(20\d\d))?")
_RELLENO_SERIE = {"n", "no", "nro", "numero", "el", "la", "del", "de", "documento", "doc"}


def referencia(args: str) -> tuple[str, int, str, str] | None:
    """(«id» | «numero», el número, la serie o "", el año o "") de lo que la persona escribió; None si no hay número."""
    m = _ID.match(args or "")
    if m:
        return ("id", int(m.group(1)), "", "")
    t = _SIN_NUMERO.sub(" ", plano(args or ""))
    m = _NUMERO.search(t)
    if not m:
        return None
    previas = re.findall(r"[a-zñ]+", t[:m.start()])
    serie = previas[-1] if previas and previas[-1] not in _RELLENO_SERIE else ""
    return ("numero", int(m.group(1)), serie, m.group(2) or "")


def numero_de_fila(d: dict) -> int | None:
    m = re.search(r"-(\d+)$", str(d.get("corta") or ""))
    return int(m.group(1)) if m else None


def de_la_serie(d: dict, serie: str, exacta: bool) -> bool:
    """¿El documento es de esa serie? Exacta: su código («OF»); si no, también por el nombre de su tipo («oficio»)."""
    s = plano(serie)
    if plano(str(d.get("serie") or "")) == s or plano(str(d.get("corta") or "")).startswith(s + "-"):
        return True
    return not exacta and (plano(str(d.get("tipo_nombre") or "")).startswith(s) or str(d.get("tipo") or "").startswith(s))


def corta(d: dict) -> str:
    return str(d.get("corta") or d.get("numero") or f"Documento {d.get('id')}")


async def _por_su_numero(c, n: int, anio: str, vista: int | None) -> list[dict]:
    """Las filas que lleva ese número. Desde el 2026-11-12 las busca el módulo (`numero`, `anio`); un Qillqasqa anterior
    no conoce el filtro (ValueError que lo nombra) y se lista por texto, como antes (se separan después aquí)."""
    try:
        return (await c.listar({"numero": n, **({"anio": anio} if anio else {})}, usuario_id=vista,
                               limite=TOPE_LISTAR))["documentos"]
    except ValueError as e:
        if "numero" not in str(e) and "anio" not in str(e):
            raise
    return (await c.listar({"texto": str(n)}, usuario_id=vista, limite=TOPE_LISTAR))["documentos"]


async def candidatos(ref: tuple[str, int, str, str], vista: int | None) -> list[dict]:
    """Los documentos que llevan ese número (de esa serie y ese año, si se dijeron), con la visibilidad de la cuenta
    `vista` (None: solo lo público). Con un contrato anterior a «listar» (o si falla), el `por_numero` de siempre, que
    solo ve lo público."""
    c = contrato("documentos.v1", DOCS)
    _clase, n, serie, anio = ref
    try:
        filas = await _por_su_numero(c, n, anio, vista)
    except (ValueError, PermissionError, ModuloAusente):
        raise
    except Exception:  # noqa: BLE001 — un contrato anterior o un fallo de la lista no deja sin la ficha de siempre
        log.warning("Documentos: no pude listar por número; uso por_numero", exc_info=True)
        d = await c.por_numero(n)
        if d is None or d["id"] not in await c.publicos([d["id"]]):
            return []
        return [d]
    hallados = [d for d in filas if numero_de_fila(d) == n
                and (not anio or anio in str(d.get("periodo") or "") or str(d.get("fecha") or "").startswith(anio))]
    if not serie:
        return hallados
    # Primero por el código de la serie; si ninguno lo lleva, por el nombre del tipo.
    return [d for d in hallados if de_la_serie(d, serie, True)] or [d for d in hallados if de_la_serie(d, serie, False)]
