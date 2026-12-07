"""Las órdenes de Yachay que consultan y gestionan (2026-11-10): la ficha completa de una norma, El
Peruano de un día (y por entidad o por tema), el acervo (en un tema, lo que ve el equipo), lo que cada cuenta sigue, las
alertas normativas con su número para cerrarlas, y los cuadernos de investigación (leer, sumar una nota en borrador,
sumar una fuente, crear un tema).

Fuentes, solo por contrato (nada de Qillqa ni de otro módulo se importa):

- «normas.v1» (Yachay): `norma_completa`, `ficha`, `proyecto`, `buscar_acervo` (en un tema compartido, con lo público
  y lo del equipo; fuera de un canal, con `usuario_id` y el rol REAL de la cuenta), `peruano_del_dia`, `resumen_hoy`
  (las alertas traen su `alerta_id`), `seguidas` y, para escribir, `seguir`, `dejar_de_seguir` y `cerrar_alerta`.
- «cuadernos.v1» (Yachay): `temas`, `cuaderno`, `nota` y, para escribir, `crear_nota` (nace en borrador), `sumar_fuente`
  y `crear_tema`.

Cada contrato valida por su cuenta (rol de la cuenta por «identidad.v1», existencia, topes) y rechaza con `ValueError`
en español; el motor lo muestra tal cual. Toda escritura pasa por la confirmación del motor.

Nunca desde el chat: publicar una nota (pasa por el verificador, en la web). Sin fuente en el sistema (no se simula):
el análisis automático de una norma, el resumen generado de un cuaderno, exportar un cuaderno, relacionar una alerta o
un proyecto del Congreso con uno de la entidad, las alertas temáticas configurables, y los proyectos del Congreso por
comisión o por autor (el acervo no los tiene como campos).

Los nombres del catálogo de Edison que equivalen a una orden van como alias: /elperuano_dia (/normas),
/norma_guardar (/seguir), /alertas_normativas (/alertas), /alerta_normativa_revisar (/cerrar_alerta),
/proyecto_congreso (/pl), /normas_resumen (/elperuano) y, de las órdenes del Legislativo, /proyectos_congreso (/pls) y
/proyectos_congreso_similares (/parecidos).
"""

from __future__ import annotations

import importlib
import logging
import re

from rimay import ordenes_formato as f
from rimay.intenciones import plano
from rimay.ordenes import Boton, Confirmar, Contexto, Respuesta, buscador, buscar_orden, contrato, orden, sumar_alias, tiene
from rimay.ordenes_modulos import _TIPO_ACERVO, _VIGENCIA, _dia_pedido, _norma_corta

log = logging.getLogger("qillqa.telegram")

_INT = "Yachay"
_CUADERNOS = "Los cuadernos de Yachay"

# Claves de `chat.ORDEN_TEMAS`.
_ALERTAS = ("inteligencia",)
_PERUANO = ("normas-del-dia",)
_CONGRESO = ("congreso-proyectos",)
_TEMAS_CUADERNO = ("cuadernos",)
_TODOS = ("inteligencia", "normas-del-dia", "congreso-proyectos", "cuadernos")

# Quién escribe en los cuadernos y cierra alertas, según Yachay (`yachay/alcance.py::EDITAN_COLECCION`). El contrato lo
# decide al aplicar; aquí solo se evita pedir una confirmación que el módulo va a rechazar.
_ESCRIBEN = ("asesor", "administrador")
_SOLO_ASESORES = "Solo los asesores escriben en los cuadernos."
_SOLO_ASESORES_ALERTAS = "Solo los asesores cierran las alertas."

MAX_ETIQUETA = 24
MAX_ORDEN = 60          # bytes de la orden de un botón
POR_LISTA = 15
DIAS_ENTIDAD = 7        # días de El Peruano que mira /normas_entidad

# La gravedad de una alerta en palabras (los grupos de `yachay/alertas.py::GRUPOS`).
_GRAVEDAD = {3: "🔴 Derogada o suspendida", 2: "🟡 Por confirmar", 1: "🔵 Cambió después del documento"}
_ESTADO_ALERTA = {"atendida": "atendida", "no_aplica": "no aplica", "nueva": "abierta otra vez"}
_ESTADO_CERRADA = {"atendida": "atendida", "no_aplica": "no aplica"}
_ESTADO_NOTA = {"borrador": "borrador", "publicada": "publicada", "archivada": "archivada"}
_CLASE = {"norma": ("📜", "Normas"), "pl": ("🏛️", "Proyectos del Congreso"), "tema": ("📓", "Temas de cuaderno")}

# Cómo empieza una norma citada («Ley 27444», «DS 004-2019-JUS», «D.L. 1440»): para no tomarla por un proyecto.
_INICIO_DE_NORMA = frozenset("ley decreto ds dl du dleg resolucion rm rs rd ordenanza constitucion codigo".split())
_PL_AL_INICIO = re.compile(r"^(?:pl\s*:?\s*|proyecto\s+(?:de\s+ley\s+)?)?(?:n(?:ro|umero)?[.°º]*\s*)?\d{1,5}\s*[/\-~]\s*\d{4}\b")


def _normas():
    return contrato("normas.v1", _INT)


def _cuadernos():
    return contrato("cuadernos.v1", _CUADERNOS)


def _plural(n: int, uno: str, varios: str) -> str:
    return f"{n} {uno if n == 1 else varios}"


def _tipo_legible(tipo: str | None) -> str:
    """«decreto_supremo» (la clave que da Yachay) → «Decreto supremo»; «Ley» queda igual (prueba aislada del 2026-11-10)."""
    t = (tipo or "").replace("_", " ").strip()
    return t[:1].upper() + t[1:]


def _boton(etiqueta: str, orden_: str) -> Boton | None:
    """Un botón que cabe: la etiqueta, cortada a 24; la orden, si no pasa de 60 bytes (si no, no hay botón)."""
    if len(orden_.encode("utf-8")) > MAX_ORDEN:
        return None
    return Boton(etiqueta if len(etiqueta) <= MAX_ETIQUETA else etiqueta[:MAX_ETIQUETA - 1] + "…", orden_)


def _botones(*bs) -> list[Boton]:
    return [b for b in bs if b is not None][:8]


def _enlace(ctx: Contexto, ruta: str, texto: str = "Abrir en Qillqa") -> str:
    return f'<a href="{f.e(ctx.base + ruta)}">{f.e(texto)}</a>' if ctx.base and ruta else ""


def _externo(url: str, texto: str) -> str:
    return f'<a href="{f.e(url)}">{f.e(texto)}</a>' if url else ""


def _sumar_alias(nombre: str, *alias: str) -> None:
    """Suma nombres del catálogo a una orden que ya existe (no la reemplaza)."""
    sumar_alias(nombre, *alias)


def _alias_previos(nombre: str) -> tuple[str, ...]:
    """Los alias que ya tiene una orden que se vuelve a registrar (los que otros grupos le sumaron no se pierden)."""
    o = buscar_orden(nombre)
    return tuple(o.alias) if o is not None and o.nombre == nombre else ()


def _escribe_en_cuadernos(ctx: Contexto) -> bool:
    return ctx.rol in _ESCRIBEN


# --- quién pidió una escritura -----------------------------------------------------------------------------------
# En `aplicar`, `ctx` es el de quien CONFIRMA (puede ser un administrador; nota del motor §3, paso 5). Lo personal
# (seguir, dejar de seguir, la nota, la fuente, el tema nuevo) se aplica sobre la cuenta de quien lo PIDIÓ: va en `datos`.

def _pidio(ctx: Contexto) -> dict:
    return {"usuario_id": ctx.usuario_id, "cuenta": ctx.cuenta or ""}


def _quien_pidio(datos: dict) -> int:
    u = datos.get("usuario_id")
    if not u:
        raise ValueError("La operación no dice quién la pidió. Pídala de nuevo.")
    return int(u)


def _otro_confirma(datos: dict, ctx: Contexto) -> bool:
    return bool(ctx.usuario_id) and ctx.usuario_id != datos.get("usuario_id")


def _de_quien(datos: dict, inicio: bool = False) -> str:
    """Quién pidió, para el resultado que confirma otra persona: su cuenta de Qillqa (no un nombre) o «quien lo pidió»."""
    if datos.get("cuenta"):
        return f"<b>{f.e(datos['cuenta'])}</b>"
    return "Quien lo pidió" if inicio else "quien lo pidió"


