import io
import logging
import re
import unicodedata

from pypdf import PdfReader

# pypdf avisa por cada fuente sin fontTools; el texto se extrae igual
logging.getLogger("pypdf").setLevel(logging.ERROR)


def normalizar(texto):
    """Minúsculas, sin tildes, sin puntuación y con las palabras partidas unidas.

    Devuelve el texto rodeado de espacios para poder buscar palabras completas
    con `" palabra " in texto`.
    """
    texto = texto.replace("­", "")                    # guion blando
    texto = re.sub(r"(\w)-[ \t]*\r?\n\s*(\w)", r"\1\2", texto)  # infor-\nmática
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = texto.lower()
    texto = re.sub(r"[\W_]+", " ", texto)                  # "/", ".", "," … → espacio
    return " " + texto.strip() + " "


def contiene(texto_normalizado, palabra):
    clave = normalizar(palabra).strip()
    return bool(clave) and f" {clave} " in texto_normalizado


def buscar(texto_normalizado, palabras):
    """Palabras de la lista que aparecen completas en el texto, en su orden original."""
    return [p for p in palabras if contiene(texto_normalizado, p)]


def paginas_pdf(contenido_pdf):
    """Texto normalizado de cada página del PDF."""
    lector = PdfReader(io.BytesIO(contenido_pdf))
    paginas = []

    for pagina in lector.pages:
        try:
            paginas.append(normalizar(pagina.extract_text() or ""))
        except Exception:
            paginas.append(" ")

    return paginas


def paginas_de(palabras, paginas_normalizadas, desplazamiento=1):
    """{palabra: [páginas]} contando desde `desplazamiento` (1 = primera página del PDF)."""
    resultado = {}

    for palabra in palabras:
        encontradas = [
            indice + desplazamiento
            for indice, texto in enumerate(paginas_normalizadas)
            if contiene(texto, palabra)
        ]
        if encontradas:
            resultado[palabra] = encontradas

    return resultado
