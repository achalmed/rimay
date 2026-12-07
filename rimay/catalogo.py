"""El catálogo de órdenes del asistente (Telegram y chat de Qillqa), generado desde el registro real.

    python -m rimay.catalogo             # simula: dice si docs/catalogo-de-ordenes.md está al día
    python -m rimay.catalogo --aplicar   # lo reescribe

El catálogo no se edita a mano: sale de `ordenes.REGISTRO` (con `ordenes_extra.cargar()`), de los temas de `chat` y de
los módulos de la ayuda. Una orden nueva, un alias o un tema cambiado aparecen al regenerarlo; `tests/test_catalogo.py`
falla si el archivo quedó viejo. Los nombres de los temas son los de fábrica: los propios de la entidad (bancada, grupo
parlamentario, radio, región) van con su nombre genérico, porque el suyo llega del .env y nada de la entidad entra aquí.
"""

from __future__ import annotations

import sys
from pathlib import Path

RUTA = Path(__file__).resolve().parent.parent / "docs" / "catalogo-de-ordenes.md"

# Nombre genérico de los temas propios de la entidad (su nombre real llega del .env: ver `chat.temas_propios`).
_GENERICOS = {"bancada": "Bancada", "grupo-parlamentario": "Grupo parlamentario", "radio": "Programa de radio",
              "recibidos-region": "Recibidos · Región", "denuncias": "Denuncias"}


def _temas() -> dict[str, tuple[str, str]]:
    """clave → (nombre, descripción), en el orden de `chat.ORDEN_TEMAS`."""
    from rimay import chat

    fabrica = {t["clave"]: (t["nombre"], t["descripcion"]) for t in chat.FABRICA}
    # Los cuatro temas de lo que llega, con el nombre vigente (2026-11-11: «Recibidos · Nacional», no el de fábrica).
    fabrica.update(chat.nombres_de_recibidos())
    for t in chat.temas_propios():
        fabrica[t["clave"]] = (_GENERICOS.get(t["clave"], t["clave"]), t["descripcion"])
    return {c: fabrica.get(c, (c, "")) for c in chat.ORDEN_TEMAS}


def _celda(texto: str) -> str:
    return (texto or "").replace("|", "\\|").replace("\n", " ").strip()


def _sintaxis(o) -> str:
    return f"/{o.nombre}" + (f" {o.ejemplo}" if o.ejemplo else "")


def _tipo(o) -> str:
    if o.permiso == "administrador":
        return "administración" + (" · gestiona" if o.escribe else "")
    return "gestiona (con confirmación)" if o.escribe else "consulta"


def _archivo(o) -> str:
    return (o.origen or "rimay.ordenes").replace(".", "/") + ".py"


def _ancla(nombre: str) -> str:
    return "orden-" + nombre.replace("_", "-")


def _frases(o) -> list[str]:
    """Las frases simples (sin expresión regular) con que también se pide; las de patrón no se muestran."""
    return [f for f in (o.frases or ()) if isinstance(f, str) and not any(ch in f for ch in "\\()[]?*+")][:4]


