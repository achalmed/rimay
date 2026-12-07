"""El catálogo de órdenes (docs/catalogo-de-ordenes.md) se genera desde el registro y no puede quedar viejo."""

from rimay import catalogo


def test_el_catalogo_esta_al_dia():
    assert catalogo.RUTA.read_text(encoding="utf-8") == catalogo.generar(), (
        "docs/catalogo-de-ordenes.md quedó viejo: python -m rimay.catalogo --aplicar")


def test_el_catalogo_trae_cada_orden_con_su_ancla_y_cada_tema():
    from rimay import chat, ordenes

    texto = catalogo.generar()
    for o in ordenes.REGISTRO:
        assert f'id="{catalogo._ancla(o.nombre)}"' in texto, o.nombre
    for clave in chat.ORDEN_TEMAS:
        assert f"(`{clave}`)" in texto, clave
