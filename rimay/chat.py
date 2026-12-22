"""rimay/chat.py — reglas y base del CHAT institucional (2026-10-12, fase 8;
`docs/plataforma/propuesta-automatizacion.md` §5; tablas en `modelos_chat.py`).

Permisos (los del sistema, sin uno nuevo): un canal `tema` de visibilidad `equipo` lo lee y
escribe todo el equipo (los módulos no se asignan por rol); `grupo` y `directo` solo sus
miembros; `invitado` no entra al chat. El administrador crea, archiva y administra los temas.
Las reglas puras (menciones, nombre del directo, texto de un mensaje automático) se prueban en
`backend/tests/test_chat.py`.
"""
from __future__ import annotations

import logging
import re
import unicodedata
from datetime import datetime, timezone

from sqlalchemy import and_, func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from tiqsi.modulo import Perezosa
from tiqsi.puertos import Usuario

from rimay.modelos import BANDEJA, AjusteRimay, Canal, CanalMiembro, Mensaje, MensajeArchivo, MensajeReaccion
from rimay.config import config, raiz

# Las cuentas (nombres, quién está activo, a quién se menciona) son del anfitrión: «identidad.v1» (Rimay R3).
identidad = Perezosa("identidad.v1")


async def cuentas() -> list[dict]:
    """Las cuentas del anfitrión {id, usuario, nombre_completo, nombres, cargo, dni, rol, activo}, en orden de id."""
    return list(await identidad.cuentas())


def nombre_de(c: dict) -> str:
    return c.get("nombre_completo") or c.get("usuario") or ""


def es_del_equipo(c: dict) -> bool:
    """Activa y no invitada: con quien se chatea y a quien se le difunde un tema del equipo."""
    return bool(c.get("activo")) and c.get("rol") != "invitado"
from tiqsi import en_vivo as difusor
from tiqsi.bandeja_sql import guardar

log = logging.getLogger("qillqa.chat")

CLASES = ("directo", "grupo", "tema")
VISIBILIDADES = ("equipo", "privado")
_MENCION = re.compile(r"(?<![\w.])@([a-z0-9][a-z0-9._-]{1,48})", re.IGNORECASE)
# También las piezas de prensa, las rendiciones, las normas y los avisos de la entidad (2026-11-12, auditoría de
# integraciones de Qillqa, pendiente 9): sus mensajes perdían la entidad y, con ella, el «Abrir» y la puesta al día.
# Y los avisos de los módulos que hablan de un tema suyo y no de un registro (2026-11-12, el pendiente del 2026-11-09):
# «observatorio:presupuesto» (Qhawana) e «inteligencia:hoy» (Yachay); sin ellos, «un aviso vivo por cosa» no los veía.
_ENTIDAD = re.compile(r"^(doc|entrada|pl|sr|tarea|evento|persona|inst|foto|pedido|comision|pieza|rend|norma|anuncio|observatorio|inteligencia)"
                      r":[\w-]{1,40}$")

# Canales de fábrica: temas del equipo, sembrados una vez (clave en `ajustes.chat_canales_fabrica`).
FABRICA = [
    {"clave": "general", "nombre": "General", "descripcion": "Lo que es de todos: avisos de la entidad, coordinación del día."},
    {"clave": "recibidos", "nombre": "Mesa de Partes", "descripcion": "Lo que llega a Mesa de Partes: cada documento nuevo, su responsable y su plazo (lo publica el sistema)."},
    {"clave": "documentos", "nombre": "Documentos", "descripcion": "Oficios numerados, firmados y enviados (lo publica el sistema)."},
    {"clave": "agenda", "nombre": "Agenda", "descripcion": "Eventos agendados y recordatorios (lo publica el sistema)."},
    {"clave": "proyectos", "nombre": "Proyectos de ley", "descripcion": "Partes aprobadas, fases hechas."},
    {"clave": "representacion", "nombre": "Semana de representación", "descripcion": "Actividades, pedidos y oficios de la Semana."},
    {"clave": "prensa", "nombre": "Prensa", "descripcion": "Piezas, publicaciones y materiales."},
    {"clave": "comisiones", "nombre": "Comisiones", "descripcion": "Un canal por comisión: citaciones, agendas, dictámenes y acuerdos."},
]
# Temas nuevos (2026-10-13, «temáticas de Telegram»): los GENÉRICOS que el despacho usaba en Telegram y
# que el sistema puede llenar solo (reglas de `eventos_sistema.FABRICA`) o que ordenan la conversación.
# Lo propio de la entidad (su bancada, su grupo parlamentario, su programa) va en `temas_propios`, con
# el nombre del .env. Se siembran una vez, por clave, como los de arriba.
FABRICA += [
    {"clave": "documentos-listos", "nombre": "Documentos listos", "descripcion": "Lo firmado, listo para enviar (lo publica el sistema)."},
    {"clave": "documentos-enviados", "nombre": "Documentos enviados", "descripcion": "Lo que salió de la entidad (lo publica el sistema)."},
    {"clave": "seguimiento", "nombre": "Seguimiento de documentos", "descripcion": "Actuaciones del seguimiento y respuestas a lo enviado (lo publica el sistema)."},
    {"clave": "borradores", "nombre": "Borradores y revisión", "descripcion": "Lo que pasa a revisión u observado (lo publica el sistema) y los borradores que se comentan entre todos."},
    {"clave": "programacion", "nombre": "Programación del día", "descripcion": "Cada mañana, las actividades del día (lo publica el sistema)."},
    {"clave": "reuniones", "nombre": "Reuniones y acuerdos", "descripcion": "Documentos, actas y acuerdos después de cada reunión."},
    {"clave": "pleno", "nombre": "Pleno", "descripcion": "Sesiones del Pleno: agenda, citaciones y votaciones (lo agendado como Pleno lo publica el sistema)."},
    {"clave": "noticias", "nombre": "Noticias", "descripcion": "Noticias locales, nacionales e internacionales (las piezas de Prensa de esa clase las publica el sistema)."},
    {"clave": "fotos", "nombre": "Fotos y videos", "descripcion": "Fotos y videos de las actividades; desde aquí se guardan en la Mediateca."},
    {"clave": "atencion", "nombre": "Atención ciudadana", "descripcion": "Pedidos de la ciudadanía y acceso a la información pública."},
]
# Los temas como un TABLERO (2026-11-09, Edison: «los mensajes se van limpiando y pasando al tópico correspondiente,
# como mover pósits en un tablero»). Lo que llega va de «por atender» a «atendidos»; lo que sale, de «En revisión» a
# «Por firmar y enviar», a «Enviados» y a «En seguimiento». «Documentos» (solo lo numerado) se archiva: lo numerado
# espera la firma con lo firmado. `reorganizar_temas` lo aplica una vez sobre los temas ya sembrados.
FABRICA += [
    {"clave": "recibidos-atendidos", "nombre": "Recibidos atendidos",
     "descripcion": "Lo que llegó a Mesa de Partes y ya se respondió (lo publica el sistema; sale de «Recibidos por atender»)."},
]
# Los temas que faltaban para que cada módulo tenga su lugar (2026-11-09, Edison: «la estructura debería contemplar los
# topics que necesita cada sección… Inteligencia Legislativa, Observatorio… cada topic debe tener una función clara»).
FABRICA += [
    {"clave": "inteligencia", "nombre": "Inteligencia Legislativa",
     "descripcion": "Alertas sobre las normas que citan los documentos de la entidad (derogadas, suspendidas o cambiadas) y "
                    "las novedades que importan (lo publica el sistema)."},
    {"clave": "tareas", "nombre": "Tareas del equipo",
     "descripcion": "Cada tarea que se asigna a alguien del equipo, con su responsable y su plazo (lo publica el sistema)."},
    {"clave": "observatorio", "nombre": "Observatorio",
     "descripcion": "Los datos del Observatorio cuando se actualizan: presupuesto, ejecución e indicadores, con su gráfico "
                    "(lo publica el sistema)."},
]
# LA ESTRUCTURA COMPLETA (2026-11-09, Edison, con los 36 temas del grupo de la entidad: «adoptar lo que existe y actualizar
# el nombre y los íconos, para no lidiar con fusionar… temas especializados y completos para todos los módulos»). Cada
# tema tiene una función y una sola; los del grupo real se ADOPTAN con `/vincular` (`telegram.py`) y conservan su
# historia. La propuesta y el mapa, en Qillqa `docs/decisiones.md` §La estructura de temas.
FABRICA += [
    # Equipo
    {"clave": "coordinacion", "nombre": "Coordinación del equipo",
     "descripcion": "La coordinación del día a día: quién hace qué, turnos y pedidos rápidos entre el equipo."},
    {"clave": "directorio", "nombre": "Directorio y contactos",
     "descripcion": "Contactos de autoridades, instituciones y del equipo; /contacto busca en el Directorio de Qillqa."},
    {"clave": "qillqa-novedades", "nombre": "Qillqa · Novedades y tutoriales",
     "descripcion": "Lo nuevo de Qillqa en cada actualización y las guías para usarlo (lo publica el sistema)."},
    # Mesa de Partes: lo que llega, por su origen; lo atendido, por cómo se atendió
    {"clave": "recibidos-fisico", "nombre": "Recibidos · En físico",
     "descripcion": "Lo que llegó impreso, confirmado por quien lo registró (lo publica el sistema)."},
    {"clave": "recibidos-congreso", "nombre": "Recibidos · Internos (Congreso)",
     "descripcion": "Lo que envían las dependencias del propio Congreso, por su membrete y su firma: Oficialía Mayor, Mesa "
                    "Directiva, comisiones, despachos y oficinas (lo publica el sistema)."},
    # Desde el 2026-11-23 es «Notificaciones · Plazos» (la clave sigue: su tema de Telegram no cambia; `nombrar_notificaciones`).
    {"clave": "atendidos-agendados", "nombre": "Notificaciones · Plazos",
     "descripcion": "Los recibidos que vencieron sin respuesta, juntos en un resumen por pasada (lo publica el sistema). Lo agendado va a «Agenda»."},
    {"clave": "atendidos-conocimiento", "nombre": "Atendidos · Para conocimiento",
     "descripcion": "Lo recibido que se leyó y se archivó sin respuesta (lo publica el sistema)."},
    # Respuestas a lo que el despacho envió
    {"clave": "respuestas-congreso", "nombre": "Respuestas · Del Congreso",
     "descripcion": "Lo que contestan las oficinas del Congreso a los documentos que les enviamos (lo publica el sistema)."},
    {"clave": "respuestas-externas", "nombre": "Respuestas · De entidades externas",
     "descripcion": "Lo que contestan las entidades de fuera del Congreso a nuestros oficios, mientras el despacho lo atiende (lo publica el sistema)."},
    {"clave": "respuestas-pedidos", "nombre": "Respuestas · Pedidos de información",
     "descripcion": "Las respuestas a nuestros pedidos de información: atiende, atiende en parte, deriva o pide prórroga (lo publica el sistema)."},
    # Agenda
    {"clave": "solicitudes-reunion", "nombre": "Solicitudes de reunión",
     "descripcion": "Quién pide reunirse con el despacho y para qué; lo que se confirma pasa a la Agenda."},
    {"clave": "plazos", "nombre": "Plazos por vencer",
     "descripcion": "Cada mañana, lo que vence hoy y en los próximos días: recibidos y tareas (lo publica el sistema)."},
    # Legislativo
    {"clave": "analisis-pl", "nombre": "Análisis de proposiciones legislativas",
     "descripcion": "Los proyectos que llegan para opinión, firma, adhesión o patrocinio: quién propone, qué pide y para cuándo (lo publica el sistema)."},
    # Inteligencia Legislativa
    {"clave": "normas-del-dia", "nombre": "Inteligencia · Normas del día",
     "descripcion": "Las normas publicadas en El Peruano que tocan al despacho (lo publica el sistema)."},
    {"clave": "congreso-proyectos", "nombre": "Inteligencia · Proyectos en el Congreso",
     "descripcion": "Los proyectos de ley que el despacho sigue, cuando cambian de estado (lo publica el sistema)."},
    {"clave": "cuadernos", "nombre": "Inteligencia · Cuadernos de investigación",
     "descripcion": "Lo que los asesores investigan y anotan en sus cuadernos."},
    # Presupuesto y datos
    {"clave": "analisis-presupuestal", "nombre": "Análisis presupuestal",
     "descripcion": "La ley de presupuesto, su ejecución y lo que el despacho analiza y pide sobre ella."},
    {"clave": "inversion-cui", "nombre": "Inversión pública y CUI",
     "descripcion": "Proyectos de inversión: pedidos de priorización, su CUI y los oficios que se envían por ellos."},
    # Prensa y medios
    {"clave": "noticias-nacionales", "nombre": "Noticias · Nacionales",
     "descripcion": "Lo que dicen los medios nacionales (las notas de Prensa de esa clase las publica el sistema)."},
    {"clave": "noticias-internacionales", "nombre": "Noticias · Internacionales",
     "descripcion": "Lo de afuera que toca al despacho o al país (las notas de Prensa de esa clase las publica el sistema)."},
    {"clave": "prensa-disenos", "nombre": "Prensa · Diseños y piezas gráficas",
     "descripcion": "Publicaciones para redes con la plantilla de la marca, afiches y tarjetas: lo que sale del editor de piezas y del de fotos."},
    {"clave": "prensa-videos", "nombre": "Prensa · Videos editados",
     "descripcion": "Videos terminados, con títulos, música y subtítulos: lo que sale del editor de video."},
    {"clave": "prensa-transmisiones", "nombre": "Prensa · Transmisiones en vivo",
     "descripcion": "Rótulos, pantallas y el aviso de cada transmisión (el kit de transmisiones)."},
    {"clave": "prensa-medios", "nombre": "Prensa · Entrevistas y agenda de medios",
     "descripcion": "Entrevistas pedidas o hechas y la agenda con los medios (lo publica el sistema)."},
    {"clave": "fotos-oficiales", "nombre": "Fotos y videos · Oficiales",
     "descripcion": "El material escogido para publicar."},
    # Herramientas: se manda un archivo o un enlace con una orden y el bot devuelve el resultado en el mismo tema
    {"clave": "herramientas-pdf", "nombre": "Tools · PDF",
     "descripcion": "Unir, dividir, comprimir, pasar a texto (OCR) y convertir Word, Excel o imágenes a PDF."},
    {"clave": "herramientas-descargas", "nombre": "Tools · Descargar video y audio",
     "descripcion": "Se pega el enlace de Facebook, YouTube o TikTok y vuelve el archivo."},
    {"clave": "herramientas-transcribir", "nombre": "Tools · Transcribir",
     "descripcion": "Audio o video a texto: entrevistas, sesiones y reuniones."},
    {"clave": "herramientas-imagenes", "nombre": "Tools · Imágenes",
     "descripcion": "Convertir, comprimir y ajustar imágenes a las medidas de las redes."},
    {"clave": "consultas", "nombre": "Consultas rápidas",
     "descripcion": "Las órdenes de consulta del bot (/pendientes, /hoy, /mistareas…), fuera de los demás temas."},
]
# Los temas que ya existían, con su nombre en la estructura (solo si conservan el nombre de fábrica o del tablero: lo que
# alguien renombró, se respeta) y su sección nueva. {clave: ((nombres viejos), nombre, descripción o "", sección o "")}.
ESTRUCTURA = {
    "recibidos": (("Recibidos por atender", "Mesa de Partes", "Recibidos"), "Recibidos · Nacional",
                  "Lo que llega de entidades, organizaciones, empresas y personas de fuera de la región y espera respuesta (lo "
                  "publica el sistema).", ""),
    "recibidos-atendidos": (("Recibidos atendidos",), "Atendidos · Respondidos con documento",
                            "Lo recibido que el despacho respondió, con su documento (lo publica el sistema).", ""),
    "borradores": (("En revisión", "Borradores y revisión", "Documentos · En revisión"), "Documents · En revisión", "", ""),
    "documentos-listos": (("Por firmar y enviar", "Documentos listos", "Documentos · Por firmar y enviar"), "Documents · Por firmar y enviar", "", ""),
    "documentos-enviados": (("Enviados", "Documentos enviados", "Documentos · Enviados"), "Documents · Enviados", "", ""),
    "seguimiento": (("En seguimiento", "Seguimiento de documentos", "Documentos · En seguimiento"), "Documents · En seguimiento", "", ""),
    "comisiones": (("Comisiones",), "Comisiones · General", "Citaciones y sesiones de las comisiones que no tienen tema propio (lo publica el sistema).", ""),
    "proyectos": (("Proyectos de ley",), "Proyectos de ley · Del despacho",
                  "Los proyectos que redacta el despacho: cada parte aprobada u observada (lo publica el sistema).", ""),
    "inteligencia": (("Inteligencia Legislativa",), "Inteligencia · Alertas normativas", "", "Inteligencia Legislativa"),
    "observatorio": (("Observatorio",), "Observatorio", "", "Presupuesto y datos"),
    "atencion": (("Atención ciudadana",), "Atención ciudadana y acceso a la información",
                 "Pedidos de la ciudadanía y de acceso a la información pública.", ""),
    "denuncias": (("Denuncias",), "Denuncias y fiscalización", "", ""),
    "noticias": (("Noticias",), "Noticias · Locales y regionales",
                 "Lo que dicen los medios de la región (las notas de Prensa de esa clase las publica el sistema).", ""),
    "prensa": (("Prensa",), "Prensa · Notas y comunicados", "Notas de prensa y comunicados oficiales de la entidad (lo publica el sistema).", ""),
    "fotos": (("Fotos y videos",), "Fotos y videos · Del equipo", "Registro de las actividades; desde aquí se guardan en la Mediateca.", ""),
}
# Los cuatro temas de lo que llega, con el nombre del reparto por quién envía (2026-11-11, Edison: «la elección de tema hay
# que reforzarla bien, no podemos confundirnos»; contrato en Qillqa, prompt 13 y `punku/entradas.py::tema_chat`): las
# claves no cambian, solo el nombre visible. {clave: (nombres viejos de fábrica)}; el nombre y la descripción nuevos son
# los de `FABRICA`, `ESTRUCTURA` y `temas_propios`. Lo aplica una vez `nombrar_recibidos` (lo renombrado a mano se respeta).
NOMBRES_RECIBIDOS = {
    "recibidos": ("Recibidos · Entidades nacionales",),
    "recibidos-congreso": ("Recibidos · Congreso",),
    "recibidos-fisico": ("Recibidos · Documentos en físico",),
    "recibidos-region": ("Recibidos · Región",),
}
# El tema de los vencidos (2026-11-23, Edison: «los vencidos tapaban lo importante en Recibidos»; lo agendado, solo en
# «Agenda»): «Atendidos · Agendados» se vuelve «Notificaciones · Plazos». {clave: (nombres viejos de fábrica)}; el nombre y la
# descripción nuevos, los de `FABRICA`. Lo aplica una vez `nombrar_notificaciones` (lo renombrado a mano se respeta).
NOMBRES_NOTIFICACIONES = {"atendidos-agendados": ("Atendidos · Agendados",)}
# Nombre y descripción del tablero (los temas que ya existían: solo si conservan el nombre de fábrica).
TABLERO = {
    "recibidos": ("Mesa de Partes", "Recibidos por atender",
                  "Lo que llega a Mesa de Partes y espera respuesta: un aviso por documento, con su responsable y su plazo; al "
                  "responderlo pasa a «Recibidos atendidos» (lo publica el sistema)."),
    "borradores": ("Borradores y revisión", "En revisión",
                   "Lo que pasa a revisión u observado (lo publica el sistema); al aprobarse pasa a «Por firmar y enviar». "
                   "También los borradores que se comentan entre todos."),
    "documentos-listos": ("Documentos listos", "Por firmar y enviar",
                          "Lo numerado que espera la firma y lo firmado que espera salir; al enviarse pasa a «Enviados» (lo publica el sistema)."),
    "documentos-enviados": ("Documentos enviados", "Enviados",
                            "Lo que salió de la entidad y espera respuesta; con la primera actuación pasa a «En seguimiento» (lo publica el sistema)."),
    "seguimiento": ("Seguimiento de documentos", "En seguimiento",
                    "Lo enviado con actuaciones o con el estado del trámite: un aviso por documento, siempre el último (lo publica el sistema)."),
}
# Los temas que se ARCHIVAN en el tablero (su lugar lo toma otro): «Documentos» → «Por firmar y enviar».
ARCHIVADOS_TABLERO = ("documentos",)
# Un aviso vivo por cosa (documento, recibido, evento) en cada FLUJO: al publicarse el nuevo, el anterior de la misma
# entidad en cualquier tema del flujo se retira (aquí y en Telegram). En `UN_SOLO_AVISO` queda solo el último del tema.
# «atendidos-agendados» salió del flujo de recibidos el 2026-11-23: es «Notificaciones · Plazos» y su resumen no reemplaza el
# aviso de llegada de ningún recibido.
FLUJOS = {
    "recibidos": ("recibidos", "recibidos-region", "recibidos-fisico", "recibidos-congreso", "recibidos-atendidos",
                  "atendidos-conocimiento", "respuestas-congreso", "respuestas-externas", "respuestas-pedidos"),
    "documentos": ("borradores", "documentos", "documentos-listos", "documentos-enviados", "seguimiento"),
    "agenda": ("agenda",),
    # La solicitud por confirmar que se mueve de fecha (2026-11-24): queda solo la de la fecha nueva.
    "solicitudes": ("solicitudes-reunion",),
    "pleno": ("pleno",),
    "comisiones": ("comisiones",),
    "tareas": ("tareas",),
    # Las actividades de la Agenda de tipo «Semana de representación» van a su tema (2026-12-11): un aviso vivo por
    # actividad, como en «Agenda». Solo ellas: ver `FLUJO_SOLO_DE`.
    "representacion": ("representacion",),
}
FLUJO_DE = {clave: flujo for flujo, claves in FLUJOS.items() for clave in claves}
# Un flujo que comparte su tema con avisos que NO son de un aviso vivo por cosa: solo las entidades de este prefijo
# entran en él. En «Semana de representación», los pedidos derivados y el informe llevan todos la entidad de la semana
# («sr:7»): cada uno es un aviso distinto y ninguno reemplaza a otro; la actividad de la Agenda («evento:9») sí.
FLUJO_SOLO_DE = {"representacion": "evento:"}