# --- lo que se ve en un tema compartido -----------------------------------------------------------------------------
# Una respuesta en un canal (tema de Telegram o del chat) la leen todos sus miembros, no solo quien pregunta. Allí el
# acervo se busca con lo público y lo del equipo y nada más (`yachay/alcance.py`: el rol «diputado» alcanza solo eso;
# sin «interno» ni «restringido», que un asesor sí ve), y de un cuaderno salen solo las notas publicadas y las normas
# entre sus fuentes. Con su rol propio, solo donde el motor marca el lugar privado (`ctx.privado`: «Mis notas» de la
# web). Un `canal_id` en None no lo es: en Telegram es el General, un tema sin canal o un grupo sin temas.

_ROL_DEL_EQUIPO = "diputado"


def _compartido(ctx: Contexto) -> bool:
    return not ctx.privado


async def _buscar_en_acervo(q: str, limite: int, ctx: Contexto) -> dict:
    if not _compartido(ctx):
        return await _normas().buscar_acervo(q, None, limite, usuario_id=ctx.usuario_id or 0)
    rol = _ROL_DEL_EQUIPO if ctx.rol and ctx.rol != "invitado" else None     # sin rol conocido: solo lo público
    return await _normas().buscar_acervo(q, rol, limite)


# --- lo que una persona escribe: una norma, un proyecto o un tema ---------------------------------------------------

def _es_norma(texto: str) -> bool:
    primera = re.split(r"[\s\d]+", plano(texto).strip(), maxsplit=1)[0].replace(".", "")
    return primera in _INICIO_DE_NORMA


def _clase_escrita(texto: str) -> tuple[str, str]:
    """(clase, valor) de lo que se quiere seguir: («pl», «1234/2025-CR»), («tema», «4» o un título), («norma», «Ley 27444»)."""
    t = texto.strip()
    llano = plano(t)
    m = re.fullmatch(r"(?:tema\s*:?\s*|#)(\d+)", llano)
    if m:
        return "tema", m.group(1)
    m = re.match(r"tema\s*:?\s+(.+)", t, re.I)
    if m:
        return "tema", m.group(1).strip()
    if llano.startswith("pl:"):
        return "pl", t[3:].strip()
    if not _es_norma(t) and _PL_AL_INICIO.match(llano):
        return "pl", re.sub(r"^(?:pl\s*:?\s*|proyecto\s+(?:de\s+ley\s+)?)", "", t, flags=re.I).strip()
    return "norma", t


async def _tema_por_titulo(valor: str) -> tuple[dict | None, str]:
    """El tema de cuaderno por su número o su título (exacto o el único que lo contiene), o el motivo de no hallarlo."""
    temas = await _cuadernos().temas()
    v = valor.strip().lstrip("#")
    if v.isdigit():
        t = next((x for x in temas if int(x["id"]) == int(v)), None)
        return (t, "") if t else (None, f"No hay un tema de cuaderno N.º {v}. La lista: /cuadernos")
    llano = plano(v).strip()
    exacto = [x for x in temas if plano(x["titulo"]).strip() == llano]
    if len(exacto) == 1:
        return exacto[0], ""
    parecidos = [x for x in temas if llano and llano in plano(x["titulo"])]
    if len(parecidos) == 1:
        return parecidos[0], ""
    if parecidos:
        opciones = "; ".join(f"{x['id']}. {x['titulo']}" for x in parecidos[:5])
        return None, f"Hay varios temas así: {opciones}. Diga cuál por su número."
    return None, f"No hay un tema de cuaderno «{v}». La lista: /cuadernos"


async def _objetivo(texto: str) -> tuple[dict | None, str]:
    """Lo que se quiere seguir, resuelto en el acervo sin escribir: {valor (lo que recibe el contrato), objetivo (como
    se guarda), legible, titulo, clase}, o el motivo de no hallarlo."""
    clase, valor = _clase_escrita(texto)
    if clase == "tema":
        t, motivo = await _tema_por_titulo(valor)
        if t is None:
            return None, motivo
        return {"valor": f"tema:{t['id']}", "objetivo": f"tema:{t['id']}", "legible": f"Tema: {t['titulo']}",
                "titulo": t["titulo"], "clase": "tema"}, ""
    if clase == "pl":
        p = await _normas().proyecto(valor)
        if p is None:
            return None, f"El proyecto «{valor}» no está en el acervo de Yachay."
        return {"valor": f"pl:{p['numero']}", "objetivo": f"pl:{p['numero']}", "legible": f"PL {p['numero']}",
                "titulo": p.get("titulo") or "", "clase": "pl"}, ""
    n = await _normas().ficha(valor)
    if n is None:
        return None, f"«{valor}» no está en el acervo de Yachay."
    return {"valor": n["clave"], "objetivo": f"norma:{n['clave']}", "legible": n.get("legible") or n["clave"],
            "titulo": n.get("titulo") or "", "clase": "norma"}, ""


async def _seguidas(ctx: Contexto, clase: str = "") -> list[dict]:
    if not ctx.usuario_id:
        return []
    return await _normas().seguidas(ctx.usuario_id, clase)


async def _sigue(ctx: Contexto, objetivo: str) -> bool:
    try:
        return any(x.get("objetivo") == objetivo for x in await _seguidas(ctx))
    except ValueError:
        return False


def _boton_de_seguir(sigo: bool, valor: str) -> Boton | None:
    return _boton("Dejar de seguir", f"/dejar_de_seguir {valor}") if sigo else _boton("Seguir", f"/seguir {valor}")


# --- una norma ------------------------------------------------------------------------------------------------------

def _relacion(r: dict, entrante: bool) -> str:
    otra = r.get("origen_legible") if entrante else r.get("destino_legible")
    verbo = (r.get("tipo") or "").replace("_", " ")
    texto = f"{verbo.capitalize()} por {otra}" if entrante else f"{verbo.capitalize()} a {otra}"
    if r.get("parcial"):
        texto += " (en parte)"
    detalle = " · ".join(x for x in (f.fecha(r.get("fecha")),
                                     "" if r.get("estado_verificacion") in ("verificada_autor", "verificada_script") else "falta confirmarlo")
                         if x)
    return f.fila(None, texto, detalle)


@orden("norma", "inteligencia", "Ficha de una norma", ejemplo="Ley 27444",
       alias=_alias_previos("norma"), temas=_TODOS,
       frases=(r"\b(?:norma|vigencia de(?: la)?|ficha de la norma)\s+(?P<arg>.+)",))
async def _norma(args: str, ctx: Contexto):
    a = args.strip()
    if len(a) < 3:
        return f.uso("/norma", "Ley 27444", "Escriba la norma como se cita: «Ley 27444», «DS 004-2019-JUS», «DL 1440».")
    try:
        n = await _normas().norma_completa(a, usuario_id=ctx.usuario_id or 0)
    except ValueError as x:
        return f.nada(str(x))
    v = n.get("vigencia") or {}
    estado = _VIGENCIA.get(v.get("estado"), (v.get("estado") or "").replace("_", " ").capitalize())
    propuesto = v.get("propuesto") if v.get("propuesto") and v.get("propuesto") != v.get("estado") else ""
    entrantes = n.get("entrantes") or []
    salientes = n.get("salientes") or []
    proyectos = n.get("proyectos") or []
    articulos = n.get("articulos") or []
    enlaces = n.get("enlaces") or {}
    externos = " · ".join(x for x in (_externo(enlaces.get("elperuano", ""), "El Peruano"), _externo(enlaces.get("spij", ""), "SPIJ")) if x)
    texto = f.armar(
        f.encabezado("📜", n.get("legible") or n["clave"], estado),
        f"<b>{f.e(n.get('titulo'))}</b>" if n.get("titulo") else "",
        f.seccion("Datos", [f.campo("Publicada", f.fecha(n.get("publicada")), "📅"), f.campo("Tipo", _tipo_legible(n.get("tipo")), "🏷️"),
                            f.campo("Propuesta de vigencia", (propuesto or "").replace("_", " "), "🔎"),
                            f.campo("En la colección", _plural(len(articulos), "artículo", "artículos") if n.get("documento") else "", "📚"),
                            "👁️ <b>La sigue</b>" if n.get("sigo") else ""]),
        f.seccion(f"Lo que la cambió ({len(entrantes)})", [_relacion(r, True) for r in entrantes[:5]]),
        f.seccion(f"Lo que ella cambia ({len(salientes)})", [_relacion(r, False) for r in salientes[:5]]),
        f.seccion(f"Proyectos del Congreso que la tocan ({len(proyectos)})",
                  [f.fila(None, f"PL {p['numero']}", " · ".join(x for x in ((p.get("estado") or "").capitalize(), f.corto(p.get("titulo"), 80)) if x),
                          negrita=True) for p in proyectos[:4]]),
        f"🔗 {externos}" if externos else "",
        _enlace(ctx, n.get("ruta", "")),
    )
    legible = n.get("legible") or n["clave"]
    valor = legible if len(f"/dejar_de_seguir {legible}".encode()) <= MAX_ORDEN else n["clave"]
    return Respuesta(texto, botones=_botones(
        _boton_de_seguir(bool(n.get("sigo")), valor),
        _boton("Antecedentes", f"/antecedentes {valor}"),
        *(_boton(f"PL {p['numero']}", f"/pl {p['numero']}") for p in proyectos[:3])))


