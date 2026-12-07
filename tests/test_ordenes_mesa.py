"""Las órdenes de Mesa de Partes que consultan y gestionan (2026-11-10): puras, con «recibidos.v1» e «identidad.v1»
simulados. Datos inventados y neutros."""
import asyncio
import html
import importlib
import re
from datetime import date, timedelta

import pytest
import tiqsi.modulo

HOY = date.today()


def _ficha(n=128, **extra):
    base = {"id": n, "registro": f"REC-2026-{n:05d}", "asunto": "Pedido de agua potable", "documento": "Oficio 12-2026",
            "remitente": "Municipalidad Distrital de Ejemplo", "remitente_cargo": "Alcalde", "estado": "nueva",
            "etiqueta_estado": "Nueva", "atencion": "responder", "etiqueta_atencion": "Responder", "abierta": True,
            "responsable_id": None, "responsable": "", "plazo": (HOY + timedelta(days=3)).isoformat(),
            "fecha_documento": "2026-11-03", "fecha_recepcion": "2026-11-04", "tipo_documental": "obra_publica",
            "etiqueta_materia": "Obra pública", "distrito": "Ejemplo", "provincia": "Provincia Uno", "departamento": "Región Uno",
            "nota": "", "casos": [{"id": 12, "tipo": "cui", "tipo_etiqueta": "CUI", "clave": "2345678", "titulo": "Agua y desagüe"}],
            "acciones": [{"descripcion": "Pedir el expediente técnico", "responsable": "Ana Pérez",
                          "plazo": (HOY + timedelta(days=5)).isoformat()}],
            "adjuntos": [{"nombre": "REC-2026-00128_OF-12.pdf", "ruta": "/no/existe/REC-2026-00128_OF-12.pdf"}],
            "seguimiento_publico": False, "respuesta_documento_id": None}
    base.update(extra)
    return base


class _Recibidos:
    """«recibidos.v1» simulado: guarda lo que se le pidió."""

    def __init__(self, fichas=None):
        self.fichas = {x["id"]: x for x in (fichas or [_ficha()])}
        self.llamadas = []

    # Las filas de la analítica: como Punku, sin `remitente_persona_id` ni `remitente_institucion_id`.
    _DE_LA_FILA = ("id", "registro", "asunto", "documento", "remitente_cargo", "estado", "abierta", "responsable",
                   "plazo", "fecha_recepcion", "tipo_documental", "via", "clase", "resumen", "distrito", "provincia")

    def _filas(self, filtros):
        filas = [{**{k: x.get(k) for k in self._DE_LA_FILA}, "entidad": x["remitente"], "estado_etiqueta": x["etiqueta_estado"]}
                 for x in self.fichas.values()]
        texto = (filtros or {}).get("texto")
        if texto and texto in self.textos:   # como la `q` de la analítica: también en el remitente y el resumen
            filas = [x for x in filas if any(texto.lower() in str(x.get(c) or "").lower()
                                             for c in ("asunto", "documento", "entidad", "resumen"))]
        return filas

    textos: tuple = ()     # los textos que este falso sí filtra (los demás, como siempre: todo)

    async def listar(self, filtros=None, limite=50, orden="recientes"):
        self.llamadas.append(("listar", dict(filtros or {}), limite, orden))
        filas = self._filas(filtros)
        return {"total": len(filas), "items": filas[:limite]}

    async def exportar_filas(self, filtros=None, orden="recientes"):
        self.llamadas.append(("exportar_filas", dict(filtros or {}), orden))
        filas = self._filas(filtros)
        return {"total": len(filas), "columnas": ["Registro", "Remitente", "Cargo", "Asunto", "Resumen"],
                "filas": [[x["registro"], x["entidad"], x["remitente_cargo"], x["asunto"], x["resumen"] or ""] for x in filas]}

    async def exportar_csv(self, filtros=None, orden="recientes"):
        self.llamadas.append(("exportar_csv", dict(filtros or {}), orden))
        return {"total": 1, "nombre": "mesa-de-partes-20261110-1000.csv", "contenido": b"\xef\xbb\xbfRegistro;Asunto\r\n"}

    async def ficha_completa(self, n):
        return self.fichas.get(int(n))

    async def ficha(self, n):
        return self.fichas.get(int(n))

    async def vocabulario(self):
        return {"atenciones": {"responder": "Responder", "agendar": "Agendar", "emitir_opinion": "Emitir opinión",
                               "interceder": "Interceder", "conocimiento": "Para conocimiento"},
                "vias": {"std": "STD", "correo": "Correo", "mano": "A mano"},
                "materias": {"obra_publica": "Obra pública", "proyecto_inversion": "Proyecto de inversión",
                             "ejecucion_presupuestal": "Ejecución presupuestal", "presupuestal": "Presupuesto"},
                "tipos_accion": {"accion": "Acción de la entidad", "reiterar": "Reiterar el pedido"}}

    async def casos(self, filtros=None, limite=50):
        self.llamadas.append(("casos", dict(filtros or {}), limite))
        return {"total": 1, "items": [{"id": 12, "tipo": "cui", "tipo_etiqueta": "CUI", "clave": "2345678",
                                       "titulo": "Agua y desagüe", "entidad": "Municipalidad", "n_documentos": 3, "n_pendientes": 1}]}

    async def acciones_pendientes(self, responsable_id=None, entrada_id=None, limite=50):
        self.llamadas.append(("acciones_pendientes", responsable_id, entrada_id, limite))
        return {"total": 1, "items": [{"id": 5, "descripcion": "Reiterar el pedido", "caso_tipo_etiqueta": "CUI",
                                       "caso_clave": "2345678", "responsable": "Ana Pérez", "plazo": HOY.isoformat()}]}

    def _cambio(self, nombre, n, **campos):
        self.llamadas.append((nombre, n, campos))
        x = self.fichas[n]
        return {**x, **{k: v for k, v in campos.items() if k in x}}

    async def asignar_responsable(self, entrada_id, responsable_id, usuario_id):
        return {**self._cambio("asignar_responsable", entrada_id, responsable_id=responsable_id, usuario_id=usuario_id),
                "responsable": "Rosa Quispe" if responsable_id else "", "estado": "en_atencion", "etiqueta_estado": "En atención"}

    async def clasificar_atencion(self, entrada_id, atencion, usuario_id):
        return self._cambio("clasificar_atencion", entrada_id, atencion=atencion, usuario_id=usuario_id)

    async def cambiar_plazo(self, entrada_id, plazo, usuario_id):
        return self._cambio("cambiar_plazo", entrada_id, plazo=plazo, usuario_id=usuario_id)

    async def cambiar_materia(self, entrada_id, materia, usuario_id):
        return self._cambio("cambiar_materia", entrada_id, materia=materia, usuario_id=usuario_id)

    async def anotar(self, entrada_id, texto, usuario_id):
        return self._cambio("anotar", entrada_id, texto=texto, usuario_id=usuario_id)

    async def archivar(self, entrada_id, usuario_id, motivo="", motivo_publico=""):
        if self.fichas[entrada_id]["estado"] == "archivada":
            raise ValueError("El recibido ya está archivado.")
        return {**self._cambio("archivar", entrada_id, motivo=motivo, usuario_id=usuario_id), "estado": "archivada",
                "etiqueta_estado": "Archivada"}

    async def reabrir(self, entrada_id, usuario_id):
        return self._cambio("reabrir", entrada_id, usuario_id=usuario_id)

    async def registrar_accion(self, caso_id, descripcion, usuario_id, tipo="accion", plazo="", responsable_id=None, quien=""):
        self.llamadas.append(("registrar_accion", caso_id, {"descripcion": descripcion, "usuario_id": usuario_id, "tipo": tipo,
                                                            "plazo": plazo, "responsable_id": responsable_id}))
        return {"id": 9, "caso_id": caso_id, "plazo": plazo, "caso_clave": "2345678", "caso_titulo": "Agua y desagüe"}


