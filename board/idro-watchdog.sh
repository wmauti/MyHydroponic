#!/bin/sh
# Watchdog dell'impianto. Girato da cron ogni 5 minuti come root.
#
# Sorveglia due guasti diversi, che hanno rimedi diversi:
#
# 1. BRIDGE MCU MUTO — il canale seriale MPU->MCU si wedgia dopo 4-7 giorni di uptime
#    (guasti confermati 2026-08-01 e 2026-08-09): l'app Python resta viva e l'API
#    risponde 200, ma ogni RPC va in timeout e l'impianto smette di irrigare senza che
#    nessuno se ne accorga (l'ultima volta 4 giorni). Riflashare l'MCU non risolve e
#    nemmeno riavviare arduino-router (provato 2026-08-12): serve il reboot, perché il
#    wedge sta nel driver kernel qcom_geni_serial. Qui si prova comunque il restart
#    prima, che costa poco, e si arriva al reboot al terzo tick.
#
# 2. FSM IN ERROR — guasto fisico (rabbocco che non riesce, livello basso). Il software
#    non può ripararlo: si notifica e si aspetta l'intervento. Nessun restart, che
#    peggiorerebbe le cose azzerando lo stato.
#
# Salute del bridge = eta' dell'ultima lettura [SENSOR] nel log del container. Usiamo quelle
# invece di mcu_healthy / mcu_last_ok_sec_ago dell'API perche' quei due ripartono da zero
# a ogni riavvio dell'app: dopo un nostro restart direbbero "sano" per 10 minuti e il
# watchdog ciclerebbe restart all'infinito senza mai arrivare al reboot.
#
# Notifiche Telegram: opzionali. Se /etc/idro-watchdog.env non esiste o non ha il token,
# il watchdog funziona esattamente come prima, silenzioso.
set -u

# ponytail: default overridabili da env solo per poterci girare test-watchdog.sh sopra
CONTAINER="${CONTAINER:-idroponica-main-1}"
API="${API:-http://localhost:7000/api/system_status}"
WINDOW_SEC="${WINDOW_SEC:-300}"              # ultima lettura piu' vecchia di cosi' = bridge muto
GRACE="${GRACE:-600}"                        # nessun intervento nei primi 10 min di uptime
REBOOT_COOLDOWN="${REBOOT_COOLDOWN:-21600}"  # 6h: se il reboot non risolve, non ciclare
ERROR_NOTIFY_AFTER="${ERROR_NOTIFY_AFTER:-900}"  # ERROR da >15 min prima di disturbare
STATE="${STATE:-/var/lib/idro-watchdog}"
LOG="${LOG:-/var/log/idro-watchdog.log}"
UPTIME_FILE="${UPTIME_FILE:-/proc/uptime}"
PAUSE_FILE="${PAUSE_FILE:-/tmp/idro-watchdog-pause}"
ENV_FILE="${ENV_FILE:-/etc/idro-watchdog.env}"

log() { echo "$(date '+%F %T') $*" >>"$LOG"; }

# TG_TOKEN / TG_CHAT vivono fuori dal repo: sono segreti e non vanno committati.
[ -f "$ENV_FILE" ] && . "$ENV_FILE"

notify() {
	[ -n "${TG_TOKEN:-}" ] && [ -n "${TG_CHAT:-}" ] || return 0
	curl -s -m 15 -o /dev/null \
		--data-urlencode "text=$1" \
		--data "chat_id=$TG_CHAT" \
		--data "disable_notification=${2:-false}" \
		"https://api.telegram.org/bot$TG_TOKEN/sendMessage" ||
		log "notifica Telegram fallita"
}

# Notifica solo i cambi di situazione: se il problema è lo stesso dell'ultimo giro tace,
# altrimenti manderebbe lo stesso messaggio ogni 5 minuti per giorni.
notify_once() {
	key=$1
	shift
	[ "$(cat "$STATE/notified" 2>/dev/null || true)" = "$key" ] && return 0
	echo "$key" >"$STATE/notified"
	notify "$*"
}

# Su questa board il binario `reboot` NON esiste (verificato 2026-08-17): chiamarlo
# falliva in silenzio e il watchdog restava a notificare riavvii che non avvenivano,
# con l'impianto fermo 12h. systemctl c'è ed è la via buona. Se fallisce anche quella
# lo diciamo, invece di fingere di aver fatto qualcosa.
do_reboot() {
	systemctl reboot && return 0
	log "systemctl reboot FALLITO — la board non si riavvia da sola"
	notify "⚠️ Impianto bloccato e non riesco a riavviare la board da solo. Serve un intervento manuale."
	return 1
}

mkdir -p "$STATE"
now=$(date +%s)

# ponytail: durante il boot l'app non ha ancora avuto modo di parlare con l'MCU
[ "$(cut -d. -f1 "$UPTIME_FILE")" -lt "$GRACE" ] && exit 0

