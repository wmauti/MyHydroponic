#!/bin/bash
# Deploy completo su idroino (via Tailscale SSH), senza passare dall'import di App Lab:
#   1. controlli pre-deploy in locale: working tree pulito, py_compile, self-check,
#      archivio completo (guardia contro .gitattributes/file non tracciati)
#   2. gate FSM: non si deploya con un ciclo in corso (override: FORCE=1 ./deploy.sh)
#   3. invio del codice, poi stop → scambio → restart in un comando solo sulla board
#      config/ e data/ (InfluxDB) sulla board NON vengono toccati
#   4. health check API + lettura vera dei sensori + retention InfluxDB rimessa a 1 anno (il restart
#      la resetta a 7 giorni) + pulizia (docker, log batteria)
#
# Rollback: git checkout <commit-buono> -- . && commit, poi ./deploy.sh
set -euo pipefail

BOARD="arduino@100.83.148.42"                       # idroino via Tailscale
APP="/home/arduino/ArduinoApps/idroponica"
API="http://100.83.148.42:7000/api/system_status"
SSH="ssh -o BatchMode=yes -o ConnectTimeout=10"

# ---------- controlli pre-deploy (nessun contatto con la board) ----------
git diff --quiet && git diff --cached --quiet \
    || { echo "ERRORE: working tree sporco — committa prima di deployare"; exit 1; }

# git archive prende solo i file tracciati: un modulo nuovo mai aggiunto a git arriverebbe
# mancante e l'app non partirebbe.
NEW=$(git ls-files --others --exclude-standard python assets sketch)
[ -z "$NEW" ] || { echo "ERRORE: file nuovi mai aggiunti a git: $NEW"; exit 1; }

