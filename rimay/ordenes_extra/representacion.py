"""Las órdenes de Representación (2026-11-10, Edison: «aumente sus capacidades a detalle»): la Semana de representación
(sus actividades por distrito, sus pedidos, los oficios que los derivan y las actas), la atención ciudadana y las
denuncias, en los temas «representacion», «atencion» y «denuncias».

Fuentes, solo por contrato:

- «semanas.v1» de Qillqasqa: `periodos`, `ficha`, `actividades`, `mapa` (para pasar del código SR-02 a la semana),
  `pedidos_de`, `actividades_por_distrito`, `actas` (los documentos de tipo «acta»: la Semana no tiene actas propias) y
  `derivar_pedido` (crea el oficio BORRADOR sin número, el botón de la web).
- «recibidos.v1» de Punku: `listar` y `ficha_completa`. La atención ciudadana y las denuncias son recibidos de cierta
  clase, vía o materia, con la regla con que Punku los reparte a esos temas (`punku/contrato.py::tema_de_muestra`).

Reglas de este grupo:

- **Consultar es directo; derivar un pedido pide confirmación** (no numera: el oficio queda en borrador y se revisa,
  numera y firma en Qillqa). Generar el informe de la Semana no procede desde el chat: `/sr_informe` lo dice y da el enlace.
- **Los datos de quien escribe no salen por el chat.** Las listas de atención y de denuncias muestran solo asunto,
  lugar, estado y fechas, y su texto libre se busca solo en el asunto y el documento (nunca en el remitente ni en el
  resumen: un nombre no debe listar lo que esa persona presentó). La ficha muestra al remitente solo si es una
  institución; el resumen y los archivos, nunca. Solo «Mis notas» de la web, que el motor marca privado
  (`Contexto.privado`), los muestra; un `canal_id` en None no es privado (es también el General o un tema sin canal).
  La regla vive en `_reserva.py`, la misma de Mesa de Partes.
- Asignar un recibido de atención o de denuncia es la orden de Mesa de Partes (`/asignar_recibido`): aquí se ofrece
  como botón, no se duplica.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from datetime import date, timedelta

from rimay import ordenes_formato as f
from rimay.ordenes import Boton, Confirmar, Contexto, Respuesta, buscador, contrato, modulo, orden
from rimay.ordenes_extra import _reserva as reserva
from rimay.ordenes_modulos import _DIAS, _fecha_de, hoy

log = logging.getLogger("qillqa.telegram")

_SR = "La Semana de representación"
_MESA = "La Mesa de Partes"
POR_LISTA = 12                 # filas de una lista en el chat
POR_BOTONES = 4                # atajos bajo una lista
MAX_ACTIVIDADES = 25           # filas de la vista de una semana

TEMA_SR = ("representacion",)
TEMA_ATENCION = ("atencion",)
TEMA_DENUNCIAS = ("denuncias",)

# Qué recibidos son de cada tema: la regla de Punku para sus temas (`punku/contrato.py::tema_de_muestra` y
# `MUESTRA_POR_MATERIA`). «recibidos.v1» no tiene todavía un filtro por esos temas: se piden por partes y se unen.
FILTROS_ATENCION = ({"canal": "mesa_virtual"}, {"clase": "solicitud"})
MATERIAS_DENUNCIA = ("denuncia", "fiscalizacion", "informe_control")
FILTROS_DENUNCIAS = tuple({"materia": m} for m in MATERIAS_DENUNCIA)
POR_PARTE = 200                # cuántos recibidos se piden en cada parte de la unión

# El estado de un recibido como lo dice una persona → la clave de Punku («» = todos los estados).
ESTADO_RECIBIDO = {
    "abiertos": "abiertas", "abiertas": "abiertas", "pendientes": "abiertas", "pendiente": "abiertas",
    "nuevos": "nueva", "nuevas": "nueva", "nuevo": "nueva", "nueva": "nueva",
    "en_atencion": "en_atencion", "atendiendose": "en_atencion",
    "respondidos": "respondida", "respondidas": "respondida", "respondido": "respondida", "respondida": "respondida",
    "archivados": "archivada", "archivadas": "archivada", "archivado": "archivada", "archivada": "archivada",
    "todos": "", "todas": "",
}
NOMBRE_ESTADO_RECIBIDO = {"abiertas": "por atender", "nueva": "nuevas", "en_atencion": "en atención",
                          "respondida": "respondidas", "archivada": "archivadas", "": "todas"}

# El estado de un pedido como lo dice una persona → el de la Semana (`ESTADOS_PEDIDO` del generador del informe).
ESTADO_PEDIDO = {
    "registrado": "registrado", "registrados": "registrado", "pendiente": "registrado", "pendientes": "registrado",
    "sin derivar": "registrado", "derivado": "derivado", "derivados": "derivado", "respondido": "respondido",
    "respondidos": "respondido", "cerrado": "cerrado", "cerrados": "cerrado",
}
ORDEN_ESTADO_PEDIDO = ("registrado", "derivado", "respondido", "cerrado")
MARCA_PEDIDO = {"registrado": "🆕", "derivado": "📤", "respondido": "📬", "cerrado": "✅"}

_COD_SR = re.compile(r"\bsr\s*-?\s*(\d{1,3})\b", re.I)
_COD_A = re.compile(r"\ba-?(\d{1,3})\b", re.I)
_COD_P = re.compile(r"\bp-?(\d{1,4})\b", re.I)
_FECHA = re.compile(r"(?<![\d/-])(\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}(?:/\d{2,4})?)(?![\d/-])")
_PAR = re.compile(r"(?<!\S)([a-zñ_]+)\s*=", re.I)
_CODIGO = re.compile(r"^\s*([a-z]+)\s*-?\s*0*(\d+)\s*$", re.I)
_NUMERO_SOLO = re.compile(r"\s*(?:n(?:ro|um(?:ero)?)?\s*[.°º]*\s*)?#?(\d+)\s*$", re.I)


# --- lo común -----------------------------------------------------------------------------------------------------------

def _plano(texto) -> str:
    """Minúsculas, sin tildes y con espacios simples (la ñ se queda)."""
    t = "".join(c if c in "ñÑ" else unicodedata.normalize("NFD", c)[0] for c in str(texto or "")).lower()
    return " ".join(t.split())


def _sr():
    return contrato("semanas.v1", _SR)


def _mesa():
    return contrato("recibidos.v1", _MESA)


def _privado(ctx: Contexto) -> bool:
    """¿Es un lugar que solo lee quien pregunta? Solo si el motor lo marca (`Contexto.privado`: «Mis notas» de la web).
    `telegram.py` descarta los chats privados con el bot, y un `canal_id` en None es también el General del grupo, un
    tema de Telegram sin canal de Qillqa o un grupo que no es foro, que lee todo el equipo (`_reserva.privado`)."""
    return reserva.privado(ctx)


def _vista(ctx: Contexto) -> int | None:
    """La cuenta con cuya visibilidad se listan documentos: la propia solo en un lugar privado; si no, ninguna: solo lo
    público, sin los borradores privados de quien pregunta."""
    return ctx.usuario_id if _privado(ctx) else None


def _codigo(prefijo: str, numero, cifras: int) -> str:
    return f"{prefijo}-{int(numero):0{cifras}d}"


def _mismo(a, b) -> bool:
    """¿Dos códigos son el mismo? «SR-2» y «SR-02», «a-1» y «A-01»."""
    ma, mb = _CODIGO.match(str(a or "")), _CODIGO.match(str(b or ""))
    if not ma or not mb:
        return _plano(a) == _plano(b) and bool(_plano(a))
    return ma.group(1).upper() == mb.group(1).upper() and int(ma.group(2)) == int(mb.group(2))


def _fecha_iso(texto: str) -> str:
    """«15/11/2026», «15/11», «2026-11-15», «hoy» o «mañana» → «2026-11-15»; si no, un `ValueError` para la persona."""
    t = _plano(texto)
    if t == "hoy":
        return hoy().isoformat()
    if t in ("manana", "mañana"):
        return (hoy() + timedelta(days=1)).isoformat()
    try:
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", t):
            return date.fromisoformat(t).isoformat()
        m = re.fullmatch(r"(\d{1,2})/(\d{1,2})(?:/(\d{2}|\d{4}))?", t)
        if m:
            anio = int(m.group(3)) if m.group(3) else hoy().year
            return date(anio + 2000 if anio < 100 else anio, int(m.group(2)), int(m.group(1))).isoformat()
    except ValueError:
        pass
    raise ValueError(f"«{texto.strip()}» no es una fecha. Escríbala como 15/11/2026 o 2026-11-15.")


class Pedido:
    """Lo que se escribió tras una orden, separado: la semana (SR-02), la actividad (A-01), el pedido (P-003), una
    fecha, los pares «clave=valor» y el texto que queda."""

    def __init__(self, args: str):
        texto = (args or "").strip()
        self.pares: dict[str, str] = {}
        claves = list(_PAR.finditer(texto))
        if claves:
            for i, m in enumerate(claves):
                fin = claves[i + 1].start() if i + 1 < len(claves) else len(texto)
                self.pares[_plano(m.group(1))] = texto[m.end():fin].strip()
            texto = texto[:claves[0].start()].strip()
        self.semana = self.actividad = self.pedido = self.fecha = None
        m = _COD_SR.search(texto)
        if m:
            self.semana = _codigo("SR", m.group(1), 2)
            texto = (texto[:m.start()] + " " + texto[m.end():]).strip()
        m = _COD_A.search(texto)
        if m:
            self.actividad = _codigo("A", m.group(1), 2)
            texto = (texto[:m.start()] + " " + texto[m.end():]).strip()
        m = _COD_P.search(texto)
        if m:
            self.pedido = _codigo("P", m.group(1), 3)
            texto = (texto[:m.start()] + " " + texto[m.end():]).strip()
        m = _FECHA.search(texto) or re.search(r"(?<!\w)(hoy|mañana|manana)(?!\w)", texto, re.I)
        if m:
            self.fecha = _fecha_iso(m.group(1))
            texto = (texto[:m.start()] + " " + texto[m.end():]).strip()
        for clave in ("desde", "hasta"):
            if self.pares.get(clave):
                self.pares[clave] = _fecha_iso(self.pares[clave])
        self.resto = " ".join(texto.split()).strip(" ,;")


async def _semana_de_codigo(sr, codigo: str) -> dict:
    """{id, codigo, estado…} de la semana con ese código (SR-02), o el `ValueError` para la persona."""
    for s in (await sr.mapa()).get("semanas") or []:
        if _mismo(s.get("codigo"), codigo):
            return s
    raise ValueError(f"No encuentro la semana «{codigo}»: use su código (SR-02).")


async def _semana_en_curso(sr) -> dict | None:
    """La semana vigente; si no hay, la próxima de los 90 días que vienen; si no, la que terminó ayer. None si ninguna."""
    h = hoy().isoformat()
    periodos = await sr.periodos((hoy() - timedelta(days=1)).isoformat(), (hoy() + timedelta(days=90)).isoformat())
    vigentes = [p for p in periodos if p["inicio"] <= h <= p["fin"]]
    proximas = [p for p in periodos if p["inicio"] > h]
    return (vigentes or proximas or list(periodos) or [None])[0]


def _cuando(inicio: str, fin: str) -> str:
    """«En curso», «Próxima» o «Realizada», por sus fechas."""
    h = hoy().isoformat()
    if inicio and fin and inicio <= h <= fin:
        return "En curso"
    if inicio and inicio > h:
        return "Próxima"
    return "Realizada"


def _lugar(x: dict) -> str:
    vistos, partes = set(), []
    for p in (x.get("lugar"), x.get("localidad"), x.get("distrito"), x.get("provincia")):
        if p and _plano(p) not in vistos:
            vistos.add(_plano(p))
            partes.append(str(p))
    return ", ".join(partes)


def _horario(x: dict) -> str:
    ini, fin = str(x.get("hora_inicio") or "")[:5], str(x.get("hora_fin") or "")[:5]
    return f"{ini} a {fin}" if ini and fin else ini


def _lista(valor) -> list[str]:
    if not valor:
        return []
    return [str(v) for v in valor] if isinstance(valor, (list, tuple)) else [str(valor)]


def _pie(texto: str) -> str:
    """Un pie en cursiva, o nada si no hay texto (un «<i></i>» suelto se vería como una línea en blanco)."""
    return f.pie(texto) if texto else ""


def _n(cuantos: int, singular: str, plural: str) -> str:
    return f"{cuantos} {singular if cuantos == 1 else plural}"


# Palabras que una persona da por neutras alrededor de un distrito («todos», «de la semana»…): se quitan de los bordes
# del texto libre antes de tomarlo como distrito (los contratos exigen que el texto esté dentro del distrito).
_RELLENO = frozenset(("todos", "todas", "todo", "toda", "de", "del", "la", "las", "los", "el", "en", "y", "por", "para",
                      "semana", "semanas", "pedido", "pedidos", "actividad", "actividades", "representacion", "sr",
                      "distrito", "distritos", "lista", "ver", "esta", "este", "actual", "curso"))


def _distrito_dicho(a: Pedido) -> str | None:
    """El distrito pedido: `distrito=` o `lugar=`; si no, el texto libre sin las palabras de relleno de sus bordes
    («todos», «de la semana»…). Un nombre con «de» o «la» dentro («San Juan de la Libertad») se queda entero. None si
    no queda nada."""
    dicho = a.pares.get("distrito") or a.pares.get("lugar")
    if dicho:
        return dicho.strip() or None
    palabras = a.resto.split()
    while palabras and _plano(palabras[0]) in _RELLENO:
        palabras.pop(0)
    while palabras and _plano(palabras[-1]) in _RELLENO:
        palabras.pop()
    return " ".join(palabras) or None


def _semana_dicha(a: Pedido) -> str:
    return f"de la {a.semana}" if a.semana else "de las semanas no archivadas"


# --- la Semana de representación ----------------------------------------------------------------------------------

# El módulo «semana» (declarado en `ordenes_modulos`) pasa a ser toda la Representación; conserva su lugar en la ayuda.
modulo("semana", "🤝", "Representación",
       "La Semana de representación (actividades por distrito, pedidos, oficios y actas), la atención ciudadana y las denuncias.")


@orden("semanasr", "semana", "Semana de representación en curso",
       alias=("representacion", "sr_semana"), temas=TEMA_SR)
async def _semanasr(args: str, ctx: Contexto):
    sr = _sr()
    a = Pedido(args)
    if a.semana:
        s = await _semana_de_codigo(sr, a.semana)
    elif a.fecha:
        periodos = await sr.periodos(a.fecha, a.fecha)
        if not periodos:
            return f.armar(f.encabezado("🤝", "Semana de representación"),
                           f.nada(f"No hay una Semana de representación el {f.fecha(a.fecha)}."))
        s = periodos[0]
    else:
        s = await _semana_en_curso(sr)
        if s is None:
            return f.armar(f.encabezado("🤝", "Semana de representación"),
                           f.nada("No hay una Semana de representación vigente ni programada en los próximos 90 días."))
    ficha = await sr.ficha(s["id"]) or {}
    codigo = ficha.get("codigo") or s.get("codigo") or ""
    inicio, fin = str(ficha.get("inicio") or s.get("inicio") or "")[:10], str(ficha.get("fin") or s.get("fin") or "")[:10]
    acts = await sr.actividades(s["id"])
    equipo = [" · ".join(q for q in (str(r.get("nombre") or ""), str(r.get("rol") or "")) if q)
              for r in await sr.responsables(s["id"]) or [] if isinstance(r, dict)]
    if a.fecha:
        acts = [x for x in acts if str(x.get("fecha") or "")[:10] == a.fecha]
    por_dia: dict[str, list[str]] = {}
    for x in acts[:MAX_ACTIVIDADES]:
        detalle = " · ".join(p for p in (f"📍 {f.corto(_lugar(x), 50)}" if _lugar(x) else "", x.get("codigo") or "",
                                         "por revisar" if x.get("por_revisar") else "") if p)
        por_dia.setdefault(str(x.get("fecha") or "")[:10], []).append(
            f.fila((x.get("hora_inicio") or "")[:5] or "—", f.corto(x.get("titulo") or "Sin título", 60), detalle, 5))
    bloques = []
    for d, filas in sorted(por_dia.items()):
        dia = _fecha_de(d)
        bloques.append(f.grupo("📅", f"{_DIAS[dia.weekday()]} {dia:%d/%m}" if dia else "Sin fecha", None, filas))
    if len(acts) > MAX_ACTIVIDADES:
        bloques.append(_pie(f"… y {len(acts) - MAX_ACTIVIDADES} actividades más: /sr_actividades {codigo}"))
    pedidos = await sr.pedidos_de(semana=codigo) if codigo else []
    cuenta = {e: sum(1 for p in pedidos if p.get("estado") == e) for e in ORDEN_ESTADO_PEDIDO}
    resumen = f.tabla([(MARCA_PEDIDO[e], e.capitalize() + "s", cuenta[e]) for e in ORDEN_ESTADO_PEDIDO]) if pedidos else ""
    vacia = f.nada("No tiene actividades ese día." if a.fecha else "Aún no tiene actividades registradas.")
    botones = []
    if codigo:
        botones = [Boton("Pedidos", f"/pedidos {codigo}"), Boton("Por distrito", f"/sr_actividades {codigo}"),
                   Boton("Oficios", f"/sr_oficios {codigo}")]
        botones += [Boton(f"{codigo} {x['codigo']}", f"/sr_actividad {codigo} {x['codigo']}") for x in acts[:3] if x.get("codigo")]
    return Respuesta(f.armar(
        f.encabezado("🤝", f"Semana de representación {codigo}".strip(),
                     " · ".join(p for p in (_cuando(inicio, fin), f"del {f.fecha(inicio)} al {f.fecha(fin)}" if inicio and fin else "",
                                            f"actividades del {f.fecha(a.fecha)}" if a.fecha else "") if p)),
        f.seccion("Datos", [f.campo("Tema", ficha.get("tema"), "🎯"), f.campo("Región", ficha.get("region"), "🗺️"),
                            f.campo("Provincias", ", ".join(ficha.get("provincias") or []), "📍")]),
        f.seccion("Equipo", [f"• {f.e(x)}" for x in equipo if x][:8]),
        *(bloques or [vacia]),
        f.seccion(f"Pedidos ({len(pedidos)})", [resumen]) if pedidos else "",
    ), botones=botones)


@orden("sr_actividades", "semana", "Actividades de la Semana",
       ejemplo="Distrito Uno", alias=("semana_distrito", "sr_distrito"), temas=TEMA_SR,
       frases=("actividades por distrito", "actividades de la semana de representacion"))
async def _sr_actividades(args: str, ctx: Contexto):
    sr = _sr()
    a = Pedido(args)
    distrito = _distrito_dicho(a)
    semana = a.semana
    if not semana and not distrito and not a.fecha:
        s = await _semana_en_curso(sr)
        semana = (s or {}).get("codigo") or None
    grupos = await sr.actividades_por_distrito(distrito=distrito or None, semana=semana)
    if a.fecha:
        grupos = {d: [x for x in filas if str(x.get("fecha") or "")[:10] == a.fecha] for d, filas in grupos.items()}
        grupos = {d: filas for d, filas in grupos.items() if filas}
    sub = " · ".join(p for p in (semana or "las semanas no archivadas", f"distrito «{distrito}»" if distrito else "",
                                 f"el {f.fecha(a.fecha)}" if a.fecha else "") if p)
    total = sum(len(v) for v in grupos.values())
    if not total:
        return f.armar(f.encabezado("📍", "Actividades por distrito", sub), f.nada("No hay actividades con eso."))
    bloques, botones, mostradas = [], [], 0
    for distrito_, filas in grupos.items():
        lineas = []
        for x in filas:
            if mostradas >= POR_LISTA * 2:
                break
            mostradas += 1
            detalle = " · ".join(p for p in (
                x.get("semana") or "", f.fecha(x.get("fecha")), x.get("tipo") or "", f.corto(x.get("lugar") or "", 40),
                _n(x["n_pedidos"], "pedido", "pedidos") if x.get("n_pedidos") else "",
                _n(x["n_hallazgos"], "hallazgo", "hallazgos") if x.get("n_hallazgos") else "") if p)
            lineas.append(f.fila(x.get("codigo") or "", f.corto(x.get("titulo") or "Sin título", 60), detalle))
            if len(botones) < POR_BOTONES and x.get("id") is not None:
                botones.append(Boton(f"{x.get('semana') or ''} {x.get('codigo') or ''}".strip()[:24] or "Ver", f"/sr_actividad {x['id']}"))
        if lineas:
            bloques.append(f.grupo("📍", distrito_, len(filas), lineas, len(filas) - len(lineas)))
    return Respuesta(f.armar(
        f.encabezado("📍", "Actividades por distrito", f"{sub} · {total} en total"), *bloques,
        _pie(f"Se muestran {mostradas} de {total}: pida un distrito o una semana." if mostradas < total else ""),
        _pie("Toque una para ver sus hallazgos y pedidos." if botones else ""),
    ), botones=botones)


async def _todas_las_actividades(sr, semana: str | None) -> list[dict]:
    return [x for filas in (await sr.actividades_por_distrito(semana=semana)).values() for x in filas]


@orden("sr_actividad", "semana", "Ficha de una actividad de la Semana", ejemplo="SR-02 A-01",
       menu=False, temas=TEMA_SR, frases=(r"\bactividad\s+(?P<arg>(?:sr-?\s?\d+\s+)?a-\d+)",))
async def _sr_actividad(args: str, ctx: Contexto):
    sr = _sr()
    a = Pedido(args)
    texto = (args or "").strip()
    if texto.isdigit():
        hallados = [x for x in await _todas_las_actividades(sr, None) if str(x.get("id")) == texto]
    elif a.actividad:
        semana = a.semana
        if not semana:
            s = await _semana_en_curso(sr)
            semana = (s or {}).get("codigo") or None
        hallados = [x for x in await _todas_las_actividades(sr, semana) if _mismo(x.get("codigo"), a.actividad)]
        if not hallados and not a.semana:
            hallados = [x for x in await _todas_las_actividades(sr, None) if _mismo(x.get("codigo"), a.actividad)]
    else:
        return f.uso("/sr_actividad", "SR-02 A-01", "Diga la semana y el código de la actividad (o el número que dan las listas).")
    if not hallados:
        return f.nada("No encuentro esa actividad en las semanas no archivadas.")
    if len(hallados) > 1:
        return Respuesta(f.armar(f.encabezado("🤔", "Varias actividades con ese código"),
                                 "\n".join(f.fila(x.get("semana") or "", f.corto(x.get("titulo"), 60), f.fecha(x.get("fecha"))) for x in hallados[:6]),
                                 f.pie("Toque la que busca.")),
                         botones=[Boton(f"{x.get('semana')} {x.get('codigo')}", f"/sr_actividad {x['id']}") for x in hallados[:6]])
    x = hallados[0]
    semana, codigo = x.get("semana") or "", x.get("codigo") or ""
    pedidos = [p for p in await sr.pedidos_de(semana=semana) if _mismo(p.get("actividad"), codigo)] if semana else []
    lineas_pedidos = [f.fila(p.get("codigo") or "", f.corto(p.get("pedido") or "", 70),
                             " · ".join(q for q in (p.get("estado_etiqueta") or "", f"oficio {p['documento_salida']}" if p.get("documento_salida") else "") if q))
                      for p in pedidos[:8]]
    hallazgos = [f"• {f.e(f.corto(h, 140))}" for h in _lista(x.get("hallazgos"))[:6]]
    botones = [Boton("Pedidos", f"/pedidos {semana} {codigo}")] if pedidos else []
    botones += [Boton(f"Derivar {p['codigo']}", f"/derivar_pedido {semana} {p['codigo']}")
                for p in pedidos if not p.get("con_oficio") and p.get("estado") in ("registrado", None)][:2]
    return Respuesta(f.armar(
        f.encabezado("📍", f"Actividad {codigo} · {semana}".strip(" ·"), x.get("semana_tema") or ""),
        f"<b>{f.e(x.get('titulo') or 'Sin título')}</b>",
        f.seccion("Datos", [
            f.campo("Fecha", f.fecha(x.get("fecha")), "📅"), f.campo("Horario", _horario(x), "🕘"),
            f.campo("Lugar", _lugar(x), "📍"), f.campo("Tipo", x.get("tipo"), "🏷️"), f.campo("Sector", x.get("sector"), "🧭"),
            f.campo("Entidades", ", ".join(_lista(x.get("instituciones"))), "🏛️"),
            f.campo("Participantes", len(_lista(x.get("participantes"))) or "", "👥"),
            f.campo("Fotos", x.get("n_fotos") or "", "📷"),
            f.campo("Documentos", ", ".join(_lista(x.get("documentos"))), "📄")]),
        f.seccion("Hallazgos", hallazgos),
        f.seccion(f"Pedidos ({len(pedidos)})", lineas_pedidos),
        f.seccion("Observaciones", [f.e(f.corto(x.get("observaciones"), 300))] if x.get("observaciones") else []),
    ), botones=botones)


def _clave_pedido(p: dict):
    estado = p.get("estado") or ""
    lugar = ORDEN_ESTADO_PEDIDO.index(estado) if estado in ORDEN_ESTADO_PEDIDO else len(ORDEN_ESTADO_PEDIDO)
    return (lugar, str(p.get("semana") or ""), str(p.get("codigo") or ""))


def _estado_pedido_dicho(a: Pedido) -> tuple[str | None, bool | None]:
    """(estado, con oficio) dichos en el texto libre; lo que se reconoce se quita de `a.resto`."""
    estado, oficio = a.pares.get("estado") or None, None
    resto = _plano(a.resto)
    for dicho, sino in (("sin oficio", False), ("con oficio", True)):
        if dicho in resto:
            oficio, resto = sino, resto.replace(dicho, " ")
    if "oficio" in a.pares:
        oficio = _plano(a.pares["oficio"]) in ("si", "con", "1", "true")
    palabras = resto.split()
    if not estado:
        for i, p in enumerate(palabras):
            dos = " ".join(palabras[i:i + 2])
            if dos in ESTADO_PEDIDO:
                estado, palabras = ESTADO_PEDIDO[dos], palabras[:i] + palabras[i + 2:]
                break
            if p in ESTADO_PEDIDO:
                estado, palabras = ESTADO_PEDIDO[p], palabras[:i] + palabras[i + 1:]
                break
    else:
        estado = ESTADO_PEDIDO.get(_plano(estado), _plano(estado))
    a.resto = " ".join(palabras)
    return estado, oficio


def _ficha_pedido(p: dict) -> Respuesta:
    semana, codigo = p.get("semana") or "", p.get("codigo") or ""
    actividad = " · ".join(q for q in (p.get("actividad") or "", f.corto(p.get("actividad_titulo") or "", 60)) if q)
    botones = []
    if p.get("documento_id"):
        botones.append(Boton("Ver el oficio", f"/documento #{p['documento_id']}"))
    elif not p.get("con_oficio"):
        botones.append(Boton("Derivar con oficio", f"/derivar_pedido {semana} {codigo}"))
    if p.get("actividad"):
        botones.append(Boton(f"Actividad {p['actividad']}"[:24], f"/sr_actividad {semana} {p['actividad']}"))
    return Respuesta(f.armar(
        f.encabezado("📝", f"Pedido {codigo} · {semana}", p.get("estado_etiqueta") or ""),
        f"<b>{f.e(f.corto(p.get('pedido') or 'Sin texto', 500))}</b>",
        f.seccion("Datos", [
            f.campo("Actividad", actividad, "📍"), f.campo("Fecha", f.fecha(p.get("fecha")), "📅"),
            f.campo("Lugar", ", ".join(q for q in (p.get("distrito"), p.get("provincia")) if q), "🗺️"),
            f.campo("Sector", p.get("sector"), "🧭"), f.campo("Entidades", ", ".join(_lista(p.get("entidades"))), "🏛️"),
            f.campo("Prioridad", p.get("prioridad"), "⭐"), f.campo("Plazo", f.fecha(p.get("plazo")), "⏳"),
            f.campo("Responsable", p.get("responsable"), "🙋"),
            f.campo("Oficio", p.get("documento_salida") or ("en borrador" if p.get("documento_id") else ""), "📄")]),
        f.seccion("Actuación", [f.e(f.corto(p.get("actuacion"), 300))] if p.get("actuacion") else []),
        f.seccion("Observaciones", [f.e(f.corto(p.get("observaciones"), 300))] if p.get("observaciones") else []),
    ), botones=botones)


@orden("pedidos", "semana", "Pedidos de la Semana",
       ejemplo="SR-02 registrados", alias=("sr_pedidos",), temas=TEMA_SR,
       frases=("pedidos de la semana de representacion", "pedidos de la semana", "pedidos de representacion"))
async def _pedidos(args: str, ctx: Contexto):
    sr = _sr()
    a = Pedido(args)
    estado, oficio = _estado_pedido_dicho(a)
    distrito = _distrito_dicho(a)
    if a.pedido:
        hallados = [p for p in await sr.pedidos_de(semana=a.semana) if _mismo(p.get("codigo"), a.pedido)]
        if not hallados:
            return f.nada(f"No encuentro el pedido {a.pedido} {_semana_dicha(a)}.")
        if len(hallados) > 1:
            return Respuesta(f.armar(f.encabezado("🤔", f"Hay {len(hallados)} pedidos {a.pedido}"),
                                     "\n".join(f.fila(p.get("semana") or "", f.corto(p.get("pedido"), 70)) for p in hallados[:6]),
                                     f.pie("Toque el de la semana que busca.")),
                             botones=[Boton(f"{p.get('semana')} {p.get('codigo')}", f"/pedidos {p.get('semana')} {p.get('codigo')}") for p in hallados[:6]])
        return _ficha_pedido(hallados[0])
    filas = await sr.pedidos_de(semana=a.semana, estado=estado, distrito=distrito, con_oficio=oficio)
    if a.actividad:
        filas = [p for p in filas if _mismo(p.get("actividad"), a.actividad)]
    filas = sorted(filas, key=_clave_pedido)
    sub = " · ".join(q for q in (a.semana or "semanas no archivadas", a.actividad or "", f"«{distrito}»" if distrito else "",
                                 f"{estado}s" if estado else "", {True: "con oficio", False: "sin oficio"}.get(oficio, "")) if q)
    if not filas:
        return f.armar(f.encabezado("📝", "Pedidos de la Semana", sub), f.nada("No hay pedidos con eso."))
    cuenta = {e: sum(1 for p in filas if p.get("estado") == e) for e in ORDEN_ESTADO_PEDIDO}
    resumen = f.tabla([(MARCA_PEDIDO[e], e.capitalize() + "s", cuenta[e]) for e in ORDEN_ESTADO_PEDIDO if cuenta[e]])
    lineas = []
    for p in filas[:POR_LISTA]:
        detalle = " · ".join(q for q in (p.get("semana") or "", p.get("actividad") or "", p.get("distrito") or "",
                                         p.get("estado_etiqueta") or "",
                                         f"oficio {p['documento_salida']}" if p.get("documento_salida") else "",
                                         f.corto(", ".join(_lista(p.get("entidades"))), 50)) if q)
        lineas.append(f.fila(p.get("codigo") or "", f.corto(p.get("pedido") or "Sin texto", 70), detalle))
    botones = [Boton(f"Derivar {p['codigo']}", f"/derivar_pedido {p['semana']} {p['codigo']}")
               for p in filas if p.get("semana") and not p.get("con_oficio") and p.get("estado") in ("registrado", None)][:3]
    botones += [Boton(f"{p['semana']} {p['codigo']}", f"/pedidos {p['semana']} {p['codigo']}")
                for p in filas[:POR_BOTONES] if p.get("semana") and p.get("codigo")]
    return Respuesta(f.armar(
        f.encabezado("📝", "Pedidos de la Semana", f"{sub} · {len(filas)}"), resumen, "\n".join(lineas),
        _pie(f"… y {len(filas) - POR_LISTA} más." if len(filas) > POR_LISTA else ""),
    ), botones=botones)


async def _aplicar_derivar(datos: dict, ctx: Contexto):
    hecho = await _sr().derivar_pedido(datos["semana"], datos["codigo"], usuario_id=ctx.usuario_id)
    doc_id = hecho.get("documento_id")
    otros = [c for c in hecho.get("pedidos") or [] if not _mismo(c, datos["codigo"])]
    enlace = f'<a href="{f.e(ctx.base + (hecho.get("enlace") or ""))}">Abrir el oficio en Qillqa</a>' if ctx.base and hecho.get("enlace") else ""
    return Respuesta(f.armar(
        f"✅ Pedido <b>{f.e(datos['codigo'])}</b> de la <b>{f.e(hecho.get('semana') or datos['semana'])}</b> derivado: "
        "se creó su oficio en borrador, sin número.",
        f.campo("También deriva", ", ".join(otros), "🔗") if otros else "",
        f.pie("El oficio se revisa, se numera y se firma en Qillqa."), enlace,
    ), botones=[Boton("Ver el oficio", f"/documento #{doc_id}")] if doc_id else [])


@orden("derivar_pedido", "semana", "Derivar un pedido a oficio",
       ejemplo="SR-02 P-003", alias=("sr_derivar",), menu=False, temas=TEMA_SR, escribe=True, aplicar=_aplicar_derivar,
       frases=(r"\bderiva(?:r)?\s+el\s+pedido\s+(?P<arg>(?:sr-?\s?\d+\s+)?p-?\s?\d+)",))
async def _derivar_pedido(args: str, ctx: Contexto):
    a = Pedido(args)
    if not a.pedido:
        return f.uso("/derivar_pedido", "SR-02 P-003", "Diga la semana y el código del pedido.")
    hallados = [p for p in await _sr().pedidos_de(semana=a.semana) if _mismo(p.get("codigo"), a.pedido)]
    if not hallados:
        raise ValueError(f"No encuentro el pedido {a.pedido} {_semana_dicha(a)}.")
    if len(hallados) > 1:
        return Respuesta(f.armar(f.encabezado("🤔", f"Hay {len(hallados)} pedidos {a.pedido}"), f.pie("Diga de qué semana es.")),
                         botones=[Boton(f"{p.get('semana')} {p.get('codigo')}", f"/derivar_pedido {p.get('semana')} {p.get('codigo')}")
                                  for p in hallados[:6]])
    p = hallados[0]
    if p.get("con_oficio"):
        oficio = f" ({p['documento_salida']})" if p.get("documento_salida") else ""
        raise ValueError(f"El pedido {p.get('codigo')} ya tiene su oficio{oficio}.")
    return Confirmar(
        f.armar(f"Derivar el pedido <b>{f.e(p.get('codigo'))}</b> de la <b>{f.e(p.get('semana'))}</b>: "
                f"«{f.e(f.corto(p.get('pedido') or '', 160))}».",
                f.campo("Entidades", ", ".join(_lista(p.get("entidades"))), "🏛️"),
                "Se creará su oficio en <b>borrador, sin número</b>, y el pedido pasará a «derivado». "
                "El oficio se revisa, se numera y se firma en Qillqa."),
        {"semana": p.get("semana"), "codigo": p.get("codigo")})


@orden("sr_oficios", "semana", "Oficios de la Semana", ejemplo="SR-02", menu=False,
       alias=("oficios_sr",), temas=TEMA_SR, frases=("oficios de la semana de representacion", "oficios de representacion"))
async def _sr_oficios(args: str, ctx: Contexto):
    sr = _sr()
    a = Pedido(args)
    todos = await sr.pedidos_de(semana=a.semana)
    if a.actividad:
        todos = [p for p in todos if _mismo(p.get("actividad"), a.actividad)]
    con = sorted((p for p in todos if p.get("con_oficio")), key=_clave_pedido)
    sin = [p for p in todos if not p.get("con_oficio")]
    sub = " · ".join(q for q in (a.semana or "semanas no archivadas", a.actividad or "") if q)
    pendientes = _pie(f"{_n(len(sin), 'pedido', 'pedidos')} aún sin oficio: /pedidos {a.semana or ''} sin oficio".replace("  ", " ")) if sin else ""
    if not con:
        return f.armar(f.encabezado("📄", "Oficios de la Semana", sub), f.nada("Ningún pedido tiene oficio todavía."), pendientes)
    lineas = [f.fila(p.get("documento_salida") or "en borrador", f"{p.get('codigo')} · {f.corto(p.get('pedido') or '', 60)}",
                     " · ".join(q for q in (p.get("semana") or "", p.get("estado_etiqueta") or "",
                                            f.corto(", ".join(_lista(p.get("entidades"))), 50)) if q))
              for p in con[:POR_LISTA]]
    botones = [Boton(f"Oficio de {p['codigo']}", f"/documento #{p['documento_id']}") for p in con if p.get("documento_id")][:POR_BOTONES]
    return Respuesta(f.armar(
        f.encabezado("📄", "Oficios de la Semana", f"{sub} · {len(con)}"), "\n".join(lineas),
        _pie(f"… y {len(con) - POR_LISTA} más." if len(con) > POR_LISTA else ""), pendientes,
    ), botones=botones)


@orden("actas_sr", "semana", "Actas de la entidad", ejemplo="SR-02",
       menu=False, alias=("sr_actas",), temas=TEMA_SR, frases=("actas de la semana de representacion", "actas de representacion"))
async def _actas_sr(args: str, ctx: Contexto):
    sr = _sr()
    a = Pedido(args)
    desde, hasta = a.pares.get("desde") or None, a.pares.get("hasta") or None
    nota = ""
    if a.semana:
        s = await _semana_de_codigo(sr, a.semana)
        ficha = await sr.ficha(s["id"]) or {}
        desde, hasta = str(ficha.get("inicio") or "")[:10] or desde, str(ficha.get("fin") or "")[:10] or hasta
        nota = f"Las fechadas en el periodo de la {a.semana}: la Semana no enlaza sus actas."
    elif a.fecha:
        desde = hasta = a.fecha
    texto = a.pares.get("texto") or a.resto or None
    r = await sr.actas(desde=desde, hasta=hasta, texto=texto, usuario_id=_vista(ctx), limite=POR_LISTA)
    docs, total = r.get("documentos") or [], r.get("total") or 0
    sub = " · ".join(q for q in (a.semana or "", f"del {f.fecha(desde)}" if desde else "", f"al {f.fecha(hasta)}" if hasta else "",
                                 f"«{texto}»" if texto else "") if q)
    if not docs:
        return f.armar(f.encabezado("🗒️", "Actas", sub), f.nada("No hay actas con eso."), _pie(nota))
    lineas = [f.fila(d.get("corta") or d.get("numero") or "sin número", f.corto(d.get("asunto") or "Sin asunto", 70),
                     " · ".join(q for q in (f.fecha(d.get("fecha")), d.get("estado_etiqueta") or "") if q))
              for d in docs]
    return Respuesta(f.armar(
        f.encabezado("🗒️", "Actas", f"{sub} · {total}" if sub else str(total)), "\n".join(lineas),
        _pie(f"… y {total - len(docs)} más." if total > len(docs) else ""), _pie(nota),
    ), botones=[Boton(str(d.get("corta") or d.get("numero") or f"#{d['id']}")[:24], f"/documento #{d['id']}")
                for d in docs[:POR_BOTONES] if d.get("id")])


@orden("sr_informe", "semana", "Informe de la Semana (se hace en Qillqa)", ejemplo="SR-02",
       menu=False, alias=("sr_reporte", "sr_consolidar"), temas=TEMA_SR)
async def _sr_informe(args: str, ctx: Contexto):
    sr = _sr()
    a = Pedido(args)
    s = await _semana_de_codigo(sr, a.semana) if a.semana else await _semana_en_curso(sr)
    enlace = (f'<a href="{f.e(ctx.base)}/informes/{s["id"]}">Abrir la semana {f.e(s.get("codigo") or "")} en Qillqa</a>'
              if s and ctx.base else "")
    return f.armar(f.encabezado("🧾", "Informe de la Semana", (s or {}).get("codigo") or ""),
                   "El informe de la Semana de representación se genera en Qillqa: compila el documento oficial y por eso "
                   "no se hace desde el chat.",
                   "Desde aquí puede revisar lo que llevará: /pedidos, /sr_actividades y /sr_oficios.", enlace)


@buscador("Pedidos de la Semana", "semana")
async def _buscar_pedidos(q: str, ctx: Contexto):
    buscado = _plano(q).split()
    hallados = []
    for p in await _sr().pedidos_de():
        texto = _plano(" ".join(str(v or "") for v in (p.get("codigo"), p.get("semana"), p.get("pedido"), p.get("distrito"),
                                                       " ".join(_lista(p.get("entidades"))))))
        if all(b in texto for b in buscado):
            hallados.append((f"{f.e(p.get('codigo'))} · {f.e(p.get('semana'))} · {f.e(f.corto(p.get('pedido'), 60))}",
                             f"/pedidos {p.get('semana')} {p.get('codigo')}"))
        if len(hallados) >= 5:
            break
    return hallados


# --- la atención ciudadana y las denuncias (recibidos de Mesa de Partes) --------------------------------------------

class _Clase:
    """Una clase de recibidos con su tema: cómo se piden, cómo se reconocen y cómo se nombran."""

    def __init__(self, clave, emoji, titulo, singular, orden_ficha, orden_lista, filtros, es):
        self.clave, self.emoji, self.titulo, self.singular = clave, emoji, titulo, singular
        self.orden_ficha, self.orden_lista, self.filtros, self.es = orden_ficha, orden_lista, filtros, es


ATENCION = _Clase("atencion", "🙋", "Atención ciudadana", "Solicitud", "solicitud", "atenciones", FILTROS_ATENCION,
                  lambda x: x.get("via") == "mesa_virtual" or x.get("clase") == "solicitud")
DENUNCIAS = _Clase("denuncias", "🚨", "Denuncias", "Denuncia", "denuncia", "denuncias", FILTROS_DENUNCIAS,
                   lambda x: x.get("tipo_documental") in MATERIAS_DENUNCIA)


def _filtros_recibidos(a: Pedido) -> tuple[dict, str, str]:
    """(filtros extra de `listar`, estado, texto a buscar) de lo escrito: un estado («pendientes», «archivadas»,
    «todas»), una fecha suelta (ese día), los pares `distrito=` o `lugar=`, `desde=`, `hasta=`, `texto=`; lo demás es
    texto a buscar. El texto NO va a `listar`: su `texto` (la `q` de la analítica) busca también en el remitente y en
    el resumen, y un nombre listaría lo que esa persona presentó. Se busca aquí, solo en el asunto y el documento."""
    extra: dict = {}
    palabras, estado = [], None
    for p in _plano(a.resto).split():
        if estado is None and p in ESTADO_RECIBIDO:
            estado = ESTADO_RECIBIDO[p]
        else:
            palabras.append(p)
    if "en atencion" in _plano(a.resto) and estado is None:
        estado, palabras = "en_atencion", [p for p in palabras if p not in ("en", "atencion")]
    if a.pares.get("estado"):
        dicho = _plano(a.pares["estado"])
        estado = ESTADO_RECIBIDO.get(dicho, ESTADO_RECIBIDO.get(dicho.replace(" ", "_"), dicho))
    estado = "abiertas" if estado is None else estado
    if estado:
        extra["estado"] = estado
    lugar = a.pares.get("distrito") or a.pares.get("lugar")
    if lugar:
        extra["lugar"] = lugar
    if a.fecha:   # «/denuncias 15/11», «/atenciones hoy»: lo recibido ese día
        extra["desde"] = extra["hasta"] = a.fecha
    for clave in ("desde", "hasta"):
        if a.pares.get(clave):
            extra[clave] = a.pares[clave]
    texto = a.pares.get("texto") or " ".join(palabras)
    return extra, estado, texto.strip()


def _casa_texto(x: dict, texto: str) -> bool:
    """¿El asunto, el documento o el registro del recibido traen todas las palabras de `texto`? (nunca el remitente
    ni el resumen)."""
    donde = _plano(" ".join(str(x.get(c) or "") for c in ("asunto", "documento", "registro")))
    return all(p in donde for p in _plano(texto).split())


async def _unidos(clase: _Clase, extra: dict) -> tuple[list[dict], bool]:
    """Los recibidos de la clase que cumplen `extra`, sin repetir, del más reciente al más antiguo, y si la cuenta es
    exacta (False si alguna parte trajo menos de los que tiene). Una parte que el módulo rechaza (una materia que esta
    instalación no tiene) se deja; si las rechaza todas, el rechazo llega a la persona."""
    c = _mesa()
    vistos: dict[int, dict] = {}
    exacto, rechazo, alguna = True, None, False
    for base in clase.filtros:
        try:
            r = await c.listar({**extra, **base}, limite=POR_PARTE)
        except ValueError as x:
            rechazo = rechazo or x
            log.warning("Representación: una parte de «%s» no procede (%s)", clase.clave, x)
            continue
        alguna = True
        items = r.get("items") or []
        exacto = exacto and (r.get("total") or 0) <= len(items)
        for x in items:
            vistos.setdefault(x["id"], x)
    if not alguna and rechazo is not None:
        raise rechazo
    return sorted(vistos.values(), key=lambda x: -int(x["id"])), exacto


def _vence(x: dict) -> str:
    if x.get("vencida"):
        return f"venció {f.fecha(x.get('plazo'))}" if x.get("plazo") else "vencida"
    return f"vence {f.fecha(x.get('plazo'))}" if x.get("plazo") and x.get("abierta", True) else ""


async def _lista_de(clase: _Clase, args: str, ctx: Contexto):
    a = Pedido(args)
    extra, estado, texto = _filtros_recibidos(a)
    filas, exacto = await _unidos(clase, extra)
    if texto:
        filas = [x for x in filas if _casa_texto(x, texto)]
    nombre_estado = NOMBRE_ESTADO_RECIBIDO.get(estado, estado)
    if extra.get("desde") and extra.get("desde") == extra.get("hasta"):
        cuando = f"el {f.fecha(extra['desde'])}"
    else:
        cuando = " ".join(q for q in (f"del {f.fecha(extra['desde'])}" if extra.get("desde") else "",
                                      f"al {f.fecha(extra['hasta'])}" if extra.get("hasta") else "") if q)
    sub = " · ".join(q for q in (nombre_estado, f"en «{extra['lugar']}»" if extra.get("lugar") else "", cuando,
                                 f"«{texto}» en el asunto" if texto else "") if q)
    if not filas:
        return f.armar(f.encabezado(clase.emoji, clase.titulo, sub), f.nada("No hay recibidos con eso."))
    ancho = f.ancho_de(x["id"] for x in filas[:POR_LISTA])
    lineas = []
    for x in filas[:POR_LISTA]:
        detalle = " · ".join(q for q in (f.fecha(x.get("fecha_recepcion")), x.get("distrito") or x.get("provincia") or "",
                                         x.get("estado_etiqueta") or "", _vence(x)) if q)
        lineas.append(f.fila(x["id"], f.corto(x.get("asunto") or x.get("documento") or "Sin asunto", 60), detalle, ancho))
    cuantos = f"{len(filas)}" if exacto else f"al menos {len(filas)}"
    return Respuesta(f.armar(
        f.encabezado(clase.emoji, clase.titulo, f"{sub} · {cuantos}"), "\n".join(lineas),
        _pie(f"… y {len(filas) - POR_LISTA} más." if len(filas) > POR_LISTA else ""),
        f.pie(f"Los datos de quien escribe no se muestran en el chat. Ficha: /{clase.orden_ficha} {filas[0]['id']}"),
    ), botones=[Boton(f"N.º {x['id']}", f"/{clase.orden_ficha} {x['id']}") for x in filas[:POR_BOTONES]])


def _remitente(x: dict, ctx: Contexto) -> str:
    """El remitente, si se puede mostrar aquí: una institución, siempre; una persona, solo en un lugar privado
    (`_reserva.ve_remitente`, la misma regla de Mesa de Partes)."""
    if reserva.ve_remitente(x, ctx):
        return " · ".join(q for q in (x.get("remitente") or "", x.get("remitente_cargo") or "") if q)
    return reserva.RESERVADO if x.get("remitente") else ""


async def _ficha_de(clase: _Clase, args: str, ctx: Contexto):
    m = _NUMERO_SOLO.match(args or "")
    if not m or not m.group(1).isascii():
        return f.uso(f"/{clase.orden_ficha}", "128", "Diga el número del recibido (lo dan las listas).")
    n = int(m.group(1))
    x = await _mesa().ficha_completa(n)
    if x is None:
        return f.nada(f"No hay un recibido N.º {n}.")
    if not clase.es(x):
        return Respuesta(f.nada(f"El recibido N.º {n} no es de «{clase.titulo}». Véalo en Mesa de Partes."),
                         botones=[Boton("Ver el recibido", f"/recibido {n}")])
    abierto = x.get("estado") in ("nueva", "en_atencion")
    casos = [f.fila(None, " · ".join(q for q in (c.get("tipo_etiqueta") or c.get("tipo") or "", c.get("clave") or "") if q),
                    f.corto(c.get("titulo") or "", 70)) for c in (x.get("casos") or [])[:4]]
    acciones = [f.fila(None, f.corto(ac.get("descripcion") or "", 80),
                       " · ".join(q for q in (ac.get("responsable") or "", f"plazo {f.fecha(ac.get('plazo'))}" if ac.get("plazo") else "") if q))
                for ac in (x.get("acciones") or [])[:5]]
    historia = [f.fila(None, h.get("texto") or "", " · ".join(q for q in (f.fecha(h.get("fecha"), con_hora=True), h.get("usuario") or "") if q))
                for h in (x.get("historia") or [])[-3:]]
    privado = _privado(ctx)
    archivos = x.get("adjuntos") or []
    enlace = f'<a href="{f.e(ctx.base)}/ir?a=entrada:{n}">Abrir en Qillqa</a>' if ctx.base else ""
    botones = []
    if abierto and not x.get("responsable_id"):
        botones.append(Boton("Asignar", f"/asignar_recibido {n}"))
    if x.get("acciones"):
        botones.append(Boton("Acciones", f"/acciones {n}"))
    if x.get("respuesta_documento_id"):
        botones.append(Boton("Ver la respuesta", f"/documento #{x['respuesta_documento_id']}"))
    if privado and archivos:
        botones.append(Boton("Archivos", f"/pdf {n}"))
    return Respuesta(f.armar(
        f.encabezado(clase.emoji, f"{clase.singular} N.º {n}", x.get("registro") or ""),
        f"<b>{f.e(f.corto(x.get('asunto') or x.get('documento') or 'Sin asunto', 200))}</b>",
        f.seccion("Datos", [
            f.campo("Estado", x.get("etiqueta_estado") or x.get("estado"), "🔄"),
            f.campo("Recibido", f.fecha(x.get("fecha_recepcion")), "📅"),
            f.campo("Materia", x.get("etiqueta_materia"), "🏷️"),
            f.campo("Lugar", ", ".join(q for q in (x.get("distrito"), x.get("provincia"), x.get("departamento")) if q), "📍"),
            f.campo("Remitente", _remitente(x, ctx), "✉️"),
            f.campo("Atención", x.get("etiqueta_atencion"), "🎯"),
            f.campo("Responsable", x.get("responsable") or ("sin responsable" if abierto else ""), "🙋"),
            f.campo("Plazo", " · ".join(q for q in (f.fecha(x.get("plazo")), "vencido" if x.get("vencida") else "") if q), "⏳"),
            f.campo("Respuesta", "con un documento propio" if x.get("respuesta_documento_id") else "", "📤"),
            f.campo("Seguimiento", "su remitente lo sigue en la mesa virtual" if x.get("seguimiento_publico") else "", "👁️"),
            f.campo("Archivos", len(archivos) or "", "📎")]),
        f.seccion("Resumen", [f.e(f.corto(x.get("resumen"), 400))] if privado and x.get("resumen") else []),
        f.seccion("Casos", casos), f.seccion("Acciones pendientes", acciones), f.seccion("Lo último", historia),
        "" if privado else f.pie("En el chat no se muestran los datos de quien escribe ni el contenido del documento."),
        enlace,
    ), botones=botones)


@orden("atenciones", "semana", "Atención ciudadana",
       ejemplo="pendientes", temas=TEMA_ATENCION,
       frases=("atencion ciudadana", "solicitudes ciudadanas", "atenciones pendientes", "pedidos ciudadanos"))
async def _atenciones(args: str, ctx: Contexto):
    return await _lista_de(ATENCION, args, ctx)


@orden("solicitud", "semana", "Ficha de una solicitud ciudadana", ejemplo="128",
       alias=("atencion", "solicitud_seguimiento"), menu=False, temas=TEMA_ATENCION,
       frases=(r"\bsolicitud\s+(?:ciudadana\s+)?(?:n(?:ro|umero)?[.°º]*\s*)?(?P<arg>\d+)\b",))
async def _solicitud(args: str, ctx: Contexto):
    # «/atencion pendientes» (el catálogo) es la lista; «/atencion 128» o «/solicitud 128», la ficha.
    if not _NUMERO_SOLO.match(args or ""):
        return await _lista_de(ATENCION, args, ctx)
    return await _ficha_de(ATENCION, args, ctx)


@orden("denuncias", "semana", "Denuncias y fiscalización", ejemplo="pendientes",
       alias=("fiscalizacion",), temas=TEMA_DENUNCIAS,
       frases=("denuncias ciudadanas", "denuncias pendientes", "lista de denuncias", "denuncias recibidas"))
async def _denuncias(args: str, ctx: Contexto):
    return await _lista_de(DENUNCIAS, args, ctx)


@orden("denuncia", "semana", "Ficha de una denuncia", ejemplo="128",
       alias=("denuncia_seguimiento", "denuncia_documentos"), menu=False, temas=TEMA_DENUNCIAS,
       frases=(r"\bdenuncia\s+(?:n(?:ro|umero)?[.°º]*\s*)?(?P<arg>\d+)\b",))
async def _denuncia(args: str, ctx: Contexto):
    return await _ficha_de(DENUNCIAS, args, ctx)