class _Identidad:
    async def cuentas(self):
        return [{"id": 7, "usuario": "ana", "nombre": "Ana Pérez", "rol": "asesor", "activo": True},
                {"id": 8, "usuario": "rosa", "nombre": "Rosa Quispe", "rol": "asesor", "activo": True, "cargo": "Asistente"},
                {"id": 9, "usuario": "rosario", "nombre": "Rosario Mamani", "rol": "asesor", "activo": True},
                {"id": 10, "usuario": "visita", "nombre": "Rosa Invitada", "rol": "invitado", "activo": True},
                {"id": 11, "usuario": "rosaura", "nombre": "Rosaura Baja", "rol": "asesor", "activo": False}]


def _grupo(monkeypatch, recibidos, identidad=None):
    identidad = identidad if identidad is not None else _Identidad()
    monkeypatch.setattr(tiqsi.modulo, "opcional",
                        lambda nombre: {"recibidos.v1": recibidos, "identidad.v1": identidad}.get(nombre))
    importlib.reload(importlib.import_module("rimay.ordenes_extra.mesa"))


def _ctx(registro, tema="", **k):
    datos = {"cuenta": "ana", "usuario_id": 7, "rol": "asesor", "tema": tema, "canal_id": 3}
    datos.update(k)
    return registro.Contexto(**datos)


def _atiende(registro, texto, ctx):
    return asyncio.run(registro.atender(texto, ctx))


def _plano(html):
    return re.sub(r"<[^>]+>", "", html)


# --- registro y forma ----------------------------------------------------------------------------------------------

def test_las_ordenes_del_grupo_son_validas_y_pocas_van_al_menu(registro, monkeypatch):
    from rimay import chat
    from rimay.ordenes_extra import mesa

    _grupo(monkeypatch, _Recibidos())
    propias = [o for o in registro.REGISTRO if o.manejar and o.manejar.__module__ == mesa.__name__]
    assert len(propias) >= 20
    assert all(re.fullmatch(r"[a-z0-9_]{1,32}", n) for o in propias for n in (o.nombre, *o.alias))
    assert all(set(o.temas) <= set(chat.ORDEN_TEMAS) for o in propias)
    assert set(mesa.FILTRO_DEL_TEMA) == set(mesa.TEMAS) <= set(chat.ORDEN_TEMAS)
    nuevas_en_menu = [o.nombre for o in propias if o.menu and o.nombre != "recibido"]
    assert len(nuevas_en_menu) <= 8
    assert all(not o.menu for o in propias if o.escribe)
    assert {o.nombre for o in propias if o.escribe} == {"asignar_recibido", "clasificar", "plazo_recibido", "materia",
                                                        "nota_recibido", "archivar_recibido", "reabrir_recibido", "accion_caso",
                                                            "vincular_respuesta", "vincular_atencion"}
    assert not any("elimin" in n or "borr" in n for o in propias for n in (o.nombre, *o.alias))
    # Los atajos del catálogo llevan a las mismas órdenes.
    assert registro.buscar_orden("mp_congreso_ver").nombre == "recibido"
    assert registro.buscar_orden("mp_nacional_derivar").nombre == "asignar_recibido"
    assert registro.buscar_orden("mp_conocimiento_recuperar").nombre == "reabrir_recibido"
    assert registro.buscar_orden("mp_region_pendientes").nombre == "mp_region"
    # Los «_pendientes» que el catálogo pide con [responsable] son variantes propias: un alias no lleva su argumento.
    assert registro.buscar_orden("mp_fisico_pendientes").nombre == "mp_fisico_pendientes"


def test_el_atajo_de_la_region_sale_del_entorno(registro, monkeypatch):
    from rimay.config import config

    monkeypatch.setattr(config, "departamento_despacho", "Región Uno")
    _grupo(monkeypatch, _Recibidos())
    assert registro.buscar_orden("mp_region_uno").nombre == "mp_region"
    assert registro.buscar_orden("mp_region_uno_ver").nombre == "recibido"


# --- listas ---------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("tema, esperado", [
    ("recibidos-congreso", {"tema_chat": "recibidos-congreso", "estado": "abiertas"}),
    ("recibidos", {"tema_chat": "recibidos", "estado": "abiertas"}),
    ("recibidos-atendidos", {"estado": "respondida"}),
    ("atendidos-agendados", {"vencidos": True, "estado": "abiertas"}),   # «Notificaciones · Plazos» (2026-11-23)
    ("atendidos-conocimiento", {"estado": "archivada", "atencion": "conocimiento"}),
    ("general", {"estado": "abiertas"}),
    ("", {"estado": "abiertas"}),
])
def test_recibidos_filtra_por_el_tema(registro, monkeypatch, tema, esperado):
    falso = _Recibidos()
    _grupo(monkeypatch, falso)
    r = _atiende(registro, "/recibidos", _ctx(registro, tema))
    assert falso.llamadas[-1][1] == esperado
    assert "N.º 128" in r.texto or "128" in _plano(r.texto)
    assert r.botones[0].orden == "/recibido 128"