def en_flujo(clave: str, entidad: str) -> str:
    """El flujo de un aviso vivo por cosa al que pertenece esa entidad en ese tema, o "" (pura)."""
    flujo = FLUJO_DE.get(clave, "")
    return flujo if flujo and (entidad or "").startswith(FLUJO_SOLO_DE.get(flujo, "")) else ""
UN_SOLO_AVISO = ("programacion",)
# El orden de cada sección: el del flujo (la web lo sigue; lo demás, después, por actividad).
ORDEN_TEMAS = ("general", "coordinacion", "directorio", "qillqa-novedades",
               "recibidos", "recibidos-region", "recibidos-fisico", "recibidos-congreso", "recibidos-atendidos", "atendidos-agendados",
               "atendidos-conocimiento",
               "borradores", "documentos-listos", "documentos-enviados", "seguimiento", "respuestas-congreso", "respuestas-externas",
               "respuestas-pedidos", "documentos",
               "programacion", "agenda", "solicitudes-reunion", "reuniones", "tareas", "plazos",
               "pleno", "comisiones", "proyectos", "analisis-pl", "bancada", "grupo-parlamentario",
               "inteligencia", "normas-del-dia", "congreso-proyectos", "cuadernos",
               "analisis-presupuestal", "inversion-cui", "observatorio",
               "representacion", "atencion", "denuncias",
               "noticias", "noticias-nacionales", "noticias-internacionales", "prensa", "prensa-disenos", "prensa-videos",
               "prensa-transmisiones", "prensa-medios", "fotos-oficiales", "fotos", "radio",
               "herramientas-pdf", "herramientas-descargas", "herramientas-transcribir", "herramientas-imagenes", "consultas")
# Temas PROPIOS de la entidad (2026-10-18, Edison: «crear los temas propios de la entidad: la bancada, el
# grupo parlamentario, el programa de radio y Denuncias»). El lugar es genérico; el NOMBRE con que el
# despacho los llama llega del .env (NOMBRE_BANCADA, NOMBRE_GRUPO_PARLAMENTARIO, NOMBRE_PROGRAMA_RADIO):
# nada de la entidad en el código (D13). Se siembran una vez, por clave; después se renombran en la web.


def nombre_region() -> str:
    """«Recibidos · Región Ayacucho»: el nombre del tema de la región, con el departamento del .env (DEPARTAMENTO_DESPACHO)."""
    return "Recibidos · Región " + config.departamento_despacho if config.departamento_despacho else "Recibidos · Región"


def temas_propios() -> list[dict]:
    return [
        {"clave": "bancada", "nombre": config.nombre_bancada or "Bancada",
         "descripcion": "La bancada: acuerdos, posiciones, votaciones y comunicados que se coordinan."},
        {"clave": "grupo-parlamentario", "nombre": config.nombre_grupo_parlamentario or "Grupo parlamentario",
         "descripcion": "El grupo parlamentario: convocatorias, agenda, vocerías y decisiones del grupo."},
        {"clave": "radio", "nombre": config.nombre_programa_radio or "Programa de radio",
         "descripcion": "El programa de radio: temas de la semana, invitados, guion y transmisión."},
        {"clave": "recibidos-region", "nombre": nombre_region(),
         "descripcion": "Lo que envía quien tiene su sede en la región y espera respuesta (lo publica el sistema)."},
        {"clave": "denuncias", "nombre": "Denuncias",
         "descripcion": "Denuncias de la ciudadanía: cada caso, sus pruebas y lo que se hace (fiscalización, oficios)."},
    ]
