"""rimay/control_bot.py — lo que el administrador controla del bot de Telegram desde Qillqa (2026-11-14, Edison: «un
centro de control del bot… solo para el administrador»).

Vive en un solo ajuste de Rimay, `rimay_ajustes.telegram_control` (sin tabla nueva):

    {"pausado": false, "pausado_por": "", "pausado_en": "",
     "sincronizacion": {"sentido": "ninguno" | "salida" | "entrada" | "ambos", "archivos": false, "pegados": false,
                        "borrar": false, "por": "", "en": ""},
     "ordenes": {"<orden>": {"nivel": "equipo" | "administrador" | "apagada", "permitidos": [usuario…], "negados": [usuario…]}}}

- **Pausa (modo silencio)**: con `pausado`, el bot no escribe en el grupo (ni avisos, ni respuestas, ni temas nuevos);
  sigue leyendo, así que lo que llega al grupo entra igual a Qillqa. Lo que se publica en el chat durante la pausa no se
  copia después (no se acumula para soltarlo de golpe al reanudar).
- **Permisos de las órdenes**: el nivel de fábrica de cada orden (`Orden.permiso`) es un piso que no se baja: una orden de
  administración no pasa a ser del equipo. Encima se puede subir (`administrador`), apagar (`apagada`) o negarla a una
  cuenta (`negados`). `permitidos` deja pasar a una cuenta del equipo cuando la orden se subió o se apagó; nunca abre una
  orden de administración de fábrica. A quien administra no se le niega nada (no se queda fuera de su propio bot).
- **Sincronización** (2026-11-21, Edison: el PDF de un recibido salía a Telegram y volvía al chat, y el disco se llena):
  en qué sentido viaja el chat entre Qillqa y el grupo y si viajan los archivos. `sentido`: «ninguno» (el bot no escribe
  en el grupo ni deja entrar nada), «salida» (solo de Qillqa a Telegram), «entrada» (solo de Telegram a Qillqa) o
  «ambos». Con `archivos` apagado viaja solo el texto del chat: lo que una persona adjunta sale nombrado y lo que entra no
  se baja; los avisos del sistema suben sus archivos igual (2026-11-23, Edison: «tiene que mandar el archivo aquí»). Sin
  ajuste rige `SINCRONIZACION_DE_FABRICA`: desde el 2026-11-23, solo de Qillqa a Telegram y sin archivos (Edison: «que lo
  escrito en Telegram ya no entre al chat de Qillqa»). `pegados` (2026-11-23): si sale al grupo, tal cual, lo que una
  persona pega en Qillqa con el resultado de un prompt (un bloque que el sistema reconoce y registra); apagado de fábrica,
  porque al registrarlo el sistema publica su propio aviso en su tema y el grupo lo veía dos veces. `borrar` (2026-11-23,
  Edison: «borrar en Qillqa no debe borrar en Telegram»): si lo que se borra, se retira o se archiva en Qillqa borra también
  su copia en el grupo; apagado de fábrica, el grupo conserva lo que ya recibió (un tema archivado se cierra, no se borra).
- **Lo último que pasó**: el último envío aceptado y los errores recientes del Bot API, en memoria del proceso
  (`anotar`); se pierden al reiniciar, como el registro.

La lectura del ajuste se guarda unos segundos (`VIGENCIA_S`): el motor de órdenes es síncrono al decidir permisos y
cada envío consulta la pausa. Escribir el ajuste refresca la copia en el acto.
"""
from __future__ import annotations

import time
from collections import deque
from datetime import datetime, timezone

CLAVE = "telegram_control"
NIVELES = ("equipo", "administrador", "apagada")
SENTIDOS = ("ninguno", "salida", "entrada", "ambos")
# Por omisión (2026-11-21, Edison: «desactivado o como mucho solo chat sin archivos»): el chat en los dos sentidos, sin
# un solo archivo. Así nada se guarda dos veces y el equipo sigue conversando.
# Desde el 2026-11-23 (Edison: «desactivar la función de recibir mensajes desde Telegram hacia la app»): solo de Qillqa a
# Telegram. Los avisos del sistema siguen saliendo (cada tema y cada regla se apagan aparte en el centro del bot).
SINCRONIZACION_DE_FABRICA = {"sentido": "salida", "archivos": False, "pegados": False, "borrar": False, "por": "", "en": ""}
# Las que siempre responden: sin ellas nadie sabría qué hace el bot ni volvería a encontrarlo.
INTOCABLES = ("ayuda", "menu", "start")
VIGENCIA_S = 15.0
MAX_ERRORES = 20

# Los métodos del Bot API que escriben en el grupo: con la pausa no salen. Leer, borrar y contestar un botón, sí.
_ESCRIBEN = ("send", "edit", "copy", "forward", "createForumTopic", "pinChatMessage", "reopenForumTopic")

_COPIA: dict = {"valor": {}, "leido": 0.0}
_ULTIMO: dict = {}
_ERRORES: deque = deque(maxlen=MAX_ERRORES)


