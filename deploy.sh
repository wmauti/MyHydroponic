#!/bin/bash
# Deploy completo su idroino (via Tailscale SSH), senza passare dall'import di App Lab:
#   1. git archive del commit corrente (.gitattributes esclude md, sim/, tooling)
#   2. stop app → sostituzione del solo codice → restart (arduino-app-cli)
#   3. config/ e data/ (InfluxDB) sulla board NON vengono toccati: nessuna
#      migrazione, l'app riparte con soglie, calibrazioni e storici correnti
#   4. health check sull'API + pulizia (immagini docker orfane, log batteria)
#
# Uso: ./deploy.sh   (richiede working tree pulito: lo zip corrisponde a un commit)
set -euo pipefail

BOARD="arduino@100.83.148.42"                       # idroino via Tailscale
APP="/home/arduino/ArduinoApps/idroponica"
API="http://100.83.148.42:7000/api/system_status"
SSH="ssh -o BatchMode=yes -o ConnectTimeout=10"

git diff --quiet && git diff --cached --quiet \
    || { echo "ERRORE: working tree sporco — committa prima di deployare"; exit 1; }

echo "→ verifica connessione board"
$SSH "$BOARD" "true" \
    || { echo "ERRORE: board non raggiungibile via SSH (Tailscale attivo?)"; exit 1; }

echo "→ stop app"
$SSH "$BOARD" "arduino-app-cli app stop $APP" || true

echo "→ sync codice ($(git rev-parse --short HEAD)) — config/ e data/ intatti"
git archive HEAD | $SSH "$BOARD" "
  set -e
  cd $APP
  rm -rf python assets sketch docs ./*.md LICENSE .gitignore app.yaml
  tar -xf -
"

echo "→ restart app (compila sketch + provisioning: può richiedere minuti)"
$SSH "$BOARD" "arduino-app-cli app restart $APP"

# Idempotente: garantisce l'autostart al boot (la board ha reboot spontanei;
# senza default l'app resterebbe spenta finché qualcuno non la riavvia a mano)
$SSH "$BOARD" "arduino-app-cli properties set default user:idroponica" || true

echo "→ health check API"
for i in $(seq 1 36); do
  sleep 5
  code=$(curl -s -m 5 -o /dev/null -w '%{http_code}' "$API" || true)
  if [ "$code" = "200" ]; then echo "OK: app risponde dopo ~$((i*5))s"; break; fi
  if [ "$i" = "36" ]; then
    echo "ERRORE: app non risponde dopo 3 min — ultimi log:"
    $SSH "$BOARD" "arduino-app-cli app logs $APP 2>&1 | tail -30" || true
    exit 1
  fi
done

echo "→ pulizia board (immagini docker orfane, log batteria >5MB)"
$SSH "$BOARD" "
  docker image prune -f >/dev/null 2>&1 || true
  find $APP/config -name battery_read.log -size +5M -exec truncate -s 0 {} \; 2>/dev/null || true
"
echo "Deploy completato: $(git rev-parse --short HEAD) in esecuzione su idroino."