# Sección de la lista de cada tema de fábrica (`canales.categoria`). Lo que crea quien administra elige
# la suya; un tema sin sección va a «Otros temas». `mesa-de-partes` por si el canal cambia de clave.
CATEGORIAS = ("Equipo", "Mesa de Partes", "Documentos", "Agenda", "Legislativo", "Inteligencia Legislativa", "Presupuesto y datos",
              "Representación", "Prensa y medios", "Herramientas")
CATEGORIA_FABRICA = {
    "general": "Equipo", "atencion": "Representación", "representacion": "Representación",
    # Lo que llega, en su sección (2026-11-09): «Mesa de Partes»; «Documentos» queda para lo que sale.
    "recibidos": "Mesa de Partes", "mesa-de-partes": "Mesa de Partes", "recibidos-atendidos": "Mesa de Partes",
    "documentos": "Documentos", "documentos-listos": "Documentos",
    "documentos-enviados": "Documentos", "seguimiento": "Documentos", "borradores": "Documentos",
    "agenda": "Agenda", "programacion": "Agenda", "reuniones": "Agenda",
    "proyectos": "Legislativo", "pleno": "Legislativo", "comisiones": "Legislativo",
    "prensa": "Prensa y medios", "noticias": "Prensa y medios", "fotos": "Prensa y medios",
    "bancada": "Legislativo", "grupo-parlamentario": "Legislativo", "radio": "Prensa y medios", "denuncias": "Representación",
    "inteligencia": "Inteligencia Legislativa", "observatorio": "Presupuesto y datos", "tareas": "Agenda",
    "coordinacion": "Equipo", "directorio": "Equipo", "qillqa-novedades": "Equipo",
    "recibidos-region": "Mesa de Partes", "recibidos-fisico": "Mesa de Partes", "recibidos-congreso": "Mesa de Partes",
    "atendidos-agendados": "Mesa de Partes", "atendidos-conocimiento": "Mesa de Partes",
    "respuestas-congreso": "Documentos", "respuestas-externas": "Documentos", "respuestas-pedidos": "Documentos",
    "solicitudes-reunion": "Agenda", "plazos": "Agenda", "analisis-pl": "Legislativo",
    "normas-del-dia": "Inteligencia Legislativa", "congreso-proyectos": "Inteligencia Legislativa", "cuadernos": "Inteligencia Legislativa",
    "analisis-presupuestal": "Presupuesto y datos", "inversion-cui": "Presupuesto y datos",
    "noticias-nacionales": "Prensa y medios", "noticias-internacionales": "Prensa y medios", "prensa-disenos": "Prensa y medios",
    "prensa-videos": "Prensa y medios", "prensa-transmisiones": "Prensa y medios", "prensa-medios": "Prensa y medios",
    "fotos-oficiales": "Prensa y medios",
    "herramientas-pdf": "Herramientas", "herramientas-descargas": "Herramientas", "herramientas-transcribir": "Herramientas",
    "herramientas-imagenes": "Herramientas", "consultas": "Herramientas",
}
EMOJIS = ("👍", "❤️", "👏", "✅", "👀", "😂", "🙏", "⚠️")