def test_recibidos_con_filtros_escritos(registro, monkeypatch):
    falso = _Recibidos()
    _grupo(monkeypatch, falso)
    _atiende(registro, "/recibidos agua entidad=Gobierno Regional desde=01/11/2026 estado=todos canal=std atención=conocimiento",
             _ctx(registro, "recibidos-region"))
    assert falso.llamadas[-1][1] == {"tema_chat": "recibidos-region", "texto": "agua", "entidad": "Gobierno Regional",
                                     "desde": "2026-11-01", "canal": "std", "atencion": "conocimiento"}
    _atiende(registro, "/recibidos origen=todos responsable=@rosa orden=plazo", _ctx(registro, "recibidos-congreso"))
    assert falso.llamadas[-1][1:] == ({"estado": "abiertas", "responsable": "8"}, 10, "plazo")
    _atiende(registro, "/recibidos sin", _ctx(registro))
    assert falso.llamadas[-1][1] == {"estado": "abiertas", "sin_responsable": True}
    _atiende(registro, "/recibidos respondidos", _ctx(registro))
    assert falso.llamadas[-1][1] == {"estado": "respondida"}


def test_recibidos_con_un_filtro_que_no_existe_o_una_persona_ambigua(registro, monkeypatch):
    _grupo(monkeypatch, _Recibidos())
    assert "No conozco el filtro «color»" in _atiende(registro, "/recibidos color=rojo", _ctx(registro)).texto
    t = _atiende(registro, "/recibidos responsable=ros", _ctx(registro)).texto
    assert "@rosa" in t and "@rosario" in t and "visita" not in t and "rosaura" not in t   # ni invitados ni inactivos
    assert "no es una fecha" in _atiende(registro, "/recibidos desde=ayer", _ctx(registro)).texto


def test_la_lista_larga_ofrece_el_csv_con_los_mismos_filtros(registro, monkeypatch):
    falso = _Recibidos([_ficha(n) for n in range(100, 115)])
    _grupo(monkeypatch, falso)
    r = _atiende(registro, "/recibidos entidad=Municipalidad", _ctx(registro, "recibidos-congreso"))
    assert "… y 5 más" in r.texto and "/recibidos_csv entidad=Municipalidad" in r.texto
    assert any(b.orden == "/recibidos_csv entidad=Municipalidad" for b in r.botones)
    # El CSV, en el mismo tema, pide lo mismo (en un tema, por sus filas: sin lo reservado).
    filtros = {"tema_chat": "recibidos-congreso", "estado": "abiertas", "entidad": "Municipalidad"}
    r = _atiende(registro, "/recibidos_csv entidad=Municipalidad", _ctx(registro, "recibidos-congreso"))
    assert ("exportar_filas", filtros, "recientes") in falso.llamadas and ("listar", filtros, 5000, "recientes") in falso.llamadas
    assert r.adjuntos[0].nombre.endswith(".csv") and r.adjuntos[0].contenido.startswith(b"\xef\xbb\xbf")
    assert r.adjuntos[0].tipo == "text/csv" and "15 recibidos" in r.texto
    assert r.adjuntos[0].contenido.decode("utf-8-sig").count("Municipalidad Distrital de Ejemplo") == 15
    # En «Mis notas», el CSV de Punku tal cual.
    _atiende(registro, "/recibidos_csv entidad=Municipalidad", _ctx(registro, "recibidos-congreso", privado=True))
    assert falso.llamadas[-1] == ("exportar_csv", filtros, "recientes")


def test_los_atajos_del_catalogo_llevan_su_filtro(registro, monkeypatch):
    falso = _Recibidos()
    _grupo(monkeypatch, falso)
    _atiende(registro, "/mp_congreso_pendientes", _ctx(registro, "general"))
    assert falso.llamadas[-1][1] == {"tema_chat": "recibidos-congreso", "estado": "abiertas"}
    _atiende(registro, "/mp_region Provincia Uno", _ctx(registro))
    assert falso.llamadas[-1][1] == {"tema_chat": "recibidos-region", "estado": "abiertas", "lugar": "Provincia Uno"}
    _atiende(registro, "/mp_conocimiento desde=2026-10-01", _ctx(registro, "recibidos"))
    assert falso.llamadas[-1][1] == {"estado": "archivada", "atencion": "conocimiento", "desde": "2026-10-01"}


def test_los_atajos_toman_el_argumento_que_documenta_el_catalogo(registro, monkeypatch):
    falso = _Recibidos()
    _grupo(monkeypatch, falso)
    # [responsable] en los «_pendientes»: pasa por las cuentas del equipo.
    _atiende(registro, "/mp_nacional_pendientes Quispe", _ctx(registro, "general"))
    assert falso.llamadas[-1][1] == {"tema_chat": "recibidos", "estado": "abiertas", "responsable": "8"}
    _atiende(registro, "/mp_agendado_pendientes @rosario", _ctx(registro))
    assert falso.llamadas[-1][1] == {"atencion": "agendar", "estado": "abiertas", "responsable": "9"}
    assert "@rosa" in _atiende(registro, "/mp_congreso_pendientes Ros", _ctx(registro)).texto   # ambigua: no se adivina
    # [desde] [hasta]: una o dos fechas sueltas.
    _atiende(registro, "/mp_respondidos 01/11/2026 10/11/2026", _ctx(registro))
    assert falso.llamadas[-1][1] == {"estado": "respondida", "desde": "2026-11-01", "hasta": "2026-11-10"}
    _atiende(registro, "/mp_conocimiento 01/10/2026", _ctx(registro))
    assert falso.llamadas[-1][1] == {"estado": "archivada", "atencion": "conocimiento", "desde": "2026-10-01"}
    _atiende(registro, "/mp_agendados 2026-11-01", _ctx(registro))
    assert falso.llamadas[-1][1] == {"atencion": "agendar", "estado": "abiertas", "desde": "2026-11-01"}
    assert "Sobran fechas" in _atiende(registro, "/mp_respondidos 01/11 02/11 03/11", _ctx(registro)).texto
    # [provincia] [estado] en la región: el estado en un borde no se come el lugar.
    _atiende(registro, "/mp_region Provincia Uno todos", _ctx(registro))
    assert falso.llamadas[-1][1] == {"tema_chat": "recibidos-region", "lugar": "Provincia Uno"}
    _atiende(registro, "/mp_region_pendientes Ejemplo pendientes", _ctx(registro))
    assert falso.llamadas[-1][1] == {"tema_chat": "recibidos-region", "estado": "abiertas", "lugar": "Ejemplo"}


