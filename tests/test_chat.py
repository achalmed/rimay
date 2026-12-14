"""tests/test_chat.py — reglas puras del chat (servicios/chat.py): menciones, clave del
directo, entidades válidas, permisos por clase de canal y texto de un mensaje automático.
Sin base de datos. Uso: cd backend && .venv/bin/python -m pytest -q tests/test_chat.py
"""
import os
from types import SimpleNamespace as NS

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://x:y@127.0.0.1/z")
os.environ.setdefault("JWT_SECRET", "prueba")

from rimay import chat  # noqa: E402


def test_menciones_clave_directo_y_entidades():
    assert chat.menciones("Hola @ana y @luis.perez, mira @nadie", {"ana", "luis.perez"}) == ["ana", "luis.perez"]
    assert chat.clave_directo(7, 2) == chat.clave_directo(2, 7) == "u:2-u:7"
    assert chat.entidad_valida("doc:95") and chat.entidad_valida("comision:educacion") and chat.entidad_valida("entrada:12")
    assert not chat.entidad_valida("doc") and not chat.entidad_valida("x:1") and not chat.entidad_valida("")
    for clave in ("pieza:4", "rend:2", "norma:ley_27444", "anuncio:7"):   # 2026-11-12
        assert chat.entidad_valida(clave), clave
    for clave in ("observatorio:presupuesto", "inteligencia:hoy"):       # 2026-11-12, los avisos de módulo
        assert chat.entidad_valida(clave), clave


def test_los_adjuntos_de_un_aviso_se_enlazan_al_chat(tmp_path, monkeypatch):
    """Los adjuntos de un aviso de módulo van al chat como ENLACE DURO (2026-11-12): el original sigue donde estaba, para
    Telegram, y el disco no se duplica (mismo inodo)."""
    monkeypatch.setattr(chat, "raiz", lambda: tmp_path / "rimay")
    origen = tmp_path / "graficos" / "gasto.png"
    origen.parent.mkdir()
    origen.write_bytes(b"\x89PNG prueba")
    hechos = chat.archivos_de_adjuntos([{"nombre": "gasto.png", "ruta": str(origen)},
                                        {"nombre": "falta.png", "ruta": str(tmp_path / "no-existe.png")}])
    assert len(hechos) == 1 and origen.exists()
    a = hechos[0]
    assert a["nombre"] == "gasto.png" and a["bytes"] == len(b"\x89PNG prueba") and len(a["sha256"]) == 64
    assert a["archivo"].startswith("chat/") and (tmp_path / "rimay" / a["archivo"]).read_bytes() == origen.read_bytes()
    assert chat.archivos_de_adjuntos([{"nombre": "gasto.png", "ruta": str(origen)}])[0]["archivo"] == a["archivo"]   # misma copia
    assert chat.archivos_de_adjuntos(None) == [] and chat.archivos_de_adjuntos([{"nombre": "x"}]) == []
    assert os.stat(origen).st_ino == os.stat(tmp_path / "rimay" / a["archivo"]).st_ino


def test_sin_enlace_solo_se_copia_una_imagen_pequena(tmp_path, monkeypatch):
    """Si el enlace duro falla (otro disco), se copia solo una imagen de hasta 2 MB; un PDF no se duplica (2026-11-12)."""
    monkeypatch.setattr(chat, "raiz", lambda: tmp_path / "rimay")

    def sin_enlace(*_a, **_k):
        raise OSError(18, "Invalid cross-device link")

    monkeypatch.setattr(os, "link", sin_enlace)
    grafico, pdf, grande = tmp_path / "g.png", tmp_path / "oficio.pdf", tmp_path / "grande.png"
    grafico.write_bytes(b"png")
    pdf.write_bytes(b"%PDF-1.7")
    grande.write_bytes(b"0" * (chat.MAX_COPIA + 1))
    hechos = chat.archivos_de_adjuntos([{"nombre": "g.png", "ruta": str(grafico)}, {"nombre": "oficio.pdf", "ruta": str(pdf)},
                                        {"nombre": "grande.png", "ruta": str(grande)}])
    assert [h["nombre"] for h in hechos] == ["g.png"]
    copia = tmp_path / "rimay" / hechos[0]["archivo"]
    assert copia.read_bytes() == b"png" and os.stat(copia).st_ino != os.stat(grafico).st_ino


def test_permisos_por_clase_de_canal():
    admin, asesor, invitado = NS(rol="administrador"), NS(rol="asesor"), NS(rol="invitado")
    tema = NS(clase="tema", visibilidad="equipo", archivado=False)
    grupo = NS(clase="grupo", visibilidad="privado", archivado=False)
    archivado = NS(clase="tema", visibilidad="equipo", archivado=True)
    assert chat.puede_leer(tema, asesor, False) and chat.puede_escribir(tema, asesor, False)
    assert not chat.puede_leer(tema, invitado, True)
    assert not chat.puede_leer(grupo, asesor, False) and chat.puede_leer(grupo, asesor, True)
    assert chat.puede_leer(archivado, admin, False) and not chat.puede_escribir(archivado, admin, False)
    assert not chat.puede_leer(archivado, asesor, False)