def slug(texto: str) -> str:
    """«Comisión de Educación, Cultura y Deporte» → `educacion-cultura-y-deporte`. Minúsculas sin tildes ni signos,
    con la misma regla que `entradas.normalizar` de Mesa de Partes (aquí, una copia: el chat no la importa)."""
    import unicodedata

    t = unicodedata.normalize("NFKD", (texto or "").replace("º", "°")).encode("ascii", "ignore").decode().lower()
    n = re.sub(r"^comision de ", "", re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", t)).strip()).strip()
    return re.sub(r"[^a-z0-9ñ]+", "-", n).strip("-")[:60]


# --- puras -----------------------------------------------------------------------------------


def menciones(texto: str, usuarios_validos: set[str]) -> list[str]:
    vistos: list[str] = []
    for m in _MENCION.finditer(texto or ""):
        u = m.group(1).lower().rstrip(".")
        if u in usuarios_validos and u not in vistos:
            vistos.append(u)
    return vistos


# El chat de uno mismo (2026-10-19, Edison: «un chat personal donde guarde información, como en
# Telegram o WhatsApp»): un directo cuyas dos puntas son la misma persona.
NOTAS_PROPIAS = "Mis notas"


def clave_directo(a: int, b: int) -> str:
    x, y = sorted((int(a), int(b)))
    return f"u:{x}-u:{y}"


def entidad_valida(entidad: str) -> bool:
    return bool(_ENTIDAD.match(entidad or ""))


def puede_leer(canal: Canal, usuario: Usuario, es_miembro: bool) -> bool:
    if usuario.rol == "invitado" or canal.archivado and not es_miembro and usuario.rol != "administrador":
        return False
    if canal.clase == "tema" and canal.visibilidad == "equipo":
        return True
    return es_miembro or (canal.clase == "tema" and usuario.rol == "administrador")


def puede_escribir(canal: Canal, usuario: Usuario, es_miembro: bool) -> bool:
    return puede_leer(canal, usuario, es_miembro) and not canal.archivado


async def nombres_vigentes(claves: set[str]) -> dict[str, str]:
    """El nombre legible y vigente de lo vinculado («doc:12» → «Oficio N° 0012-… — Asunto»), por «etiquetas.v1»
    del anfitrión (Rimay R1); lo que no se resuelve no aparece y se muestra la clave."""
    from tiqsi.modulo import opcional

    etiquetas = opcional("etiquetas.v1")
    return await etiquetas.de(set(claves)) if etiquetas is not None and claves else {}


async def cortas_vigentes(claves: set[str]) -> dict[str, str]:
    """El código vigente de lo vinculado («pl:3» → su código), por «etiquetas.v1».cortas_de; {} si no está."""
    from tiqsi.modulo import opcional

    etiquetas = opcional("etiquetas.v1")
    if etiquetas is None or not claves or not hasattr(etiquetas, "cortas_de"):
        return {}
    return await etiquetas.cortas_de(set(claves))


def nombre_de_proyecto(nombre: str, corta: str, larga: str) -> str:
    """El nombre que el chat muestra del canal de un proyecto de ley (2026-11-12, «Todo vinculado, lo que falta»). Se creó
    como «<código> · <título>» (`Proyecto.tsx`) y quedaba copiado; si sigue siendo ese (su código o su título de entonces
    es aún el de hoy), se muestra con los VIGENTES: el número oficial que llegó, el título corregido. Otro nombre (lo
    renombró una persona) queda. `corta` y `larga`: «etiquetas.v1» del `pl:N` («<código>» y «<código> — <título>», o el
    título solo si no tiene código). Pura."""
    if " · " not in (nombre or "") or not larga:
        return nombre
    codigo_viejo, titulo_viejo = (x.strip() for x in nombre.split(" · ", 1))
    codigo = corta if corta and larga.startswith(f"{corta} — ") else ""
    titulo = larga[len(codigo) + 3:] if codigo else larga
    if titulo_viejo and titulo and (titulo_viejo.startswith(titulo) or titulo.startswith(titulo_viejo)):
        titulo = titulo_viejo if len(titulo_viejo) > len(titulo) else titulo   # el título de entonces, si «larga» lo corta
    elif codigo_viejo != codigo:
        return nombre   # ni el código ni el título son los de hoy: no se sabe si es el de entonces
    return (f"{codigo} · {titulo}" if codigo else titulo)[:120]


async def vigentes_seguro(claves: set[str]) -> dict[str, str]:
    """`nombres_vigentes` para lo que se difunde en vivo (2026-11-12, «Todo vinculado, lo que falta»): un mensaje nuevo o
    puesto al día lleva su `entidad_etiqueta` como la lista, y la web no se queda con la vieja. Si el anfitrión no responde,
    se anota y el mensaje sale sin ella (la web muestra la clave)."""
    claves = {c for c in claves if c}
    if not claves:
        return {}
    try:
        return await nombres_vigentes(claves)
    except Exception:  # noqa: BLE001
        log.warning("No se pudieron nombrar %s para el mensaje en vivo.", sorted(claves)[:5], exc_info=True)
        return {}


def tarjeta_anuncio(texto: str) -> dict:
    """La tarjeta del anuncio corto que el chat escribe cuando alguien crea una tarea o agenda una actividad
    («Tarea creada: Revisar · vence lun 14/10 · Ana»); {} si el texto no es un anuncio. La de los avisos de un
    evento la compone Qillqa (servicios/avisos_chat.py, «redaccion.v1»); esta es la misma regla para el anuncio."""
    for prefijo, que, icono in (("Tarea creada: ", "Tarea creada", "tarea"), ("Actividad agendada: ", "Actividad agendada", "agenda")):
        if (texto or "").startswith(prefijo):
            partes = texto[len(prefijo):].split(" · ")
            return {"que": que, "icono": icono, "titulo": partes[0].strip(), "detalle": "", "meta": [x.strip() for x in partes[1:] if x.strip()]}
    return {}


# --- canales ---------------------------------------------------------------------------------


async def miembro_de(sesion: AsyncSession, canal_id: int, usuario_id: int) -> CanalMiembro | None:
    return (await sesion.execute(select(CanalMiembro).where(CanalMiembro.canal_id == canal_id, CanalMiembro.usuario_id == usuario_id))).scalar_one_or_none()


async def unir(sesion: AsyncSession, canal: Canal, usuario_id: int, papel: str = "miembro") -> CanalMiembro:
    m = await miembro_de(sesion, canal.id, usuario_id)
    if m is None:
        m = CanalMiembro(canal_id=canal.id, usuario_id=usuario_id, papel=papel)
        sesion.add(m)
        await sesion.flush()
    return m


async def canal_directo(sesion: AsyncSession, a: int, b: int) -> Canal:
    """El canal directo entre dos personas; se crea la primera vez (idempotente por `clave`)."""
    clave = clave_directo(a, b)
    # Candado por clave hasta el fin de la transacción (2026-10-12): dos pedidos a la vez (dos pestañas, o el
    # efecto de `?directo=` que React dispara dos veces en desarrollo) creaban dos directos con la misma clave.
    await sesion.execute(text("SELECT pg_advisory_xact_lock(hashtext(:k))"), {"k": f"chat:{clave}"})
    # Si ya hay duplicados de antes, manda el más antiguo (scalar_one_or_none fallaría con dos).
    c = (await sesion.execute(
        select(Canal).where(Canal.clase == "directo", Canal.clave == clave).order_by(Canal.id).limit(1)
    )).scalar_one_or_none()
    if c is None:
        c = Canal(clase="directo", nombre="", visibilidad="privado", clave=clave, creado_por=a)
        sesion.add(c)
        await sesion.flush()
        await unir(sesion, c, a)
        await unir(sesion, c, b)
    return c


async def canal_por_clave(sesion: AsyncSession, clave: str) -> Canal | None:
    return (await sesion.execute(select(Canal).where(Canal.clase == "tema", Canal.clave == clave))).scalar_one_or_none()


async def canal_de_entidad(sesion: AsyncSession, entidad: str, nombre: str, usuario_id: int | None, padre_clave: str = "") -> Canal:
    """El canal temático de una entidad (`pl:3`, `sr:2`, `comision:educacion`); se crea al primer uso."""
    c = (await sesion.execute(select(Canal).where(Canal.clase == "tema", Canal.entidad == entidad))).scalar_one_or_none()
    if c is None:
        padre = await canal_por_clave(sesion, padre_clave) if padre_clave else None
        c = Canal(clase="tema", nombre=nombre[:120], entidad=entidad, visibilidad="equipo", padre_id=padre.id if padre else None, creado_por=usuario_id)
        sesion.add(c)
        await sesion.flush()
    return c


async def sembrar_fabrica(sesion: AsyncSession) -> int:
    fila = await sesion.get(AjusteRimay, "chat_canales_fabrica")
    hechas = set((fila.valor or {}).get("claves", [])) if fila else set()
    nuevos = 0
    recien: set[str] = set()
    for c in FABRICA + temas_propios():
        if c["clave"] in hechas:
            continue
        sesion.add(Canal(clase="tema", visibilidad="equipo", categoria=CATEGORIA_FABRICA.get(c["clave"], ""), **c))
        hechas.add(c["clave"])
        recien.add(c["clave"])
        nuevos += 1
    # Secciones (2026-10-13): los temas de fábrica ya sembrados toman la suya si aún no tienen.
    for clave, cat in CATEGORIA_FABRICA.items():
        await sesion.execute(update(Canal).where(Canal.clase == "tema", Canal.clave == clave, Canal.categoria == "").values(categoria=cat))
    await _ordenar_temas_viejos(sesion, recien)
    await reorganizar_temas(sesion)
    await aplicar_estructura(sesion)
    await nombrar_recibidos(sesion)
    await nombrar_notificaciones(sesion)
    if "denuncias" in recien:
        await sesion.execute(update(Canal).where(Canal.clase == "tema", Canal.clave == "atencion",
                                                 Canal.descripcion == "Pedidos de la ciudadanía, denuncias y acceso a la información pública.")
                             .values(descripcion="Pedidos de la ciudadanía y acceso a la información pública (las denuncias, en su tema)."))
    # Un canal por comisión (2026-10-12, fase 9.2), bajo el tema «Comisiones»; el catálogo es el de Qillqa
    # («catalogos.v1», Rimay R3): sin él, ninguno.
    from tiqsi.modulo import opcional

    catalogos = opcional("catalogos.v1")
    COMISIONES = list(catalogos.comisiones()) if catalogos is not None else []
    if "comisiones" in hechas:
        await sesion.flush()
        padre = await canal_por_clave(sesion, "comisiones")
        for nombre in COMISIONES:
            clave = f"comision:{slug(nombre)}"
            if clave in hechas:
                continue
            sesion.add(Canal(clase="tema", visibilidad="equipo", nombre=nombre.replace("Comisión de ", ""), entidad=clave,
                             clave=clave, padre_id=padre.id if padre else None, descripcion=nombre))
            hechas.add(clave)
            nuevos += 1
    if nuevos:
        if fila:
            fila.valor = {"claves": sorted(hechas)}
        else:
            sesion.add(AjusteRimay(clave="chat_canales_fabrica", valor={"claves": sorted(hechas)}))
        log.info("Canales de fábrica sembrados: %s", nuevos)
    await sesion.commit()
    return nuevos


async def _ordenar_temas_viejos(sesion: AsyncSession, recien: set[str]) -> None:
    """Una sola vez, al sembrar los temas nuevos (2026-10-13): la descripción del tema «Documentos» dice que lo firmado
    y lo enviado van a sus temas. Lo de las REGLAS (apagar o acotar las de fábrica) es de Qillqa: le llega por la
    bandeja como «conversaciones.temas_nuevos» (servicios/avisos_chat.py, Rimay R2)."""
    if "documentos-listos" in recien or "documentos-enviados" in recien:
        await sesion.execute(update(Canal).where(Canal.clase == "tema", Canal.clave == "documentos",
                                                 Canal.descripcion == "Oficios numerados, firmados y enviados (lo publica el sistema).")
                             .values(descripcion="Cada documento numerado (lo publica el sistema); lo firmado y lo enviado, en sus temas."))
    if recien:
        await guardar(sesion, BANDEJA, "conversaciones.temas_nuevos", {"claves": sorted(recien)}, origen="chat")


async def reorganizar_temas(sesion: AsyncSession) -> dict:
    """UNA VEZ (2026-11-09, ajuste `chat_tablero`): los temas de documentos como un tablero (`TABLERO`): nombres y
    descripciones nuevos (si conservan el de fábrica), «recibidos» a la sección «Mesa de Partes», «Documentos»
    archivado; y la LIMPIEZA de lo viejo: en cada flujo queda solo el último aviso del sistema de cada entidad, y en la
    programación solo el último. Lo retirado se anota (ids) en el ajuste para poder deshacerlo
    (`UPDATE mensajes SET eliminado_en = NULL WHERE id = ANY(…)`). A Qillqa le avisa por la bandeja
    («conversaciones.temas_nuevos» con `tablero`), que mueve sus reglas. → {renombrados, archivados, retirados}."""
    fila = await sesion.get(AjusteRimay, "chat_tablero")
    if fila is not None:
        return {}
    renombrados = archivados = 0
    for clave, (viejo, nuevo, descripcion) in TABLERO.items():
        r = await sesion.execute(update(Canal).where(Canal.clase == "tema", Canal.clave == clave, Canal.nombre == viejo)
                                 .values(nombre=nuevo, descripcion=descripcion))
        renombrados += r.rowcount or 0
    await sesion.execute(update(Canal).where(Canal.clase == "tema", Canal.clave.in_(("recibidos", "recibidos-atendidos")),
                                             Canal.categoria == "Documentos").values(categoria="Mesa de Partes"))
    for clave in ARCHIVADOS_TABLERO:
        r = await sesion.execute(update(Canal).where(Canal.clase == "tema", Canal.clave == clave, Canal.archivado.is_(False))
                                 .values(archivado=True))
        archivados += r.rowcount or 0
    retirados = await _limpiar_tablero(sesion)
    sesion.add(AjusteRimay(clave="chat_tablero", valor={"renombrados": renombrados, "archivados": archivados, "retirados": retirados,
                                                        "en": datetime.now(timezone.utc).isoformat()}))
    await guardar(sesion, BANDEJA, "conversaciones.temas_nuevos", {"claves": ["recibidos-atendidos"], "tablero": True}, origen="chat")
    log.info("Temas en tablero: %s renombrados, %s archivados, %s avisos viejos retirados.", renombrados, archivados, len(retirados))
    return {"renombrados": renombrados, "archivados": archivados, "retirados": retirados}


async def aplicar_estructura(sesion: AsyncSession) -> dict:
    """UNA VEZ (2026-11-09, ajuste `chat_estructura`): los temas que ya existían toman su nombre, su descripción y su
    sección de la estructura completa (`ESTRUCTURA`), solo si conservan un nombre de fábrica; lo que alguien renombró, se
    respeta. Lo cambiado se anota en el ajuste ({clave: [nombre de antes, sección de antes]}) para poder deshacerlo."""
    if await sesion.get(AjusteRimay, "chat_estructura") is not None:
        return {}
    antes: dict[str, list[str]] = {}
    for clave, (viejos, nombre, descripcion, seccion) in ESTRUCTURA.items():
        c = (await sesion.execute(select(Canal).where(Canal.clase == "tema", Canal.clave == clave))).scalar_one_or_none()
        if c is None or c.nombre not in viejos:
            continue
        antes[clave] = [c.nombre, c.categoria or ""]
        c.nombre = nombre
        if descripcion:
            c.descripcion = descripcion
        if seccion:
            c.categoria = seccion
    sesion.add(AjusteRimay(clave="chat_estructura", valor={"antes": antes, "en": datetime.now(timezone.utc).isoformat()}))
    await sesion.commit()
    log.info("Estructura de temas: %s temas con su nombre nuevo.", len(antes))
    return antes


def nombres_de_recibidos() -> dict[str, tuple[str, str]]:
    """{clave: (nombre, descripción)} de los cuatro temas de lo que llega, como los deja la estructura vigente (pura)."""
    de_fabrica = {t["clave"]: (t["nombre"], t["descripcion"]) for t in FABRICA + temas_propios()}
    salida = {clave: de_fabrica[clave] for clave in NOMBRES_RECIBIDOS if clave in de_fabrica}
    _viejos, nombre, descripcion, _seccion = ESTRUCTURA["recibidos"]
    salida["recibidos"] = (nombre, descripcion)
    return salida


async def nombrar_recibidos(sesion: AsyncSession) -> dict:
    """UNA VEZ (2026-11-11, ajuste `chat_nombres_recibidos`): los cuatro temas de lo que llega toman su nombre nuevo
    («Recibidos · Nacional», «Recibidos · Internos (Congreso)», «Recibidos · En físico», «Recibidos · Región <dep.>»), solo
    si conservan un nombre de fábrica (`NOMBRES_RECIBIDOS`); lo que alguien renombró, se respeta. Telegram toma el nombre en
    la próxima puesta al día de los temas. Lo cambiado se anota ({clave: [nombre de antes, descripción de antes]})."""
    if await sesion.get(AjusteRimay, "chat_nombres_recibidos") is not None:
        return {}
    nuevos = nombres_de_recibidos()
    antes: dict[str, list[str]] = {}
    for clave, viejos in NOMBRES_RECIBIDOS.items():
        nombre, descripcion = nuevos.get(clave, ("", ""))
        c = (await sesion.execute(select(Canal).where(Canal.clase == "tema", Canal.clave == clave))).scalar_one_or_none()
        if c is None or not nombre or c.nombre == nombre or c.nombre not in viejos:
            continue
        antes[clave] = [c.nombre, c.descripcion or ""]
        c.nombre, c.descripcion = nombre, descripcion
    sesion.add(AjusteRimay(clave="chat_nombres_recibidos", valor={"antes": antes, "en": datetime.now(timezone.utc).isoformat()}))
    await sesion.commit()
    log.info("Temas de recibidos: %s con su nombre nuevo.", len(antes))
    return antes


async def nombrar_notificaciones(sesion: AsyncSession) -> dict:
    """UNA VEZ (2026-11-23, ajuste `chat_notificaciones_plazos`): «Atendidos · Agendados» toma su nombre nuevo, «Notificaciones ·
    Plazos», y su descripción, solo si conserva el de fábrica (`NOMBRES_NOTIFICACIONES`). Telegram toma el nombre en la próxima
    puesta al día de los temas (`telegram.sincronizar_temas`, al arrancar, por `editForumTopic`): sus mensajes viejos quedan
    en el tema. Lo cambiado se anota ({clave: [nombre de antes, descripción de antes]})."""
    if await sesion.get(AjusteRimay, "chat_notificaciones_plazos") is not None:
        return {}
    nuevos = {c["clave"]: (c["nombre"], c["descripcion"]) for c in FABRICA if c["clave"] in NOMBRES_NOTIFICACIONES}
    antes: dict[str, list[str]] = {}
    for clave, viejos in NOMBRES_NOTIFICACIONES.items():
        nombre, descripcion = nuevos.get(clave, ("", ""))
        c = (await sesion.execute(select(Canal).where(Canal.clase == "tema", Canal.clave == clave))).scalar_one_or_none()
        if c is None or not nombre or c.nombre == nombre or c.nombre not in viejos:
            continue
        antes[clave] = [c.nombre, c.descripcion or ""]
        c.nombre, c.descripcion = nombre, descripcion
    sesion.add(AjusteRimay(clave="chat_notificaciones_plazos", valor={"antes": antes, "en": datetime.now(timezone.utc).isoformat()}))
    await sesion.commit()
    log.info("Tema de los plazos: %s con su nombre nuevo.", len(antes))
    return antes


async def _limpiar_tablero(sesion: AsyncSession) -> list[int]:
    """Los avisos del sistema que sobran en el tablero (lo viejo de cada entidad en su flujo; la programación de otros
    días), marcados como eliminados. Sin commit. → sus ids."""
    canales = {c.id: c.clave for c in (await sesion.execute(select(Canal).where(
        Canal.clase == "tema", Canal.clave.in_(list(FLUJO_DE) + list(UN_SOLO_AVISO))))).scalars()}
    if not canales:
        return []
    filas = (await sesion.execute(select(Mensaje.id, Mensaje.canal_id, Mensaje.entidad).where(
        Mensaje.canal_id.in_(list(canales)), Mensaje.autor_id.is_(None), Mensaje.eliminado_en.is_(None), Mensaje.padre_id.is_(None),
    ).order_by(Mensaje.id.desc()))).all()
    vistos: set[tuple[str, str]] = set()
    sobran: list[int] = []
    for mid, cid, entidad in filas:
        clave = canales[cid]
        if clave in UN_SOLO_AVISO:
            llave = ("solo", clave)
        elif entidad and en_flujo(clave, entidad):
            llave = (FLUJO_DE[clave], entidad)
        else:
            continue
        if llave in vistos:
            sobran.append(mid)
        else:
            vistos.add(llave)
    if sobran:
        await sesion.execute(update(Mensaje).where(Mensaje.id.in_(sobran)).values(eliminado_en=datetime.now(timezone.utc)))
    return sobran


async def avisos_que_reemplaza(sesion: AsyncSession, canal: Canal, entidad: str, nuevo_id: int) -> list[Mensaje]:
    """Los avisos del sistema que el nuevo (`nuevo_id`, en `canal`) deja atrás: los de la misma entidad en los temas
    de su flujo, o, en un tema de un solo aviso, todos los anteriores del tema. Sin hilo (un aviso con respuestas en
    hilo también se retira: el hilo queda con su padre)."""
    if canal.clave in UN_SOLO_AVISO:
        q = select(Mensaje).where(Mensaje.canal_id == canal.id)
    elif entidad and en_flujo(canal.clave, entidad):
        ids = select(Canal.id).where(Canal.clase == "tema", Canal.clave.in_(FLUJOS[FLUJO_DE[canal.clave]]))
        q = select(Mensaje).where(Mensaje.canal_id.in_(ids), Mensaje.entidad == entidad)
    else:
        return []
    q = q.where(Mensaje.autor_id.is_(None), Mensaje.eliminado_en.is_(None), Mensaje.padre_id.is_(None), Mensaje.id != nuevo_id)
    return list((await sesion.execute(q)).scalars())


async def avisos_de_flujo(sesion: AsyncSession, entidad: str, flujo: str) -> list[Mensaje]:
    """Los avisos del sistema vigentes de una entidad en los temas de un flujo (para retirarlos: el documento volvió a
    borrador o se archivó)."""
    if flujo not in FLUJOS or not entidad or not entidad.startswith(FLUJO_SOLO_DE.get(flujo, "")):
        return []
    ids = select(Canal.id).where(Canal.clase == "tema", Canal.clave.in_(FLUJOS[flujo]))
    q = select(Mensaje).where(Mensaje.canal_id.in_(ids), Mensaje.entidad == entidad, Mensaje.autor_id.is_(None),
                              Mensaje.eliminado_en.is_(None), Mensaje.padre_id.is_(None))
    return list((await sesion.execute(q)).scalars())


async def retirar(sesion: AsyncSession, mensajes: list[Mensaje], destino: str = "") -> int:
    """Retira avisos del sistema: eliminados aquí (no se listan; la web los quita en vivo) y, en segundo plano, en
    Telegram (`destino`: el tema al que pasó, para la línea que queda allá si Telegram no deja borrar). Hace commit.

    El retiro en Telegram se anota en la cola durable en la MISMA transacción que el `eliminado_en` (2026-12-16): un
    reinicio de la API justo después dejaba el aviso retirado en Qillqa y su copia vieja, con el PDF anterior, en el grupo
    (el OM-0020 y el OF-0309); ahora `telegram.reanudar_pendientes` lo termina al arrancar."""
    if not mensajes:
        return 0
    ahora = datetime.now(timezone.utc)
    for m in mensajes:
        m.eliminado_en = ahora
    copias = [m for m in mensajes if (m.telegram or {}).get("id")]
    retiros: list[tuple[int, int, dict]] = []
    if copias:
        from rimay import telegram as svc_telegram

        if svc_telegram.activo():
            retiros = await svc_telegram.anotar_retiros(sesion, copias, destino)
    await sesion.commit()
    por_canal: dict[int, list[int]] = {}
    for m in mensajes:
        por_canal.setdefault(m.canal_id, []).append(m.id)
    for cid, ids in por_canal.items():
        c = await sesion.get(Canal, cid)
        if c is None:
            continue
        lectores = await lectores_de(sesion, c)
        for mid in ids:
            difusor.publicar(lectores, {"tipo": "mensaje_eliminado", "canal_id": cid, "mensaje_id": mid, "sistema": True})
    if retiros:
        from rimay import telegram as svc_telegram

        svc_telegram.en_segundo_plano(svc_telegram.retirar_anotados(retiros))
    return len(mensajes)


# --- fusionar dos temas (2026-11-09, Edison: «¿es posible fusionar topics sin eliminar ni perder información?») ------

def puede_fusionar(origen: Canal, destino: Canal) -> str:
    """Por qué NO se pueden fusionar (puro), o "" si se puede: dos temas distintos, abiertos y del mismo alcance; el
    General no se disuelve en otro."""
    if origen.id == destino.id:
        return "Elija otro tema: es el mismo."
    if origen.clase != "tema" or destino.clase != "tema":
        return "Solo se fusionan temas (no grupos ni directos)."
    if origen.archivado or destino.archivado:
        return "Uno de los dos temas está archivado."
    if origen.clave == "general":
        return "El General no se fusiona en otro tema (fusione otro tema en el General)."
    if origen.visibilidad != destino.visibilidad:
        return "Uno es del equipo y el otro privado: no se mezclan."
    return ""


async def fusiones(sesion: AsyncSession) -> dict[str, int]:
    """{id del tema fusionado: id del tema que lo absorbió} (ajuste `chat_fusiones`)."""
    fila = await sesion.get(AjusteRimay, "chat_fusiones")
    return {str(k): int(v) for k, v in ((fila.valor or {}) if fila else {}).items()}


async def destino_vigente(sesion: AsyncSession, canal: Canal | None) -> Canal | None:
    """El tema donde vive hoy lo de `canal`: él mismo o, si se fusionó, el que lo absorbió (siguiendo la cadena)."""
    mapa, vistos = None, set()
    while canal is not None and canal.archivado and canal.id not in vistos:
        vistos.add(canal.id)
        mapa = mapa if mapa is not None else await fusiones(sesion)
        siguiente = mapa.get(str(canal.id))
        if siguiente is None:
            break
        canal = await sesion.get(Canal, siguiente)
    return canal


async def fusionar(sesion: AsyncSession, origen: Canal, destino: Canal, usuario_id: int | None = None) -> dict:
    """Fusiona `origen` en `destino` sin perder nada: sus mensajes (con hilos, archivos, reacciones y encuestas, que
    cuelgan del mensaje) y sus integrantes pasan al destino; el origen queda ARCHIVADO, con una nota de adónde fue, y lo
    que el sistema publicaba en él (sus reglas lo nombran por id o por clave) llega desde ahora al destino
    (`destino_vigente`). Hace commit. → {mensajes, integrantes}."""
    motivo = puede_fusionar(origen, destino)
    if motivo:
        raise ValueError(motivo)
    mensajes = (await sesion.execute(update(Mensaje).where(Mensaje.canal_id == origen.id).values(canal_id=destino.id))).rowcount or 0
    integrantes = (await sesion.execute(text(
        # Todas las columnas obligatorias: en producción `ultimo_recibido_id` es NOT NULL sin valor por omisión (el ensayo
        # sin integrantes no lo vio; la prueba en vivo del 2026-11-09, sí).
        "INSERT INTO canal_miembros (canal_id, usuario_id, papel, ultimo_leido_id, ultimo_recibido_id, silenciado_hasta, unido_en) "
        "SELECT :d, usuario_id, papel, 0, 0, silenciado_hasta, unido_en FROM canal_miembros WHERE canal_id = :o "
        "ON CONFLICT (canal_id, usuario_id) DO NOTHING"), {"o": origen.id, "d": destino.id})).rowcount or 0
    hoy = datetime.now(timezone.utc).astimezone().strftime("%d/%m/%Y")
    origen.descripcion = f"Fusionado en «{destino.nombre}» el {hoy}. " + (origen.descripcion or "")
    origen.archivado = True
    if origen.ultimo_mensaje_en and (destino.ultimo_mensaje_en is None or origen.ultimo_mensaje_en > destino.ultimo_mensaje_en):
        destino.ultimo_mensaje_en = origen.ultimo_mensaje_en
    mapa = await fusiones(sesion)
    mapa[str(origen.id)] = destino.id
    fila = await sesion.get(AjusteRimay, "chat_fusiones")
    if fila:
        fila.valor = mapa
    else:
        sesion.add(AjusteRimay(clave="chat_fusiones", valor=mapa))
    await sesion.commit()
    log.info("Chat: tema «%s» fusionado en «%s» (%s mensajes, %s integrantes nuevos; por %s).", origen.nombre, destino.nombre,
             mensajes, integrantes, usuario_id)
    return {"mensajes": mensajes, "integrantes": integrantes}


async def canales_de(sesion: AsyncSession, usuario: Usuario) -> list[dict]:
    """Los canales que la persona ve, con no leídos y el último mensaje: los temas del equipo
    (aunque no se haya unido) y los grupos y directos de los que es miembro."""
    if usuario.rol == "invitado":
        return []
    miembros = {m.canal_id: m for m in (await sesion.execute(select(CanalMiembro).where(CanalMiembro.usuario_id == usuario.id))).scalars()}
    # Por id (Rimay R3): los que empatan en el último mensaje (los que aún no tienen) salían en el orden físico de la
    # tabla, que cambia con cada actualización y al mudar la base; ahora, siempre el mismo.
    q = select(Canal).where(Canal.archivado.is_(False), or_(
        (Canal.clase == "tema") & (Canal.visibilidad == "equipo"), Canal.id.in_(list(miembros) or [0]),
    )).order_by(Canal.id)
    canales = (await sesion.execute(q)).scalars().all()
    ids = [c.id for c in canales]
    # No leídos: mensajes con id > ultimo_leido_id del miembro (0 si no se ha unido), sin los propios.
    no_leidos: dict[int, int] = {}
    ultimos: dict[int, Mensaje] = {}
    if ids:
        filas = (await sesion.execute(
            select(Mensaje.canal_id, func.count(Mensaje.id)).where(Mensaje.canal_id.in_(ids), Mensaje.eliminado_en.is_(None), Mensaje.padre_id.is_(None),
                                                                 or_(Mensaje.autor_id != usuario.id, Mensaje.autor_id.is_(None)))
            .group_by(Mensaje.canal_id)
        )).all()
        for cid, total in filas:
            leido = miembros[cid].ultimo_leido_id if cid in miembros else 0
            if leido:
                n = (await sesion.execute(select(func.count(Mensaje.id)).where(Mensaje.canal_id == cid, Mensaje.id > leido, Mensaje.eliminado_en.is_(None),
                                                                                   or_(Mensaje.autor_id != usuario.id, Mensaje.autor_id.is_(None))))).scalar_one()
            else:
                n = total
            no_leidos[cid] = int(n)
        sub = select(Mensaje.canal_id, func.max(Mensaje.id).label("mid")).where(Mensaje.canal_id.in_(ids), Mensaje.eliminado_en.is_(None)).group_by(Mensaje.canal_id).subquery()
        for m in (await sesion.execute(select(Mensaje).join(sub, Mensaje.id == sub.c.mid))).scalars():
            ultimos[m.canal_id] = m
    # Nombre del directo: la otra persona.
    otros: dict[int, str] = {}
    directos = [c for c in canales if c.clase == "directo"]
    if directos:
        filas = (await sesion.execute(
            select(CanalMiembro.canal_id, CanalMiembro.usuario_id)
            .where(CanalMiembro.canal_id.in_([c.id for c in directos]), CanalMiembro.usuario_id != usuario.id)
        )).all()
        por_id = {c["id"]: c for c in await cuentas()}
        for cid, uid in filas:
            if uid in por_id:   # como la unión con la cuenta: la que ya no existe no nombra el directo
                otros[cid] = nombre_de(por_id[uid])
    autores = await nombres_usuarios(sesion, {m.autor_id for m in ultimos.values() if m.autor_id})
    # La vista previa de un mensaje sin texto (un adjunto, una nota de voz) o de una encuesta.
    from rimay.modelos import Encuesta

    primeros: dict[int, MensajeArchivo] = {}
    con_encuesta: set[int] = set()
    if ultimos:
        mids = [m.id for m in ultimos.values()]
        sin_texto = [m.id for m in ultimos.values() if not (m.texto or "").strip()]
        if sin_texto:
            for a in (await sesion.execute(select(MensajeArchivo).where(MensajeArchivo.mensaje_id.in_(sin_texto)).order_by(MensajeArchivo.id))).scalars():
                primeros.setdefault(a.mensaje_id, a)
        con_encuesta = set((await sesion.execute(select(Encuesta.mensaje_id).where(Encuesta.mensaje_id.in_(mids)))).scalars().all())
    salida = []
    ahora = datetime.now(timezone.utc)
    vigentes = await nombres_vigentes({c.entidad for c in canales if c.entidad})
    de_proyecto = {c.entidad for c in canales if c.clase == "tema" and (c.entidad or "").startswith("pl:")}
    cortas = await cortas_vigentes(de_proyecto) if de_proyecto else {}
    for c in canales:
        u = ultimos.get(c.id)
        mi = miembros.get(c.id)
        silenciado = bool(mi and mi.silenciado_hasta and mi.silenciado_hasta > ahora)
        salida.append({
            **canal_dict(c), "nombre": otros.get(c.id, c.nombre or NOTAS_PROPIAS) if c.clase == "directo"
            else nombre_de_proyecto(c.nombre, cortas.get(c.entidad, ""), vigentes.get(c.entidad, "")) if c.entidad in de_proyecto
            else c.nombre,
            "miembro": c.id in miembros, "papel": miembros[c.id].papel if c.id in miembros else "",
            "silenciado": silenciado, "silenciado_hasta": mi.silenciado_hasta.isoformat() if silenciado else None,
            "no_leidos": no_leidos.get(c.id, 0), "entidad_etiqueta": vigentes.get(c.entidad, ""),
            "ultimo": {"id": u.id, "autor_id": u.autor_id, "texto": vista_previa(u.texto, primeros[u.id].nombre if u.id in primeros else "", u.id in con_encuesta)[:120], "autor": autores.get(u.autor_id or 0, "Sistema") if u.autor_id else ((u.tarjeta or {}).get("firma") or "Sistema"), "creado_en": u.creado_en.isoformat()} if u else None,
        })
    salida.sort(key=lambda x: (x["ultimo"]["creado_en"] if x["ultimo"] else ""), reverse=True)
    return salida


_NEGRITA = re.compile(r"(^|[^\w*])\*(?=\S)([^*\n]*?\S)\*(?![\w*])")
_CURSIVA = re.compile(r"(^|[^\w_])_(?=\S)([^_\n]*?\S)_(?![\w_])")


def texto_llano(texto: str) -> str:
    """El texto en una línea, sin los asteriscos de la *negrita* ni los guiones de la _cursiva_ (lista de chats y avisos push): los
    saltos de un mensaje escrito como en Telegram pasan a « · »."""
    t = _CURSIVA.sub(r"\1\2", _NEGRITA.sub(r"\1\2", texto or ""))
    return " · ".join(x.strip() for x in t.splitlines() if x.strip())


def vista_previa(texto: str, archivo: str = "", encuesta: bool = False) -> str:
    """La línea de la lista de chats: «Encuesta: ¿Qué día?», «Nota de voz», el nombre del
    archivo si el mensaje solo trae un adjunto, o el texto."""
    if encuesta:
        return f"Encuesta: {texto}"
    if (texto or "").strip():
        return texto_llano(texto)
    if archivo:
        return "Nota de voz" if es_nota_de_voz(archivo) else archivo
    return ""


def canal_dict(c: Canal) -> dict:
    return {"id": c.id, "clase": c.clase, "nombre": c.nombre, "descripcion": c.descripcion, "entidad": c.entidad, "padre_id": c.padre_id,
            "visibilidad": c.visibilidad, "clave": c.clave, "archivado": c.archivado, "creado_por": c.creado_por,
            "categoria": seccion_de(c), "en_telegram": c.en_telegram is not False}


def seccion_de(c) -> str:
    """La sección de un tema: la suya, la de fábrica o, para el tema de una comisión, «Legislativo»."""
    clave = getattr(c, "clave", "") or ""
    return (getattr(c, "categoria", "") or "").strip() or CATEGORIA_FABRICA.get(clave, "") or ("Legislativo" if clave.startswith("comision:") else "")


async def nombres_usuarios(sesion: AsyncSession, ids: set[int]) -> dict[int, str]:
    ids = {i for i in ids if i}
    if not ids:
        return {}
    return {c["id"]: nombre_de(c) for c in await cuentas() if c["id"] in ids}


async def miembros_de(sesion: AsyncSession, canal: Canal) -> list[dict]:
    filas = (await sesion.execute(select(CanalMiembro).where(CanalMiembro.canal_id == canal.id).order_by(CanalMiembro.id))).scalars().all()
    por_id = {c["id"]: c for c in await cuentas()}
    return [{"usuario_id": u["id"], "nombre": nombre_de(u), "cuenta": u["usuario"], "papel": m.papel, "ultimo_leido_id": m.ultimo_leido_id,
             "ultimo_recibido_id": max(m.ultimo_recibido_id or 0, m.ultimo_leido_id or 0)}
            for m in filas if (u := por_id.get(m.usuario_id)) is not None]


async def lectores_de(sesion: AsyncSession, canal: Canal) -> set[int]:
    """A quién se le difunde lo que pasa en el canal: el equipo entero en un tema abierto; los
    miembros en los demás."""
    if canal.clase == "tema" and canal.visibilidad == "equipo":
        return {c["id"] for c in await cuentas() if es_del_equipo(c)}
    return set((await sesion.execute(select(CanalMiembro.usuario_id).where(CanalMiembro.canal_id == canal.id))).scalars().all())


# --- mensajes --------------------------------------------------------------------------------


def mensaje_dict(m: Mensaje, autores: dict[int, str], archivos: list[dict] | None = None) -> dict:
    return {
        "id": m.id, "canal_id": m.canal_id, "autor_id": m.autor_id, "autor": autores.get(m.autor_id or 0, "Sistema") if m.autor_id else "Sistema",
        "padre_id": m.padre_id, "responde_a_id": m.responde_a_id, "texto": "" if m.eliminado_en else m.texto, "menciones": m.menciones or [], "entidad": m.entidad,
        "evento_sistema_id": m.evento_sistema_id, "acciones": m.acciones or [], "respuestas": m.respuestas,
        "editado_en": m.editado_en.isoformat() if m.editado_en else None, "eliminado": m.eliminado_en is not None,
        "creado_en": m.creado_en.isoformat() if m.creado_en else None, "archivos": archivos or [],
        "tarjeta": (m.tarjeta or {}) if not m.eliminado_en else {},
    }


async def archivos_de(sesion: AsyncSession, ids: list[int]) -> dict[int, list[dict]]:
    if not ids:
        return {}
    salida: dict[int, list[dict]] = {}
    for a in (await sesion.execute(select(MensajeArchivo).where(MensajeArchivo.mensaje_id.in_(ids)))).scalars():
        salida.setdefault(a.mensaje_id, []).append({"id": a.id, "referencia": a.referencia, "archivo": a.archivo, "nombre": a.nombre, "bytes": a.bytes, "duracion_ms": a.duracion_ms})
    return salida


async def avisar_en_la_campana(sesion: AsyncSession, usuario_id: int | None, texto: str, tipo: str, evitar: int | None = None,
                               destino: str = "") -> None:
    """Un aviso en la campana de `usuario_id` (nadie se avisa a sí mismo): sale por la bandeja del chat como «aviso.nuevo»
    en su transacción y Qillqa lo pone en la campana tras el commit (Rimay R2; como Tareas y Agenda). El sonido y el
    aviso push del mensaje no esperan: los da `avisar` en el acto."""
    if not usuario_id or usuario_id == evitar:
        return
    await guardar(sesion, BANDEJA, "aviso.nuevo", {"usuario_id": usuario_id, "texto": texto[:500], "tipo": tipo, "destino": destino[:80]},
                  origen="chat")


async def publicar(sesion: AsyncSession, canal: Canal, *, autor: Usuario | None, texto: str, padre_id: int | None = None,
                   entidad: str = "", evento_sistema_id: int | None = None, acciones: list[dict] | None = None,
                   archivos: list[dict] | None = None, difundir: bool = True, tarjeta: dict | None = None,
                   responde_a_id: int | None = None, alertar: bool = True) -> Mensaje:
    """Escribe el mensaje, resuelve menciones (aviso en la campana), cuenta la respuesta en el
    padre, actualiza el canal y lo difunde en vivo a quien lo lee. Sin commit. Al difundir, lo
    marca como recibido por quien tiene el socket abierto (el segundo ✓) y avisa (`avisar`).

    `alertar=False` (2026-11-10, revisión: lo que se le pide al asistente y lo que contesta): se ve en el canal y en su
    contador, pero no suena ni manda push ni deja aviso en la campana de nadie. Una consulta es de quien pregunta: sus
    recibidos no llegan al bolsillo de la otra persona de un directo ni de todo un tema."""
    por_cuenta = {c["usuario"].lower(): c for c in await cuentas() if c.get("activo") and c.get("usuario")}
    mencionados = menciones(texto, set(por_cuenta))
    m = Mensaje(canal_id=canal.id, autor_id=autor.id if autor else None, padre_id=padre_id, responde_a_id=responde_a_id, texto=(texto or "").strip(),
                menciones=mencionados, entidad=entidad if entidad_valida(entidad) else "", evento_sistema_id=evento_sistema_id,
                acciones=acciones or [], tarjeta=tarjeta or {})
    sesion.add(m)
    await sesion.flush()
    for a in archivos or []:
        sesion.add(MensajeArchivo(mensaje_id=m.id, referencia=a.get("referencia", ""), archivo=a.get("archivo", ""),
                                  nombre=a.get("nombre", "")[:300], bytes=int(a.get("bytes") or 0), sha256=a.get("sha256", ""),
                                  duracion_ms=int(a["duracion_ms"]) if a.get("duracion_ms") else None))
    if padre_id:
        await sesion.execute(update(Mensaje).where(Mensaje.id == padre_id).values(respuestas=Mensaje.respuestas + 1))
    canal.ultimo_mensaje_en = datetime.now(timezone.utc)
    if autor:
        mi = await unir(sesion, canal, autor.id) if canal.clase == "tema" else await miembro_de(sesion, canal.id, autor.id)
        if mi:
            mi.ultimo_leido_id = m.id
    quien = autor.nombre_completo if autor else "El sistema"
    for cuenta in (mencionados if alertar else []):
        u = por_cuenta[cuenta]
        if not autor or u["id"] != autor.id:
            await avisar_en_la_campana(sesion, u["id"], f"{quien} le mencionó en {canal.nombre or 'un chat'}: {m.texto[:140]}", "mencion",
                                       evitar=autor.id if autor else None, destino=f"chat:{canal.id}:{m.id}")
    # En un directo, la otra persona recibe un aviso en la campana (no está mirando el chat), salvo que lo silenciara.
    if canal.clase == "directo" and autor and alertar:
        ahora = datetime.now(timezone.utc)
        for mb in (await sesion.execute(select(CanalMiembro).where(CanalMiembro.canal_id == canal.id))).scalars():
            if mb.usuario_id != autor.id and not (mb.silenciado_hasta and mb.silenciado_hasta > ahora):
                await avisar_en_la_campana(sesion, mb.usuario_id, f"{quien}: {m.texto[:140]}", "chat", evitar=autor.id, destino=f"chat:{canal.id}:{m.id}")
    autores = await nombres_usuarios(sesion, {m.autor_id} if m.autor_id else set())
    if difundir:  # sin difundir: quien llama completa el mensaje (una encuesta) y lo difunde él
        vigentes = await vigentes_seguro({m.entidad or ""})
        carga = {"tipo": "mensaje", "canal_id": canal.id, "mensaje": {**mensaje_dict(m, autores, [dict(a) for a in archivos or []]),
                                                                       "entidad_etiqueta": vigentes.get(m.entidad or "", "")}}
        lectores = await lectores_de(sesion, canal)
        difusor.publicar(lectores, carga)
        await avisar(sesion, canal, m, lectores, {por_cuenta[c]["id"] for c in mencionados}, quien if autor else (tarjeta or {}).get("firma", ""),
                     (archivos or [{}])[0].get("nombre", "") if archivos else "", alertar=alertar)
    return m


async def avisar(sesion: AsyncSession, canal: Canal, m: Mensaje, lectores: set[int], mencionados: set[int], autor: str,
                 archivo: str = "", encuesta: bool = False, alertar: bool = True) -> None:
    """Tras difundir un mensaje (2026-10-13): (1) quien tiene el socket abierto ya lo recibió en
    un dispositivo: segundo ✓ (`lecturas`); (2) a quien corresponde avisar (`destinatarios_chat`)
    y no tiene esa conversación a la vista: `{tipo: 'alerta'}` por el socket (la web suena con el
    sonido de Qillqa) y, si no tiene Qillqa a la vista en ningún lado, el aviso push. El aviso push es de
    la plataforma («push.v1», Rimay R2): sin él, solo el sonido en la aplicación."""
    from tiqsi.modulo import opcional

    filas = (await sesion.execute(select(CanalMiembro).where(CanalMiembro.canal_id == canal.id))).scalars().all()
    ahora = datetime.now(timezone.utc)
    conectados = difusor.conectados()
    cambios = []
    for mb in filas:
        if mb.usuario_id != m.autor_id and mb.usuario_id in conectados and (mb.ultimo_recibido_id or 0) < m.id:
            mb.ultimo_recibido_id = m.id
            cambios.append(lectura_dict(mb))
    if cambios:
        difusor.publicar({mb.usuario_id for mb in filas} | ({m.autor_id} if m.autor_id else set()),
                         {"tipo": "lecturas", "canal_id": canal.id, "cambios": cambios})
    if not alertar or en_pausa(canal.clase):   # el segundo ✓ sí; ni sonido ni push (`publicar`, `alertar`; grupos en pausa)
        return
    miembros = {mb.usuario_id: bool(mb.silenciado_hasta and mb.silenciado_hasta > ahora) for mb in filas}
    # En un tema, «miembros» son quienes ya lo abrieron o escribieron en él (`unir`).
    destino = destinatarios_chat(clase=canal.clase, autor_id=m.autor_id, miembros=miembros, mencionados=mencionados, lectores=lectores)
    destino = {u for u in destino if not difusor.viendo(u, canal.id)}
    if not destino:
        return
    for grupo, mencion in ((destino - mencionados, False), (destino & mencionados, True)):
        if grupo:
            difusor.publicar(grupo, {"tipo": "alerta", "canal_id": canal.id, "mensaje_id": m.id, "mencion": mencion})
    push = opcional("push.v1")
    lejos = push.sin_la_app_a_la_vista(destino) if push is not None else set()
    if not lejos:
        return
    titulo = autor if canal.clase == "directo" and autor else (canal.nombre or "Chat de Qillqa")
    cuerpo = cuerpo_chat(canal.clase, autor or "Sistema", texto_llano(m.texto), archivo, es_nota_de_voz(archivo), encuesta)
    url = f"/chat?canal={canal.id}&mensaje={m.id}"
    for uid in lejos:
        datos = push.carga(titulo, cuerpo, url, f"chat-{canal.id}", clase="chat",
                           acuse={"u": uid, "c": canal.id, "m": m.id, "f": push.firma_acuse(uid, canal.id, m.id)})
        push.programar({uid}, datos, retraso=0.8)


# --- a quién avisar un mensaje y cómo (venían de servicios/push.py; Rimay R2) -------------------------------------


def _recortar(texto: str, maximo: int = 180) -> str:
    t = " ".join((texto or "").split())
    return t if len(t) <= maximo else t[: maximo - 1] + "…"


def destinatarios_chat(*, clase: str, autor_id: int | None, miembros: dict[int, bool], mencionados: set[int],
                       lectores: set[int]) -> set[int]:
    """A quién se le avisa un mensaje del chat (sonido en la app abierta o push si no la mira).

    - Nunca a quien lo escribió.
    - Directo y grupo: a sus integrantes que no lo silenciaron.
    - Tema del equipo: a quienes ya están en él (lo abrieron o escribieron) y no lo silenciaron,
      solo si lo escribió una persona; lo que publica el sistema en un tema (numerados, agenda…)
      se ve en el canal y en su contador, sin sonar en el bolsillo de todos (para avisos
      personales están las reglas `notificar`, que van a la campana y sí llegan por push).
    - Una mención llega siempre, aunque el canal esté silenciado (como en WhatsApp).
    `miembros` = {usuario_id: silenciado}; `lectores` = quienes pueden leer el canal.
    """
    salida: set[int] = set()
    if clase in ("directo", "grupo") or (clase == "tema" and autor_id is not None):
        salida = {u for u, silenciado in miembros.items() if not silenciado}
    salida |= set(mencionados)
    if lectores:
        salida &= lectores
    if autor_id is not None:
        salida.discard(autor_id)
    return salida


def cuerpo_chat(clase: str, autor: str, texto: str, archivo: str = "", es_voz: bool = False, encuesta: bool = False) -> str:
    """«Ana: Ya está el oficio» en un grupo; en un directo, solo el texto (el título ya es Ana)."""
    if encuesta:
        t = f"Encuesta: {texto}"
    elif (texto or "").strip():
        t = texto
    elif es_voz:
        t = "Nota de voz"
    elif archivo:
        t = f"Archivo: {archivo}"
    else:
        t = "Mensaje nuevo"
    return _recortar(t if clase == "directo" else f"{autor}: {t}")


def lectura_dict(mb: CanalMiembro) -> dict:
    return {"usuario_id": mb.usuario_id, "ultimo_leido_id": mb.ultimo_leido_id or 0,
            "ultimo_recibido_id": max(mb.ultimo_recibido_id or 0, mb.ultimo_leido_id or 0)}


async def difundir_lecturas(sesion: AsyncSession, canal_id: int, cambios: list[dict]) -> None:
    """Cuenta a los integrantes del canal hasta dónde llegó y leyó alguien (✓✓ y «Leído por»)."""
    if not cambios:
        return
    ids = set((await sesion.execute(select(CanalMiembro.usuario_id).where(CanalMiembro.canal_id == canal_id))).scalars().all())
    difusor.publicar(ids, {"tipo": "lecturas", "canal_id": canal_id, "cambios": cambios})


async def marcar_recibidos(sesion: AsyncSession, usuario_id: int, hasta: dict[int, int]) -> dict[int, dict]:
    """La persona tiene en un dispositivo hasta `hasta[canal]` (abrió la lista de chats, el contador
    o le llegó el aviso push): sube `ultimo_recibido_id` donde es menor. Sin commit. → {canal: lectura}."""
    if not hasta:
        return {}
    filas = (await sesion.execute(select(CanalMiembro).where(CanalMiembro.usuario_id == usuario_id, CanalMiembro.canal_id.in_(list(hasta))))).scalars().all()
    cambios: dict[int, dict] = {}
    for mb in filas:
        tope = int(hasta.get(mb.canal_id) or 0)
        if tope > max(mb.ultimo_recibido_id or 0, mb.ultimo_leido_id or 0):
            mb.ultimo_recibido_id = tope
            cambios[mb.canal_id] = lectura_dict(mb)
    return cambios


async def marcar_leido(sesion: AsyncSession, canal: Canal, usuario: Usuario, mensaje_id: int) -> dict | None:
    """Sube hasta dónde leyó (y, con ello, hasta dónde recibió). → la lectura nueva, o None si no cambió."""
    mi = await unir(sesion, canal, usuario.id) if canal.clase == "tema" else await miembro_de(sesion, canal.id, usuario.id)
    if mi and mensaje_id > (mi.ultimo_leido_id or 0):
        mi.ultimo_leido_id = mensaje_id
        mi.ultimo_recibido_id = max(mi.ultimo_recibido_id or 0, mensaje_id)
        return lectura_dict(mi)
    return None


# Búsqueda sin tildes y por comienzo de palabra (2026-11-13, Edison desde el celular: «presupu» no hallaba
# «Presupuesto»). No hay extensión `unaccent`: la columna se pasa por `translate(lower(…))` con estas dos tiras y el
# término se normaliza igual aquí (`terminos_busqueda`). Las mayúsculas con tilde van también por si la base usa el
# locale C, donde `lower()` solo baja las letras ASCII.
_TILDES_DE = "áéíóúüñàèìòùÁÉÍÓÚÜÑÀÈÌÒÙ"
_TILDES_A = "aeiouunaeiouaeiouunaeiou"
_MAX_TERMINOS = 8


def terminos_busqueda(q: str) -> list[str]:
    """Las palabras de una búsqueda, sin tildes, en minúscula y solo con letras y cifras (así van seguras dentro de una
    expresión regular); sin repetir y como mucho `_MAX_TERMINOS`. «Presupuesto  ÑANDÚ» → ["presupuesto", "nandu"]."""
    plano = "".join(ch for ch in unicodedata.normalize("NFD", q.lower()) if not unicodedata.combining(ch))
    vistos: list[str] = []
    for palabra in re.findall(r"[a-z0-9]+", plano):
        if palabra not in vistos:
            vistos.append(palabra)
    return vistos[:_MAX_TERMINOS]


def condicion_busqueda(q: str):
    """La condición SQL de `buscar`: TODAS las palabras al comienzo de una palabra del texto (sin tildes), o el texto
    completo en español de siempre (que además encuentra las otras formas: «documentos» por «documento»)."""
    completo = text("to_tsvector('spanish', mensajes.texto) @@ plainto_tsquery('spanish', :q)").bindparams(q=q)
    terminos = terminos_busqueda(q)
    if not terminos:
        return completo
    # `\m` es el comienzo de palabra en las expresiones regulares de PostgreSQL; el término solo trae [a-z0-9].
    columna = f"translate(lower(mensajes.texto), '{_TILDES_DE}', '{_TILDES_A}')"
    partes = [text(f"{columna} ~ :t{i}").bindparams(**{f"t{i}": "\\m" + t}) for i, t in enumerate(terminos)]
    return or_(and_(*partes), completo)


async def buscar(sesion: AsyncSession, usuario: Usuario, q: str, limite: int = 50, solo_publicos: bool = False) -> list[dict]:
    """Búsqueda en los canales que la persona ve: sin tildes ni mayúsculas, por comienzo de palabra y con todas las
    palabras (`condicion_busqueda`), lo más reciente primero y como mucho `limite`. `solo_publicos` (el bot de Telegram,
    2026-11-09, Edison: «el bot no debe tener acceso, bajo ninguna circunstancia, a los chats directos ni a mis notas»):
    solo los temas abiertos al equipo, nunca un directo, un grupo, un tema privado ni «Mis notas»."""
    # La persona no busca en los grupos en pausa (2026-11-23); el bot, solo en los temas abiertos.
    visibles = [c["id"] for c in await canales_de(sesion, usuario)
                if ((c.get("clase") == "tema" and c.get("visibilidad") == "equipo" and not c.get("archivado"))
                    if solo_publicos else not en_pausa(c.get("clase")))]
    if not visibles or not q.strip():
        return []
    filas = (await sesion.execute(
        select(Mensaje).where(Mensaje.canal_id.in_(visibles), Mensaje.eliminado_en.is_(None), condicion_busqueda(q))
        .order_by(Mensaje.id.desc()).limit(limite)
    )).scalars().all()
    autores = await nombres_usuarios(sesion, {m.autor_id for m in filas if m.autor_id})
    return [mensaje_dict(m, autores) for m in filas]


async def total_no_leidos(sesion: AsyncSession, usuario: Usuario) -> int:
    """Para el contador junto a la campana: los canales silenciados no suman, ni los grupos en pausa."""
    return sum(c["no_leidos"] for c in solo_activos(await canales_de(sesion, usuario)) if not c.get("silenciado"))


def en_pausa(clase: str | None) -> bool:
    """¿Este canal está en pausa? Con `chat_grupos_en_pausa` (2026-11-23), todo lo que no es un directo: los grupos y los
    temas. Los directos y «Mis notas» siguen activos."""
    return bool(config.chat_grupos_en_pausa) and (clase or "") != "directo"


def solo_activos(lista: list[dict]) -> list[dict]:
    """La lista de canales sin los que están en pausa (pura salvo la configuración)."""
    return [c for c in lista if not en_pausa(c.get("clase"))]


# --- adjuntos subidos desde el chat (2026-10-12, fase 9.1) -------------------------------------------

MAX_ADJUNTO = 50 * 1024 * 1024


def ruta_archivo(relativa: str):
    """Ruta absoluta de un archivo subido al chat (relativa a su raíz, carpeta `chat/`: la documental o, sola, la suya)."""
    if not relativa:
        return None
    base = raiz().resolve()
    ruta = (base / relativa).resolve()
    return ruta if base in ruta.parents and ruta.is_file() else None


def guardar_archivo(origen, nombre: str) -> tuple[str, str, int]:
    """Mueve el archivo subido a `chat/AAAA-MM/<sha8>_<nombre>` bajo su raíz (`rimay_config.raiz`).
    → (ruta relativa, sha256, bytes)."""
    import hashlib
    import re as _re
    import shutil
    from datetime import date
    from pathlib import Path

    h = hashlib.sha256()
    with Path(origen).open("rb") as fh:
        for trozo in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(trozo)
    sha = h.hexdigest()
    limpio = _re.sub(r"[^\w.\-() ]+", "_", Path(nombre).name)[:150] or "archivo"
    carpeta = raiz() / "chat" / date.today().strftime("%Y-%m")
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / f"{sha[:8]}_{limpio}"
    if not destino.exists():
        shutil.move(str(origen), str(destino))
    else:
        Path(origen).unlink(missing_ok=True)
    return str(destino.relative_to(raiz())), sha, destino.stat().st_size


# Lo que se copia cuando el enlace duro no se puede (otro disco): solo imágenes pequeñas; un PDF grande no se duplica.
COPIABLES = (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg")
MAX_COPIA = 2 * 1024 * 1024


def copiar_archivo(origen, nombre: str) -> tuple[str, str, int] | None:
    """Como `guardar_archivo`, pero sin mover (2026-11-12): los adjuntos de un aviso de módulo (los gráficos del
    Observatorio, el PDF del «Enviado», los anexos de un recibido) siguen siendo de quien los manda, y Telegram los lee
    después desde su ruta. Va como ENLACE DURO, que no ocupa disco (está al 96 %); si el enlace no se puede (otro sistema
    de archivos, permisos), solo se copia una imagen de hasta `MAX_COPIA`, y lo demás se omite: el mensaje lo nombra en
    el texto y Telegram sigue usando el original. Si ya está en la carpeta del mes (mismo sha y nombre), no hace nada.
    → (ruta relativa, sha256, bytes) o None si no existe, pasa de `MAX_ADJUNTO` o no se pudo enlazar ni copiar."""
    import hashlib
    import os
    import re as _re
    import shutil
    from datetime import date
    from pathlib import Path

    p = Path(str(origen or ""))
    if not p.is_file() or p.stat().st_size > MAX_ADJUNTO:
        return None
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for trozo in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(trozo)
    sha = h.hexdigest()
    limpio = _re.sub(r"[^\w.\-() ]+", "_", Path(nombre or p.name).name)[:150] or "archivo"
    carpeta = raiz() / "chat" / date.today().strftime("%Y-%m")
    carpeta.mkdir(parents=True, exist_ok=True)
    destino = carpeta / f"{sha[:8]}_{limpio}"
    if not destino.exists():
        try:
            os.link(p, destino)
        except OSError:
            if p.suffix.lower() not in COPIABLES or p.stat().st_size > MAX_COPIA:
                log.info("El adjunto %s no se enlazó al chat (otro disco) ni se copia: queda solo en Telegram.", p.name)
                return None
            shutil.copy2(str(p), str(destino))
    return str(destino.relative_to(raiz())), sha, destino.stat().st_size


def archivos_de_adjuntos(adjuntos: list[dict] | None) -> list[dict]:
    """Los adjuntos [{nombre, ruta}] de un aviso de módulo como archivos del mensaje en la web (copiados al chat); los que
    no existen o pasan del límite se omiten."""
    salida = []
    for a in adjuntos or []:
        hecho = copiar_archivo(a.get("ruta"), str(a.get("nombre") or ""))
        if hecho is not None:
            relativa, sha, n = hecho
            salida.append({"archivo": relativa, "nombre": str(a.get("nombre") or relativa.rsplit("/", 1)[-1])[:300], "bytes": n, "sha256": sha})
    return salida


def registro():
    """«registro.v1» de Qillqa (lo que se reconoce y registra desde el chat, Rimay R1b), o None si no está."""
    from tiqsi.modulo import opcional

    return opcional("registro.v1")


def bloque_recibido(texto: str | None) -> bool:
    """¿El mensaje trae un bloque `documento-recibido` válido? (sus imágenes son el documento). Lo dice Qillqa."""
    r = registro()
    return bool(r is not None and r.bloque_recibido(texto or ""))


def acciones_de_archivo(archivo: MensajeArchivo, con_bloque_recibido: bool = False) -> list[dict]:
    """Qué ofrece el sistema con un archivo subido (registrarlo en Mesa de Partes o guardarlo en la Mediateca): lo
    decide Qillqa («registro.v1».ofrecer_archivo, Rimay R1b); la nota de voz se queda en el chat. Sin Qillqa, nada."""
    if es_nota_de_voz(archivo.nombre):  # una nota de voz se queda en el chat (no es un video de la Mediateca)
        return []
    r = registro()
    if r is None:
        return []
    return [{**o, "archivo_id": archivo.id} for o in r.ofrecer_archivo(archivo.nombre, con_bloque_recibido)]


async def reaccionar(sesion: AsyncSession, mensaje: Mensaje, usuario: Usuario, emoji: str) -> list[dict]:
    """Alterna la reacción de la persona; devuelve el resumen [{emoji, n, mia}] del mensaje."""
    fila = (await sesion.execute(select(MensajeReaccion).where(MensajeReaccion.mensaje_id == mensaje.id, MensajeReaccion.usuario_id == usuario.id, MensajeReaccion.emoji == emoji))).scalar_one_or_none()
    if fila:
        await sesion.delete(fila)
    else:
        sesion.add(MensajeReaccion(mensaje_id=mensaje.id, usuario_id=usuario.id, emoji=emoji))
    await sesion.flush()
    return (await reacciones_de(sesion, [mensaje.id], usuario.id)).get(mensaje.id, [])


async def reacciones_de(sesion: AsyncSession, ids: list[int], usuario_id: int) -> dict[int, list[dict]]:
    """{mensaje_id: [{emoji, n, mia}]} para los mensajes dados."""
    if not ids:
        return {}
    filas = (await sesion.execute(select(MensajeReaccion).where(MensajeReaccion.mensaje_id.in_(ids)).order_by(MensajeReaccion.id))).scalars().all()
    por: dict[int, dict[str, dict]] = {}
    for r in filas:
        d = por.setdefault(r.mensaje_id, {}).setdefault(r.emoji, {"emoji": r.emoji, "n": 0, "mia": False})
        d["n"] += 1
        if r.usuario_id == usuario_id:
            d["mia"] = True
    return {mid: list(v.values()) for mid, v in por.items()}


# --- encuestas (2026-10-12, fase 9.6) ---------------------------------------------------------------

MIN_OPCIONES, MAX_OPCIONES = 2, 10


def limpiar_opciones(opciones: list[str]) -> list[str]:
    """Las opciones sin blancos ni repetidas (sin distinguir mayúsculas), en su orden. Lanza
    ValueError si quedan menos de 2 o más de 10."""
    vistas: set[str] = set()
    salida: list[str] = []
    for o in opciones or []:
        t = " ".join(str(o or "").split())[:120]
        if t and t.lower() not in vistas:
            vistas.add(t.lower())
            salida.append(t)
    if len(salida) < MIN_OPCIONES:
        raise ValueError("Una encuesta necesita al menos dos opciones distintas.")
    if len(salida) > MAX_OPCIONES:
        raise ValueError("Una encuesta admite hasta diez opciones.")
    return salida


def aplicar_voto(actuales: set[int], opcion: int, multiple: bool, n_opciones: int) -> set[int]:
    """Lo que la persona queda votando tras tocar `opcion`: tocar lo ya votado lo quita; en una
    de respuesta única, tocar otra la reemplaza; en una de varias, se suman. Lanza ValueError si
    la opción no existe."""
    if not 0 <= opcion < n_opciones:
        raise ValueError("Esa opción no existe en la encuesta.")
    if opcion in actuales:
        return set(actuales) - {opcion}
    return (set(actuales) | {opcion}) if multiple else {opcion}


def encuesta_cerrada(cerrada: bool, cierra_en: datetime | None, ahora: datetime | None = None) -> bool:
    return bool(cerrada) or bool(cierra_en and cierra_en <= (ahora or datetime.now(timezone.utc)))


def resumen_encuesta(e, votos: list[tuple[int, int]], nombres: dict[int, str], yo: int | None, ahora: datetime | None = None) -> dict:
    """Lo que la web pinta de una encuesta: por opción, cuántos votos, el porcentaje (sobre
    quienes votaron), si es la mía y, si no es anónima, quiénes. `votos` = [(usuario_id, opcion)]."""
    opciones = list(e.opciones or [])
    votantes = {u for u, _ in votos}
    total = len(votantes)
    filas = []
    for i, texto in enumerate(opciones):
        quienes = [u for u, o in votos if o == i]
        filas.append({
            "texto": texto, "votos": len(quienes), "porcentaje": round(100 * len(quienes) / total) if total else 0,
            "mia": yo is not None and yo in quienes,
            "votantes": [] if e.anonima else [{"id": u, "nombre": nombres.get(u, "")} for u in quienes],
        })
    return {
        "id": e.id, "mensaje_id": e.mensaje_id, "pregunta": e.pregunta, "multiple": bool(e.multiple), "anonima": bool(e.anonima),
        "cierra_en": e.cierra_en.isoformat() if e.cierra_en else None, "cerrada": encuesta_cerrada(e.cerrada, e.cierra_en, ahora),
        "creado_por": e.creado_por, "votantes": total, "opciones": filas,
    }


async def encuestas_de(sesion: AsyncSession, mensaje_ids: list[int], yo: int | None) -> dict[int, dict]:
    """{mensaje_id: resumen} de las encuestas de esos mensajes (vistas por `yo`)."""
    from rimay.modelos import Encuesta, EncuestaVoto

    if not mensaje_ids:
        return {}
    encuestas = (await sesion.execute(select(Encuesta).where(Encuesta.mensaje_id.in_(mensaje_ids)))).scalars().all()
    if not encuestas:
        return {}
    votos: dict[int, list[tuple[int, int]]] = {}
    for v in (await sesion.execute(select(EncuestaVoto).where(EncuestaVoto.encuesta_id.in_([e.id for e in encuestas])).order_by(EncuestaVoto.id))).scalars():
        votos.setdefault(v.encuesta_id, []).append((v.usuario_id, v.opcion))
    publicas = {u for e in encuestas if not e.anonima for u, _ in votos.get(e.id, [])}
    nombres = await nombres_usuarios(sesion, publicas)
    return {e.mensaje_id: resumen_encuesta(e, votos.get(e.id, []), nombres, yo) for e in encuestas}


async def difundir_encuesta(sesion: AsyncSession, canal: Canal, mensaje_id: int) -> None:
    """Los resultados al día a cada pestaña conectada que lee el canal, cada una con SU «mía»
    (por eso se publica persona por persona, no un solo dict para todos)."""
    for uid in (await lectores_de(sesion, canal)) & difusor.conectados():
        r = (await encuestas_de(sesion, [mensaje_id], uid)).get(mensaje_id)
        if r:
            difusor.publicar({uid}, {"tipo": "encuesta", "canal_id": canal.id, "mensaje_id": mensaje_id, "encuesta": r})


# --- notas de voz (2026-10-12, fase 9.6) ------------------------------------------------------------

EXT_AUDIO = {".webm", ".weba", ".ogg", ".oga", ".opus", ".m4a", ".mp4", ".aac", ".mp3", ".wav", ".flac", ".amr", ".3gp"}


def es_nota_de_voz(nombre: str) -> bool:
    """Lo que graba el micrófono del chat se llama `nota-de-voz-AAAAMMDD-HHMMSS.<webm|m4a|ogg>`."""
    from pathlib import Path

    p = Path(nombre or "")
    return p.name.lower().startswith("nota-de-voz") and p.suffix.lower() in EXT_AUDIO


def tipo_de_archivo(nombre: str) -> str:
    """El Content-Type con que se sirve un adjunto: una nota de voz `.webm` es audio, no video."""
    import mimetypes
    from pathlib import Path

    ext = Path(nombre or "").suffix.lower()
    if es_nota_de_voz(nombre) and ext == ".webm":
        return "audio/webm"
    return {".weba": "audio/webm", ".opus": "audio/ogg", ".oga": "audio/ogg", ".m4a": "audio/mp4", ".amr": "audio/amr"}.get(ext) \
        or mimetypes.guess_type(nombre or "")[0] or "application/octet-stream"


def arreglar_nota_de_voz(ruta) -> int | None:
    """MediaRecorder escribe un webm sin duración ni índice (Chrome no puede adelantarlo y muestra
    «Infinity»): si hay ffmpeg, se reempaqueta sin recodificar (`-c copy`), que escribe ambos, y
    se mide la duración con ffprobe. Mejor esfuerzo: sin ffmpeg o si falla, el archivo queda como
    llegó. → duración en ms, o None."""
    import shutil
    import subprocess
    from pathlib import Path

    ruta = Path(ruta)
    if not shutil.which("ffprobe"):
        return None
    try:
        if ruta.suffix.lower() == ".webm" and shutil.which("ffmpeg"):
            tmp = ruta.with_name(ruta.stem + ".remux.webm")
            r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(ruta), "-c", "copy", str(tmp)], capture_output=True, timeout=60)
            if r.returncode == 0 and tmp.exists() and tmp.stat().st_size > 0:
                tmp.replace(ruta)
            else:
                tmp.unlink(missing_ok=True)
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(ruta)], capture_output=True, text=True, timeout=30)
        segundos = float((r.stdout or "").strip() or "nan")
        return int(segundos * 1000) if segundos == segundos and segundos > 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        log.warning("No se pudo arreglar la nota de voz %s", ruta.name)
        return None