@pytest.mark.parametrize("args, esperado", [
    ("congreso", {"tema_chat": "recibidos-congreso", "estado": "abiertas"}),
    ("del Congreso", {"tema_chat": "recibidos-congreso", "estado": "abiertas"}),
    ("de la región", {"tema_chat": "recibidos-region", "estado": "abiertas"}),
    ("en físico todos", {"tema_chat": "recibidos-fisico"}),
    ("agua potable nuevos", {"tema_chat": "recibidos", "estado": "nueva", "texto": "agua potable"}),
    ("Gobierno Regional", {"tema_chat": "recibidos", "estado": "abiertas", "texto": "Gobierno Regional"}),
])
def test_el_texto_libre_de_una_lista_dice_el_origen_o_el_estado(registro, monkeypatch, args, esperado):
    falso = _Recibidos()
    _grupo(monkeypatch, falso)
    _atiende(registro, f"/recibidos {args}", _ctx(registro, "recibidos"))
    assert falso.llamadas[-1][1] == esperado


def test_la_frase_de_recibidos_pide_un_origen_y_no_toma_un_acuse(registro, monkeypatch):
    from rimay import intenciones

    falso = _Recibidos()
    _grupo(monkeypatch, falso)
    ctx = _ctx(registro, "recibidos")
    # En respuesta al bot (modo estricto), un acuse es conversación.
    for acuse in ("Recibidos de conformidad, gracias", "Recibidos de conformidad", "Recibidos, gracias",
                  "Recibidos del congreso, gracias"):
        assert intenciones.a_orden(acuse, ctx, estricto=True) is None, acuse
    assert intenciones.a_orden("recibidos del Congreso", ctx, estricto=True) == "/recibidos Congreso"
    assert intenciones.a_orden("bot, recibidos de la región pendientes", ctx) == "/recibidos región pendientes"
    _atiende(registro, "bot, recibidos del congreso", ctx)
    assert falso.llamadas[-1][1] == {"tema_chat": "recibidos-congreso", "estado": "abiertas"}
    _atiende(registro, "/recibidos_csv congreso", ctx)
    assert ("exportar_filas", {"tema_chat": "recibidos-congreso", "estado": "abiertas"}, "recientes") in falso.llamadas


class _SoloPorLugar(_Recibidos):
    """Punku no busca el texto en el lugar: con texto no halla nada; con el lugar, sí."""

    async def listar(self, filtros=None, limite=50, orden="recientes"):
        r = await super().listar(filtros, limite, orden)
        return {"total": 0, "items": []} if (filtros or {}).get("texto") else r

    async def exportar_csv(self, filtros=None, orden="recientes"):
        r = await super().exportar_csv(filtros, orden)
        return {"total": 0} if (filtros or {}).get("texto") else r

    async def exportar_filas(self, filtros=None, orden="recientes"):
        r = await super().exportar_filas(filtros, orden)
        return {**r, "total": 0, "filas": []} if (filtros or {}).get("texto") else r


def test_un_texto_que_no_halla_nada_se_prueba_como_lugar(registro, monkeypatch):
    falso = _SoloPorLugar()
    _grupo(monkeypatch, falso)
    r = _atiende(registro, "/recibidos Provincia Uno", _ctx(registro))
    assert [ll[1] for ll in falso.llamadas] == [{"estado": "abiertas", "texto": "Provincia Uno"},
                                               {"estado": "abiertas", "lugar": "Provincia Uno"}]
    assert "lugar «Provincia Uno»" in _plano(r.texto) and r.botones[0].orden == "/recibido 128"
    r = _atiende(registro, "/recibidos_csv Provincia Uno", _ctx(registro))
    assert ("exportar_filas", {"estado": "abiertas", "lugar": "Provincia Uno"}, "recientes") in falso.llamadas
    assert r.adjuntos and "lugar «Provincia Uno»" in _plano(r.texto)
    # Con texto= dicho, es una búsqueda y nada más.
    falso.llamadas.clear()
    assert "No hay recibidos" in _atiende(registro, "/recibidos texto=Provincia Uno", _ctx(registro)).texto
    assert len(falso.llamadas) == 1


def test_mis_recibidos_sin_responsable_y_vencidos(registro, monkeypatch):
    falso = _Recibidos()
    _grupo(monkeypatch, falso)
    _atiende(registro, "/misrecibidos", _ctx(registro, "recibidos-congreso"))
    assert falso.llamadas[-1][1:] == ({"responsable": "7", "estado": "abiertas"}, 10, "plazo")
    assert "vinculado" in _atiende(registro, "/misrecibidos", _ctx(registro, usuario_id=None, rol="")).texto
    _atiende(registro, "/sinresponsable", _ctx(registro, "recibidos-fisico"))
    assert falso.llamadas[-1][1] == {"tema_chat": "recibidos-fisico", "sin_responsable": True, "estado": "abiertas"}
    _atiende(registro, "/vencidos", _ctx(registro, "atendidos-agendados"))   # lo atendido no recorta los vencidos
    assert falso.llamadas[-1][1:] == ({"vencidos": True, "estado": "abiertas"}, 10, "plazo")


def test_casos_y_acciones(registro, monkeypatch):
    falso = _Recibidos()
    _grupo(monkeypatch, falso)
    t = _atiende(registro, "/casos agua provincia=Provincia Uno", _ctx(registro)).texto
    assert falso.llamadas[-1] == ("casos", {"texto": "agua", "provincia": "Provincia Uno"}, 10)
    assert "Agua y desagüe" in t and "CUI 2345678" in t and "1 pendiente" in t
    _atiende(registro, "/acciones mías", _ctx(registro))
    assert falso.llamadas[-1] == ("acciones_pendientes", 7, None, 10)
    t = _atiende(registro, "/acciones 128", _ctx(registro)).texto
    assert falso.llamadas[-1] == ("acciones_pendientes", None, 128, 10) and "Reiterar el pedido" in t and "vence hoy" in t


# --- la ficha y sus archivos ----------------------------------------------------------------------------------------

