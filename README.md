# oposiciones-bot

Bot de Telegram que revisa cada día, de lunes a sábado a las 10:00, tres fuentes:

- el **BOE**,
- el **BOCM**,
- el **tablón de edictos del Ayuntamiento de Leganés**.

Avisa de oposiciones de informática (nivel C1) y del avance de los procesos que se siguen: admitidos provisionales y definitivos, tribunal, exámenes, notas y nombramientos.
No usa IA: descarga los anuncios y busca palabras clave. Solo responde al usuario `ADMIN_CHAT_ID`.

## Fuentes

| Fuente | Qué se lee |
|---|---|
| BOE | API de datos abiertos (`/datosabiertos/api/boe/sumario/AAAAMMDD`). Sección II.B completa, más la II.A de los organismos que se siguen. Se lee el texto del XML de cada anuncio |
| BOCM | Sumario XML diario. Se leen *I. Comunidad de Madrid › B) Autoridades y Personal* y, de *III. Administración Local*, los anuncios de empleo o personal y los de organismos seguidos. Se lee el texto del JSON de cada disposición |
| Tablón de Leganés | Edictos en vigor con origen "Procesos Selectivos", es decir, los mismos que se ven al pulsar "Ver más" en la sede electrónica. Aquí salen las listas de admitidos, las notas y demás, que **no** se publican en el BOCM |

## Avisos

Llega **un mensaje cada día**, aunque no haya novedades, con el estado de cada fuente y los anuncios nuevos agrupados así:

- 📌 **Seguimiento**: anuncio del organismo seguido que contiene todas las palabras de la plaza.
- 🔴 **Alta**: palabra de *tema* (informática…) y de *nivel* (C1…).
- 🟡 **Media**: solo palabra de *tema*.

Cada anuncio incluye la fase, las palabras encontradas con su página y el enlace (en el BOE, la página del propio boletín).
Los anuncios ya enviados no se repiten.

Si la Pi ha estado apagada, se recuperan los boletines de hasta 7 días atrás. Si una fuente falla, se reintenta a los 30 y a los 60 minutos.

## Comandos

| Comando | Qué hace |
|---|---|
| `/revisar_ahora` | Revisa ahora mismo |
| `/palabras` | Muestra las palabras clave por grupo (`tema`, `nivel`, `fase`, `excluir`) |
| `/palabra_add <grupo> <texto>` | Añade una palabra |
| `/palabra_del <grupo> <texto>` | Quita una palabra |
| `/seguir <organismo> \| <plaza>` | Empieza a seguir una plaza. Ej.: `/seguir Leganés \| analista programador` |
| `/siguiendo` | Lista numerada de seguimientos |
| `/dejar <n>` | Deja de seguir el número n |

Las palabras y los seguimientos se guardan en `datos/oposiciones.db` (SQLite). La primera vez se cargan los de `oposiciones/palabras_iniciales.py`.

## Variables del `.env`

```
BOT_TOKEN=...       # bot nuevo, creado con @BotFather
ADMIN_CHAT_ID=...   # tu ID numérico de Telegram
```

> El `.env` lo leen tanto Python como systemd (`EnvironmentFile=`): usa el formato `CLAVE=valor`, sin `export` delante.

## Probar en el PC

```bash
python -m venv venv
venv\Scripts\pip install -r requirements.txt
venv\Scripts\python -m pytest

# Revisión en seco: no envía nada y usa una base de datos temporal
venv\Scripts\python -m oposiciones.revision --fecha 2026-10-07 --fuentes BOE
venv\Scripts\python -m oposiciones.revision --fuentes LEGANES

# Bot real
venv\Scripts\python bot.py
```

## Instalación en la Raspberry Pi (una sola vez)

```bash
cd ~/projects
git clone <url-del-repo> oposiciones-bot
cd oposiciones-bot
python3 -m venv venv
venv/bin/pip install -r requirements.txt
nano .env          # BOT_TOKEN y ADMIN_CHAT_ID
chmod 600 .env
chmod +x deploy/*.sh

sudo cp deploy/oposiciones-bot.service deploy/oposiciones-bot-fallo.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now oposiciones-bot
```

La hora de la Pi no influye, porque el bot programa la revisión en hora de Madrid (`Europe/Madrid`).

## Actualizar el código

Desde el PC, después de hacer `git push`:

```bash
ssh -t daviduser@<ip-pi> ~/projects/oposiciones-bot/deploy/deploy.sh
```

## Actualización automática

Cada 5 minutos la Pi mira si hay commits nuevos en GitHub. Si los hay, los baja, instala dependencias, reinicia
`oposiciones-bot` y comprueba que funciona. Te avisa por Telegram de cada actualización. Si algo falla, vuelve a
la versión anterior, te avisa y no reintenta ese commit hasta que subas otro. Sin cambios, no hace nada.

Activarla, una sola vez, en la Pi:

```bash
cd ~/projects/oposiciones-bot
git pull --ff-only && chmod +x deploy/*.sh
# Reiniciar los servicios sin contraseña (solo eso). visudo -c comprueba que la regla es válida.
sudo install -m 440 deploy/sudoers-actualizar /etc/sudoers.d/oposiciones-bot-actualizar && sudo visudo -c
sudo cp deploy/oposiciones-bot-actualizar.service deploy/oposiciones-bot-actualizar.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now oposiciones-bot-actualizar.timer
```

Comprobar: `systemctl list-timers oposiciones-bot-actualizar.timer` y `journalctl -u oposiciones-bot-actualizar -n 30`.
Necesita que `git fetch` funcione sin pedir nada: la clave SSH de la Pi para GitHub no puede tener contraseña.
Lo que no se actualiza solo: cambios en los ficheros `.service` o `.timer` (hay que volver a copiarlos) y el `.env`.
`deploy/deploy.sh` sigue sirviendo para actualizar a mano.

## Comandos útiles

```bash
systemctl status oposiciones-bot
journalctl -u oposiciones-bot -f
sudo systemctl restart oposiciones-bot
```

## Límites conocidos

- Del tablón de Leganés solo se lee el título del edicto, y el enlace lleva a la página del tablón, no al documento concreto.
- El tablón solo muestra los edictos en vigor. Si el bot pasa varias semanas sin funcionar, puede perderse alguno.
- Las palabras se buscan como palabras completas, sin tildes ni mayúsculas: "informática" no encuentra "informáticos".
