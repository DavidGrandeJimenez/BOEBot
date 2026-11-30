#!/usr/bin/env bash
# Actualización automática en la Raspberry Pi. La lanza cada 5 minutos oposiciones-bot-actualizar.timer.
# Si GitHub tiene commits nuevos en la rama: los baja, instala dependencias, reinicia y comprueba que funciona.
# Sin cambios no hace nada. Si algo falla, vuelve a la versión anterior, avisa por Telegram (BOT_TOKEN y
# ADMIN_CHAT_ID del .env) y no reintenta ese mismo commit hasta que llegue otro.
# Reiniciar sin contraseña necesita la regla de deploy/sudoers-actualizar (ver README).

SERVICIOS="oposiciones-bot"
SALUD=""   # URL que debe responder tras reiniciar; vacía si no hay API

# Todo va dentro de main(): bash la lee entera antes de ejecutarla, así que el git pull puede cambiar
# este mismo fichero sin romper la ejecución en curso.
main() {
    set -uo pipefail
    cd "$(dirname "$0")/.." || exit 1
    PROYECTO="$(basename "$PWD")"
    FALLIDO=".git/autoactualizar-fallido"

    if ! git fetch -q 2>&1; then
        echo "git fetch ha fallado (¿sin red?); se reintenta en el próximo ciclo" >&2
        exit 0
    fi
    ANTES="$(git rev-parse HEAD)"
    DESPUES="$(git rev-parse '@{u}')"
    [ "$ANTES" = "$DESPUES" ] && exit 0
    if [ "$(cat "$FALLIDO" 2>/dev/null)" = "$DESPUES" ]; then
        exit 0  # ya falló con este commit y se avisó; espera a uno nuevo
    fi

    NUEVOS="$(git log --format='- %s' "$ANTES..$DESPUES" | head -n 10)"
    echo "Actualizando $PROYECTO a $(git rev-parse --short "$DESPUES")"

    git merge -q --ff-only "$DESPUES" || fallo "git no puede avanzar (¿cambios hechos a mano en la Pi?)" no
    venv/bin/python -m pip install -q -r requirements.txt || fallo "no se pudieron instalar las dependencias" no
    sudo -n systemctl restart $SERVICIOS || fallo "no se pudo reiniciar $SERVICIOS (¿falta la regla de sudoers?)" no
    sleep 8
    for s in $SERVICIOS; do
        systemctl is-active -q "$s" || fallo "$s no arranca con la versión nueva" si
    done
    if [ -n "$SALUD" ]; then
        curl -fsS --max-time 10 "$SALUD" >/dev/null || fallo "la API no responde en $SALUD" si
    fi

    rm -f "$FALLIDO"
    avisar "✅ $PROYECTO actualizado en $(hostname)
$NUEVOS"
}

avisar() {
    echo "$1"
    [ -n "${BOT_TOKEN:-}" ] && [ -n "${ADMIN_CHAT_ID:-}" ] || return 0
    curl -s -o /dev/null --max-time 15 "https://api.telegram.org/bot${BOT_TOKEN}/sendMessage" \
        --data-urlencode "chat_id=${ADMIN_CHAT_ID}" --data-urlencode "text=$1" || true
}

# fallo <motivo> <reiniciar otra vez: si|no>
fallo() {
    echo "$1" >&2
    # Vuelve al commit anterior conservando cualquier cambio local, y a la versión que funcionaba
    git reset -q --keep "$ANTES" 2>/dev/null || true
    if [ "$2" = "si" ]; then
        sudo -n systemctl restart $SERVICIOS 2>/dev/null || true
    fi
    echo "$DESPUES" > "$FALLIDO"
    avisar "⚠️ No se pudo actualizar $PROYECTO en $(hostname): $1.
Sigue con la versión anterior. Revisa: journalctl -u $PROYECTO-actualizar -n 50"
    exit 1
}

main "$@"; exit