def limpio(valor) -> dict:
    """El ajuste con su forma completa y sin basura (puro): lo que no se reconoce se deja fuera."""
    v = dict(valor or {})
    ordenes = {}
    for nombre, regla in dict(v.get("ordenes") or {}).items():
        regla = dict(regla or {})
        nivel = regla.get("nivel") if regla.get("nivel") in NIVELES else ""
        permitidos = sorted({str(x).strip() for x in regla.get("permitidos") or [] if str(x).strip()})
        negados = sorted({str(x).strip() for x in regla.get("negados") or [] if str(x).strip()} - set(permitidos))
        if nivel or permitidos or negados:
            ordenes[str(nombre)] = {"nivel": nivel, "permitidos": permitidos, "negados": negados}
    return {"pausado": bool(v.get("pausado")), "pausado_por": str(v.get("pausado_por") or ""),
            "pausado_en": str(v.get("pausado_en") or ""), "sincronizacion": sincronizacion_limpia(v.get("sincronizacion")),
            "ordenes": ordenes}


def sincronizacion_limpia(valor) -> dict:
    """La sincronización con su forma completa (pura): un sentido que no se reconoce vuelve al de fábrica."""
    v = dict(valor or {}) if isinstance(valor, dict) else {}
    sentido = v.get("sentido") if v.get("sentido") in SENTIDOS else SINCRONIZACION_DE_FABRICA["sentido"]
    archivos = bool(v["archivos"]) if "archivos" in v else SINCRONIZACION_DE_FABRICA["archivos"]
    pegados = bool(v["pegados"]) if "pegados" in v else SINCRONIZACION_DE_FABRICA["pegados"]
    borrar = bool(v["borrar"]) if "borrar" in v else SINCRONIZACION_DE_FABRICA["borrar"]
    return {"sentido": sentido, "archivos": archivos, "pegados": pegados, "borrar": borrar, "por": str(v.get("por") or ""),
            "en": str(v.get("en") or "")}


def actual() -> dict:
    """La copia vigente del ajuste (sin ir a la base)."""
    return limpio(_COPIA["valor"])


def pausado() -> bool:
    return bool(_COPIA["valor"].get("pausado"))


def sincronizacion(valor: dict | None = None) -> dict:
    """La sincronización vigente (pura con `valor`; sin él, la copia)."""
    return (limpio(valor) if valor is not None else actual())["sincronizacion"]


def sale(valor: dict | None = None) -> bool:
    """¿Lo que se escribe en Qillqa (personas y avisos) sale al grupo? (puro con `valor`)"""
    return sincronizacion(valor)["sentido"] in ("salida", "ambos")


def entra(valor: dict | None = None) -> bool:
    """¿Lo que se escribe en el grupo entra al chat de Qillqa? (puro con `valor`)"""
    return sincronizacion(valor)["sentido"] in ("entrada", "ambos")


def con_archivos(valor: dict | None = None) -> bool:
    """¿Viajan los archivos (en el sentido que esté abierto)? (puro con `valor`)"""
    return sincronizacion(valor)["archivos"]


def con_pegados(valor: dict | None = None) -> bool:
    """¿Sale al grupo, tal cual, lo que una persona pega con el resultado de un prompt? (puro con `valor`)"""
    return sincronizacion(valor)["pegados"]


def borra_en_telegram(valor: dict | None = None) -> bool:
    """¿Lo que se borra, se retira o se archiva en Qillqa borra también su copia en el grupo? (puro con `valor`)"""
    return sincronizacion(valor)["borrar"]


def sale_lo_escrito(reconocido: bool, valor: dict | None = None) -> bool:
    """¿La copia de lo que escribió una persona sale al grupo? Sí, salvo que sea un bloque pegado que el sistema reconoció
    (el resultado de un prompt) y los pegados estén apagados (puro con `valor`). El sentido lo mira `encolar`."""
    return not reconocido or con_pegados(valor)


def callado(valor: dict | None = None) -> bool:
    """¿El bot no escribe nada en el grupo? Con la pausa o sin sincronización (puro con `valor`)."""
    v = limpio(valor) if valor is not None else actual()
    return v["pausado"] or v["sincronizacion"]["sentido"] == "ninguno"


def escribe(metodo: str) -> bool:
    """¿Este método del Bot API escribe en el grupo? (puro)"""
    return any(metodo.startswith(p) for p in _ESCRIBEN)


async def leer(forzar: bool = False) -> dict:
    """El ajuste, de la base si la copia venció. Nunca falla: sin base, sigue la copia de antes."""
    if not forzar and time.monotonic() - _COPIA["leido"] < VIGENCIA_S:
        return actual()
    try:
        from rimay.db import SesionRimay
        from rimay.modelos import AjusteRimay

        async with SesionRimay() as sesion:
            fila = await sesion.get(AjusteRimay, CLAVE)
            _COPIA["valor"] = limpio(fila.valor if fila else {})
    except Exception:  # noqa: BLE001 — sin la base (pruebas, arranque) rige lo último conocido
        pass
    _COPIA["leido"] = time.monotonic()
    return actual()