# --- un proyecto del Congreso (la ficha es de aquí; la lista y los parecidos, del Legislativo) ------------------------

@orden("pl", "inteligencia", "Proyecto del Congreso por su número", ejemplo="1234/2025-CR",
       alias=_alias_previos("pl") + tuple(a for a in ("proyecto_congreso",) if a not in _alias_previos("pl")),
       temas=_CONGRESO + ("inteligencia", "pleno", "comisiones", "proyectos", "analisis-pl", "bancada", "grupo-parlamentario"))
async def _pl(args: str, ctx: Contexto):
    a = args.strip()
    if not re.search(r"\d", a):
        return f.uso("/pl", "1234/2025-CR", "Escriba el número del proyecto de ley del Congreso.")
    p = await _normas().proyecto(a)
    if p is None:
        return f.nada(f"No encontré el proyecto «{a}» entre los del Congreso que tiene Qillqa.")
    sigo = await _sigue(ctx, f"pl:{p['numero']}")
    texto = f.armar(f.encabezado("🏛️", f"Proyecto de ley {p['numero']}", (p.get("estado") or "").capitalize()),
                    f"<b>{f.e(p.get('titulo'))}</b>",
                    f.seccion("Datos", [f.campo("Fecha", f.fecha(p.get("fecha")), "📅"), f.campo("Proponente", p.get("proponente"), "👤"),
                                        "👁️ <b>Lo sigue</b>" if sigo else ""]),
                    _enlace(ctx, p.get("ruta", "")))
    return Respuesta(texto, botones=_botones(_boton_de_seguir(sigo, f"pl:{p['numero']}"),
                                             _boton("Parecidos", f"/parecidos {p['numero']}"),
                                             _boton("Antecedentes", f"/antecedentes {p['numero']}")))


# --- El Peruano ----------------------------------------------------------------------------------------------------

def _fecha_pedida(args: str) -> tuple[str | None, str]:
    """(fecha para el contrato, lo que sobra): «hoy», «ayer», «12/11», «12/11/2026», «2026-11-12»; sin fecha, None."""
    a = args.strip()
    if not a:
        return None, ""
    primera, _, resto = a.partition(" ")
    llano = plano(primera)
    if llano in ("hoy", "ayer"):
        return llano, resto.strip()
    d = _dia_pedido(primera)
    if d is not None:
        return d.isoformat(), resto.strip()
    # La fecha al final: «/normas_entidad Ministerio de Salud 12/11».
    cabeza, _, ultima = a.rpartition(" ")
    d = _dia_pedido(ultima) if cabeza else None
    if d is not None:
        return d.isoformat(), cabeza.strip()
    if plano(ultima) in ("hoy", "ayer") and cabeza:
        return plano(ultima), cabeza.strip()
    return None, a


def _linea_peruano(x: dict) -> str:
    nombre, que = _norma_corta(x.get("titulo") or "")
    titulo = _externo(x.get("enlace", ""), nombre) if x.get("enlace") else f.e(nombre)
    detalle = " · ".join(q for q in (f.corto(que, 90), f.corto(x.get("entidad"), 50)) if q)
    return f"• <b>{titulo}</b>" + (f"\n      <i>{f.e(detalle)}</i>" if detalle else "")


def _pie_lectura(r: dict) -> str:
    u = r.get("ultima_lectura") or {}
    if u.get("error"):
        return f.pie(f"⚠️ La última lectura de El Peruano ({f.fecha(u.get('en'), con_hora=True)}) no terminó bien: puede faltar algo.")
    return f.pie(f"Leído de El Peruano el {f.fecha(u.get('en'), con_hora=True)}.") if u.get("en") else ""


@orden("normas", "inteligencia", "Normas de El Peruano de un día", ejemplo="10/11",
       alias=("elperuano_dia",), temas=_PERUANO + _ALERTAS,
       frases=(r"\b(?:normas|el peruano) del (?:dia )?(?P<arg>\d{1,2}/\d{1,2}(?:/\d{2,4})?)", r"\b(?:normas|el peruano) de (?P<arg>ayer)\b"))
async def _normas_del_dia(args: str, ctx: Contexto):
    fecha, sobra = _fecha_pedida(args)
    if sobra:
        return f.uso("/normas", "10/11", "Escriba la fecha como día/mes (o «hoy», «ayer»). Por entidad: /normas_entidad; "
                                         "por tema: /normas_tema.")
    r = await _normas().peruano_del_dia(fecha, 200)
    lista, total = r.get("normas") or [], r.get("total") or 0
    sub = f"{f.fecha(r.get('fecha'))} · {_plural(total, 'norma', 'normas')}"
    dias = [d["fecha"] for d in r.get("dias") or []]
    antes = next((d for d in dias if d < r.get("fecha", "")), None)
    despues = next((d for d in reversed(dias) if d > r.get("fecha", "")), None)
    botones = _botones(_boton(f"◀ {f.fecha(antes)[:5]}", f"/normas {antes}") if antes else None,
                       _boton(f"{f.fecha(despues)[:5]} ▶", f"/normas {despues}") if despues else None)
    if not lista:
        return Respuesta(f.armar(f.encabezado("📰", "El Peruano", sub), f.nada("No hay normas de El Peruano de ese día en el acervo."),
                                 _pie_lectura(r)), botones=botones)
    bloques, mostradas = [], 0
    por_cuadernillo: dict[str, list[dict]] = {}
    for x in lista:
        por_cuadernillo.setdefault(x.get("cuadernillo") or "Normas legales", []).append(x)
    for nombre, xs in por_cuadernillo.items():
        cupo = max(0, 25 - mostradas)
        if not cupo:
            break
        bloques.append(f.grupo("📄", nombre, len(xs), [_linea_peruano(x) for x in xs[:cupo]], len(xs) - min(cupo, len(xs))))
        mostradas += min(cupo, len(xs))
    pie = f"Se muestran {mostradas} de {total}; el resto, en Yachay." if total > mostradas else ""
    return Respuesta(f.armar(f.encabezado("📰", "El Peruano", sub), *bloques, f.pie(pie) if pie else "", _pie_lectura(r),
                             f.pie("Lo que toca al despacho: /elperuano")), botones=botones)


@orden("normas_entidad", "inteligencia", "Normas de una entidad",
       ejemplo="Ministerio de Salud", menu=False, temas=_PERUANO,
       frases=(r"\bnormas de(?:l| la)?\s+(?P<arg>(?:ministerio|municipalidad|gobierno regional|superintendencia|presidencia|"
               r"poder judicial|tribunal|contraloria|jurado)\b.+)",))
async def _normas_entidad(args: str, ctx: Contexto):
    fecha, entidad = _fecha_pedida(args)
    if len(entidad) < 3:
        return f.uso("/normas_entidad", "Ministerio de Salud", "Escriba la entidad (y, si quiere, el día: «… 10/11»).")
    buscada = plano(entidad).split()
    normas = _normas()
    if tiene(normas, "peruano"):   # desde el 2026-11-12, una sola lectura por entidad y rango
        r = await normas.peruano(entidad, desde=fecha or "", hasta=fecha or "", limite=200)
        halladas, total = list(r.get("normas") or []), int(r.get("total") or 0)
        sub = f"«{entidad}» · " + (f.fecha(fecha) if fecha else f"del {f.fecha(r.get('desde'))} al {f.fecha(r.get('hasta'))}")
        return _lista_de_entidad(halladas, total, sub)
    if fecha:
        dias = [fecha]
    else:
        r0 = await normas.peruano_del_dia(None, 200)
        dias = [d["fecha"] for d in r0.get("dias") or []][:DIAS_ENTIDAD]
    halladas = []
    for d in dias:     # uno tras otro: cada lectura abre su sesión, y no se agota la base con una orden del chat
        r = await normas.peruano_del_dia(d, 200)
        halladas += [x for x in r.get("normas") or [] if all(p in plano(x.get("entidad") or "") for p in buscada)]
    sub = f"«{entidad}» · " + (f.fecha(fecha) if fecha else f"últimos {len(dias)} días leídos")
    return _lista_de_entidad(halladas, len(halladas), sub)