def test_la_ficha_completa_con_sus_botones(registro, monkeypatch):
    _grupo(monkeypatch, _Recibidos())
    r = _atiende(registro, "/recibido 128", _ctx(registro, "recibidos", base="https://qillqa.example"))
    t = _plano(r.texto)
    for dato in ("REC-2026-00128", "Obra pública", "Ejemplo · Provincia Uno · Región Uno", "Sin responsable",
                 "vence en 3 días", "CUI 2345678", "Pedir el expediente técnico", "/pdf 128"):
        assert dato in t, dato
    assert "https://qillqa.example/ir?a=entrada:128" in r.texto
    assert [b.orden for b in r.botones] == ["/pdf 128", "/asignar_recibido 128", "/clasificar 128"]
    assert all(len(b.etiqueta) <= 24 for b in r.botones)
    # Un archivado ofrece reabrirlo; un número que no existe se dice.
    _grupo(monkeypatch, _Recibidos([_ficha(estado="archivada", etiqueta_estado="Archivada", abierta=False, adjuntos=[])]))
    assert [b.orden for b in _atiende(registro, "/mp_conocimiento_ver 128", _ctx(registro)).botones] == ["/reabrir_recibido 128"]
    assert "No hay un recibido N.º 5" in _atiende(registro, "/recibido 5", _ctx(registro)).texto


def test_pdf_adjunta_el_documento_a_una_cuenta_vinculada(registro, monkeypatch):
    _grupo(monkeypatch, _Recibidos())
    r = _atiende(registro, "/pdf 128", _ctx(registro))
    assert [(a.nombre, a.ruta, a.tipo) for a in r.adjuntos] == [("REC-2026-00128_OF-12.pdf", "/no/existe/REC-2026-00128_OF-12.pdf", "application/pdf")]
    sin_cuenta = _atiende(registro, "/pdf 128", _ctx(registro, usuario_id=None, rol=""))
    assert not sin_cuenta.adjuntos and "vinculado" in sin_cuenta.texto
    _grupo(monkeypatch, _Recibidos([_ficha(adjuntos=[])]))
    assert "no tiene su archivo" in _atiende(registro, "/pdf 128", _ctx(registro)).texto


def test_una_frase_pide_el_pdf_y_no_la_ficha(registro, monkeypatch):
    _grupo(monkeypatch, _Recibidos())
    r = _atiende(registro, "bot, el pdf del recibido 128", _ctx(registro, "recibidos"))
    assert r.adjuntos


# --- escrituras: nada sin confirmación ------------------------------------------------------------------------------

def _confirma(registro, texto, ctx):
    from rimay import operaciones

    r = _atiende(registro, texto, ctx)
    assert r.operacion, r.texto
    return r, asyncio.run(operaciones.resolver(r.operacion, "s", ctx))


def test_asignar_resuelve_a_la_persona_y_pide_confirmacion(registro, almacen, monkeypatch):
    falso = _Recibidos()
    _grupo(monkeypatch, falso)
    ctx = _ctx(registro, "recibidos")
    # Sin persona: el equipo como botones (sin invitados ni inactivos); ambigua: las opciones, sin operación.
    r = _atiende(registro, "/asignar_recibido 128", ctx)
    assert not r.operacion and {b.orden for b in r.botones} == {"/asignar_recibido 128 @ana", "/asignar_recibido 128 @rosa",
                                                                "/asignar_recibido 128 @rosario"}
    r = _atiende(registro, "/asignar_recibido 128 Ros", ctx)
    assert not r.operacion and len(r.botones) == 2
    assert "No hay en el equipo" in _atiende(registro, "/asignar_recibido 128 Zoila", ctx).texto
    # Única: confirma y aplica por el contrato con quien confirma.
    r, hecho = _confirma(registro, "/mp_nacional_derivar 128 a Rosa Quispe", ctx)
    assert "Rosa Quispe" in r.texto and "Sin responsable" in r.texto
    assert falso.llamadas[-1] == ("asignar_responsable", 128, {"responsable_id": 8, "usuario_id": 7})
    assert "a cargo de" in hecho.texto and hecho.botones[0].orden == "/recibido 128"
    assert "no tiene responsable que quitar" in _atiende(registro, "/asignar_recibido 128 sin", ctx).texto


class _EquipoGrande:
    async def cuentas(self):
        return [{"id": 20 + i, "usuario": f"persona{chr(97 + i)}", "nombre": f"Persona {chr(65 + i)}", "rol": "asesor",
                 "activo": True} for i in range(12)]


def test_asignar_con_un_equipo_grande_dice_cuantos_faltan(registro, almacen, monkeypatch):
    _grupo(monkeypatch, _Recibidos(), _EquipoGrande())
    r = _atiende(registro, "/asignar_recibido 128", _ctx(registro, "recibidos"))
    t = html.unescape(_plano(r.texto))
    assert len(r.botones) == 8 and "… y 4 más" in t and "/asignar_recibido 128 <nombre o @usuario>" in t
    assert "Persona I" not in t                     # la novena no sale, pero se dice cómo pedirla
    # Una búsqueda que da más de 8 también lo dice.
    r = _atiende(registro, "/asignar_recibido 128 Persona", _ctx(registro, "recibidos"))
    assert not r.operacion and "… y 4 más" in _plano(r.texto)
    # Con las pocas que caben, el pie igual dice que se puede escribir el nombre.
    _grupo(monkeypatch, _Recibidos())
    t = _plano(_atiende(registro, "/asignar_recibido 128", _ctx(registro, "recibidos")).texto)
    assert "más" not in t and "o escriba /asignar_recibido 128" in t


def test_nada_se_escribe_antes_del_si_y_cancelar_no_escribe(registro, almacen, monkeypatch):
    from rimay import operaciones

    falso = _Recibidos()
    _grupo(monkeypatch, falso)
    ctx = _ctx(registro, "recibidos")
    r = _atiende(registro, "/clasificar 128 conocimiento", ctx)
    assert r.operacion and "Para conocimiento" in r.texto
    assert not [x for x in falso.llamadas if x[0] == "clasificar_atencion"]
    asyncio.run(operaciones.resolver(r.operacion, "n", ctx))
    assert not [x for x in falso.llamadas if x[0] == "clasificar_atencion"]
    r, hecho = _confirma(registro, "/clasificar 128 opinión", ctx)
    assert falso.llamadas[-1] == ("clasificar_atencion", 128, {"atencion": "emitir_opinion", "usuario_id": 7})
    # Sin atención: las opciones como botones.
    r = _atiende(registro, "/clasificar 128", ctx)
    assert not r.operacion and "/clasificar 128 conocimiento" in [b.orden for b in r.botones]


