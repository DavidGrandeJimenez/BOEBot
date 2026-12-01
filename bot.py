"""Bot de Telegram que avisa de oposiciones de informática (BOE, BOCM, tablón de Leganés)."""
import asyncio
import datetime as dt
import functools
import sys
import traceback

from telegram import Update
from telegram.constants import ParseMode
from telegram.error import NetworkError
from telegram.ext import Application, CommandHandler, ContextTypes

from oposiciones import config
from oposiciones.db import BaseDatos
from oposiciones.mensajes import construir
from oposiciones.palabras_iniciales import GRUPOS
from oposiciones.revision import NOMBRES, revisar

AYUDA = (
    "Comandos:\n"
    "/revisar_ahora: revisa BOE, BOCM y el tablón de Leganés ahora\n"
    "/palabras: palabras clave por grupo\n"
    "/palabra_add <grupo> <texto>: añade una palabra\n"
    "/palabra_del <grupo> <texto>: quita una palabra\n"
    "/seguir <organismo> | <plaza>: p. ej. /seguir Leganés | analista programador\n"
    "/siguiendo: lista de seguimientos\n"
    "/dejar <n>: deja de seguir el número n\n\n"
    f"Grupos: {', '.join(GRUPOS)}.\n"
    "La revisión automática es de lunes a sábado a las "
    f"{config.HORA_REVISION:%H:%M}."
)

db = BaseDatos(config.DB_PATH)
candado_revision = asyncio.Lock()


def solo_admin(func):
    """Ignora cualquier petición que no venga del usuario ADMIN_CHAT_ID."""
    @functools.wraps(func)
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE):
        usuario = update.effective_user

        if usuario is None or usuario.id != config.ADMIN_CHAT_ID:
            print(f"Acceso denegado al usuario {usuario.id if usuario else 'desconocido'}")
            return

        return await func(update, context)

    return wrapper


async def notificar_admin(bot, texto, html=False):
    try:
        await bot.send_message(
            chat_id=config.ADMIN_CHAT_ID,
            text=texto[:4000],
            parse_mode=ParseMode.HTML if html else None,
            disable_web_page_preview=True,
        )
    except Exception as error_envio:
        print(f"No se pudo enviar la notificación al admin: {error_envio}")
        raise


async def error_handler(update, context):
    error = context.error

    # Cortes de red al pedir actualizaciones a Telegram (Bad Gateway, timeouts...):
    # la librería reintenta sola, así que solo se anotan en el log.
    if update is None and context.job is None and isinstance(error, NetworkError):
        print(f"Error de red transitorio en el polling ({type(error).__name__}): {error}")
        return

    detalles = "".join(traceback.format_exception(type(error), error, error.__traceback__))
    print(detalles)

    try:
        await notificar_admin(
            context.bot,
            "🚨 ERROR EN EL BOT\n\n"
            f"Tipo: {type(error).__name__}\n"
            f"Mensaje: {error}\n\n"
            f"Detalles:\n{detalles}",
        )
    except Exception:
        pass


# --- Revisión --------------------------------------------------------------

async def ejecutar_revision(bot, fuentes=None, intento=0, titulo="📋 <b>Oposiciones</b>"):
    """Revisa, envía el resultado y programa reintentos de las fuentes que fallen.

    Devuelve False si ya había una revisión en marcha.
    """
    if candado_revision.locked():
        return False

    async with candado_revision:
        informe = await asyncio.to_thread(revisar, db, None, fuentes)

    hora_reintento = None
    if informe.fallidas and intento < config.NUM_REINTENTOS:
        hora_reintento = dt.datetime.now(config.ZONA) + config.ESPERA_REINTENTO

    mensajes = construir(
        informe,
        horas_reintento=f"{hora_reintento:%H:%M}" if hora_reintento else None,
        titulo=titulo,
    )
    for mensaje in mensajes:
        await notificar_admin(bot, mensaje, html=True)

    # Solo cuando el mensaje ha salido se dan por vistos
    db.marcar_vistos(informe.documentos())

    if hora_reintento:
        programar_reintento(informe.fallidas, intento + 1, config.ESPERA_REINTENTO)
    elif informe.fallidas:
        nombres = ", ".join(NOMBRES.get(f, f) for f in informe.fallidas)
        await notificar_admin(bot, f"⛔ Hoy no se ha podido revisar: {nombres}. Prueba con /revisar_ahora más tarde.")

    return True


def programar_reintento(fuentes, intento, espera):
    async def reintento(context: ContextTypes.DEFAULT_TYPE):
        await ejecutar_revision(
            context.bot, fuentes=fuentes, intento=intento, titulo="🔁 <b>Reintento</b>"
        )

    aplicacion.job_queue.run_once(reintento, when=espera, name=f"reintento-{intento}")


async def revision_diaria(context: ContextTypes.DEFAULT_TYPE):
    if not await ejecutar_revision(context.bot):
        await notificar_admin(context.bot, "⏳ Ya había una revisión en marcha a la hora programada.")


# --- Comandos --------------------------------------------------------------

@solo_admin
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Hola. Te aviso de oposiciones de informática.\n\n" + AYUDA)