def _lista_de_entidad(halladas: list[dict], total: int, sub: str) -> str:
    if not halladas:
        return f.armar(f.encabezado("📰", "El Peruano por entidad", sub), f.nada("No hay normas de esa entidad en esos días."))
    filas = [_linea_peruano({**x, "entidad": f.fecha(x.get("fecha"))}) for x in halladas[:POR_LISTA]]
    pie = f"Se muestran {POR_LISTA} de {total}." if total > POR_LISTA else ""
    return f.armar(f.encabezado("📰", "El Peruano por entidad", f"{sub} · {_plural(total, 'norma', 'normas')}"),
                   "\n".join(filas), f.pie(pie) if pie else "")


_ES_NORMA = ("norma", "elperuano")


@orden("normas_tema", "inteligencia", "Normas sobre un tema", ejemplo="agua potable", menu=False,
       temas=_PERUANO + _ALERTAS, frases=(r"\bnormas sobre\s+(?P<arg>.+)",))
async def _normas_tema(args: str, ctx: Contexto):
    a = args.strip()
    if len(a) < 3:
        return f.uso("/normas_tema", "agua potable", "Escriba el tema (unas palabras).")
    r = await _buscar_en_acervo(a, 10, ctx)
    lista = [x for x in r.get("resultados") or [] if x.get("tipo") in _ES_NORMA or x.get("fuente") == "elperuano"]
    sub = f"«{a}»"
    if not lista:
        return f.armar(f.encabezado("📜", "Normas sobre un tema", sub), f.nada("No hay normas entre lo más pertinente del acervo."),
                       f.pie(f"Todo el acervo: /acervo {a}"))
    filas = [f.elemento(i, f.corto(x["titulo"], 90), f.corto(x.get("pasaje"), 140),
                        " · ".join(q for q in (_TIPO_ACERVO.get(x.get("tipo"), ""), f.fecha(x.get("fecha"))) if q))
             for i, x in enumerate(lista, 1)]
    return f.armar(f.encabezado("📜", "Normas sobre un tema", sub), "\n".join(filas),
                   f.pie(f"Entre los 10 resultados más pertinentes del acervo; todo lo demás: /acervo {a}"))


@orden("acervo", "inteligencia", "Buscar en el acervo normativo",
       ejemplo="agua potable rural", temas=_TODOS)
async def _acervo(args: str, ctx: Contexto):
    a = args.strip()
    if len(a) < 3:
        return f.uso("/acervo", "agua potable rural", "Escriba lo que busca (palabras o una frase entre comillas).")
    r = await _buscar_en_acervo(a, 5, ctx)
    total = r.get("total") or 0
    if not total:
        return f.armar(f.encabezado("🔎", "Búsqueda en el acervo", f"«{a}»"), f.nada("Sin resultados."))
    filas = []
    for i, x in enumerate(r.get("resultados") or [], 1):
        meta = " · ".join(p for p in (_TIPO_ACERVO.get(x.get("tipo"), (x.get("tipo") or "").replace("_", " ").capitalize()),
                                      f.fecha(x.get("fecha"))) if p)
        filas.append(f"{i}. <b>{f.e(f.corto(x['titulo'], 80))}</b>\n      <i>{f.e(meta)}</i>"
                     + (f"\n      «{f.e(f.corto(x.get('pasaje'), 150))}»" if x.get("pasaje") else ""))
    return f.armar(f.encabezado("🔎", "Búsqueda en el acervo", f"«{a}» · {_plural(total, 'resultado', 'resultados')}"),
                   "\n\n".join(filas),
                   f.pie("Los 5 más pertinentes de " + ("lo que ve todo el equipo (aquí lo leen todos)" if _compartido(ctx) else "lo que su cuenta puede ver")
                         + "; el resto, en Yachay."))


# --- lo que sigue cada cuenta ---------------------------------------------------------------------------------------

_CLASE_PEDIDA = {"normas": "norma", "norma": "norma", "proyectos": "pl", "proyecto": "pl", "pl": "pl", "pls": "pl",
                 "temas": "tema", "tema": "tema", "cuadernos": "tema"}
_CLASE_DEL_TEMA = {"congreso-proyectos": "pl", "cuadernos": "tema"}


def _abrir_seguido(x: dict) -> str:
    clase, _, clave = (x.get("objetivo") or "").partition(":")
    return {"norma": f"/norma {x.get('legible') or clave}", "pl": f"/pl {clave}", "tema": f"/cuaderno {clave}"}.get(clase, "")


@orden("seguidas", "inteligencia", "Lo que sigo", ejemplo="normas",
       alias=("seguimientos",), temas=_TODOS, frases=("mis seguimientos", "normas que sigo", "proyectos que sigo"))
async def _seguidas_(args: str, ctx: Contexto):
    a = plano(args).strip()
    if a and a not in _CLASE_PEDIDA and a != "todo":
        return f.uso("/seguidas", "normas", "Diga qué: normas, proyectos, temas o todo.")
    clase = "" if a == "todo" else _CLASE_PEDIDA.get(a) or _CLASE_DEL_TEMA.get(ctx.tema, "")
    lista = await _normas().seguidas(ctx.usuario_id or 0, clase)
    sub = _CLASE[clase][1] if clase else "Todo"
    if not lista:
        return f.armar(f.encabezado("👁️", "Lo que sigue", sub), f.nada("No sigue nada aquí todavía."),
                       f.pie("Para seguir una norma: /seguir Ley 27444"))
    bloques = []
    for c, (emoji, titulo) in _CLASE.items():
        xs = [x for x in lista if x.get("clase") == c]
        filas = [f.fila(None, x.get("legible") or x.get("objetivo"),
                        " · ".join(q for q in ((x.get("estado") or "").capitalize(), f.corto(x.get("titulo"), 80)
                                               if x.get("titulo") != x.get("legible") else "") if q), negrita=True)
                 for x in xs[:POR_LISTA]]
        bloques.append(f.grupo(emoji, titulo, len(xs), filas, len(xs) - POR_LISTA))
    return Respuesta(f.armar(f.encabezado("👁️", "Lo que sigue", f"{sub} · {len(lista)}"), *bloques,
                             f.pie("Le llegan los avisos de lo que sigue. Para dejarlo: /dejar_de_seguir Ley 27444"),
                             f.pie("Todo: /seguidas todo") if clase and not a else ""),
                     botones=_botones(*(_boton(x.get("legible") or "", _abrir_seguido(x)) for x in lista[:6] if _abrir_seguido(x))))


async def _aplicar_seguir(datos: dict, ctx: Contexto):
    r = await _normas().seguir(datos["valor"], usuario_id=_quien_pidio(datos))
    que = f"<b>{f.e(r.get('legible') or datos['legible'])}</b>"
    return Respuesta(f.armar(f"✅ {_de_quien(datos, inicio=True)} ahora sigue {que}." if _otro_confirma(datos, ctx) else f"✅ Ahora sigue {que}.",
                             f.pie("Le llegarán sus avisos. Lo que sigue: /seguidas"), _enlace(ctx, r.get("ruta", ""))),
                     botones=_botones(_boton("Lo que sigo", "/seguidas")))


@orden("seguir", "inteligencia", "Seguir una norma o un tema",
       ejemplo="Ley 27444", alias=("norma_guardar",), menu=False, temas=_TODOS, escribe=True, aplicar=_aplicar_seguir,
       frases=(r"(?<!de )\bseguir (?:la |el )?(?P<arg>(?:ley|decreto|pl|proyecto|tema)\b.+)",))
