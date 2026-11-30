#!/usr/bin/env bash
# Actualiza el código en la Raspberry Pi y reinicia el servicio.
# Uso desde el PC:  ssh -t daviduser@<ip-pi> ~/projects/oposiciones-bot/deploy/deploy.sh
set -euo pipefail

cd "$(dirname "$0")/.."

echo "==> git pull"
git pull --ff-only

echo "==> Instalando dependencias"
venv/bin/python -m pip install -q -r requirements.txt

echo "==> Reiniciando servicio"
sudo systemctl restart oposiciones-bot

sleep 3
systemctl --no-pager --lines=10 status oposiciones-bot