def test_plazo_materia_y_nota(registro, almacen, monkeypatch):
    falso = _Recibidos()
    _grupo(monkeypatch, falso)
    ctx = _ctx(registro, "recibidos")
    _confirma(registro, "/plazo_recibido 128 15/12/2026", ctx)
    assert falso.llamadas[-1] == ("cambiar_plazo", 128, {"plazo": "2026-12-15", "usuario_id": 7})
    _confirma(registro, "/plazo_recibido 128 sin", ctx)
    assert falso.llamadas[-1] == ("cambiar_plazo", 128, {"plazo": None, "usuario_id": 7})
    assert "no es una fecha" in _atiende(registro, "/plazo_recibido 128 31/02/2026", ctx).texto
    r = _atiende(registro, "/materia 128 presupuest", ctx)
    assert not r.operacion and len(r.botones) == 2          # ejecución presupuestal y presupuesto
    _confirma(registro, "/materia 128 Proyecto de inversión", ctx)
    assert falso.llamadas[-1] == ("cambiar_materia", 128, {"materia": "proyecto_inversion", "usuario_id": 7})
    assert "ya tiene la materia" in _atiende(registro, "/materia 128 obra publica", ctx).texto
    r, _ = _confirma(registro, "/nota_recibido 128 Se llamó a la entidad", ctx)
    assert "Se llamó a la entidad" in r.texto
    assert falso.llamadas[-1] == ("anotar", 128, {"texto": "Se llamó a la entidad", "usuario_id": 7})
    assert "muy larga" in _atiende(registro, "/nota_recibido 128 " + "x" * 2001, ctx).texto


def test_archivar_y_reabrir(registro, almacen, monkeypatch):
    falso = _Recibidos([_ficha(seguimiento_publico=True)])
    _grupo(monkeypatch, falso)
    ctx = _ctx(registro, "atendidos-conocimiento")
    r, hecho = _confirma(registro, "bot, archiva el recibido 128 Duplicado", ctx)
    assert "Pide «Responder» y no tiene respuesta" in _plano(r.texto) and "mesa virtual" in r.texto
    assert falso.llamadas[-1] == ("archivar", 128, {"motivo": "Duplicado", "usuario_id": 7}) and "archivado" in hecho.texto
    assert "no está archivado" in _atiende(registro, "/reabrir_recibido 128", ctx).texto
    falso.fichas[128] = _ficha(estado="archivada")
    assert "ya está archivado" in _atiende(registro, "/mp_conocimiento_archivar 128", ctx).texto
    _confirma(registro, "/mp_conocimiento_recuperar 128", ctx)
    assert falso.llamadas[-1] == ("reabrir", 128, {"usuario_id": 7})


def test_el_rechazo_del_modulo_al_aplicar_llega_tal_cual(registro, almacen, monkeypatch):
    from rimay import operaciones

    falso = _Recibidos()
    _grupo(monkeypatch, falso)
    ctx = _ctx(registro)
    r = _atiende(registro, "/archivar_recibido 128", ctx)
    falso.fichas[128]["estado"] = "archivada"      # otro lo archivó mientras tanto
    hecho = asyncio.run(operaciones.resolver(r.operacion, "s", ctx))
    assert "ya está archivado" in hecho.texto
    assert almacen.filas[r.operacion]["estado"] == "rechazada"


def test_accion_en_un_caso(registro, almacen, monkeypatch):
    falso = _Recibidos()
    _grupo(monkeypatch, falso)
    ctx = _ctx(registro)
    r, hecho = _confirma(registro, "/accion_caso 12 Reiterar el pedido plazo=20/12/2026 responsable=@rosa tipo=reiterar", ctx)
    assert "Agua y desagüe" in r.texto and "Rosa Quispe" in r.texto
    assert falso.llamadas[-1] == ("registrar_accion", 12, {"descripcion": "Reiterar el pedido", "usuario_id": 7,
                                                           "tipo": "reiterar", "plazo": "2026-12-20", "responsable_id": 8})
    assert "Acción registrada" in hecho.texto
    assert "No hay un caso N.º 99" in _atiende(registro, "/accion_caso 99 Algo", ctx).texto
    assert "No conozco el filtro" in _atiende(registro, "/accion_caso 12 Algo color=rojo", ctx).texto


def test_sin_cuenta_o_con_el_modulo_apagado(registro, almacen, monkeypatch):
    _grupo(monkeypatch, _Recibidos())
    invitado = _atiende(registro, "/asignar_recibido 128 Rosa", _ctx(registro, rol="invitado"))
    assert "Sin permiso" in invitado.texto and not invitado.operacion
    sin_resolver = _atiende(registro, "/archivar_recibido 128", _ctx(registro, usuario_id=None, rol=""))
    assert "Sin permiso" in sin_resolver.texto and not sin_resolver.operacion
    _grupo(monkeypatch, None)
    for texto in ("/recibidos", "/recibido 128", "/archivar_recibido 128", "/casos"):
        assert "no está disponible" in _atiende(registro, texto, _ctx(registro)).texto


def test_registrar_explica_el_camino_del_archivo(registro, monkeypatch):
    _grupo(monkeypatch, _Recibidos())
    t = _atiende(registro, "/mp_fisico_registrar", _ctx(registro, "recibidos-fisico")).texto
    assert "archivo" in t and "Registrar" in t


def test_el_buscador_de_recibidos(registro, monkeypatch):
    falso = _Recibidos()
    _grupo(monkeypatch, falso)
    r = asyncio.run(registro.buscar_en_todo("agua", _ctx(registro)))
    assert "Pedido de agua potable" in r.texto and any(b.orden == "/recibido 128" for b in r.botones)
    # En un lugar compartido, la búsqueda por texto se trae entera y se filtra aquí (`_reserva.filtrar_filas`).
    assert ("listar", {"texto": "agua"}, 5000, "recientes") in falso.llamadas


# --- lo reservado: la atención ciudadana, las denuncias y lo que firma una persona (revisión del 2026-11-10) -------------

def _denuncia(n=128, **extra):
    return _ficha(n, asunto="Denuncia por obra paralizada", documento="Escrito s/n", remitente="Ciudadana Inventada",
                  remitente_cargo="Vecina", remitente_persona_id=55, remitente_institucion_id=None, via="mesa_virtual",
                  clase="solicitud", tipo_documental="denuncia", resumen="Relata lo que vio en la obra",
                  nota="Llamó dos veces", **extra)


def _lugares(registro, tema="recibidos"):
    """Los lugares compartidos: un tema de la web, uno de Telegram con canal y, sobre todo, uno sin canal de Qillqa (el
    General, un tema creado a mano en el grupo o un grupo sin temas), que también lee todo el grupo."""
    return [_ctx(registro, tema, origen="web"), _ctx(registro, tema, origen="telegram"),
            _ctx(registro, tema, origen="telegram", canal_id=None), _ctx(registro, "", origen="telegram", canal_id=None)]