@solo_admin
async def revisar_ahora(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("🔎 Revisando… puede tardar uno o dos minutos.")
    if not await ejecutar_revision(context.bot):
        await update.message.reply_text("⏳ Ya hay una revisión en marcha, espera a que termine.")


@solo_admin
async def palabras(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lineas = []
    for grupo, lista in db.palabras().items():
        lineas.append(f"• {grupo}: " + (", ".join(lista) if lista else "(vacío)"))
    await update.message.reply_text("Palabras clave:\n\n" + "\n\n".join(lineas))


def _grupo_y_texto(context):
    if len(context.args) < 2:
        return None, None
    grupo = context.args[0].lower()
    if grupo not in GRUPOS:
        return None, None
    return grupo, " ".join(context.args[1:]).strip()


@solo_admin
async def palabra_add(update: Update, context: ContextTypes.DEFAULT_TYPE):
    grupo, texto = _grupo_y_texto(context)
    if not grupo:
        await update.message.reply_text(f"Uso: /palabra_add <grupo> <texto>\nGrupos: {', '.join(GRUPOS)}")
        return
    if db.anadir_palabra(grupo, texto):
        await update.message.reply_text(f"✅ Añadida a {grupo}: {texto}")
    else:
        await update.message.reply_text(f"Ya estaba en {grupo}: {texto}")


@solo_admin
async def palabra_del(update: Update, context: ContextTypes.DEFAULT_TYPE):
    grupo, texto = _grupo_y_texto(context)
    if not grupo:
        await update.message.reply_text(f"Uso: /palabra_del <grupo> <texto>\nGrupos: {', '.join(GRUPOS)}")
        return
    if db.quitar_palabra(grupo, texto):
        await update.message.reply_text(f"🗑 Quitada de {grupo}: {texto}")
    else:
        await update.message.reply_text(f"No estaba en {grupo}: {texto}")


@solo_admin
async def seguir(update: Update, context: ContextTypes.DEFAULT_TYPE):
    texto = " ".join(context.args)
    organismo, _, plaza = texto.partition("|")
    organismo, plaza = organismo.strip(), plaza.strip()

    if not organismo or not plaza:
        await update.message.reply_text(
            "Uso: /seguir <organismo> | <plaza>\nEj.: /seguir Leganés | analista programador"
        )
        return

    db.anadir_seguimiento(organismo, plaza)
    await update.message.reply_text(
        f"👁 Siguiendo: {organismo} · {plaza}\n"
        "Te avisaré de cualquier anuncio de ese organismo que mencione todas esas palabras."
    )


@solo_admin
async def siguiendo(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lista = db.seguimientos()
    if not lista:
        await update.message.reply_text("No sigues nada. Usa /seguir <organismo> | <plaza>")
        return

    lineas = [f"{n}. {s['organismo']} · {s['plaza']}" for n, s in enumerate(lista, 1)]
    await update.message.reply_text("Sigues:\n\n" + "\n".join(lineas) + "\n\nPara quitar uno: /dejar <n>")


@solo_admin
async def dejar(update: Update, context: ContextTypes.DEFAULT_TYPE):
    lista = db.seguimientos()

    try:
        numero = int(context.args[0])
        if numero < 1:
            raise IndexError
        seguimiento = lista[numero - 1]
    except (IndexError, ValueError):
        await update.message.reply_text("Uso: /dejar <n> (mira los números con /siguiendo)")
        return

    db.quitar_seguimiento(seguimiento["id"])
    await update.message.reply_text(f"🗑 Ya no sigues: {seguimiento['organismo']} · {seguimiento['plaza']}")


# --- Arranque --------------------------------------------------------------

async def al_arrancar(app: Application):
    app.job_queue.run_daily(
        revision_diaria,
        time=config.HORA_REVISION,
        days=(1, 2, 3, 4, 5, 6),   # PTB ≥ 20: 0 = domingo … 6 = sábado
        name="revision-diaria",
    )
    print("Bot de oposiciones iniciado")
    await notificar_admin(app.bot, f"✅ Bot de oposiciones arrancado (revisión L-S a las {config.HORA_REVISION:%H:%M})")


def main():
    if not config.BOT_TOKEN or not config.ADMIN_CHAT_ID:
        print("Faltan BOT_TOKEN o ADMIN_CHAT_ID en el .env")
        return 1

    global aplicacion
    aplicacion = Application.builder().token(config.BOT_TOKEN).post_init(al_arrancar).build()
    aplicacion.add_error_handler(error_handler)

    for nombre, funcion in [
        ("start", start), ("ayuda", start), ("revisar_ahora", revisar_ahora),
        ("palabras", palabras), ("palabra_add", palabra_add), ("palabra_del", palabra_del),
        ("seguir", seguir), ("siguiendo", siguiendo), ("dejar", dejar),
    ]:
        aplicacion.add_handler(CommandHandler(nombre, funcion))

    # run_polling gestiona SIGTERM/SIGINT y apaga limpiamente
    aplicacion.run_polling()
    return 0


aplicacion: Application


if __name__ == "__main__":
    sys.exit(main())
