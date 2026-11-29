import re

from .modelos import Coincidencia
from .texto import buscar, contiene, normalizar

# (etiqueta, expresión sobre texto normalizado). Se usa la primera que encaja,
# así que las fases más concretas van antes.
_CERCA = r" (?:\w+ ){0,8}?"    # un espacio y hasta 8 palabras entre medias

FASES = [
    ("Admitidos provisional",
     rf"admitid\w*{_CERCA}provisional|provisional\w*{_CERCA}admitid"),
    ("Admitidos definitiva",
     rf"admitid\w*{_CERCA}definitiv|definitiv\w*{_CERCA}admitid"),
    ("Tribunal",
     r"tribunal(es)? calificador|composicion del tribunal|nombramiento del tribunal|"
     r"designa\w* (los )?miembros del tribunal|comision\w* (de )?seleccion|vocales"),
    ("Fecha de examen",
     r"fecha (y lugar )?de (celebracion|realizacion)|lugar fecha y hora|"
     r"convoca\w* (a los aspirantes )?(para|a) (la realizacion|el primer|el segundo)|"
     r"llamamiento"),
    ("Calificaciones",
     r"calificacion\w*|puntuacion\w*|(relacion|lista) de aprobados|aspirantes aprobados|"
     r"valoracion\w* (provisional|definitiva)"),
    ("Nombramiento",
     r"nombra\w* (como )?(personal )?funcionari|propuesta de nombramiento|"
     r"nombramiento\w* (de )?funcionari"),
    ("Bolsa",
     r"bolsa (de )?(trabajo|empleo)"),
    ("Convocatoria / bases",
     r"\bbases\b|convoca|plazo de presentacion de solicitudes|proveer"),
]

_CORRECCION = r"correccion de errores|se corrigen errores|error material|rectificacion"


def detectar_fase(titulo, texto=""):
    """Fase del proceso según el título; si el título no basta, según el comienzo del texto.

    Solo el comienzo: unas bases mencionan más adelante todas las fases futuras
    ("se publicará la lista provisional de admitidos…").
    """
    for fuente in (normalizar(titulo), normalizar(texto[:600])):
        for etiqueta, patron in FASES:
            if re.search(patron, fuente):
                if re.search(_CORRECCION, fuente):
                    return f"{etiqueta} (corrección)"
                return etiqueta

        if re.search(_CORRECCION, fuente):
            return "Corrección"

    return "Otro"


def sin_redundantes(palabras):
    """Quita duplicados y palabras ya contenidas en otra más larga ("C1" si está "subgrupo C1")."""
    normalizadas = [normalizar(p) for p in palabras]
    resultado = []

    for i, palabra in enumerate(palabras):
        repetida = normalizadas[i] in normalizadas[:i]
        contenida = any(
            j != i and len(otra) > len(normalizadas[i]) and normalizadas[i] in otra
            for j, otra in enumerate(normalizadas)
        )
        if not repetida and not contenida:
            resultado.append(palabra)

    return resultado


def seguimientos_que_encajan(documento, texto_normalizado, seguimientos):
    """Seguimientos cuyo organismo y todas las palabras de la plaza aparecen."""
    donde_organismo = normalizar(f"{documento.organismo} {documento.titulo}")
    encajan = []

    for seguimiento in seguimientos:
        if not contiene(donde_organismo, seguimiento["organismo"]):
            continue

        palabras_plaza = normalizar(seguimiento["plaza"]).split()
        if all(f" {p} " in texto_normalizado for p in palabras_plaza):
            encajan.append(seguimiento)

    return encajan


def clasificar(documento, palabras, seguimientos):
    """Devuelve una Coincidencia o None si el anuncio no interesa.

    palabras: {"tema": [...], "nivel": [...], "fase": [...], "excluir": [...]}
    seguimientos: [{"id", "organismo", "plaza"}, ...]
    """
    texto = normalizar(f"{documento.titulo} {documento.texto}")

    seguidos = seguimientos_que_encajan(documento, texto, seguimientos)
    tema = buscar(texto, palabras.get("tema", []))
    nivel = buscar(texto, palabras.get("nivel", []))
    excluir = buscar(texto, palabras.get("excluir", []))

    if seguidos:
        prioridad = "seguimiento"
    elif excluir:
        return None
    elif tema and nivel:
        prioridad = "alta"
    elif tema:
        prioridad = "media"
    else:
        return None

    encontradas = tema + nivel + buscar(texto, palabras.get("fase", []))
    for seguimiento in seguidos:
        encontradas += normalizar(seguimiento["plaza"]).split()

    return Coincidencia(
        documento=documento,
        prioridad=prioridad,
        fase=detectar_fase(documento.titulo, documento.texto),
        palabras=sin_redundantes(encontradas),
        seguimientos=[f'{s["organismo"]} · {s["plaza"]}' for s in seguidos],
    )
