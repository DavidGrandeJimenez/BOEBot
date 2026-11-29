"""BOE: API de datos abiertos (sumario diario en JSON) + XML de cada anuncio."""
import xml.etree.ElementTree as ET

from .. import config
from ..modelos import Documento, NoPublicado, Resultado
from ..texto import contiene, normalizar

FUENTE = "BOE"
URL_SUMARIO = "https://www.boe.es/datosabiertos/api/boe/sumario/{:%Y%m%d}"


def _lista(valor):
    if valor is None:
        return []
    return valor if isinstance(valor, list) else [valor]


def anuncios_sumario(datos):
    """Recorre el sumario y devuelve dicts {seccion, departamento, item}."""
    anuncios = []

    for diario in _lista(datos["data"]["sumario"].get("diario")):
        for seccion in _lista(diario.get("seccion")):
            for departamento in _lista(seccion.get("departamento")):
                items = _lista(departamento.get("item"))
                for epigrafe in _lista(departamento.get("epigrafe")):
                    items += _lista(epigrafe.get("item"))

                for item in items:
                    anuncios.append({
                        "seccion": seccion.get("codigo", ""),
                        "departamento": departamento.get("nombre", ""),
                        "item": item,
                    })

    return anuncios


def texto_xml(contenido):
    """Notas + texto del XML de un anuncio."""
    raiz = ET.fromstring(contenido)
    partes = [" ".join(n.itertext()) for n in raiz.iter("nota")]
    cuerpo = raiz.find("texto")
    if cuerpo is not None:
        partes.append(" ".join(cuerpo.itertext()))
    return "\n".join(partes)


def interesa(anuncio, organismos_seguidos):
    """2B (oposiciones) siempre; 2A (nombramientos) solo de organismos que se siguen."""
    if anuncio["seccion"] == "2B":
        return True

    if anuncio["seccion"] == "2A":
        titulo = normalizar(anuncio["item"].get("titulo", ""))
        return any(contiene(titulo, o) for o in organismos_seguidos)

    return False


def obtener(cliente, fecha, organismos_seguidos=()):
    respuesta = cliente.get(URL_SUMARIO.format(fecha), headers={"Accept": "application/json"})

    if respuesta.status_code == 404:
        # El BOE sale de lunes a sábado de madrugada: si hoy da 404, aún no ha salido
        if fecha >= config.hoy():
            raise NoPublicado("aún no está publicado")
        return Resultado("sin_boletin", detalle="sin boletín")
    respuesta.raise_for_status()

    documentos = []
    for anuncio in anuncios_sumario(respuesta.json()):
        if not interesa(anuncio, organismos_seguidos):
            continue

        item = anuncio["item"]
        url_pdf = item.get("url_pdf") or {}
        if isinstance(url_pdf, str):
            url_pdf = {"texto": url_pdf}

        texto = ""
        if item.get("url_xml"):
            xml = cliente.get(item["url_xml"])
            if xml.status_code == 200:
                texto = texto_xml(xml.content)

        pagina = url_pdf.get("pagina_inicial")
        documentos.append(Documento(
            fuente=FUENTE,
            id=item["identificador"],
            fecha=fecha,
            organismo=anuncio["departamento"],
            titulo=item.get("titulo", ""),
            texto=texto,
            url_html=item.get("url_html", ""),
            url_pdf=url_pdf.get("texto", ""),
            pagina_inicial=int(pagina) if pagina and str(pagina).isdigit() else None,
        ))

    return Resultado("ok", documentos, detalle=f"{len(documentos)} anuncios revisados")
