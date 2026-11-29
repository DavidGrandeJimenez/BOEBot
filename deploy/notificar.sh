#!/usr/bin/env bash
# Envía un aviso por Telegram cuando el servicio cae.
# Lo llama systemd:
#   - "caida":   desde ExecStopPost, cada vez que el bot se para.
#   - "rendido": desde la unidad OnFailure, cuando systemd deja de reintentar.
# Necesita BOT_TOKEN y ADMIN_CHAT_ID en el entorno (EnvironmentFile=.env).

MODO="${1:-caida}"
SERVICIO="oposiciones-bot"

if [ -z "$BOT_TOKEN" ] || [ -z "$ADMIN_CHAT_ID" ]; then
    echo "notificar.sh: faltan BOT_TOKEN o ADMIN_CHAT_ID" >&2
    exit 0
fi

if [ "$MODO" = "caida" ]; then
    # Parada limpia (systemctl stop, reinicio por deploy...): no avisar
    if [ "$SERVICE_RESULT" = "success" ]; then
        exit 0
    fi

    TITULO="⚠️ El bot de oposiciones se ha caído en $(hostname)
Resultado: ${SERVICE_RESULT:-?} | ${EXIT_CODE:-?} ${EXIT_STATUS:-?}
systemd lo reiniciará en 10 s."
else
    TITULO="⛔ systemd ha dejado de reintentar $SERVICIO en $(hostname).
Revísalo con: journalctl -u $SERVICIO -n 100"
fi

# Si el usuario no puede leer el journal, simplemente no se adjunta
LOG="$(journalctl -u "$SERVICIO" -n 15 --no-pager -o cat 2>/dev/null | tail -c 3000)"

TEXTO="$TITULO"
if [ -n "$LOG" ]; then
    TEXTO="$TEXTO

Últimas líneas del log:
$LOG"
fi

curl -s -o /dev/null --max-time 15 \
    "https://api.telegram.org/bot${BOT_TOKEN}/sendMessage" \
    --data-urlencode "chat_id=${ADMIN_CHAT_ID}" \
    --data-urlencode "text=${TEXTO}" \
    || echo "notificar.sh: no se pudo enviar el aviso" >&2

exit 0