async def _seguir(args: str, ctx: Contexto):
    if len(args.strip()) < 2:
        return f.uso("/seguir", "Ley 27444", "Una norma («Ley 27444»), un proyecto («1234/2025-CR») o un tema («tema 4»).")
    o, motivo = await _objetivo(args)
    if o is None:
        return f.nada(motivo)
    if await _sigue(ctx, o["objetivo"]):
        return f.nada(f"Ya sigue {o['legible']}. Lo que sigue: /seguidas")
    detalle = f"\n<i>{f.e(f.corto(o['titulo'], 140))}</i>" if o["titulo"] and o["titulo"] != o["legible"] else ""
    return Confirmar(f"Seguir <b>{f.e(o['legible'])}</b>.{detalle}\nLe llegarán sus avisos (cambios, El Peruano, Congreso).",
                     {"valor": o["valor"], "legible": o["legible"], **_pidio(ctx)})


async def _aplicar_dejar(datos: dict, ctx: Contexto):
    r = await _normas().dejar_de_seguir(datos["valor"], usuario_id=_quien_pidio(datos))
    que = f"<b>{f.e(r.get('legible') or datos['legible'])}</b>"
    return f.armar(f"✅ {_de_quien(datos, inicio=True)} dejó de seguir {que}." if _otro_confirma(datos, ctx) else f"✅ Dejó de seguir {que}.",
                   f.pie("Lo que sigue: /seguidas"))


@orden("dejar_de_seguir", "inteligencia", "Dejar de seguir", ejemplo="Ley 27444",
       menu=False, temas=_TODOS, escribe=True, aplicar=_aplicar_dejar,
       frases=(r"\bdejar de seguir (?:la |el )?(?P<arg>.+)",))
async def _dejar(args: str, ctx: Contexto):
    a = args.strip()
    if len(a) < 2:
        return f.uso("/dejar_de_seguir", "Ley 27444", "Diga qué deja de seguir (como sale en /seguidas).")
    seguidas = await _seguidas(ctx)
    # Primero como sale en /seguidas («Ley 27444», «PL 1234/2025-CR», «Tema: Agua»), que vale aunque ya no esté en el acervo.
    llano = plano(a).strip()
    x = next((x for x in seguidas if plano(x.get("legible") or "").strip() in (llano, f"tema: {llano}")), None)
    if x is None:
        o, _motivo = await _objetivo(a)
        x = next((s for s in seguidas if o and s.get("objetivo") == o["objetivo"]), None)
    if x is None:
        return f.nada(f"No sigue «{a}». Lo que sigue: /seguidas")
    clase, _, clave = x["objetivo"].partition(":")
    valor = clave if clase == "norma" else x["objetivo"]
    return Confirmar(f"Dejar de seguir <b>{f.e(x.get('legible') or x['objetivo'])}</b>. Ya no le llegarán sus avisos.",
                     {"valor": valor, "legible": x.get("legible") or x["objetivo"], **_pidio(ctx)})


# --- las alertas normativas -----------------------------------------------------------------------------------------

def _alertas_abiertas(r: dict) -> list[tuple[dict, dict]]:
    """[(alerta de un documento, norma con su alerta_id)] de `resumen_hoy`, en su orden (lo más grave primero)."""
    return [(a, n) for a in r.get("alertas") or [] for n in a.get("normas") or []]


# Sin `ejemplo`: con él, lo que sobra de una frase («alertas normativas de hoy») pasaría como filtro de texto y no
# saldría ninguna. El filtro se escribe solo con la orden: «/alertas Ley 27444».
@orden("alertas", "inteligencia", "Alertas normativas", alias=("alertas_normativas",), temas=_ALERTAS + _PERUANO,
       frases=("alertas normativas", "normas que cambiaron", "alertas abiertas",
               r"\balertas\b(?!\s*(?:n(?:ro|umero)?[.°º]*\s*)?#?\d)"))   # «alerta 12» es /alerta_normativa
async def _alertas(args: str, ctx: Contexto):
    filtro = plano(args).strip()
    r = await _normas().resumen_hoy(usuario_id=ctx.usuario_id or 0)
    c = r.get("cifras") or {}
    pares = _alertas_abiertas(r)
    if filtro:
        pares = [(a, n) for a, n in pares if all(p in plano(f"{a.get('documento')} {n.get('nombre')} {n.get('motivo')}")
                                                for p in filtro.split())]
    por_doc: dict[int, tuple[dict, list[dict]]] = {}
    for a, n in pares:
        por_doc.setdefault(id(a), (a, []))[1].append(n)
    filas = []
    for a, ns in list(por_doc.values())[:6]:
        lineas = [f"    <code>{f.e(('#' + str(n['alerta_id'])) if n.get('alerta_id') else '·')}</code> {f.e(n.get('nombre'))}: "
                  f"<i>{f.e(f.corto(n.get('motivo'), 90))}</i>" for n in ns[:3]]
        filas.append(f"• <b>{f.e(f.corto(a.get('documento'), 70))}</b>" + (f" · {f.e(a.get('tipo'))}" if a.get("tipo") else "")
                     + "\n" + "\n".join(lineas))
    bloques = [f.grupo("🚨", "Documentos con normas que cambiaron", len(por_doc), filas, len(por_doc) - 6)]
    if not filtro:
        cambios = [f.fila(f.fecha(x.get("fecha"))[:5], f.corto(x["texto"], 80), "" if x.get("seguro") else "falta confirmarlo", 5)
                   for x in (r.get("cambios") or [])[:4]]
        congreso = [f.fila(None, f"PL {x['numero']}", " · ".join(q for q in ((x.get("estado") or "").capitalize(), f.corto(x.get("titulo"), 60)) if q),
                           negrita=True) for x in (r.get("congreso") or [])[:4]]
        bloques += [f.grupo("🔄", "Cambios recientes", None, cambios), f.grupo("🏛️", "En el Congreso", None, congreso)]
    numeradas = [n for _a, n in pares if n.get("alerta_id")]
    return Respuesta(
        f.armar(f.encabezado("🧠", "Alertas normativas", " · ".join(x for x in (f.fecha(r.get("fecha")), f"«{args.strip()}»" if filtro else "") if x)),
                "" if filtro else (f"<i>{f.e(r.get('frase'))}</i>" if r.get("frase") else ""),
                "" if filtro else f.tabla([("🚨", "Alertas abiertas", c.get("alertas", 0)), ("🔎", "Por revisar", c.get("por_revisar", 0)),
                                           ("📜", "Normas que cita el despacho", c.get("normas_citadas", 0))]),
                *bloques,
                "" if pares else f.nada("No hay alertas abiertas" + (" con eso." if filtro else ".")),
                f.pie("Una alerta: /alerta_normativa 12 · cerrarla: /cerrar_alerta 12") if numeradas else ""),
        botones=_botones(*(_boton(f"Alerta {n['alerta_id']} · {n.get('nombre') or ''}", f"/alerta_normativa {n['alerta_id']}")
                           for n in numeradas[:4])))


def _numero_de(args: str) -> tuple[int | None, str]:
    m = re.match(r"\s*(?:n(?:ro|umero)?[.°º]*\s*)?#?(\d+)\b\s*(.*)", args or "", re.S | re.I)
    return (int(m.group(1)), m.group(2).strip()) if m else (None, (args or "").strip())


async def _alerta(n: int, ctx: Contexto) -> tuple[dict, dict] | None:
    """(su documento, la alerta). Desde el 2026-11-12 Yachay la lee por su número, abierta o cerrada (`alerta`, con
    `estado` y `abierta`); un Yachay anterior, entre las abiertas de `resumen_hoy`."""
    normas = _normas()
    if tiene(normas, "alerta"):
        x = await normas.alerta(n, usuario_id=ctx.usuario_id or 0)
        return (x.get("documento") or {}, x) if x else None
    r = await normas.resumen_hoy(usuario_id=ctx.usuario_id or 0)
    return next(((a, x) for a, x in _alertas_abiertas(r) if x.get("alerta_id") == n), None)


def _cerrada(x: dict) -> bool:
    """¿La alerta ya se cerró? Solo lo sabe la de `alerta` (las de `resumen_hoy` son todas abiertas)."""
    return x.get("abierta") is False


@orden("alerta_normativa", "inteligencia", "Ficha de una alerta normativa",
       ejemplo="12", menu=False, temas=_ALERTAS,
       frases=(r"\balerta (?:normativa )?(?:n(?:ro|umero)?[.°º]*\s*)?#?(?P<arg>\d+)",))