echo "→ py_compile (un errore di sintassi non deve arrivare sulla board)"
(cd python && python3 -m py_compile ./*.py) \
    || { echo "ERRORE: python non compila"; exit 1; }

echo "→ self-check (dosi, log e batteria non devono arrivare rotti sulla board)"
(cd python && python3 pid_controller.py && python3 dose_log.py \
    && python3 fsm_log.py && python3 litime_battery.py \
    && python3 config_manager.py && python3 command_guard.py && python3 predictive_model.py) \
    || { echo "ERRORE: self-check fallito"; exit 1; }

echo "→ verifica completezza archivio"
TAR_LIST=$(git archive HEAD | tar -tf -)
for f in app.yaml python/main.py python/fsm_log.py python/refill_log.py \
         sketch/sketch.ino assets/index.html assets/app.js assets/style.css; do
    echo "$TAR_LIST" | grep -qx "$f" \
        || { echo "ERRORE: '$f' assente dall'archivio (untracked o export-ignore?)"; exit 1; }
done

# ---------- board ----------
echo "→ verifica connessione board"
$SSH "$BOARD" "true" \
    || { echo "ERRORE: board non raggiungibile via SSH (Tailscale attivo?)"; exit 1; }

# Gate FSM: con un ciclo attuatori in corso il deploy va rimandato (o FORCE=1).
# App giù o in IDLE/ERROR → si procede.
STATE=$($SSH "$BOARD" "curl -s -m 5 http://localhost:7000/api/system_status" 2>/dev/null \
        | python3 -c 'import json,sys; print(json.load(sys.stdin).get("state","?"))' 2>/dev/null \
        || echo "?")
case "$STATE" in
    IDLE|ERROR|"?") echo "→ FSM: $STATE — ok" ;;
    *)
        if [ "${FORCE:-0}" = "1" ]; then
            echo "→ FSM: $STATE — deploy FORZATO"
        else
            echo "ERRORE: FSM in $STATE (ciclo in corso). Riprova a fine ciclo o FORCE=1 ./deploy.sh"
            exit 1
        fi ;;
esac

# Tutto ciò che attraversa la rete arriva PRIMA dello stop, in una cartella a parte: se la
# connessione cade qui, l'impianto non se ne accorge.
echo "→ invio codice ($(git rev-parse --short HEAD))"
git archive HEAD | $SSH "$BOARD" "
  set -e
  rm -rf $APP.new && mkdir -p $APP.new
  tar -xf - -C $APP.new
  [ -f $APP.new/python/main.py ] || { echo 'estrazione incompleta'; exit 1; }
  rm -rf $APP.new/config                       # mai toccare i config vivi
"

# Stop, scambio e avvio in un comando solo, staccato dalla sessione: se la connessione cade a
# metà la board finisce da sola, invece di restare con l'impianto spento.
# --force: da app-cli 0.15 il restart può essere una ricarica veloce, che non ricarica lo sketch
echo "→ stop, scambio del codice e riavvio (compila lo sketch: può richiedere minuti)"
$SSH "$BOARD" "setsid sh -c '
  arduino-app-cli app stop $APP
  cd $APP && rm -rf python assets sketch docs ./*.md LICENSE app.yaml \\
    && cp -a $APP.new/. $APP/ && rm -rf $APP.new
  arduino-app-cli app restart --force $APP
' > /tmp/idro-deploy.log 2>&1 < /dev/null & wait \$!; rc=\$?; cat /tmp/idro-deploy.log; exit \$rc"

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

# MCU: lo sketch flash può fallire in modo silenzioso (visto un verify failed). Si chiede una
# lettura vera: mcu_healthy parte da true e nel primo minuto direbbe OK anche a MCU muto.
for i in $(seq 1 12); do
  SENS=$(curl -s -m 15 "${API%/*}/current_sensors" || true)
  case "$SENS" in *'"status":"ok"'* | *'"status": "ok"'*) echo "OK: l'MCU risponde"; break ;; esac
  [ "$i" = 12 ] && echo "ATTENZIONE: nessuna lettura dall'MCU — sketch non caricato?"
  sleep 5
done

# Retention del bucket: il restart qui sopra ricrea il container InfluxDB e App Lab la
# rimette al default di 168h (visto al deploy del 23/09/2026). Lasciata cosi', il servizio
# di retention cancella lo storico piu' vecchio di 7 giorni al primo giro. Si riporta
# subito a 1 anno, con la stessa logica di board/install-board-fixes.sh: per NOME del
# bucket (l'ID cambia dopo un flash EDL) e senza mai accorciare una retention infinita (0s).
ret=$($SSH "$BOARD" 'C=idroponica-dbstorage-influx-1
T=$(docker inspect $C --format "{{range .Config.Env}}{{println .}}{{end}}" | sed -n "s/^INFLUXDB_ADMIN_TOKEN=//p")
bucket_row() { docker exec $C influx bucket list --org arduino --token "$T" 2>/dev/null | awk "\$2==\"arduinostorage\"{print \$1, \$3}"; }
ROW=$(bucket_row); BEFORE=${ROW#* }
case "$BEFORE" in
  ""|8760h0m0s|0s) ;;
  *) docker exec $C influx bucket update --id "${ROW%% *}" --token "$T" --retention 8760h >/dev/null 2>&1 ;;
esac
ROW=$(bucket_row)
echo "$BEFORE ${ROW#* }"' 2>/dev/null || true)
ret_before=${ret%% *}; ret_after=${ret##* }
case "$ret_after" in
  8760h0m0s|0s)
    if [ "$ret_before" = "$ret_after" ]; then echo "OK: retention InfluxDB $ret_after"
    else echo "OK: retention InfluxDB riportata da ${ret_before:-?} a $ret_after (il restart l'aveva resettata)"; fi ;;
  "") echo "ATTENZIONE: retention InfluxDB non leggibile — controllala a mano, lo storico potrebbe scadere a 7 giorni" ;;
  *)  echo "ATTENZIONE: retention InfluxDB ferma a $ret_after, update fallito — rilancia board/install-board-fixes.sh" ;;
esac

echo "→ pulizia board (immagini docker orfane, log batteria >5MB)"
$SSH "$BOARD" "
  docker image prune -f >/dev/null 2>&1 || true
  find $APP/config -name battery_read.log -size +5M -exec truncate -s 0 {} \; 2>/dev/null || true
"
echo "Deploy completato: $(git rev-parse --short HEAD) in esecuzione su idroino."
