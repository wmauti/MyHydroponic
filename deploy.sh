#!/bin/bash
# Genera lo zip pulito per l'import in App Lab.
#
# Contenuto: i file tracciati da git (meno gli export-ignore in .gitattributes)
# + i config JSON vivi scaricati dalla board, così l'app importata riparte con
# soglie, calibrazioni e storici correnti senza doverli reinserire.
#
# Uso: ./deploy.sh          (richiede un commit pulito di ciò che vuoi deployare)
set -euo pipefail

BOARD="arduino@100.83.148.42"                       # idroino via Tailscale
REMOTE_APP="idroponica_old"                         # app sulla board da cui prendere i config vivi
OUT=~/Desktop/idroponica-app.zip

STAGING=$(mktemp -d)
trap 'rm -rf "$STAGING"' EXIT

git archive HEAD | tar -x -C "$STAGING"

# Config vivi dalla board (niente battery_read.log: è solo un log, pesa MB)
mkdir -p "$STAGING/config"
CFG_FILES="config.json liquids_config.json pid_config.json pid_queue.json refill_history.json fsm_history.json phdata.txt battery_state.json"
ssh -o BatchMode=yes "$BOARD" "cd /home/arduino/ArduinoApps/$REMOTE_APP/config && tar cf - $CFG_FILES" \
    | tar -xf - -C "$STAGING/config" || { echo "ERRORE: fetch config dalla board fallito"; exit 1; }

rm -f "$OUT"
(cd "$STAGING" && zip -qr "$OUT" .)
echo "OK → $OUT"
unzip -l "$OUT" | tail -1