async def _alerta_normativa(args: str, ctx: Contexto):
    n, _ = _numero_de(args)
    if n is None:
        return f.uso("/alerta_normativa", "12", "Escriba el número de la alerta (sale en /alertas).")
    hallada = await _alerta(n, ctx)
    if hallada is None:
        return f.nada(f"No hay una alerta abierta N.º {n}. Las abiertas: /alertas")
    a, x = hallada
    cerrada = _cerrada(x)
    texto = f.armar(
        f.encabezado("🚨", f"Alerta normativa N.º {n}", _GRAVEDAD.get(x.get("nivel"), "")),
        f"✅ <b>Cerrada: {f.e(_ESTADO_CERRADA.get(x.get('estado'), x.get('estado') or ''))}</b>"
        + (f" · <i>{f.e(f.corto(x.get('nota'), 140))}</i>" if x.get("nota") else "") if cerrada else "",
        f"<b>{f.e(a.get('documento'))}</b>",
        f.seccion("Datos", [f.campo("Documento", " · ".join(q for q in (a.get("tipo"), f.fecha(a.get("fecha"))) if q), "📄"),
                            f.campo("En curso", "sí" if a.get("en_curso") else "", "⏳"),
                            f.campo("Norma", x.get("nombre"), "📜"), f.campo("Qué pasó", x.get("motivo"), "🔎"),
                            f.campo("Tarea", f"N.º {x['tarea_id']}" if x.get("tarea_id") else "", "✅")]),
        f.pie("La coincidencia es una alerta para revisar, no una conclusión jurídica."),
        _enlace(ctx, a.get("ruta", ""), "Abrir el documento en Qillqa"),
    )
    if cerrada:
        return Respuesta(texto, botones=_botones(_boton("Reabrir", f"/cerrar_alerta {n} reabrir"),
                                                 _boton(f"Ver {x.get('nombre') or 'la norma'}", f"/norma {x.get('nombre')}") if x.get("nombre") else None))
    return Respuesta(texto, botones=_botones(_boton("Atendida", f"/cerrar_alerta {n}"), _boton("No aplica", f"/cerrar_alerta {n} no aplica"),
                                             _boton(f"Ver {x.get('nombre') or 'la norma'}", f"/norma {x.get('nombre')}") if x.get("nombre") else None,
                                             _boton(f"Tarea {x['tarea_id']}", f"/tarea {x['tarea_id']}") if x.get("tarea_id") else None))


_ESTADOS_PEDIDOS = (("no aplica", "no_aplica"), ("no_aplica", "no_aplica"), ("noaplica", "no_aplica"), ("atendida", "atendida"),
                    ("reabrir", "nueva"), ("reabierta", "nueva"), ("nueva", "nueva"))


def _estado_y_nota(resto: str) -> tuple[str, str]:
    llano = plano(resto)
    for forma, estado in _ESTADOS_PEDIDOS:
        if llano == forma or llano.startswith(forma + " ") or llano.startswith(forma + ":") or llano.startswith(forma + ","):
            return estado, resto[len(forma):].lstrip(" :,").strip()
    return "atendida", resto.strip()


async def _aplicar_cerrar(datos: dict, ctx: Contexto):
    r = await _normas().cerrar_alerta(datos["numero"], usuario_id=ctx.usuario_id, estado=datos["estado"], nota=datos["nota"])
    return f.armar(f"✅ Alerta N.º {r.get('id') or datos['numero']} ({f.e(r.get('legible') or '')}) quedó "
                   f"<b>{f.e(_ESTADO_ALERTA.get(r.get('estado'), r.get('estado') or datos['estado']))}</b>.",
                   f.pie("Las abiertas: /alertas"))


@orden("cerrar_alerta", "inteligencia", "Cerrar una alerta normativa",
       ejemplo="12 no aplica Se revisó el oficio", alias=("alerta_normativa_revisar",), menu=False, temas=_ALERTAS,
       escribe=True, aplicar=_aplicar_cerrar, frases=(r"\bcerrar (?:la )?alerta\s+(?:n(?:ro|umero)?[.°º]*\s*)?#?(?P<arg>\d+)",))
async def _cerrar_alerta(args: str, ctx: Contexto):
    n, resto = _numero_de(args)
    if n is None:
        return f.uso("/cerrar_alerta", "12 no aplica Se revisó el oficio",
                      "El número de la alerta (sale en /alertas); después, si quiere, «no aplica» o «reabrir» y una nota.")
    if not _escribe_en_cuadernos(ctx):
        return f.nada(_SOLO_ASESORES_ALERTAS)
    estado, nota = _estado_y_nota(resto)
    if len(nota) > 1000:
        return f.nada("La nota de la alerta no pasa de 1000 caracteres.")
    hallada = await _alerta(n, ctx)
    if hallada is None and estado != "nueva":
        return f.nada(f"No hay una alerta abierta N.º {n}. Las abiertas: /alertas")
    if hallada is not None and _cerrada(hallada[1]) and estado != "nueva":
        return f.nada(f"La alerta N.º {n} ya está cerrada ({_ESTADO_CERRADA.get(hallada[1].get('estado'), '')}). "
                      f"Para reabrirla: /cerrar_alerta {n} reabrir")
    if hallada is not None and hallada[1].get("abierta") is True and estado == "nueva":
        return f.nada(f"La alerta N.º {n} ya está abierta.")
    que = {"atendida": "como <b>atendida</b>", "no_aplica": "como <b>no aplica</b>", "nueva": "otra vez (<b>reabrirla</b>)"}[estado]
    accion = "Abrir" if estado == "nueva" else "Cerrar"
    detalle = ""
    if hallada is not None:
        a, x = hallada
        detalle = f"\n• {f.e(x.get('nombre'))}: <i>{f.e(f.corto(x.get('motivo'), 100))}</i>\n• En: {f.e(f.corto(a.get('documento'), 90))}"
    return Confirmar(f"{accion} la alerta N.º {n} {que}.{detalle}" + (f"\n• Nota: <i>{f.e(f.corto(nota, 200))}</i>" if nota else ""),
                     {"numero": n, "estado": estado, "nota": nota})


# --- los cuadernos ---------------------------------------------------------------------------------------------------

# Sin `ejemplo` y con frases propias (no las heredadas de `ordenes_modulos._FRASES_DE`): en una frase de palabras
# clave nada pasa como filtro («los cuadernos de investigación» es la lista entera); el filtro, solo tras «sobre».
@orden("cuadernos", "inteligencia", "Cuadernos de investigación",
       temas=_TEMAS_CUADERNO + _ALERTAS,
       frases=("cuadernos de estudio", "cuadernos de investigacion", "cuadernos",
               r"\bcuadernos (?:sobre|que tratan(?: de| sobre)?)\s+(?P<arg>.+)"))
async def _cuadernos_(args: str, ctx: Contexto):
    temas = await _cuadernos().temas()
    filtro = plano(args).strip()
    if filtro:
        temas = [t for t in temas if all(p in plano(f"{t['titulo']} {t.get('resumen') or ''}") for p in filtro.split())]
    if not temas:
        return f.armar(f.encabezado("📓", "Cuadernos"), f.nada("No hay cuadernos con eso." if filtro else "Aún no hay cuadernos."))
    filas = [f.fila(t["id"], t["titulo"], f.corto(t.get("resumen"), 100), len(str(max(int(x["id"]) for x in temas))), negrita=True)
             for t in temas[:POR_LISTA]]
    pie = f"Se muestran {POR_LISTA} de {len(temas)}: afine con una palabra." if len(temas) > POR_LISTA else ""
    return Respuesta(f.armar(f.encabezado("📓", "Cuadernos de investigación", _plural(len(temas), "tema", "temas")), "\n".join(filas),
                             f.pie(pie) if pie else "", f.pie(f"Uno: /cuaderno {temas[0]['id']}")),   # uno que existe
                     botones=_botones(*(_boton(t["titulo"], f"/cuaderno {t['id']}") for t in temas[:6])))


@orden("cuaderno", "inteligencia", "Cuaderno de un tema", ejemplo="4", temas=_TEMAS_CUADERNO,
       frases=(r"\bcuaderno (?:de|sobre|del tema)\s+(?P<arg>.+)",))
