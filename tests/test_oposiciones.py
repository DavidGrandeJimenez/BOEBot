import datetime as dt
import json
from pathlib import Path

import pytest

from oposiciones import palabras_iniciales
from oposiciones.db import BaseDatos
from oposiciones.fuentes import bocm, boe, tablon_leganes
from oposiciones.mensajes import construir, trocear
from oposiciones.modelos import Coincidencia, Documento
from oposiciones.reglas import clasificar, detectar_fase, sin_redundantes
from oposiciones.revision import Informe, fechas_pendientes
from oposiciones.texto import buscar, normalizar

FIXTURES = Path(__file__).parent / "fixtures"
PALABRAS = palabras_iniciales.PALABRAS
SEGUIR_LEGANES = [{"id": 1, "organismo": "Leganés", "plaza": "analista programador"}]


def leer(nombre, modo="r"):
    ruta = FIXTURES / nombre
    return ruta.read_bytes() if modo == "rb" else ruta.read_text(encoding="utf-8")


def doc(titulo, texto="", organismo="", fuente="BOE"):
    return Documento(fuente, "X-1", dt.date(2026, 11, 27), organismo, titulo, texto)


# --- texto -------------------------------------------------------------------

def test_normalizar_tildes_barras_y_guiones():
    texto = normalizar("Analista/Programador/a de INFOR-\nMÁTICA, Subgrupo C1.")
    assert " analista programador a " in texto
    assert " informatica " in texto
    assert " subgrupo c1 " in texto


def test_buscar_palabras_completas():
    texto = normalizar("Presentación por medios informáticos. Grupo C, subgrupo C2.")
    assert buscar(texto, ["informática", "C1", "subgrupo C1"]) == []
    assert buscar(normalizar("Técnico Auxiliar de Informática (C1)"), ["informática", "C1"]) == [
        "informática", "C1"]


def test_sin_redundantes():
    assert sin_redundantes(["analista programador", "programador", "C1", "subgrupo C1", "C1"]) == [
        "analista programador", "subgrupo C1"]


# --- reglas ------------------------------------------------------------------

@pytest.mark.parametrize("titulo, fase", [
    ("Resolución por la que se aprueba la lista provisional de personas admitidas y excluidas",
     "Admitidos provisional"),
    ("Resolución por la que se corrigen errores en la relación definitiva de personas admitidas",
     "Admitidos definitiva (corrección)"),
    ("Anuncio Calificación Definitiva y Plazo Presentación Documentación", "Calificaciones"),
    ("Se nombra personal funcionario de carrera", "Nombramiento"),
    ("Ha aprobado las bases que han de regir la convocatoria", "Convocatoria / bases"),
    ("Aprobadas las bases de la convocatoria", "Convocatoria / bases"),
    ("Se amplía el número de vocales de las comisiones de selección", "Tribunal"),
])
def test_detectar_fase(titulo, fase):
    assert detectar_fase(titulo) == fase


def test_fase_no_mira_el_final_de_unas_bases():
    texto = "Se convoca proceso selectivo. " + "x " * 400 + "se publicará la lista provisional de admitidos"
    assert detectar_fase("Proceso selectivo", texto) == "Convocatoria / bases"


def test_prioridades():
    alta = clasificar(doc("Convocatoria Técnico Auxiliar de Informática, subgrupo C1"), PALABRAS, [])
    media = clasificar(doc("Convocatoria plazas de Técnico Superior de Informática, subgrupo A1"), PALABRAS, [])
    nada = clasificar(doc("Convocatoria de Auxiliares de Archivos, subgrupo C1"), PALABRAS, [])
    excluida = clasificar(doc("Concurso de cuerpos docentes universitarios: Lenguajes y Sistemas Informáticos"),
                          PALABRAS, [])

    assert alta.prioridad == "alta"
    assert media.prioridad == "media"
    assert nada is None
    assert excluida is None