def test_el_tablero_esta_completo():
    """Cada tema del tablero tiene sección, lugar en el orden y un solo flujo (2026-11-09)."""
    claves = {c["clave"] for c in chat.FABRICA + chat.temas_propios()}
    assert set(chat.FLUJO_DE) <= claves and set(chat.UN_SOLO_AVISO) <= claves
    assert claves <= set(chat.ORDEN_TEMAS)
    assert all(chat.CATEGORIA_FABRICA.get(c) in chat.CATEGORIAS for c in claves)
    assert chat.CATEGORIA_FABRICA["recibidos"] == chat.CATEGORIA_FABRICA["recibidos-atendidos"] == "Mesa de Partes"
    assert set(chat.TABLERO) <= claves and set(chat.ARCHIVADOS_TABLERO) <= set(chat.FLUJO_DE)
    assert sum(len(v) for v in chat.FLUJOS.values()) == len(chat.FLUJO_DE)       # ningún tema en dos flujos


def test_el_canal_de_un_proyecto_con_su_nombre_vigente():
    """«<código> · <título>» copiado al crear el canal se muestra con lo vigente; lo renombrado queda (2026-11-12)."""
    np = chat.nombre_de_proyecto
    # Llegó el número oficial: el título de entonces sigue, el código es el de hoy.
    assert np("PL-2026-3 · Ley de agua potable", "PL 12345/2026-CR", "PL 12345/2026-CR — Ley de agua potable") \
        == "PL 12345/2026-CR · Ley de agua potable"
    # Se corrigió el título: el código de entonces sigue.
    assert np("PL-2026-3 · Ley de agua", "PL-2026-3", "PL-2026-3 — Ley de agua potable y saneamiento") \
        == "PL-2026-3 · Ley de agua potable y saneamiento"
    # La etiqueta corta el título a 80: el de entonces, entero, gana.
    largo = "Ley " + "x" * 100
    assert np(f"PL-1 · {largo}", "PL-2", f"PL-2 — {largo[:80]}") == f"PL-2 · {largo}"[:120]
    # Lo renombró una persona, o no se sabe: queda.
    assert np("Agua potable (equipo)", "PL-1", "PL-1 — Ley de agua potable") == "Agua potable (equipo)"
    assert np("Otro · Tema", "PL-1", "PL-1 — Ley de agua potable") == "Otro · Tema"
    assert np("PL-1 · Ley de agua", "PL-1", "") == "PL-1 · Ley de agua"
    # Sin código (larga = el título).
    assert np(" · Ley de agua", "Ley de agua potable", "Ley de agua potable") == "Ley de agua potable"


def test_lo_que_se_difunde_en_vivo_lleva_su_etiqueta(monkeypatch):
    """`vigentes_seguro` nombra lo vinculado del mensaje en vivo; si el anfitrión falla, sale sin etiqueta (2026-11-12)."""
    import asyncio

    async def bien(claves):
        return {c: f"«{c}»" for c in claves}

    async def mal(_claves):
        raise RuntimeError("anfitrión caído")

    monkeypatch.setattr(chat, "nombres_vigentes", bien)
    assert asyncio.run(chat.vigentes_seguro({"doc:1", ""})) == {"doc:1": "«doc:1»"}
    assert asyncio.run(chat.vigentes_seguro({""})) == {}
    monkeypatch.setattr(chat, "nombres_vigentes", mal)
    assert asyncio.run(chat.vigentes_seguro({"doc:1"})) == {}


def test_busqueda_sin_tildes_y_por_comienzo_de_palabra():
    """«presupu» encuentra «Presupuesto» (2026-11-13): el término va sin tildes ni mayúsculas, palabra por palabra
    (todas deben estar) y al comienzo de una palabra; el texto completo en español sigue como alternativa."""
    from sqlalchemy.dialects import postgresql

    assert chat.terminos_busqueda("Presupuesto  ÑANDÚ presupuesto, ¿qué? 2027") == ["presupuesto", "nandu", "que", "2027"]
    assert chat.terminos_busqueda("  ¿?  ") == []
    assert len(chat.terminos_busqueda(" ".join(f"p{i}" for i in range(20)))) == 8
    # Las dos tiras de `translate` se corresponden letra por letra.
    assert len(chat._TILDES_DE) == len(chat._TILDES_A)
    compilado = chat.condicion_busqueda("Presupu LEY").compile(dialect=postgresql.dialect())
    sql, params = str(compilado), compilado.params
    assert sql.count("translate(lower(mensajes.texto)") == 2 and " AND " in sql and " OR " in sql and "to_tsvector('spanish'" in sql
    assert params["t0"] == r"\mpresupu" and params["t1"] == r"\mley" and params["q"] == "Presupu LEY"
    # Sin palabras útiles, solo el texto completo.
    assert "translate" not in str(chat.condicion_busqueda("¿?").compile(dialect=postgresql.dialect()))


def test_en_la_semana_solo_la_actividad_de_la_agenda_es_de_un_aviso_vivo():
    """2026-12-11: las actividades de tipo «Semana de representación» van a su tema. Los pedidos y el informe comparten
    la entidad de la semana («sr:7») y ninguno reemplaza a otro; la actividad («evento:9») sí deja solo su último aviso."""
    assert chat.en_flujo("representacion", "evento:9") == "representacion"
    assert chat.en_flujo("representacion", "sr:7") == "" and chat.en_flujo("representacion", "") == ""
    assert chat.en_flujo("agenda", "evento:9") == "agenda" and chat.en_flujo("recibidos", "entrada:3") == "recibidos"
    assert chat.en_flujo("general", "evento:9") == ""
