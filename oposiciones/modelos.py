import datetime as dt
from dataclasses import dataclass, field


@dataclass
class Documento:
    """Un anuncio de cualquier fuente, ya con su texto completo."""
    fuente: str              # "BOE", "BOCM", "LEGANES"
    id: str                  # BOE-A-..., BOCM-..., dboid del tablón
    fecha: dt.date
    organismo: str
    titulo: str
    texto: str = ""
    url_html: str = ""
    url_pdf: str = ""
    pagina_inicial: int | None = None   # página del BOE donde empieza el anuncio


@dataclass
class Resultado:
    """Lo que devuelve una fuente para una fecha."""
    estado: str                          # "ok", "sin_boletin", "pendiente" o "error"
    documentos: list[Documento] = field(default_factory=list)
    detalle: str = ""


@dataclass
class Coincidencia:
    documento: Documento
    prioridad: str                       # "seguimiento", "alta", "media"
    fase: str
    palabras: list[str]                  # palabras clave encontradas
    seguimientos: list[str] = field(default_factory=list)
    paginas: dict[str, list[int]] = field(default_factory=dict)


class NoPublicado(Exception):
    """El boletín de esa fecha todavía no está publicado."""