_INTRO = """# Catálogo de órdenes del asistente

> GENERADO por `python -m rimay.catalogo --aplicar` desde el registro real de órdenes; no editar a mano.
> Sirve igual para los temas de Telegram y para los temas del chat de Qillqa: un solo motor responde en los dos.

## 1. Cómo se usa

- **Sintaxis.** `/orden dato`: la orden, un espacio y el dato que pide (un número, un nombre, una fecha). Lo que va
  después de la orden en la columna «Sintaxis» es un ejemplo del dato; las órdenes sin dato se escriben solas.
- **Fechas.** `hoy`, `mañana`, `lunes`, `12/11`, `2026-11-12`; horas `15:30` o `3 pm`. Si una fecha es ambigua, el
  asistente pregunta en vez de adivinar.
- **Personas.** Por su usuario (`@rosa`) o por su nombre; si hay varias que coinciden, el asistente lista las opciones
  con botones.
- **Dónde responde.** En el mismo tema donde se preguntó. Lo que se pide en el chat de Qillqa se responde en el chat de
  Qillqa y no se copia a Telegram, y al revés.
- **Ayuda en cada tema.** `/ayuda` muestra solo las órdenes de ese tema (las que hacen un cambio, aparte, en
  «Gestionar»); `/menu` las da como botones. La lista de todas, `/comandos`, vive en el tema *Qillqa · Novedades y
  tutoriales*: en los demás temas solo dice dónde está, para no llenar el tema.
- **Sin «/».** En el tema *Consultas rápidas* se puede escribir la pregunta con palabras («recibidos del congreso»,
  «mis tareas»). En los demás temas, solo si se le habla al asistente («bot, …», «qillqa, …», o respondiendo a un
  mensaje suyo); así la conversación del equipo nunca se toma por una orden.

## 2. Permisos

| quién | qué puede |
|---|---|
| cuenta del equipo vinculada | consultar todo lo que su rol le deja ver en Qillqa y **gestionar con confirmación** |
| cuenta sin vincular a Qillqa | solo consultas generales; para gestionar, el administrador la vincula |
| invitado | no usa el asistente |
| administrador | además, las órdenes de administración (`/admin_…`, `/operaciones`) |

Los permisos se comprueban en cada orden, no solo al vincular la cuenta, y cada módulo vuelve a validar lo suyo: lo
que la web no deja hacer a una persona, el asistente tampoco.

## 3. Flujos

### 3.1 Consulta

1. La persona escribe la orden (o pulsa un botón del asistente).
2. El asistente lee el dato en su módulo y responde en el mismo tema, con botones para lo siguiente (abrir la ficha,
   ver el PDF, la orden que suele seguir) y, si se pidió, el PDF, el CSV o el gráfico adjunto.
3. Si el módulo no está disponible o aún no tiene esa capacidad, lo dice con claridad; nunca muestra un error técnico.

### 3.2 Gestión con confirmación

1. La persona pide el cambio: `/asignar_recibido 128 @rosa`.
2. El asistente **no cambia nada todavía**: responde «Confirme el cambio» con el resumen exacto y dos botones,
   **Confirmar** y **Cancelar**.
3. Solo puede confirmar **quien lo pidió** (o un administrador). La confirmación vence a los **10 minutos** y vale
   **una sola vez**.
4. Al confirmar, el módulo hace el cambio con sus propias reglas (las mismas de la web) y el asistente responde con el
   resultado; los botones desaparecen en todas las pantallas.
5. Cada operación queda registrada (quién, qué orden, módulo, registro, resultado): pendiente, hecha, cancelada,
   vencida, rechazada o fallida. El administrador la ve con `/operaciones`.

### 3.3 Formulario guiado

1. Una orden que gestiona y llega sin sus datos (por ejemplo `/nueva_tarea` sola) responde qué falta, con un ejemplo.
2. La **respuesta** de la misma persona a ese mensaje (citándolo en Telegram; respondiendo en la web), en el mismo
   tema y dentro de 10 minutos, completa la orden y sigue al paso 2 de la gestión con confirmación.
3. `cancelar` cierra el formulario.

### 3.4 Lo que nunca se hace desde el chat

Firmar, numerar, aprobar una revisión que numera, eliminar, enviar un documento oficial, publicar contenido oficial y
generar el informe de la Semana de representación. Para eso el asistente indica dónde se hace en Qillqa.

### 3.5 Los avisos automáticos no son órdenes

Lo que el sistema publica solo en cada tema (un recibido nuevo, la programación del día, un documento que cambia de
paso) sale de los módulos cuando ocurre algo real. Un reinicio de Qillqa no publica nada en los temas.

## 4. El menú «/» de Telegram

Telegram admite un solo menú «/» por grupo: **no permite un menú distinto por tema**. Por eso hay dos menús:

- **En el grupo**, uno corto con lo que sirve en todos los temas: `/menu` (botones con las órdenes del tema donde se
  escribe), `/ayuda` (las órdenes del tema, explicadas), `/buscar`, `/resumen` y `/cancelar`.
- **En el chat privado con el bot**, el completo: una selección de cada módulo (Telegram rechaza los menús muy largos).

Todas las órdenes funcionan igual aunque no aparezcan en el menú: se escriben, o se eligen con `/menu`. Las respuestas
van sin sangrías y sin citar el mensaje al que contestan. La columna «Menú
«/»» de la §7 se refiere al menú del chat privado.
"""


