"""Los grupos de órdenes que, además de consultar, gestionan (2026-11-10): uno por archivo de este paquete (`mesa.py`,
`agenda.py`…). Cada archivo registra sus órdenes al importarse, con `rimay.ordenes.orden` y `rimay.ordenes.buscador`.

Para añadir un grupo basta crear su archivo aquí: `cargar()` importa todos los del paquete, en orden alfabético, después
de las órdenes de lectura de siempre (`rimay.ordenes_modulos`). Una orden que se registra con un nombre que ya existe la
reemplaza en su mismo lugar («la última gana»), así un grupo puede mejorar una orden de lectura.

Los archivos cuyo nombre empieza con «_» no se cargan (sirven para lo compartido entre grupos).
"""

from __future__ import annotations

import importlib
import logging
import pkgutil

log = logging.getLogger("qillqa.telegram")

_CARGADO = False


def cargar() -> None:
    """Registra todas las órdenes: las de `ordenes_modulos` y las de cada grupo de este paquete. Idempotente; un grupo
    que no se deja importar se anota en el registro y no impide cargar los demás."""
    global _CARGADO
    if _CARGADO:
        return
    _CARGADO = True
    from rimay import ordenes_modulos  # noqa: F401 — registra las órdenes de lectura de cada módulo

    for info in sorted(pkgutil.iter_modules(__path__), key=lambda m: m.name):
        if info.name.startswith("_"):
            continue
        try:
            importlib.import_module(f"{__name__}.{info.name}")
        except Exception:  # noqa: BLE001 — un grupo roto no deja al bot sin órdenes
            log.exception("Órdenes: no se pudo cargar el grupo «%s»", info.name)