async def guardar(valor: dict) -> dict:
    """Escribe el ajuste entero (ya validado) y refresca la copia."""
    from rimay.db import SesionRimay
    from rimay.modelos import AjusteRimay

    valor = limpio(valor)
    async with SesionRimay() as sesion:
        fila = await sesion.get(AjusteRimay, CLAVE)
        if fila:
            fila.valor = valor
        else:
            sesion.add(AjusteRimay(clave=CLAVE, valor=valor))
        await sesion.commit()
    _COPIA.update(valor=valor, leido=time.monotonic())
    return actual()


def con_pausa(valor: dict, pausar: bool, por: str, ahora: datetime | None = None) -> dict:
    """El ajuste con la pausa puesta o quitada (puro)."""
    v = limpio(valor)
    if pausar:
        v.update(pausado=True, pausado_por=por, pausado_en=(ahora or datetime.now(timezone.utc)).isoformat())
    else:
        v.update(pausado=False, pausado_por="", pausado_en="")
    return v


def con_sincronizacion(valor: dict, sentido: str, archivos: bool, por: str, ahora: datetime | None = None,
                       pegados: bool | None = None, borrar: bool | None = None) -> dict:
    """El ajuste con otra sincronización (puro). `ValueError` con el motivo para la persona si el sentido no existe.
    `pegados` y `borrar` sin dar conservan los vigentes."""
    if sentido not in SENTIDOS:
        raise ValueError(f"Sentido desconocido: use {', '.join(SENTIDOS)}.")
    v = limpio(valor)
    pegados = v["sincronizacion"]["pegados"] if pegados is None else bool(pegados)
    borrar = v["sincronizacion"]["borrar"] if borrar is None else bool(borrar)
    v["sincronizacion"] = {"sentido": sentido, "archivos": bool(archivos) and sentido != "ninguno",
                           "pegados": pegados and sentido in ("salida", "ambos"), "borrar": borrar, "por": por,
                           "en": (ahora or datetime.now(timezone.utc)).isoformat()}
    return v


def con_orden(valor: dict, nombre: str, nivel: str, permitidos: list[str], negados: list[str], de_fabrica: str) -> dict:
    """El ajuste con la regla de una orden (puro). `ValueError` con el motivo para la persona si no procede."""
    if nivel and nivel not in NIVELES:
        raise ValueError(f"Nivel desconocido: use {', '.join(NIVELES)}.")
    if nombre in INTOCABLES and (nivel == "apagada" or negados):
        raise ValueError(f"/{nombre} siempre responde: sin ella nadie encuentra las demás.")
    if de_fabrica == "administrador" and nivel == "equipo":
        raise ValueError(f"/{nombre} es de administración de fábrica: no se abre al equipo.")
    v = limpio(valor)
    v["ordenes"][nombre] = {"nivel": "" if nivel == de_fabrica else nivel, "permitidos": permitidos, "negados": negados}
    return limpio(v)


def nivel_de(nombre: str, de_fabrica: str, valor: dict | None = None) -> str:
    """El nivel vigente de una orden: el ajustado, o el de fábrica (puro con `valor`; sin él, la copia)."""
    regla = (limpio(valor) if valor is not None else actual())["ordenes"].get(nombre) or {}
    nivel = regla.get("nivel") or de_fabrica
    return de_fabrica if de_fabrica == "administrador" and nivel == "equipo" else nivel


def motivo(nombre: str, de_fabrica: str, cuenta: str | None, es_admin: bool, valor: dict | None = None) -> str:
    """Por qué el ajuste le niega la orden a esta cuenta, o "" (puro con `valor`). Lo de fábrica lo decide el motor."""
    if es_admin:
        return ""
    regla = (limpio(valor) if valor is not None else actual())["ordenes"].get(nombre) or {}
    if cuenta and cuenta in regla.get("negados", []):
        return "El administrador no le dio permiso para esta orden."
    nivel = nivel_de(nombre, de_fabrica, valor)
    if nivel == "equipo" or (cuenta and cuenta in regla.get("permitidos", []) and de_fabrica == "equipo"):
        return ""
    if nivel == "apagada":
        return "Esta orden está apagada por el administrador."
    return "Esta orden es solo para el administrador de Qillqa."


def anotar(metodo: str, codigo: int, descripcion: str = "") -> None:
    """El resultado de una llamada que escribe en el grupo: el último aceptado y los errores recientes."""
    if not escribe(metodo):
        return
    ahora = datetime.now(timezone.utc).isoformat()
    if codigo == 200:
        _ULTIMO.update(metodo=metodo, en=ahora)
    else:
        _ERRORES.appendleft({"metodo": metodo, "codigo": int(codigo), "descripcion": (descripcion or "")[:300], "en": ahora})


def ultimo() -> dict:
    return dict(_ULTIMO)


def errores() -> list[dict]:
    return list(_ERRORES)