def test_seguimiento_necesita_organismo_y_todas_las_palabras():
    leganes = doc("Resolución del Ayuntamiento de Leganés (Madrid), convocatoria",
                  "Cuatro plazas de Analista/Programador/a", "ADMINISTRACIÓN LOCAL")
    getafe = doc("Resolución del Ayuntamiento de Getafe, convocatoria",
                 "Plazas de Analista/Programador", "ADMINISTRACIÓN LOCAL")
    solo_analista = doc("Ayuntamiento de Leganés", "Una plaza de analista de datos")

    assert clasificar(leganes, PALABRAS, SEGUIR_LEGANES).prioridad == "seguimiento"
    assert clasificar(getafe, PALABRAS, SEGUIR_LEGANES).prioridad == "media"
    assert clasificar(solo_analista, PALABRAS, SEGUIR_LEGANES) is None


# --- fuentes -----------------------------------------------------------------

def test_boe_sumario():
    anuncios = boe.anuncios_sumario(json.loads(leer("boe-sumario-20261127.json")))
    secciones = {a["seccion"] for a in anuncios}
    oposiciones = [a for a in anuncios if a["seccion"] == "2B"]

    assert {"1", "2A", "2B", "3"} <= secciones
    assert len(oposiciones) > 10
    assert all("identificador" in a["item"] for a in oposiciones)
    assert all(boe.interesa(a, []) for a in oposiciones)


def test_boe_texto_xml_incluye_notas_y_texto():
    texto = boe.texto_xml(leer("boe-BOE-A-2026-20873.xml", "rb"))
    assert "Analista/Programador/a 4 plazas" in texto       # nota
    assert "Cuatro plazas de Analista" in texto              # texto


def test_bocm_sumario_y_filtro():
    entradas = bocm.disposiciones_sumario(leer("bocm-sumario-20261127.xml", "rb"))
    secciones = {e["seccion"] for e in entradas}
    elegidas = [e for e in entradas if bocm.interesa(e, ["Leganés"])]
    organismos = {e["organismo"] for e in elegidas}

    assert any(s.startswith("III.") for s in secciones)
    assert any(e["apartado"] == "B) Autoridades y Personal" for e in elegidas)
    assert "LEGANÉS" in organismos                                  # se sigue Leganés
    assert "ALCOBENDAS" in organismos                               # "Ofertas de empleo"
    assert "CABANILLAS DE LA SIERRA" not in organismos              # ordenanza: no interesa


def test_bocm_numeros():
    html = 'href="/boletin/CM_Boletin_BOCM/2026/11/28/BOCM-20261128286.xml"'
    assert bocm.numeros_en_portada(html) == {dt.date(2026, 11, 28): 286}
    assert bocm.estimar_numero(dt.date(2026, 11, 27), (dt.date(2026, 11, 28), 286)) == 285
    assert bocm.estimar_numero(dt.date(2026, 11, 30), (dt.date(2026, 11, 28), 286)) == 287  # salta el domingo


def test_tablon_leganes():
    documentos = tablon_leganes.documentos_de(tablon_leganes.edictos(leer("tablon-leganes.html")))

    assert len(documentos) == 17
    assert all(d.organismo == "Ayuntamiento de Leganés" for d in documentos)
    assert any("Inspector Fiscal".upper() in d.titulo.upper() for d in documentos)


def test_tablon_edicto_de_analista_encaja_con_el_seguimiento():
    edicto = doc("SE_CUATRO PLAZAS DE ANALISTA / PROGRAMADOR DE INFORMÁTICA_Anuncio Lista Provisional "
                 "de Admitidos y Excluidos", organismo="Ayuntamiento de Leganés", fuente="LEGANES")
    coincidencia = clasificar(edicto, PALABRAS, SEGUIR_LEGANES)

    assert coincidencia.prioridad == "seguimiento"
    assert coincidencia.fase == "Admitidos provisional"


# --- base de datos y fechas ---------------------------------------------------

def test_db_carga_inicial_y_edicion(tmp_path):
    db = BaseDatos(tmp_path / "x.db")

    assert "informática" in db.palabras()["tema"]
    assert db.seguimientos()[0]["plaza"] == "analista programador"

    assert db.anadir_palabra("tema", "ciberseguridad")
    assert not db.anadir_palabra("tema", "ciberseguridad")
    assert db.quitar_palabra("tema", "CIBERSEGURIDAD")

    # Reabrir no vuelve a cargar los iniciales
    db.quitar_seguimiento(db.seguimientos()[0]["id"])
    assert BaseDatos(tmp_path / "x.db").seguimientos() == []


