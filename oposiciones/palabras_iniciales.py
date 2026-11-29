"""Palabras clave que se cargan en la base de datos la primera vez.

Después se editan desde Telegram con /palabra_add y /palabra_del.
"""

GRUPOS = ("tema", "nivel", "fase", "excluir")

PALABRAS = {
    # De qué trata la plaza. Sin al menos una de estas no se avisa (salvo seguimientos).
    "tema": [
        "técnico auxiliar de informática",
        "técnicos auxiliares de informática",
        "analista programador",
        "programador",
        "programadora",
        "informática",
        "sistemas informáticos",
        "microinformática",
        "TIC",
        "técnico de sistemas",
        "operador de informática",
        "soporte informático",
    ],
    # Nivel al que se puede acceder con un grado superior de FP.
    "nivel": [
        "subgrupo C1",
        "C1",
        "título de técnico superior",
        "técnico superior de formación profesional",
        "formación profesional de grado superior",
        "ciclo formativo de grado superior",
        "bachiller",
    ],
    # Solo informativas: se muestran entre las palabras detectadas.
    "fase": [
        "admitidos",
        "excluidos",
        "provisional",
        "definitiva",
        "tribunal",
        "ejercicio",
        "calificación",
        "aprobados",
        "bolsa de trabajo",
        "nombramiento",
    ],
    # Si aparece alguna, el anuncio se descarta (salvo que sea un seguimiento).
    "excluir": [
        "profesores de enseñanza secundaria",
        "cuerpos docentes universitarios",
        "licitación",
    ],
}

SEGUIMIENTOS = [
    ("Leganés", "analista programador"),
]
