import os
import datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo

import truststore
from dotenv import load_dotenv

# Usar los certificados del sistema operativo en vez de los de certifi.
# Así funciona también detrás de antivirus que inspeccionan HTTPS (p. ej. Avast en el PC).
truststore.inject_into_ssl()

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

BOT_TOKEN = os.getenv("BOT_TOKEN")
ADMIN_CHAT_ID = int(os.getenv("ADMIN_CHAT_ID") or 0)

DB_PATH = Path(os.getenv("DB_PATH") or BASE_DIR / "datos" / "oposiciones.db")

ZONA = ZoneInfo("Europe/Madrid")

# Revisión diaria de lunes a sábado (el BOE y el BOCM no publican en domingo)
HORA_REVISION = dt.time(10, 0, tzinfo=ZONA)
# Si una fuente falla, se reintenta solo esa fuente cada 30 min, hasta 2 veces
# (con la revisión de las 10:00: a las 10:30 y a las 11:00)
NUM_REINTENTOS = 2
ESPERA_REINTENTO = dt.timedelta(minutes=30)

# Días hacia atrás que se recuperan si la Pi ha estado apagada
DIAS_RECUPERACION = 7


def hoy():
    return dt.datetime.now(ZONA).date()
