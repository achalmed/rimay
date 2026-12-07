"""El mapa de temas de un grupo de Telegram, llevado de una base a otra por la CLAVE de cada tema (2026-11-10).

    python -m rimay.temas_telegram exportar > mapa.json        # con el entorno de la base de origen
    python -m rimay.temas_telegram importar mapa.json          # con el de la base de destino: simula
    python -m rimay.temas_telegram importar mapa.json --aplicar

Para qué: el grupo de prueba sigue con su propio bot y la instancia de prueba (`qillqa/scripts/instancia_prueba.sh`), pero
esa base nace de cero y numera sus temas distinto que producción. El mapa guardado («tema de Qillqa → tema de Telegram»)
va por el id del tema, así que se exporta por su clave y se importa traduciéndola a los ids de la otra base. Así la prueba
reconoce los temas que el grupo ya tiene y no crea duplicados. Solo escribe el ajuste `telegram_temas`; nunca llama a
Telegram ni toca mensajes.
"""

from __future__ import annotations

import asyncio
import json
import sys


async def exportar() -> dict:
    from sqlalchemy import select

    from rimay.db import SesionRimay
    from rimay.modelos import AjusteRimay, Canal

    async with SesionRimay() as sesion:
        fila = await sesion.get(AjusteRimay, "telegram_temas")
        valor = dict(fila.valor or {}) if fila else {}
        claves = {str(c.id): c.clave for c in (await sesion.execute(select(Canal).where(Canal.clase == "tema"))).scalars() if c.clave}
    temas = {claves[k]: v for k, v in (valor.get("temas") or {}).items() if k in claves}
    alias = {h: claves[str(c)] for h, c in (valor.get("alias") or {}).items() if str(c) in claves}
    presentados = [claves[str(c)] for c in valor.get("presentados") or [] if str(c) in claves]
    return {"chat": valor.get("chat", ""), "temas": temas, "adoptados": valor.get("adoptados") or [], "alias": alias,
            "crear": valor.get("crear", True), "presentados": presentados}


async def importar(mapa: dict, aplicar: bool = False) -> str:
    from sqlalchemy import select

    from rimay.db import SesionRimay
    from rimay.modelos import AjusteRimay, Canal

    async with SesionRimay() as sesion:
        ids = {c.clave: str(c.id) for c in (await sesion.execute(select(Canal).where(Canal.clase == "tema"))).scalars() if c.clave}
        temas = {ids[k]: int(v) for k, v in (mapa.get("temas") or {}).items() if k in ids}
        sin_tema = sorted(k for k in (mapa.get("temas") or {}) if k not in ids)
        valor = {"chat": str(mapa.get("chat") or ""), "temas": temas, "adoptados": [int(x) for x in mapa.get("adoptados") or []],
                 "alias": {str(h): int(ids[k]) for h, k in (mapa.get("alias") or {}).items() if k in ids},
                 "crear": bool(mapa.get("crear", True)), "presentados": [ids[k] for k in mapa.get("presentados") or [] if k in ids]}
        informe = (f"Grupo {valor['chat'] or '(sin grupo)'}: {len(temas)} temas reconocidos"
                   + (f"; sin tema en esta base: {', '.join(sin_tema)}" if sin_tema else "") + ".")
        if not aplicar:
            return informe + " Simulación: nada escrito (use --aplicar)."
        fila = await sesion.get(AjusteRimay, "telegram_temas")
        if fila:
            fila.valor = valor
        else:
            sesion.add(AjusteRimay(clave="telegram_temas", valor=valor))
        await sesion.commit()
        return informe + " Escrito."


def main(argv: list[str]) -> int:
    if argv[:1] == ["exportar"]:
        print(json.dumps(asyncio.run(exportar()), ensure_ascii=False, indent=1))
        return 0
    if argv[:1] == ["importar"] and len(argv) >= 2:
        with open(argv[1], encoding="utf-8") as f:
            print(asyncio.run(importar(json.load(f), aplicar="--aplicar" in argv)))
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
