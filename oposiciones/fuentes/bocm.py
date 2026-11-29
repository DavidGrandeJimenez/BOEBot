"""BOCM: sumario diario en XML + JSON con el texto de cada disposición."""
import datetime as dt
import re
import xml.etree.ElementTree as ET

from ..modelos import Documento, NoPublicado, Resultado
from ..texto import contiene, normalizar

FUENTE = "BOCM"
PORTADA = "https://www.bocm.es/"
URL_SUMARIO = "https://www.bocm.es/boletin/CM_Boletin_BOCM/{f:%Y/%m/%d}/BOCM-{f:%Y%m%d}{n}.xml"

# En la Administración Local solo interesan estos apartados del título
_TITULOS_EMPLEO = ("ofertas de empleo", "personal", "proceso selectivo", "oposicion")


def numeros_en_portada(html):
    """{fecha: número} de los sumarios enlazados en la portada."""
    numeros = {}
    for fecha, numero in re.findall(r"BOCM-(\d{8})(\d+)\.xml", html):
        numeros[dt.datetime.strptime(fecha, "%Y%m%d").date()] = int(numero)
    return numeros


def estimar_numero(fecha, referencia):
    """Número aproximado contando los días de lunes a sábado desde un número conocido.

    El servidor del BOCM sirve el sumario aunque el número no sea exacto, pero se
    intenta acertar por si algún día deja de hacerlo.
    """
    if referencia is None:
        return 1

    fecha_ref, numero_ref = referencia
    if fecha.year != fecha_ref.year:
        return 1

    paso = 1 if fecha >= fecha_ref else -1
    numero, dia = numero_ref, fecha_ref
    while dia != fecha:
        dia += dt.timedelta(days=paso)
        if dia.weekday() != 6:
            numero += paso
    return max(numero, 1)


def disposiciones_sumario(contenido):
    """Recorre el sumario y devuelve dicts {seccion, apartado, organismo, disposicion}."""
    raiz = ET.fromstring(contenido)
    resultado = []

    def recoger(seccion, apartado, contenedor):
        for organismo in contenedor.iter("organismo"):
            for disposicion in organismo.iter("disposicion"):
                resultado.append({
                    "seccion": seccion,
                    "apartado": apartado,
                    "organismo": organismo.get("nombre", ""),
                    "disposicion": disposicion,
                })

    # Unas secciones tienen apartados (I. Comunidad de Madrid) y otras cuelgan
    # los organismos directamente (III. Administración Local)
    for seccion in raiz.iter("seccion"):
        nombre = seccion.get("nombre", "")
        for hijo in seccion:
            if hijo.tag == "apartado":
                recoger(nombre, hijo.get("nombre", ""), hijo)
            elif hijo.tag == "organismo":
                recoger(nombre, "", hijo)   # iter() incluye al propio elemento

    return resultado


def interesa(entrada, organismos_seguidos):
    seccion = entrada["seccion"].upper()
    apartado = entrada["apartado"].upper()

    if seccion.startswith("I.") and "AUTORIDADES Y PERSONAL" in apartado:
        return True

    if seccion.startswith("III."):
        if any(contiene(normalizar(entrada["organismo"]), o) for o in organismos_seguidos):
            return True
        titulo = normalizar(entrada["disposicion"].findtext("titulo") or "")
        return any(contiene(titulo, t) for t in _TITULOS_EMPLEO)

    return False


def _sumario(cliente, fecha, db):
    """Contenido del sumario de esa fecha, o None si no hay boletín."""
    portada = cliente.get(PORTADA)
    numeros = numeros_en_portada(portada.text) if portada.status_code == 200 else {}

    for fecha_portada, numero in numeros.items():
        if db is not None:
            db.guardar_numero_bocm(fecha_portada, numero)

    if fecha in numeros:
        candidatos = [numeros[fecha]]
    else:
        referencia = db.ultimo_numero_bocm() if db is not None else None
        estimado = estimar_numero(fecha, referencia)
        candidatos = [estimado, estimado - 1, estimado + 1, estimado - 2]

    for numero in candidatos:
        respuesta = cliente.get(URL_SUMARIO.format(f=fecha, n=numero))
        if respuesta.status_code == 200 and respuesta.content.lstrip().startswith(b"<sumario"):
            return respuesta.content

    # Si la portada ya muestra boletines posteriores, ese día no hubo boletín.
    # Si no, todavía no se ha publicado: es un error para que se reintente.
    if numeros and max(numeros) >= fecha:
        return None
    raise NoPublicado("aún no está publicado")


def obtener(cliente, fecha, organismos_seguidos=(), db=None):
    contenido = _sumario(cliente, fecha, db)
    if contenido is None:
        return Resultado("sin_boletin", detalle="sin boletín")

    documentos = []
    for entrada in disposiciones_sumario(contenido):
        if not interesa(entrada, organismos_seguidos):
            continue

        disposicion = entrada["disposicion"]
        titulo = " ".join((disposicion.findtext("titulo") or "").split())
        url_json = disposicion.findtext("url_json_ld") or ""

        texto = ""
        if url_json:
            respuesta = cliente.get(url_json)
            if respuesta.status_code == 200:
                try:
                    texto = respuesta.json().get("text", "")
                except ValueError:
                    texto = ""

        # El texto empieza con la cabecera de sección: se salta hasta el organismo
        posicion = texto.upper().find(entrada["organismo"].upper())
        if 0 <= posicion < 400:
            texto = texto[posicion + len(entrada["organismo"]):]

        documentos.append(Documento(
            fuente=FUENTE,
            id=disposicion.findtext("identificador") or "",
            fecha=fecha,
            organismo=entrada["organismo"],
            titulo=titulo,
            texto=texto,
            url_html=disposicion.findtext("url_html") or "",
            url_pdf=disposicion.findtext("url_pdf") or "",
        ))

    return Resultado("ok", documentos, detalle=f"{len(documentos)} anuncios revisados")