# Pausa manuale, per gli aggiornamenti di sistema: durante un update i container sono
# giù e il watchdog li scambierebbe per un guasto, arrivando a riavviare la board a
# metà di un apt upgrade. Il file sta in /tmp di proposito — si crea senza sudo e
# sparisce da solo al reboot — e contiene una SCADENZA, perché un watchdog spento e
# dimenticato è peggio di uno che si intromette:
#   ssh arduino@idroino "date -d '+90 minutes' +%s > /tmp/idro-watchdog-pause"
#   ssh arduino@idroino "rm -f /tmp/idro-watchdog-pause"     # riattiva subito
if [ -f "$PAUSE_FILE" ]; then
	until_ts=$(cat "$PAUSE_FILE" 2>/dev/null || echo 0)
	case "$until_ts" in '' | *[!0-9]*) until_ts=0 ;; esac # file illeggibile = pausa finita
	if [ "$now" -lt "$until_ts" ]; then
		log "in pausa per altri $(((until_ts - now) / 60)) min"
		exit 0
	fi
	log "pausa scaduta, riprendo la sorveglianza"
	rm -f "$PAUSE_FILE"
fi

# Eta' dell'ultima lettura. NON `docker logs --since`: per filtrare per tempo docker
# rilegge il file json-file dall'inizio, e se contiene byte NUL — scrittura troncata da
# uno spegnimento brusco, successo il 13/09/2026 staccando la corrente — abortisce con
# "invalid character '\x00'" e restituisce zero righe, per sempre. Cosi' il watchdog ha
# riavviato la board ogni 6h per due giorni mentre l'impianto irrigava regolarmente.
# `--tail` legge dalla fine e non arriva alla parte corrotta.
# ponytail: 200 righe bastano finche' [SENSOR] domina il log (~1 riga ogni 30s); a bridge
# muto le righe di timeout le spingono fuori, ed e' giusto che risulti "nessuna lettura".
last=$(docker logs --timestamps --tail 200 "$CONTAINER" 2>&1 | grep 'Z \[SENSOR\]' | tail -1 | cut -d' ' -f1)
last_ts=0
# Il controllo sul vuoto serve: `date -d ""` NON fallisce, restituisce la mezzanotte di
# oggi (verificato sulla board). Senza, "nessuna lettura" poco dopo mezzanotte
# risulterebbe fresca.
[ -n "$last" ] && last_ts=$(date -d "$last" +%s 2>/dev/null || echo 0)

# ── guasto 1: bridge muto → escalation ──────────────────────────────────────
if [ $((now - last_ts)) -gt "$WINDOW_SEC" ]; then
	fails=$(($(cat "$STATE/fails" 2>/dev/null || echo 0) + 1))
	echo "$fails" >"$STATE/fails"
	log "nessuna lettura sensore da oltre ${WINDOW_SEC}s, ultima: ${last:-mai} (tick $fails)"
	notify_once "bridge" "⚠️ Impianto: nessuna lettura dai sensori da $((WINDOW_SEC / 60))m. Il bridge verso l'MCU non risponde, provo a recuperare da solo (restart, poi reboot)."

	case "$fails" in
	1)
		log "gradino 1: restart arduino-router + $CONTAINER"
		systemctl restart arduino-router
		sleep 5
		docker restart "$CONTAINER" >/dev/null 2>&1 || log "docker restart fallito"
		;;
	2)
		: # il gradino 1 ha bisogno di un tick per fare effetto
		;;
	*)
		last=$(cat "$STATE/last_reboot" 2>/dev/null || echo 0)
		if [ $((now - last)) -lt "$REBOOT_COOLDOWN" ]; then
			log "ancora muto, ma reboot gia' fatto $(((now - last) / 60)) min fa: non riavvio"
			exit 0
		fi
		log "gradino 2: restart inefficace, reboot"
		echo "$now" >"$STATE/last_reboot"
		notify "🔄 Impianto: il restart non è bastato, riavvio la board."
		do_reboot
		;;
	esac
	exit 0
fi

rm -f "$STATE/fails"

# ── guasto 2: FSM in ERROR → notifica, nessun rimedio automatico ────────────
# Il dettaglio arriva già pronto dall'API (state_detail_full), lo stesso testo che la UI
# mostra in tooltip: se cambia lì cambia anche qui, senza duplicare la spiegazione.
status=$(curl -s -m 15 "$API" 2>/dev/null)
fsm=$(printf '%s' "$status" | python3 -c 'import sys,json
try:
    d = json.load(sys.stdin)
except Exception:
    sys.exit(1)
print(d.get("state",""), int(d.get("state_elapsed_sec") or 0), sep="|")
print(d.get("state_detail_full") or "")' 2>/dev/null)

if [ -z "$fsm" ]; then
	log "API non risponde ma i sensori si leggono: non intervengo"
	exit 0
fi

fsm_state=$(printf '%s' "$fsm" | head -1 | cut -d'|' -f1)
fsm_elapsed=$(printf '%s' "$fsm" | head -1 | cut -d'|' -f2)
fsm_detail=$(printf '%s' "$fsm" | tail -n +2)

if [ "$fsm_state" = "ERROR" ] && [ "$fsm_elapsed" -ge "$ERROR_NOTIFY_AFTER" ]; then
	log "FSM in ERROR da ${fsm_elapsed}s"
	notify_once "error" "🚨 Impianto in ERRORE da $((fsm_elapsed / 60)) minuti.

${fsm_detail:-Nessun dettaglio disponibile.}

Serve un intervento sul posto: il software non riparte da solo finché il livello non risale."
	exit 0
fi

# ── tutto bene: se veniamo da un problema, dillo e riparti pulito ───────────
if [ -s "$STATE/notified" ]; then
	log "impianto tornato normale (stato $fsm_state)"
	rm -f "$STATE/notified"
	notify "✅ Impianto tornato operativo (stato $fsm_state)." true
fi