def test_la_ficha_de_una_denuncia_no_muestra_los_datos_de_quien_escribe(registro, monkeypatch):
    _grupo(monkeypatch, _Recibidos([_denuncia()]))
    for ctx in _lugares(registro):
        r = _atiende(registro, "/recibido 128", ctx)
        t = _plano(r.texto)
        assert "Denuncia por obra paralizada" in t and "reservado en el chat" in t, ctx
        for oculto in ("Ciudadana Inventada", "Vecina", "Relata lo que vio", "Llamó dos veces", "/pdf 128"):
            assert oculto not in t, (oculto, ctx)
        assert "/pdf 128" not in [b.orden for b in r.botones]
        r = _atiende(registro, "/pdf 128", ctx)
        assert not r.adjuntos and "no se envían" in r.texto, ctx
    # Solo en «Mis notas» (lo marca el motor: `privado`), todo.
    mis_notas = _ctx(registro, "", origen="web", privado=True)
    t = _plano(_atiende(registro, "/recibido 128", mis_notas).texto)
    assert "Ciudadana Inventada" in t and "Relata lo que vio" in t and "/pdf 128" in t


def test_lo_que_firma_una_persona_tambien_es_reservado_y_una_institucion_no(registro, monkeypatch):
    persona = _ficha(130, remitente="Persona Inventada", remitente_persona_id=60, remitente_institucion_id=None,
                     resumen="Pide una audiencia")
    institucion = _ficha(131, tipo_documental="informe_control", remitente="Órgano de Control Ejemplo",
                         remitente_institucion_id=4, via="std", resumen="Hallazgos del informe")
    _grupo(monkeypatch, _Recibidos([persona, institucion]))
    ctx = _ctx(registro, "recibidos", canal_id=None)
    t = _plano(_atiende(registro, "/recibido 130", ctx).texto)
    assert "Persona Inventada" not in t and "Pide una audiencia" not in t
    t = _plano(_atiende(registro, "/recibido 131", ctx).texto)       # el remitente sí (una institución); el resumen, no
    assert "Órgano de Control Ejemplo" in t and "Hallazgos del informe" not in t


def test_un_nombre_no_lista_lo_que_esa_persona_presento(registro, monkeypatch):
    falso = _Recibidos([_denuncia(128), _ficha(129, asunto="Pedido de Ciudadana Inventada sobre agua")])
    falso.textos = ("Ciudadana Inventada", "obra")
    _grupo(monkeypatch, falso)
    for ctx in _lugares(registro):
        t = _plano(_atiende(registro, "/recibidos Ciudadana Inventada estado=todos", ctx).texto)
        assert "129" in t and "Denuncia por obra" not in t, ctx           # el 128 solo casaba por su remitente
        t = _plano(_atiende(registro, "/recibidos obra estado=todos", ctx).texto)
        assert "Denuncia por obra paralizada" in t and "Ciudadana Inventada" not in t, ctx   # por su asunto, sí; sin quién
        t = _plano(_atiende(registro, "/recibidos entidad=Ciudadana estado=todos", ctx).texto)
        assert "Denuncia por obra" not in t, ctx
        r = asyncio.run(registro.buscar_en_todo("Ciudadana Inventada", ctx))
        assert "Denuncia por obra" not in r.texto, ctx
    mis_notas = _ctx(registro, "", origen="web", privado=True)
    assert "Denuncia por obra" in _plano(_atiende(registro, "/recibidos Ciudadana Inventada estado=todos", mis_notas).texto)


def test_el_csv_de_un_tema_va_sin_los_datos_de_quien_escribe(registro, monkeypatch):
    falso = _Recibidos([_denuncia(128), _ficha(129)])
    _grupo(monkeypatch, falso)
    r = _atiende(registro, "/recibidos_csv estado=todos", _ctx(registro, "recibidos", canal_id=None))
    csv = r.adjuntos[0].contenido.decode("utf-8-sig")
    assert csv.startswith("Registro;Remitente;Cargo;Asunto;Resumen")
    assert "REC-2026-00128;;;Denuncia por obra paralizada;" in csv
    assert "Ciudadana Inventada" not in csv and "Relata lo que vio" not in csv
    assert "Municipalidad Distrital de Ejemplo;Alcalde" in csv                       # lo de una institución, completo
    # Un listado que cambió entre las dos lecturas no sale.
    class _Movido(_Recibidos):
        async def exportar_filas(self, filtros=None, orden="recientes"):
            r = await super().exportar_filas(filtros, orden)
            return {**r, "filas": r["filas"][:1]}
    _grupo(monkeypatch, _Movido([_denuncia(128), _ficha(129)]))
    r = _atiende(registro, "/recibidos_csv estado=todos", _ctx(registro, "recibidos"))
    assert not r.adjuntos and "pídalo otra vez" in r.texto


def test_la_ayuda_del_tema_pone_primero_lo_de_la_mesa(registro, monkeypatch):
    _grupo(monkeypatch, _Recibidos())
    t = asyncio.run(registro.responder("/ayuda", _ctx(registro, "recibidos-congreso")))
    propias = t.split("Y en cualquier tema")[0]
    for nombre in ("/recibidos", "/misrecibidos", "/asignar_recibido", "/archivar_recibido"):
        assert nombre in propias
    assert "/mp_congreso " not in propias      # los atajos del catálogo no llenan la ayuda del tema


# --- quién envía y «¿Se recibió impreso?» (2026-11-11) --------------------------------------------------------------

@pytest.mark.parametrize("args, tipo", [
    ("organizacion", "organizacion"), ("de organizaciones", "organizacion"), ("entidad", "entidad_publica"),
    ("empresas", "empresa"), ("particular pendientes", "particular"), ("tipo=empresa estado=todos", "empresa"),
])
def test_recibidos_filtra_por_quien_envia(registro, monkeypatch, args, tipo):
    falso = _Recibidos()
    _grupo(monkeypatch, falso)
    r = _atiende(registro, f"/recibidos {args}", _ctx(registro, "recibidos"))
    assert falso.llamadas[-1][1]["tipo_remitente"] == tipo and falso.llamadas[-1][1]["tema_chat"] == "recibidos"
    assert "texto" not in falso.llamadas[-1][1] and "de " in _plano(r.texto)