async def _cuaderno(args: str, ctx: Contexto):
    a = args.strip()
    if not a:
        return f.uso("/cuaderno", "4", "Diga el tema por su número o su título. La lista: /cuadernos")
    try:
        c = await _cuadernos().cuaderno(a, usuario_id=ctx.usuario_id or 0)
    except ValueError as x:
        return f.armar(f.error(str(x)), f.pie("La lista: /cuadernos"))
    fuentes = c.get("fuentes") or []
    notas = c.get("notas") or []
    compartido = _compartido(ctx)
    if compartido:
        # Lo leen todos los del tema: solo las normas entre las fuentes (el contrato no dice el alcance de un documento)
        # y solo las notas publicadas (los borradores, a quien escribe, en Qillqa).
        visibles = [x for x in fuentes if x.get("visible") and x.get("tipo") == "norma"]
        notas = [x for x in notas if x.get("estado") == "publicada"]
    else:
        visibles = [x for x in fuentes if x.get("visible")]
    ocultas = len(fuentes) - len(visibles)
    lineas_f = [f.fila(None, f.corto(x.get("titulo") or x.get("clave"), 80),
                       " · ".join(q for q in ((x.get("tipo") or "").replace("_", " ").capitalize(), f.corto(x.get("nota"), 80)) if q))
                for x in visibles[:8]]
    lineas_n = [f.fila(x["id"], f.corto(x.get("titulo"), 80),
                       " · ".join(q for q in (x.get("tipo"), _ESTADO_NOTA.get(x.get("estado"), x.get("estado") or ""),
                                              f.fecha(x.get("publicada_en") or x.get("actualizada"))) if q), negrita=True)
                for x in notas[:8]]
    texto = f.armar(
        f.encabezado("📓", f"Cuaderno N.º {c['id']}", c.get("titulo") or ""),
        f"<i>{f.e(f.corto(c.get('resumen'), 400))}</i>" if c.get("resumen") else "",
        "👁️ <b>Lo sigue</b>" if c.get("sigo") else "",
        f.seccion(f"Fuentes ({len(fuentes)})", lineas_f + ([f.pie(
            f"{ocultas} más: los documentos, en Qillqa (aquí lo leen todos)." if compartido
            else f"{ocultas} más que su cuenta no puede ver.")] if ocultas else [])),
        f.seccion(f"Notas publicadas ({len(notas)})" if compartido else f"Notas ({len(notas)})", lineas_n),
        "" if fuentes or notas else f.nada("Aún no tiene fuentes ni notas publicadas." if compartido else "Aún no tiene fuentes ni notas."),
        f.pie(f"Sumar: /nota {c['id']} <texto> · /cuaderno_agregar {c['id']} Ley 27444") if c.get("edita") else "",
        _enlace(ctx, c.get("ruta", "")),
    )
    publicadas = [x for x in notas if x.get("estado") == "publicada"]
    return Respuesta(texto, botones=_botones(_boton_de_seguir(bool(c.get("sigo")), f"tema:{c['id']}"),
                                             *(_boton(x.get("titulo") or f"Nota {x['id']}", f"/cuaderno_nota {x['id']}") for x in publicadas[:4])))


def _recorte(texto, n: int) -> str:
    """Como `f.corto`, pero conserva los párrafos."""
    t = (texto or "").strip()
    return t if len(t) <= n else t[: n - 1].rstrip() + "…"


@orden("cuaderno_nota", "inteligencia", "Nota de un cuaderno", ejemplo="31", menu=False,
       temas=_TEMAS_CUADERNO)
async def _cuaderno_nota(args: str, ctx: Contexto):
    n, _ = _numero_de(args)
    if n is None:
        return f.uso("/cuaderno_nota", "31", "Escriba el número de la nota (sale en /cuaderno).")
    x = await _cuadernos().nota(n)
    if x is None:
        return f.nada(f"No hay una nota publicada N.º {n}. Los borradores se leen en Qillqa.")
    afirmaciones = [f.fila(None, f.corto(a.get("texto"), 160), "; ".join(a.get("citas") or []) or "sin cita")
                    for a in (x.get("afirmaciones") or [])[:6]]
    return Respuesta(
        f.armar(f.encabezado("📝", f"Nota N.º {x['id']}", x.get("tipo") or ""), f"<b>{f.e(x.get('titulo'))}</b>",
                f.e(_recorte(x.get("texto"), 1500)), f.seccion("De dónde sale cada dato", afirmaciones), _enlace(ctx, x.get("ruta", ""))),
        botones=_botones(_boton("El cuaderno", f"/cuaderno {x['tema_id']}") if x.get("tema_id") else None))


@orden("cuaderno_buscar", "inteligencia", "Buscar en los cuadernos", ejemplo="agua potable",
       menu=False, temas=_TEMAS_CUADERNO, frases=(r"\bbusca(?:r)? en (?:los )?cuadernos\s+(?P<arg>.+)",))
async def _cuaderno_buscar(args: str, ctx: Contexto):
    a = args.strip()
    if len(a) < 3:
        return f.uso("/cuaderno_buscar", "agua potable", "Escriba lo que busca (unas palabras).")
    palabras = plano(a).split()
    temas = [t for t in await _cuadernos().temas() if all(p in plano(f"{t['titulo']} {t.get('resumen') or ''}") for p in palabras)]
    r = await _buscar_en_acervo(a, 10, ctx)
    notas = [x for x in r.get("resultados") or [] if x.get("tipo") == "nota"]
    filas_t = [f.fila(t["id"], t["titulo"], f.corto(t.get("resumen"), 90), negrita=True) for t in temas[:8]]
    filas_n = [f.elemento(i, f.corto(x["titulo"], 90), f.corto(x.get("pasaje"), 140), f.fecha(x.get("fecha")))
               for i, x in enumerate(notas[:6], 1)]
    return Respuesta(
        f.armar(f.encabezado("📓", "Búsqueda en los cuadernos", f"«{a}»"),
                f.seccion(f"Temas ({len(temas)})", filas_t), f.seccion(f"Notas ({len(notas)})", filas_n),
                "" if temas or notas else f.nada("Sin resultados en los cuadernos."),
                f.pie(f"Las notas, entre los 10 más pertinentes del acervo. Antecedentes en el Congreso: /antecedentes {a}")),
        botones=_botones(*(_boton(t["titulo"], f"/cuaderno {t['id']}") for t in temas[:4])))


def _tema_y_resto(args: str) -> tuple[str, str]:
    """(tema, lo demás) de «4 texto…», «#4 texto…» o «Título del tema: texto…»; («», args) si no se distingue."""
    a = (args or "").strip()
    m = re.match(r"(?:tema\s*:?\s*)?#?(\d+)\b[\s:,]*(.*)", a, re.S | re.I)
    if m:
        return m.group(1), m.group(2).strip()
    cabeza, dos_puntos, resto = a.partition(":")
    if dos_puntos and cabeza.strip() and "\n" not in cabeza and len(cabeza) <= 200:
        return re.sub(r"^tema\s+", "", cabeza.strip(), flags=re.I), resto.strip()
    return "", a


_COMO_TEMA = "El tema por su número (/cuadernos) o su título seguido de dos puntos."


async def _aplicar_nota(datos: dict, ctx: Contexto):
    r = await _cuadernos().crear_nota(datos["tema"], datos["texto"], usuario_id=_quien_pidio(datos))
    return Respuesta(f.armar(f"📝 Nota N.º {r['id']} <b>{f.e(r.get('titulo'))}</b> en el cuaderno «{f.e(r.get('tema') or datos['titulo'])}», "
                             "en <b>borrador</b>.", f.pie("Se revisa y se publica en Qillqa (pasa por el verificador de citas)."),
                             _enlace(ctx, r.get("ruta", ""))),
                     botones=_botones(_boton("El cuaderno", f"/cuaderno {datos['tema']}")))


@orden("nota", "inteligencia", "Escribir una nota en un cuaderno", ejemplo="4 Lo que dijo la entidad sobre…",
       menu=False, temas=_TEMAS_CUADERNO, escribe=True, aplicar=_aplicar_nota)
