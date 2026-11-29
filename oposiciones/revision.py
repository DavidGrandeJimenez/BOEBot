"""Revisión de las fuentes: descarga, clasifica y descarta lo ya enviado.

Ejecución en seco (sin Telegram, con una base de datos temporal):
    python -m oposiciones.revision --fecha 2026-10-07
"""
import argparse
import datetime as dt
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from . import config
from .db import BaseDatos
from .fuentes import bocm, boe, tablon_leganes
from .modelos import NoPublicado, Resultado
from .red import Cliente
from .reglas import clasificar
from .texto import paginas_de, paginas_pdf

FUENTES = {
    "BOE": boe,
    "BOCM": bocm,
    "LEGANES": tablon_leganes,
}

NOMBRES = {
    "BOE": "BOE",
    "BOCM": "BOCM",
    "LEGANES": "Tablón de Leganés",
}

MAX_PDF = 20 * 1024 * 1024


@dataclass
class Informe:
    fecha: dt.date
    # fuente → [(fecha, estado, detalle)]
    estados: dict = field(default_factory=dict)
    coincidencias: list = field(default_factory=list)
    fallidas: list = field(default_factory=list)

    def documentos(self):
        return [c.documento for c in self.coincidencias]


def fechas_pendientes(db, fuente, hoy):
    """Fechas a revisar: desde la última revisión correcta (máx. N días), sin domingos.

    El tablón solo muestra lo que está en vigor: se revisa una vez, sin fechas.
    """
    if fuente == "LEGANES":
        return [hoy]

    ultima = db.ultima_revision_correcta(fuente)
    if ultima is None or ultima >= hoy:
        inicio = hoy
    else:
        inicio = max(ultima + dt.timedelta(days=1), hoy - dt.timedelta(days=config.DIAS_RECUPERACION))

    fechas = []
    dia = inicio
    while dia <= hoy:
        if dia.weekday() != 6:
            fechas.append(dia)
        dia += dt.timedelta(days=1)
    return fechas


def _obtener(cliente, fuente, fecha, organismos, db):
    modulo = FUENTES[fuente]
    if fuente == "BOCM":
        return modulo.obtener(cliente, fecha, organismos, db=db)
    return modulo.obtener(cliente, fecha, organismos)


def _anadir_paginas(cliente, coincidencia):
    documento = coincidencia.documento
    if not documento.url_pdf:
        return

    try:
        respuesta = cliente.get(documento.url_pdf)
        if respuesta.status_code != 200 or len(respuesta.content) > MAX_PDF:
            return
        paginas = paginas_pdf(respuesta.content)
    except Exception as error:
        print(f"No se pudo leer el PDF {documento.url_pdf}: {error!r}")
        return

    coincidencia.paginas = paginas_de(
        coincidencia.palabras, paginas, desplazamiento=documento.pagina_inicial or 1
    )


def revisar(db, hoy=None, fuentes=None, fecha_forzada=None, guardar=True, ahora=None):
    """Revisa las fuentes y devuelve un Informe con lo nuevo.

    No marca nada como visto: eso lo hace quien envía el mensaje (db.marcar_vistos),
    para no perder avisos si el envío falla.
    """
    hoy = hoy or config.hoy()
    ahora = ahora or dt.datetime.now(config.ZONA)
    temprano = ahora.time() < config.HORA_REVISION.replace(tzinfo=None)
    palabras = db.palabras()
    seguimientos = db.seguimientos()
    organismos = [s["organismo"] for s in seguimientos]
    informe = Informe(fecha=fecha_forzada or hoy)
    ya_incluidos = set()

    with Cliente() as cliente:
        for fuente in fuentes or list(FUENTES):
            if fecha_forzada and fuente != "LEGANES":
                fechas = [fecha_forzada]
            else:
                fechas = fechas_pendientes(db, fuente, hoy)

            informe.estados.setdefault(fuente, [])   # sin fechas (domingo): "nada que revisar"

            for fecha in fechas:
                try:
                    resultado = _obtener(cliente, fuente, fecha, organismos, db)
                except NoPublicado as error:
                    # Antes de las 10:00 es normal: se revisará en la revisión diaria
                    estado = "pendiente" if temprano else "error"
                    detalle = f"{error}" + (f" (se revisará a las {config.HORA_REVISION:%H:%M})" if temprano else "")
                    resultado = Resultado(estado, detalle=detalle)
                except Exception as error:
                    resultado = Resultado("error", detalle=f"{type(error).__name__}: {error}")

                informe.estados.setdefault(fuente, []).append(
                    (fecha, resultado.estado, resultado.detalle)
                )

                if resultado.estado == "error":
                    if fuente not in informe.fallidas:
                        informe.fallidas.append(fuente)
                    if guardar:
                        db.guardar_revision(fuente, fecha, "error")
                    continue
                if resultado.estado == "pendiente":
                    continue   # no se guarda: la próxima revisión volverá a esta fecha

                for documento in resultado.documentos:
                    clave = (documento.fuente, documento.id)
                    if clave in ya_incluidos or db.visto(*clave):
                        continue

                    coincidencia = clasificar(documento, palabras, seguimientos)
                    if coincidencia:
                        _anadir_paginas(cliente, coincidencia)
                        informe.coincidencias.append(coincidencia)
                        ya_incluidos.add(clave)

                if guardar:
                    db.guardar_revision(fuente, fecha, resultado.estado)

    return informe


def main():
    from .mensajes import construir

    parser = argparse.ArgumentParser(description="Revisión en seco, sin enviar nada a Telegram")
    parser.add_argument("--fecha", type=dt.date.fromisoformat, help="AAAA-MM-DD (por defecto, hoy)")
    parser.add_argument("--fuentes", default="BOE,BOCM,LEGANES", help="p. ej. BOE,BOCM")
    parser.add_argument("--db", type=Path, help="base de datos (por defecto, una temporal nueva)")
    args = parser.parse_args()

    if args.db:
        db = BaseDatos(args.db)
    else:
        db = BaseDatos(Path(tempfile.mkdtemp()) / "prueba.db")

    fuentes = [f.strip().upper() for f in args.fuentes.split(",") if f.strip()]
    informe = revisar(db, fuentes=fuentes, fecha_forzada=args.fecha, guardar=False)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    for mensaje in construir(informe):
        print(mensaje)
        print("-" * 60)


if __name__ == "__main__":
    main()