def test_con_una_punku_vieja_el_tipo_se_ignora_sin_error(registro, monkeypatch):
    class _Vieja(_Recibidos):
        async def listar(self, filtros=None, limite=50, orden="recientes"):
            if "tipo_remitente" in (filtros or {}):
                raise ValueError("El filtro «tipo_remitente» no existe. Filtros: estado, via.")
            return await super().listar(filtros, limite, orden)

    falso = _Vieja()
    _grupo(monkeypatch, falso)
    r = _atiende(registro, "/recibidos organizacion", _ctx(registro, "recibidos"))
    assert falso.llamadas[-1][1] == {"tema_chat": "recibidos", "estado": "abiertas"} and "128" in _plano(r.texto)
    assert "Nacional" in _plano(r.texto)
    assert "no existe" in _atiende(registro, "/recibidos tipo=marciano", _ctx(registro)).texto


def test_impreso_contesta_la_pregunta(registro, monkeypatch):
    from rimay import impreso

    class _ConImpreso(_Recibidos):
        async def parece_escaneo(self, n):
            return True

        async def confirmar_impreso(self, n, si, usuario_id):
            self.llamadas.append(("confirmar_impreso", n, si, usuario_id))

    datos = {"128": {"usuario_id": 7}}

    async def leer():
        return {k: dict(v) for k, v in datos.items()}

    async def guardar(abiertas):
        datos.clear()
        datos.update(abiertas)

    monkeypatch.setattr(impreso, "_leer", leer)
    monkeypatch.setattr(impreso, "_guardar", guardar)
    falso = _ConImpreso()
    _grupo(monkeypatch, falso)
    assert "si o no" in _atiende(registro, "/impreso 128", _ctx(registro)).texto
    assert "quien registró" in _atiende(registro, "/impreso 128 si", _ctx(registro, usuario_id=8, cuenta="rosa")).texto
    assert "llegó impreso" in _atiende(registro, "/impreso 128 sí", _ctx(registro)).texto
    assert falso.llamadas[-1] == ("confirmar_impreso", 128, True, 7)
    assert "ya se contestó" in _atiende(registro, "/impreso 128 no", _ctx(registro)).texto


def test_asunto_y_documento_van_a_punku_sin_la_pasada_de_lo_reservado(registro, monkeypatch):
    """`asunto=` y `documento=` (2026-11-12) no buscan en el remitente ni en el resumen: en un lugar compartido van a
    Punku tal cual, con su límite, sin pedir 5000 filas para quitar lo reservado; una Punku anterior lo dice."""
    falso = _Recibidos()
    _grupo(monkeypatch, falso)
    r = _atiende(registro, "/recibidos asunto=agua potable documento=OF 12", _ctx(registro))
    llamada = falso.llamadas[-1]
    assert llamada[0] == "listar" and llamada[1]["asunto"] == "agua potable" and llamada[1]["documento"] == "OF 12"
    assert llamada[2] != 5000 and "asunto con «agua potable»" in _plano(r.texto)

    class _Anterior(_Recibidos):
        async def listar(self, filtros=None, limite=50, orden="recientes"):
            if "asunto" in (filtros or {}):
                raise ValueError("El filtro «asunto» no existe. Filtros: desde, hasta, …")
            return await super().listar(filtros, limite, orden)

    _grupo(monkeypatch, _Anterior())
    assert "todavía no filtra por asunto" in _atiende(registro, "/recibidos asunto=agua", _ctx(registro)).texto


class _ConVincular(_Recibidos):
    async def vincular_documento(self, entrada_id, documento_id, vinculo, usuario_id):
        self.llamadas.append(("vincular_documento", entrada_id, documento_id, vinculo, usuario_id))
        return {"id": entrada_id, "estado": "en_atencion", "etiqueta_estado": "En atención"}


class _DocsPorCodigo:
    def __init__(self, con_por_codigo=True):
        if not con_por_codigo:
            self.por_codigo = None   # un Qillqasqa anterior (`tiene` mira el atributo)

    async def ficha_completa(self, doc_id, usuario_id):
        if doc_id != 204:
            raise ValueError("El documento no existe.")
        return {"id": 204, "corta": "OF-0204", "asunto": "Pedido de información"}

    async def por_codigo(self, codigo, usuario_id=None, limite=20):
        filas = {"OF-0204": [{"id": 204, "corta": "OF-0204", "asunto": "Pedido de información"}],
                 "0204": [{"id": 204, "corta": "OF-0204", "asunto": "Pedido de información"},
                          {"id": 205, "corta": "OM-0204", "asunto": "Otro pedido"}]}.get(codigo, [])
        return {"total": len(filas), "documentos": filas}


def _grupo_con_docs(monkeypatch, recibidos, docs):
    monkeypatch.setattr(tiqsi.modulo, "opcional", lambda nombre: {"recibidos.v1": recibidos, "identidad.v1": _Identidad(),
                                                                  "documentos.v1": docs}.get(nombre))
    importlib.reload(importlib.import_module("rimay.ordenes_extra.mesa"))


def test_vincular_un_recibido_con_un_documento_propio(registro, almacen, monkeypatch):
    """`/vincular_respuesta` y `/vincular_atencion` (2026-11-12): los dos sentidos de `vincular_documento`, con confirmación."""
    falso = _ConVincular()
    _grupo_con_docs(monkeypatch, falso, _DocsPorCodigo())
    ctx = _ctx(registro, "recibidos")
    r, hecho = _confirma(registro, "/vincular_respuesta 128 OF-0204", ctx)
    assert "Responde a" in r.texto and "OF-0204" in r.texto and "Pedido de información" in r.texto
    assert falso.llamadas[-1] == ("vincular_documento", 128, 204, "respondido", 7)
    assert "responde a nuestro" in hecho.texto and hecho.botones[0].orden == "/recibido 128"
    r, _ = _confirma(registro, "/vincular_atencion 128 #204", ctx)
    assert "Lo atiende" in r.texto and falso.llamadas[-1] == ("vincular_documento", 128, 204, "responde", 7)
    r = _atiende(registro, "/vincular_atencion 128 0204", ctx)
    assert not r.operacion and "más de un documento" in r.texto
    assert "No encontré un documento propio" in _atiende(registro, "/vincular_respuesta 128 CA-9999", ctx).texto
    assert "#999 que usted pueda ver" in _atiende(registro, "/vincular_respuesta 128 #999", ctx).texto
    assert "Falta el documento" in _atiende(registro, "/vincular_respuesta 128", ctx).texto
    _grupo_con_docs(monkeypatch, falso, _DocsPorCodigo(con_por_codigo=False))
    assert "con su #número" in _atiende(registro, "/vincular_respuesta 128 OF-0204", ctx).texto
    _grupo_con_docs(monkeypatch, _Recibidos(), _DocsPorCodigo())   # una Punku sin `vincular_documento`
    assert "hágalo en la ficha" in _atiende(registro, "/vincular_respuesta 128 OF-0204", ctx).texto