async def _nota(args: str, ctx: Contexto):
    tema, texto = _tema_y_resto(args)
    if not tema or len(texto) < 3:
        return f.uso("/nota", "4 Lo que dijo la entidad sobre el expediente", f"{_COMO_TEMA} Después, la nota (la primera línea es su título).")
    if not _escribe_en_cuadernos(ctx):
        return f.nada(_SOLO_ASESORES)
    if len(texto) > 20000:
        return f.nada("La nota no pasa de 20 000 caracteres.")
    c = await _cuadernos().cuaderno(tema, usuario_id=ctx.usuario_id or 0)   # resuelve el tema (o lo rechaza) sin escribir
    primera = texto.splitlines()[0].strip()
    return Confirmar(f"Escribir una nota en <b>borrador</b> en el cuaderno N.º {c['id']} «{f.e(c.get('titulo'))}».\n"
                     f"• Título: <i>{f.e(f.corto(primera, 80))}</i>\n• Texto: <i>{f.e(f.corto(texto, 300))}</i>\n"
                     "Se publica después, en Qillqa.",
                     {"tema": int(c["id"]), "titulo": c.get("titulo") or "", "texto": texto, **_pidio(ctx)})


async def _aplicar_fuente(datos: dict, ctx: Contexto):
    r = await _cuadernos().sumar_fuente(datos["tema"], datos["fuente"], usuario_id=_quien_pidio(datos), nota=datos["nota"])
    return Respuesta(f.armar(f"📎 <b>{f.e(r.get('legible') or datos['legible'])}</b> quedó entre las fuentes del cuaderno "
                             f"«{f.e(datos['titulo'])}».", _enlace(ctx, r.get("ruta", ""))),
                     botones=_botones(_boton("El cuaderno", f"/cuaderno {datos['tema']}")))


@orden("cuaderno_agregar", "inteligencia", "Sumar una fuente a un cuaderno",
       ejemplo="4 Ley 27444 | base del análisis", menu=False, temas=_TEMAS_CUADERNO, escribe=True, aplicar=_aplicar_fuente)
async def _cuaderno_agregar(args: str, ctx: Contexto):
    tema, resto = _tema_y_resto(args)
    fuente, _, nota = resto.partition("|")
    fuente, nota = fuente.strip(), nota.strip()
    if not tema or len(fuente) < 3:
        return f.uso("/cuaderno_agregar", "4 Ley 27444 | base del análisis",
                     f"{_COMO_TEMA} Después, la fuente: una norma («Ley 27444») o la clave de un documento del acervo "
                     "(«calibre:10517»); tras «|», una nota si quiere.")
    if not _escribe_en_cuadernos(ctx):
        return f.nada(_SOLO_ASESORES)
    if len(nota) > 1000:
        return f.nada("La nota de la fuente no pasa de 1000 caracteres.")
    c = await _cuadernos().cuaderno(tema, usuario_id=ctx.usuario_id or 0)
    if ":" in fuente and not plano(fuente).startswith("norma:"):
        legible, clave = fuente, fuente                               # un documento del acervo: lo comprueba el módulo
    else:
        n = await _normas().ficha(fuente)
        if n is None:
            return f.nada(f"«{fuente}» no está en el acervo de Yachay.")
        legible, clave = n.get("legible") or n["clave"], f"norma:{n['clave']}"
    ya = any(x.get("clave") == clave for x in c.get("fuentes") or [])
    return Confirmar(f"Sumar <b>{f.e(legible)}</b> a las fuentes del cuaderno N.º {c['id']} «{f.e(c.get('titulo'))}»."
                     + (" Ya está: solo cambia su nota." if ya else "")
                     + (f"\n• Nota: <i>{f.e(f.corto(nota, 200))}</i>" if nota else ""),
                     {"tema": int(c["id"]), "titulo": c.get("titulo") or "", "fuente": fuente, "legible": legible, "nota": nota,
                      **_pidio(ctx)})


async def _aplicar_tema(datos: dict, ctx: Contexto):
    r = await _cuadernos().crear_tema(datos["titulo"], usuario_id=_quien_pidio(datos), resumen=datos["resumen"])
    sigue = f"lo sigue {_de_quien(datos)}" if _otro_confirma(datos, ctx) else "usted lo sigue"
    return Respuesta(f.armar(f"📓 Cuaderno N.º {r['id']} <b>{f.e(r.get('titulo') or datos['titulo'])}</b> creado; {sigue}.",
                             f.pie(f"Sumar una nota: /nota {r['id']} <texto>"), _enlace(ctx, r.get("ruta", ""))),
                     botones=_botones(_boton("Abrirlo", f"/cuaderno {r['id']}")))


@orden("cuaderno_crear", "inteligencia", "Crear un cuaderno",
       ejemplo="Agua potable rural", menu=False, temas=_TEMAS_CUADERNO, escribe=True, aplicar=_aplicar_tema)
async def _cuaderno_crear(args: str, ctx: Contexto):
    a = (args or "").strip()
    titulo, _, resumen = a.partition("\n")
    if "|" in titulo:
        titulo, _, resto = titulo.partition("|")
        resumen = (resto + "\n" + resumen).strip()
    titulo, resumen = titulo.strip(), resumen.strip()
    if not 3 <= len(titulo) <= 200:
        return f.uso("/cuaderno_crear", "Agua potable rural", "El título, de 3 a 200 caracteres; tras «|» o en otra línea, su resumen.")
    if not _escribe_en_cuadernos(ctx):
        return f.nada(_SOLO_ASESORES)
    if len(resumen) > 4000:
        return f.nada("El resumen no pasa de 4000 caracteres.")
    igual = next((t for t in await _cuadernos().temas() if plano(t["titulo"]).strip() == plano(titulo)), None)
    aviso = f"\n⚠️ Ya hay un cuaderno con ese título: N.º {igual['id']} (/cuaderno {igual['id']})." if igual else ""
    return Confirmar(f"Crear el cuaderno <b>{f.e(titulo)}</b>; usted lo seguirá."
                     + (f"\n• Resumen: <i>{f.e(f.corto(resumen, 200))}</i>" if resumen else "") + aviso,
                     {"titulo": titulo, "resumen": resumen, **_pidio(ctx)})


# --- lo que nunca se hace desde el chat, o aún no tiene fuente -----------------------------------------------------

@orden("norma_analizar", "inteligencia", "Analizar una norma (en un cuaderno)",
       ejemplo="Ley 27444", menu=False, temas=_ALERTAS + _PERUANO)
async def _norma_analizar(args: str, ctx: Contexto):
    return f.armar(f.nada("El chat no analiza normas por su cuenta: no hay análisis automático."),
                   "Lo que hay: la ficha (/norma), sus antecedentes en el Congreso (/antecedentes) y, para el análisis del "
                   "equipo, una nota en el cuaderno del tema (/nota 4 …), que se revisa y se publica en Qillqa.",
                   _enlace(ctx, "/inteligencia"))


# --- /buscar ---------------------------------------------------------------------------------------------------------

@buscador("Acervo normativo", "inteligencia")
async def _buscar_acervo(q: str, ctx: Contexto):
    if len(q.strip()) < 3:
        return []
    r = await _buscar_en_acervo(q.strip(), 5, ctx)
    return [(f"{f.e(_TIPO_ACERVO.get(x.get('tipo'), 'Documento'))} · {f.e(f.corto(x['titulo'], 90))}", "")
            for x in (r.get("resultados") or [])[:5]]


@buscador("Cuadernos", "inteligencia")
async def _buscar_cuadernos(q: str, ctx: Contexto):
    palabras = plano(q).split()
    if not palabras:
        return []
    temas = [t for t in await _cuadernos().temas() if all(p in plano(f"{t['titulo']} {t.get('resumen') or ''}") for p in palabras)]
    return [(f"Cuaderno N.º {t['id']} · {f.e(t['titulo'])}", f"/cuaderno {t['id']}") for t in temas[:5]]


# --- los nombres del catálogo sobre órdenes que ya existen ---------------------------------------------------------

_sumar_alias("elperuano", "normas_resumen")
_o = buscar_orden("elperuano")
if _o is not None:
    _o.menu = False          # /normas (el día) va en el menú; /elperuano (lo que toca al despacho) sigue a mano

# /pls y /parecidos son del Legislativo, que se carga después de este grupo (orden alfabético): se importa aquí para
# sumarles los nombres del catálogo de Yachay. Si no se deja importar, solo faltan esos dos alias.
try:
    importlib.import_module("rimay.ordenes_extra.legislativo")
except Exception:  # noqa: BLE001 (un grupo roto no deja sin órdenes a este)
    log.exception("Órdenes: no se pudo cargar el Legislativo para sumarle los alias de Yachay")
_sumar_alias("pls", "proyectos_congreso")
_sumar_alias("parecidos", "proyectos_congreso_similares")
