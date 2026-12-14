"""La configuración PROPIA del chat (proyecto Rimay R3; fase 10.2b de docs/plataforma/propuesta-repositorios.md,
2026-10-20). Lee las mismas variables que Qillqa (DATABASE_URL, ZONA_HORARIA, MDD_DOCUMENTOS/MDD_RUTA, los nombres de
los temas propios de la entidad y el puente de Telegram) más las suyas: RIMAY_DATABASE_URL (vacía: la base documental,
como hasta hoy) y RIMAY_DIR (sola: su carpeta). No depende de `app.config`: viaja con el módulo.
"""
from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings


class ConfigRimay(BaseSettings):
    database_url: str = "postgresql+asyncpg://qillqa:qillqa@db:5432/qillqa"
    rimay_database_url: str = ""
    zona_horaria: str = "America/Lima"
    # Dónde viven los archivos subidos al chat (`chat/AAAA-MM/…`, relativos a esta raíz): la raíz documental de
    # siempre (MDD_DOCUMENTOS o <MDD_RUTA>/documentos) o, sola, RIMAY_DIR.
    mdd_ruta: str = "/framework"
    mdd_documentos: str = ""
    # Cuando corre SOLA (rimay/sola.py): su carpeta (sus archivos y las cuentas del anfitrión mínimo) y la firma
    # de las sesiones.
    rimay_dir: str = ""
    jwt_secret: str = ""
    # Los temas propios de la entidad: el lugar es genérico, el nombre llega del .env (nada de la entidad en el código).
    nombre_bancada: str = "Bancada"
    nombre_grupo_parlamentario: str = "Grupo parlamentario"
    nombre_programa_radio: str = "Programa de radio"
    # El departamento de la entidad (2026-11-09): da nombre al tema «Recibidos · Región …» (DEPARTAMENTO_DESPACHO del .env).
    departamento_despacho: str = ""
    # LOS GRUPOS DEL CHAT, EN PAUSA (2026-11-23, Edison: «el chat de Qillqa no lo usamos en nada, solo los chats personales;
    # los grupales no: ponlos en pausa y deja activos solo los personales»). En pausa, la lista de chats, el contador y la
    # búsqueda muestran solo los directos (y «Mis notas»); un grupo o un tema no suena ni manda aviso push y nadie escribe
    # en él. Los avisos del sistema siguen entrando a sus temas y saliendo a Telegram. CHAT_GRUPOS_EN_PAUSA=false los vuelve.
    chat_grupos_en_pausa: bool = True
    # El puente con el grupo de Telegram (vacío = apagado).
    telegram_token: str = ""
    telegram_chat: str = ""
    telegram_usuario: str = ""
    # Los remitentes autorizados (2026-11-07): «id_de_telegram:usuario_de_qillqa,…». Con la lista, solo ellos registran
    # documentos y consultan, y cada documento queda a nombre de SU cuenta; sin ella, el grupo entero (como antes).
    telegram_cuentas: str = ""
    # El nombre corto de la MINI APP de Qillqa en @BotFather (2026-12-09,
    # `qillqa/docs/plataforma/propuesta-mini-app-telegram.md`): con él, los enlaces «Abrir en Qillqa» abren Qillqa
    # DENTRO de Telegram (`t.me/<bot>/<app>?startapp=…`); sin él, la web de siempre. Es el interruptor de la Mini App.
    telegram_mini_app: str = ""
    # A quién cita el aviso de cada tema en Telegram (2026-11-12): «clave_del_tema:usuario_de_qillqa|Nombre visible, …»
    # (el usuario, uno de TELEGRAM_CUENTAS). Vacía: los avisos no citan a nadie.
    telegram_citar: str = ""
    # La dirección pública de la web del anfitrión (QILLQA_URL_PUBLICA en Qillqa): el botón «Abrir en Qillqa» de los avisos
    # que salen a Telegram lleva a `<esta>/ir?a=<entidad>` (2026-11-09). Vacía: los avisos salen sin botón.
    qillqa_url_publica: str = ""


config = ConfigRimay()


def url_base() -> str:
    """La URL de su base: RIMAY_DATABASE_URL o, mientras no se separe, la documental."""
    return config.rimay_database_url or config.database_url


def raiz() -> Path:
    """La raíz de sus archivos: RIMAY_DIR (sola) o la raíz documental de Qillqa (la misma regla que app.config)."""
    if config.rimay_dir:
        return Path(config.rimay_dir)
    return Path(config.mdd_documentos) if config.mdd_documentos else Path(config.mdd_ruta) / "documentos"
