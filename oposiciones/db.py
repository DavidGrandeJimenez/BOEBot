import datetime as dt
import sqlite3
from contextlib import closing

from . import palabras_iniciales

ESQUEMA = """
CREATE TABLE IF NOT EXISTS palabras (
    grupo TEXT NOT NULL,
    texto TEXT NOT NULL,
    PRIMARY KEY (grupo, texto)
);
CREATE TABLE IF NOT EXISTS seguimientos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    organismo TEXT NOT NULL,
    plaza TEXT NOT NULL,
    creado TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS vistos (
    fuente TEXT NOT NULL,
    id_externo TEXT NOT NULL,
    fecha TEXT NOT NULL,
    notificado TEXT NOT NULL,
    PRIMARY KEY (fuente, id_externo)
);
CREATE TABLE IF NOT EXISTS revisiones (
    fuente TEXT NOT NULL,
    fecha TEXT NOT NULL,
    estado TEXT NOT NULL,
    actualizado TEXT NOT NULL,
    PRIMARY KEY (fuente, fecha)
);
CREATE TABLE IF NOT EXISTS bocm_numeros (
    fecha TEXT PRIMARY KEY,
    numero INTEGER NOT NULL
);
"""


def _ahora():
    return dt.datetime.now().isoformat(timespec="seconds")


class BaseDatos:
    """Acceso a SQLite. Abre una conexión por operación: se usa desde varios hilos."""

    def __init__(self, ruta):
        self.ruta = ruta
        ruta.parent.mkdir(parents=True, exist_ok=True)

        with closing(self._conectar()) as con, con:
            nueva = con.execute(
                "SELECT name FROM sqlite_master WHERE name = 'palabras'"
            ).fetchone() is None
            con.executescript(ESQUEMA)

            if nueva:
                for grupo, lista in palabras_iniciales.PALABRAS.items():
                    con.executemany(
                        "INSERT OR IGNORE INTO palabras VALUES (?, ?)",
                        [(grupo, p) for p in lista],
                    )
                con.executemany(
                    "INSERT INTO seguimientos (organismo, plaza, creado) VALUES (?, ?, ?)",
                    [(o, p, _ahora()) for o, p in palabras_iniciales.SEGUIMIENTOS],
                )

    def _conectar(self):
        con = sqlite3.connect(self.ruta, timeout=30)
        con.row_factory = sqlite3.Row
        return con

    def _consulta(self, sql, parametros=()):
        with closing(self._conectar()) as con:
            return con.execute(sql, parametros).fetchall()

    def _ejecutar(self, sql, parametros=()):
        with closing(self._conectar()) as con, con:
            return con.execute(sql, parametros).rowcount

    # --- Palabras -----------------------------------------------------------

    def palabras(self):
        resultado = {grupo: [] for grupo in palabras_iniciales.GRUPOS}
        for fila in self._consulta("SELECT grupo, texto FROM palabras ORDER BY rowid"):
            resultado.setdefault(fila["grupo"], []).append(fila["texto"])
        return resultado

    def anadir_palabra(self, grupo, texto):
        return self._ejecutar("INSERT OR IGNORE INTO palabras VALUES (?, ?)", (grupo, texto)) > 0

    def quitar_palabra(self, grupo, texto):
        return self._ejecutar(
            "DELETE FROM palabras WHERE grupo = ? AND lower(texto) = lower(?)", (grupo, texto)
        ) > 0

    # --- Seguimientos -------------------------------------------------------

    def seguimientos(self):
        return [dict(f) for f in self._consulta("SELECT * FROM seguimientos ORDER BY id")]

    def anadir_seguimiento(self, organismo, plaza):
        self._ejecutar(
            "INSERT INTO seguimientos (organismo, plaza, creado) VALUES (?, ?, ?)",
            (organismo, plaza, _ahora()),
        )

    def quitar_seguimiento(self, id_seguimiento):
        return self._ejecutar("DELETE FROM seguimientos WHERE id = ?", (id_seguimiento,)) > 0

    # --- Anuncios ya enviados ----------------------------------------------

    def visto(self, fuente, id_externo):
        return bool(self._consulta(
            "SELECT 1 FROM vistos WHERE fuente = ? AND id_externo = ?", (fuente, id_externo)
        ))

    def marcar_vistos(self, documentos):
        with closing(self._conectar()) as con, con:
            con.executemany(
                "INSERT OR IGNORE INTO vistos VALUES (?, ?, ?, ?)",
                [(d.fuente, d.id, d.fecha.isoformat(), _ahora()) for d in documentos],
            )

    # --- Revisiones ---------------------------------------------------------

    def guardar_revision(self, fuente, fecha, estado):
        self._ejecutar(
            "INSERT OR REPLACE INTO revisiones VALUES (?, ?, ?, ?)",
            (fuente, fecha.isoformat(), estado, _ahora()),
        )

    def ultima_revision_correcta(self, fuente):
        filas = self._consulta(
            "SELECT max(fecha) AS f FROM revisiones "
            "WHERE fuente = ? AND estado IN ('ok', 'sin_boletin')",
            (fuente,),
        )
        valor = filas[0]["f"] if filas else None
        return dt.date.fromisoformat(valor) if valor else None

    # --- Números de boletín del BOCM ---------------------------------------

    def guardar_numero_bocm(self, fecha, numero):
        self._ejecutar(
            "INSERT OR REPLACE INTO bocm_numeros VALUES (?, ?)", (fecha.isoformat(), numero)
        )

    def ultimo_numero_bocm(self):
        filas = self._consulta(
            "SELECT fecha, numero FROM bocm_numeros ORDER BY fecha DESC LIMIT 1"
        )
        if not filas:
            return None
        return dt.date.fromisoformat(filas[0]["fecha"]), filas[0]["numero"]