def test_fechas_pendientes_recupera_dias_sin_domingos(tmp_path):
    db = BaseDatos(tmp_path / "x.db")
    hoy = dt.date(2026, 11, 30)                      # lunes

    assert fechas_pendientes(db, "BOE", hoy) == [hoy]

    db.guardar_revision("BOE", dt.date(2026, 11, 26), "ok")
    assert fechas_pendientes(db, "BOE", hoy) == [
        dt.date(2026, 11, 27), dt.date(2026, 11, 28), hoy]
    assert fechas_pendientes(db, "LEGANES", hoy) == [hoy]


# --- mensajes ----------------------------------------------------------------

def test_mensajes_sin_resultados_y_troceo():
    informe = Informe(fecha=dt.date(2026, 11, 27), estados={"BOE": [(dt.date(2026, 11, 27), "ok", "40 anuncios")]})
    mensajes = construir(informe)
    assert len(mensajes) == 1 and "No hay nada nuevo" in mensajes[0]

    partes = trocear(["a" * 1500] * 7, limite=4000)
    assert all(len(p) <= 4000 for p in partes)
    assert sum(p.count("a") for p in partes) == 1500 * 7


def test_mensaje_con_coincidencia_escapa_html():
    documento = Documento("BOE", "BOE-A-1", dt.date(2026, 11, 27), "Ayto <X>", "Título & más",
                          url_html="https://boe.es/a?x=1&y=2", url_pdf="https://boe.es/a.pdf",
                          pagina_inicial=100)
    coincidencia = Coincidencia(documento, "alta", "Convocatoria / bases", ["informática"],
                                paginas={"informática": [100, 101]})
    informe = Informe(fecha=dt.date(2026, 11, 27), coincidencias=[coincidencia])

    texto = "\n".join(construir(informe))
    assert "Ayto &lt;X&gt;" in texto and "Título &amp; más" in texto
    assert "informática (pág. BOE 100, 101)" in texto
    assert 'href="https://boe.es/a?x=1&amp;y=2"' in texto


# --- boletín aún no publicado -------------------------------------------------
class _Respuesta404:
    status_code = 404


class _Cliente404:
    def get(self, *args, **kwargs):
        return _Respuesta404()


def test_boe_404_de_hoy_es_no_publicado_y_de_otro_dia_sin_boletin(monkeypatch):
    from oposiciones import config
    from oposiciones.modelos import NoPublicado

    monkeypatch.setattr(config, "hoy", lambda: dt.date(2026, 11, 30))
    with pytest.raises(NoPublicado):
        boe.obtener(_Cliente404(), dt.date(2026, 11, 30))
    assert boe.obtener(_Cliente404(), dt.date(2026, 11, 28)).estado == "sin_boletin"


@pytest.mark.parametrize("hora, estado, reintenta", [(0, "pendiente", False), (10, "error", True)])
def test_no_publicado_antes_y_despues_de_la_hora(tmp_path, monkeypatch, hora, estado, reintenta):
    from types import SimpleNamespace

    from oposiciones import config, revision
    from oposiciones.modelos import NoPublicado

    def obtener(*args, **kwargs):
        raise NoPublicado("aún no está publicado")

    monkeypatch.setitem(revision.FUENTES, "BOE", SimpleNamespace(obtener=obtener))
    db = BaseDatos(tmp_path / "t.db")
    lunes = dt.date(2026, 11, 30)
    ahora = dt.datetime.combine(lunes, dt.time(hora, 5), tzinfo=config.ZONA)

    informe = revision.revisar(db, hoy=lunes, fuentes=["BOE"], ahora=ahora)

    assert informe.estados["BOE"][0][1] == estado
    assert ("BOE" in informe.fallidas) == reintenta
    assert db.ultima_revision_correcta("BOE") is None


def test_tablon_sin_numero_de_edictos():
    informe = Informe(fecha=dt.date(2026, 11, 30))
    informe.estados["LEGANES"] = [(informe.fecha, "ok", "16 edictos de procesos selectivos en vigor revisados")]
    texto = construir(informe)[0]
    assert "Tablón de Leganés: No hay nuevas noticias sobre oposiciones de informática" in texto
    assert "16" not in texto
