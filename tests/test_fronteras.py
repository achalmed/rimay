"""tests/test_fronteras.py — Rimay solo usa lo suyo, Tiqsi y sus dependencias declaradas: nada de Qillqa (`app.`)
ni de otro proyecto de la plataforma. Así funciona igual dentro de Qillqa que sola."""
import ast
from pathlib import Path

PAQUETE = Path(__file__).resolve().parents[1] / "rimay"
TERCEROS = {"fastapi", "sqlalchemy", "pydantic", "pydantic_settings", "jwt", "PIL", "pillow_heif", "starlette", "tiqsi",
            "cv2", "numpy", "multipart", "httpx"}


def _importados(archivo: Path) -> set[str]:
    raiz = set()
    for nodo in ast.walk(ast.parse(archivo.read_text(encoding="utf-8"))):
        if isinstance(nodo, ast.Import):
            raiz |= {a.name.split(".")[0] for a in nodo.names}
        elif isinstance(nodo, ast.ImportFrom) and nodo.level == 0 and nodo.module:
            raiz.add(nodo.module.split(".")[0])
    return raiz


def test_solo_usa_lo_suyo_tiqsi_y_sus_dependencias():
    import sys
    estandar = set(sys.stdlib_module_names) | {"__future__"}
    # rglob: también los subpaquetes (rimay/ordenes_extra/ y los que vengan), no solo la carpeta de arriba.
    archivos = sorted(PAQUETE.rglob("*.py"))
    assert any(p.parent.name == "ordenes_extra" for p in archivos)
    faltas = {f"{p.relative_to(PAQUETE)}: {m}" for p in archivos for m in _importados(p)
              if m not in estandar and m not in TERCEROS and m != "rimay"}
    assert not faltas, sorted(faltas)


def test_la_rueda_lleva_todos_los_paquetes():
    """pyproject.toml declara todos los paquetes de rimay/: una lista a mano («packages = ["rimay"]») dejaba fuera
    rimay.ordenes_extra, y una instalación que no fuera editable no arrancaba (revisión del 2026-11-10)."""
    import fnmatch
    import tomllib

    datos = tomllib.loads((PAQUETE.parent / "pyproject.toml").read_text(encoding="utf-8"))
    st = datos.get("tool", {}).get("setuptools", {})
    paquetes = {".".join(p.parent.relative_to(PAQUETE.parent).parts) for p in PAQUETE.rglob("__init__.py")
                if "__pycache__" not in p.parts}
    assert {"rimay", "rimay.ordenes_extra"} <= paquetes
    if isinstance(st.get("packages"), list):
        declarados = set(st["packages"])
        faltan = paquetes - declarados
    else:
        incluir = st.get("packages", {}).get("find", {}).get("include") or ["*"]
        faltan = {p for p in paquetes if not any(fnmatch.fnmatchcase(p, patron) for patron in incluir)}
    assert not faltan, sorted(faltan)
