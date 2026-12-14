"""El manifiesto del chat (proyecto Rimay; fase 10.2b de docs/plataforma/propuesta-repositorios.md, 2026-10-20).

Ofrece «conversaciones.v1» (servicios/rimay_contrato.py). Aprovecha «redaccion.v1»: el texto con que el sistema
anuncia una tarea o una actividad y la tarjeta de los avisos viejos los compone Qillqa; sin él, el chat escribe el
anuncio corto. Y «registro.v1»: qué se reconoce en un mensaje (un prompt pegado), qué se ofrece con un archivo y
«Registrar en …» (Rimay R1b); sin él, el chat es solo conversación. Lo que Qillqa publica o pone al día en sus
canales le llega por el bus después de su commit (a lo sumo ~2 s).

Desde R2: el canal en vivo es `tiqsi.en_vivo` y el aviso al celular, «push.v1» de la plataforma; lo que avisa a la
campana (una mención, un directo) y los temas nuevos salen por su bandeja (`rimay_bandeja`); siembra sus temas al
arrancar; y el puente de Telegram es suyo (su tarea de fondo, solo con TELEGRAM_TOKEN): lo que trae lo registra
Qillqa por «registro.v1» con la cuenta de «identidad.v1».

Las copias que el puente deja en el grupo también son suyas y se gobiernan desde Qillqa, no desde el cliente de
Telegram (2026-12-07): «conversaciones.v1» ofrece `quitar_copia` (quitar allá la copia de un aviso sin tocarlo aquí) y
`copias_telegram` (qué registros tienen copia en el grupo, para el indicador de las fichas y las listas).

Desde R3: su configuración (servicios/rimay_config.py), su sesión y su base (servicios/rimay_db.py: con
RIMAY_DATABASE_URL, la suya), su Base sin claves foráneas hacia Qillqa y sus ajustes (`rimay_ajustes`); las cuentas, por
«identidad.v1» (también la ficha del WebSocket); las comisiones, por «catalogos.v1»; los archivos, con `tiqsi.web`.
"""
from __future__ import annotations

from tiqsi import Manifiesto
from tiqsi.bandeja_sql import BandejaSQL

from rimay import api as chat
from rimay.modelos import BANDEJA
from rimay import db as rimay_db
from rimay.db import SesionRimay
from rimay import contrato as rimay_contrato

VERSION = "0.1.0"


async def _preparar_base(_anfitrion) -> None:
    """Su base (si falta), sus tablas y sus migraciones (R3)."""
    await rimay_db.preparar()


async def _sembrar(_anfitrion) -> None:
    """Sus temas de fábrica y uno por comisión, sembrados una vez (por clave); lo nuevo se cuenta a Qillqa por la bandeja."""
    from rimay import chat as svc_chat

    async with SesionRimay() as sesion:
        await svc_chat.sembrar_fabrica(sesion)


async def _ordenes(_anfitrion) -> None:
    """Las órdenes del asistente (las de cada módulo y las de `ordenes_extra`), registradas desde el arranque, haya
    Telegram o no: una confirmación pulsada en la web justo tras un reinicio encuentra su orden (2026-11-10)."""
    from rimay import ordenes_extra

    ordenes_extra.cargar()


async def _telegram(_anfitrion) -> None:
    """Puente de Telegram (2026-10-12): solo con TELEGRAM_TOKEN; un fallo allá no toca la API."""
    from rimay import telegram as svc_telegram

    if svc_telegram.activo():
        await svc_telegram.bucle()


async def _vencidas(_anfitrion) -> None:
    """Las confirmaciones que nadie pulsó pierden sus botones al vencer (2026-11-12)."""
    from rimay import operaciones

    await operaciones.vigilar_vencidas()


MANIFIESTO = Manifiesto(
    id="chat", nombre="Chat", version=VERSION, contrato="^0.1",
    routers=[chat.router], prefijos=("/api/chat",),
    necesita=("identidad.v1",), aprovecha=("redaccion.v1", "registro.v1", "etiquetas.v1", "push.v1", "catalogos.v1",
                                              # Lo que el motor de órdenes y el puente de Telegram leen de cada módulo (se
                                              # usaban sin declararse; auditoría de integraciones, 2026-11-12).
                                              "documentos.v1", "relaciones.v1", "proyectos.v1", "semanas.v1", "recibidos.v1",
                                              "tareas.v1", "agenda.v1", "directorio.v1", "calendario.v1", "normas.v1",
                                              "cuadernos.v1", "observatorio.v1", "biblioteca.v1", "medios.v2", "piezas.v1",
                                              "rendiciones.v1", "pdf.v1", "plataforma.v1"),
    al_arrancar=[_preparar_base, _sembrar, _ordenes], tareas=[_telegram, _vencidas],
    bandeja=BandejaSQL(SesionRimay, BANDEJA),   # lo que avisa a la campana («aviso.nuevo»), tras su commit
    ofrece={"conversaciones.v1": rimay_contrato.CONVERSACIONES_V1},
    eventos={"conversaciones.publicar": [rimay_contrato.al_publicar],
             "conversaciones.actualizar": [rimay_contrato.al_actualizar],
             "conversaciones.retirar": [rimay_contrato.al_retirar],
             "conversaciones.mover": [rimay_contrato.al_mover],
             "referencias.reapuntar": [rimay_contrato.al_reapuntar]},
)