def generar() -> str:
    from rimay import ordenes, ordenes_extra

    ordenes_extra.cargar()
    registro = sorted(ordenes.REGISTRO, key=lambda o: (list(ordenes.MODULOS).index(o.modulo) if o.modulo in ordenes.MODULOS else 99, o.nombre))
    temas = _temas()
    from rimay import chat

    secciones: dict[str, list[str]] = {}
    for clave in temas:
        secciones.setdefault(chat.CATEGORIA_FABRICA.get(clave, "Otros temas"), []).append(clave)

    en_menu = {x["command"] for x in ordenes.menu()}
    escriben = sum(o.escribe for o in registro)
    admin = sum(o.permiso == "administrador" for o in registro)
    alias = sum(len(o.alias) for o in registro)
    out = [_INTRO]
    out.append(f"**Cifras:** {len(registro)} órdenes, {alias} alias, {escriben} que gestionan con confirmación, "
               f"{admin} de administración y {len(en_menu)} en el menú «/» de Telegram.\n")

    # 5. Por tema
    out.append("## 5. Órdenes por tema\n")
    out.append("Cada tema lista las órdenes que sirven allí; el detalle de cada una está en la §7. Las de la §6 sirven en "
               "cualquier tema.\n")
    for seccion, claves in secciones.items():
        out.append(f"### {seccion}\n")
        for clave in claves:
            nombre, descripcion = temas[clave]
            propias = [o for o in registro if clave in o.temas]
            out.append(f"#### {nombre} (`{clave}`)\n")
            if descripcion:
                out.append(f"{descripcion}\n")
            if not propias:
                out.append("Sin órdenes propias: sirven las de la §6.\n")
                continue
            out.append("| orden | qué hace | tipo |\n|---|---|---|")
            for o in propias:
                out.append(f"| [`/{o.nombre}`](#{_ancla(o.nombre)}) | {_celda(o.descripcion)} | {_tipo(o)} |")
            out.append("")

    # 6. En cualquier tema
    out.append("## 6. Órdenes que sirven en cualquier tema\n")
    out.append("| orden | qué hace | tipo |\n|---|---|---|")
    for o in registro:
        if not o.temas:
            out.append(f"| [`/{o.nombre}`](#{_ancla(o.nombre)}) | {_celda(o.descripcion)} | {_tipo(o)} |")
    out.append("")

    # 7. Referencia
    out.append("## 7. Referencia de cada orden\n")
    out.append("Por módulo. «Archivo» es donde vive la orden y donde se cambian sus textos y su respuesta.\n")
    modulo_actual = None
    for o in registro:
        if o.modulo != modulo_actual:
            modulo_actual = o.modulo
            emoji, nombre, para = ordenes.MODULOS.get(o.modulo, ("", o.modulo, ""))
            out.append(f"### {emoji} {nombre}\n".replace("###  ", "### "))
            if para:
                out.append(f"{para}\n")
        out.append(f'<a id="{_ancla(o.nombre)}"></a>\n')
        out.append(f"#### `/{o.nombre}`\n")
        out.append(f"{o.descripcion}\n")
        filas = [("Sintaxis", f"`{_sintaxis(o)}`"), ("Tipo", _tipo(o)),
                 ("Permiso", "administrador" if o.permiso == "administrador" else
                  ("equipo, con cuenta vinculada" if o.escribe else "equipo"))]
        if o.alias:
            filas.append(("Alias", ", ".join(f"`/{a}`" for a in o.alias)))
        filas.append(("Temas", ", ".join(f"`{t}`" for t in o.temas) if o.temas else "cualquiera"))
        filas.append(("Menú «/»", "sí" if o.nombre in en_menu else "no (se escribe o se pide con /ayuda)"))
        if (frases := _frases(o)):
            filas.append(("También con palabras", ", ".join(f"«{f}»" for f in frases)))
        filas.append(("Flujo", "gestión con confirmación (§3.2); sin datos, formulario guiado (§3.3)" if o.escribe else "consulta (§3.1)"))
        filas.append(("Archivo", f"`{_archivo(o)}`"))
        out.append("| | |\n|---|---|")
        out.extend(f"| {k} | {_celda(v)} |" for k, v in filas)
        out.append("")
    return "\n".join(out).rstrip() + "\n"


def main(argv: list[str]) -> int:
    texto = generar()
    actual = RUTA.read_text(encoding="utf-8") if RUTA.exists() else ""
    if "--aplicar" in argv:
        RUTA.parent.mkdir(parents=True, exist_ok=True)
        RUTA.write_text(texto, encoding="utf-8")
        print(f"Escrito {RUTA} ({len(texto.splitlines())} líneas).")
        return 0
    if texto == actual:
        print(f"{RUTA.name} está al día.")
        return 0
    print(f"{RUTA.name} está viejo: regenerar con «python -m rimay.catalogo --aplicar» (simulación, nada escrito).")
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