# --- tareas y actividades creadas desde el chat (2026-10-12, fase 9.6) --------------------------------

_DIAS = ("lun", "mar", "mié", "jue", "vie", "sáb", "dom")


def cuando_legible(fecha: datetime | None, con_hora: bool = True) -> str:
    """«lun 14/10 10:30» en la hora de la entidad; sin hora, «lun 14/10»."""
    if fecha is None:
        return ""
    from zoneinfo import ZoneInfo

    local = fecha.astimezone(ZoneInfo(config.zona_horaria or "America/Lima")) if fecha.tzinfo else fecha
    base = f"{_DIAS[local.weekday()]} {local:%d/%m}"
    return f"{base} {local:%H:%M}" if con_hora else base


def texto_anuncio(clase: str, titulo: str, cuando: str = "", responsable: str = "", lugar: str = "") -> str:
    """El mensaje del sistema cuando alguien crea una tarea o agenda una actividad desde el chat:
    «Tarea creada: Revisar el oficio · vence lun 14/10 · Ana»."""
    if clase == "tarea":
        partes = [f"Tarea creada: {titulo}"] + ([f"vence {cuando}"] if cuando else []) + ([responsable] if responsable else [])
    else:
        partes = [f"Actividad agendada: {titulo}"] + ([cuando] if cuando else []) + ([lugar] if lugar else [])
    return " · ".join(partes)
