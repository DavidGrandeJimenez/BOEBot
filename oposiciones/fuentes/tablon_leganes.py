"""Tablón de anuncios y edictos electrónico del Ayuntamiento de Leganés.

Reproduce el clic público en "Ayuntamiento de Leganés › Ver más": la respuesta
trae todos los edictos en vigor en `var dataset_TABLON = [...]`.
No requiere identificación (lo dice el propio tablón).
"""
import datetime as dt
import json
import re

from ..modelos import Documento, Resultado

FUENTE = "LEGANES"
ORGANISMO = "Ayuntamiento de Leganés"

URL_TABLON = "https://sede.leganes.org/sta/CarpetaPublic/doEvent?APP_CODE=STA&PAGE_CODE=TABLON"
URL_AJAX = "https://sede.leganes.org/sta/CarpetaPublic/submitAjax.aa"
CLAVE_TABLON_AYUNTAMIENTO = "3223502133872243509840"
REMITENTE = "Procesos Selectivos"


def edictos(html):
    """Lista de edictos (dicts) que trae la respuesta del tablón."""
    coincidencia = re.search(r"var dataset_TABLON\s*=\s*(\[.*?\]);", html, re.S)
    if not coincidencia:
        raise ValueError("la respuesta del tablón no trae dataset_TABLON")
    return json.loads(coincidencia.group(1))


def _fecha(valor):
    try:
        return dt.date(valor["year"], valor["month"], valor["day"])
    except (KeyError, TypeError, ValueError):
        return None


def documentos_de(lista):
    documentos = []

    for edicto in lista:
        if (edicto.get("remitent") or {}).get("description") != REMITENTE:
            continue

        documentos.append(Documento(
            fuente=FUENTE,
            id=edicto["dboid"],
            fecha=_fecha(edicto.get("pubDateIni")) or dt.date.today(),
            organismo=ORGANISMO,
            titulo=" ".join((edicto.get("descriptionProc") or "").split()),
            url_html=URL_TABLON,
        ))

    return documentos


def obtener(cliente, fecha=None, organismos_seguidos=()):
    # Primera visita para obtener la cookie de sesión, como haría el navegador
    cliente.get(URL_TABLON).raise_for_status()

    respuesta = cliente.post(
        URL_AJAX,
        headers={"Referer": URL_TABLON},
        data={
            "eventScreenId": "TABLON",
            "eventComponent": "",
            "eventObject": "LISTATABLON",
            "eventAction": "LISTATABLON",
            "eventArguments": f"KEY={CLAVE_TABLON_AYUNTAMIENTO}",
            "PAGE_CODE": "TABLON",
            "APP_CODE": "STA",
            "ROOTID": "1",
            "HFC": "HEADER#FOOTER",
            "aaxmlrequest": "true",
        },
    )
    respuesta.raise_for_status()

    documentos = documentos_de(edictos(respuesta.text))
    return Resultado("ok", documentos, detalle=f"{len(documentos)} edictos de procesos selectivos en vigor revisados")
