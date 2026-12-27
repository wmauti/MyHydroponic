#!/bin/sh
# Watchdog dell'impianto. Girato da cron ogni 5 minuti come root.
#
# Sorveglia cinque guasti diversi, che hanno rimedi diversi:
#
# 1. BRIDGE MCU MUTO — l'app Python resta viva e l'API risponde 200, ma ogni RPC va in
#    timeout e l'impianto smette di irrigare senza che nessuno se ne accorga. 14 episodi
#    dal 16/09 al 02/11/2026, a distanze da 27 minuti a 10 giorni, causa prima ancora
#    aperta. Riavviare arduino-router non ne ha recuperato nessuno (0 su 14): resetta
#    l'MCU ma lo sketch non torna a registrarsi. Il primo gradino quindi fotografa il
#    guasto e riavvia l'app, che fa ripartire lo sketch; se al giro dopo è ancora muto,
#    reboot. Un reboot su cinque non basta: si riprova dopo REBOOT_COOLDOWN (con 6h, il
#    vecchio valore, cinque episodi sono costati 36 ore di fermo), con un tetto al giorno.
#
# 2. FSM IN ERROR — guasto fisico (rabbocco che non riesce, livello basso). Il software
#    non può ripararlo: si notifica e si aspetta l'intervento. Nessun restart, che
#    peggiorerebbe le cose azzerando lo stato.
#
# 3. BLUETOOTH BLOCCATO — la batteria non si legge più, l'impianto non ne risente. Si
#    ricarica il driver, al massimo una volta l'ora.
#
# 4. APP NON PARTITA AL BOOT — arduino-app-cli non riprova: la si avvia subito, senza
#    aspettare la fine del GRACE.
#
# 5. WI-FI CADUTA E MAI RIPRESA — l'impianto non ne risente ma la board è irraggiungibile.
#    Si riattiva una rete salvata a ogni giro finché non si collega.
#
# 6. DATABASE FERMO AD APP AVVIATA — l'app non se ne accorge (scrive in differita e non
#    riceve errori) e lo storico si perde. Lo si riavvia al secondo giro.
#
# E avvisa di quello che deve fare una persona: bottiglie quasi vuote, batteria scarica,
# pH o EC fuori soglia da ore. Sta qui e non nell'app (Arduino ha un brick telegram_bot)
# perché così i messaggi partono anche ad app ferma, e il token resta fuori dal container.
#
# Salute del bridge = eta' dell'ultima lettura [SENSOR] nel log del container. Usiamo quelle
# invece di mcu_healthy / mcu_last_ok_sec_ago dell'API perche' quei due ripartono da zero
# a ogni riavvio dell'app: dopo un nostro restart direbbero "sano" per 10 minuti e il
# watchdog ciclerebbe restart all'infinito senza mai arrivare al reboot.
#
# Notifiche Telegram: opzionali. Se /etc/idro-watchdog.env non esiste o non ha il token,
# il watchdog funziona esattamente come prima, silenzioso.
set -u
# Il cron di /etc/cron.d gira con PATH=/usr/bin:/bin, ma modprobe sta in /usr/sbin.
# In coda, così gli stub di test-watchdog.sh restano davanti.
PATH="$PATH:/usr/sbin:/sbin"

# ponytail: default overridabili da env solo per poterci girare test-watchdog.sh sopra
CONTAINER="${CONTAINER:-idroponica-main-1}"
DB="${DB:-idroponica-dbstorage-influx-1}"
API="${API:-http://localhost:7000/api/system_status}"
WINDOW_SEC="${WINDOW_SEC:-300}"              # ultima lettura piu' vecchia di cosi' = bridge muto
GRACE="${GRACE:-600}"                        # nessun intervento nei primi 10 min di uptime
REBOOT_COOLDOWN="${REBOOT_COOLDOWN:-3600}"   # 1h tra un reboot e l'altro
MAX_REBOOTS_DAY="${MAX_REBOOTS_DAY:-6}"      # tetto su 24h: niente loop se il watchdog sbaglia
ERROR_NOTIFY_AFTER="${ERROR_NOTIFY_AFTER:-900}"  # ERROR da >15 min prima di disturbare
BT_STALE_SEC="${BT_STALE_SEC:-1800}"         # batteria ferma da 30 min (6 letture perse)
BT_RETRY_SEC="${BT_RETRY_SEC:-3600}"         # un tentativo sul Bluetooth all'ora
APP_DIR="${APP_DIR:-/home/arduino/ArduinoApps/idroponica}"
DIAG_DIR="${DIAG_DIR:-/var/log/idro-bridge}" # una fotografia per episodio, ultime 20
PROC_TTY="${PROC_TTY:-/proc/tty/driver}"
STATE="${STATE:-/var/lib/idro-watchdog}"
LOG="${LOG:-/var/log/idro-watchdog.log}"
UPTIME_FILE="${UPTIME_FILE:-/proc/uptime}"
PAUSE_FILE="${PAUSE_FILE:-/tmp/idro-watchdog-pause}"
ENV_FILE="${ENV_FILE:-/etc/idro-watchdog.env}"
BACKUP_STAMP="${BACKUP_STAMP:-/home/arduino/.idro-last-backup}"  # scritto dal Mac a backup riuscito
BACKUP_MAX_AGE="${BACKUP_MAX_AGE:-259200}"   # 3 giorni senza backup fuori dalla board
ALERT_REPEAT_SEC=86400                       # se resta così, lo ricorda una volta al giorno

log() { echo "$(date '+%F %T') $*" >>"$LOG"; }

# TG_TOKEN / TG_CHAT vivono fuori dal repo: sono segreti e non vanno committati.
[ -f "$ENV_FILE" ] && . "$ENV_FILE"

# -f: senza, un messaggio rifiutato da Telegram (token o chat sbagliati) passava per
# consegnato. Nel log curl 22 = rifiutato, 6/7/28 = rete.
notify() {
	[ -n "${TG_TOKEN:-}" ] && [ -n "${TG_CHAT:-}" ] || return 0
	curl -sf -m 15 -o /dev/null \
		--data-urlencode "text=$1" \
		--data "chat_id=$TG_CHAT" \
		--data "disable_notification=${2:-false}" \
		"https://api.telegram.org/bot$TG_TOKEN/sendMessage" && return 0
	log "notifica Telegram fallita (curl $?)"
	return 1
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

# Avvisi con uno stato per ciascuno (notify_once tiene una chiave sola): possono essere
# attivi insieme. alert CHIAVE ATTIVO RITARDO TESTO. Un invio fallito si ritenta al giro
# dopo, perché .sent si scrive solo a messaggio consegnato.
num() { # file vuoto o corrotto (corrente mancata durante la scrittura) = 0
	v=$(cat "$1" 2>/dev/null)
	case "$v" in '' | *[!0-9]*) v=0 ;; esac
	echo "$v"
}
alert() {
	f="$STATE/alert_$1"
	if [ "$2" = 0 ]; then
		[ -f "$f.sent" ] && notify "✅ $4" true
		rm -f "$f.since" "$f.sent"
		return 0
	fi
	[ -f "$f.since" ] || echo "$now" >"$f.since"
	[ $((now - $(num "$f.since"))) -ge "$3" ] || return 0
	[ $((now - $(num "$f.sent"))) -ge "$ALERT_REPEAT_SEC" ] || return 0
	log "avviso: $4"
	notify "$4" && echo "$now" >"$f.sent"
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

# Riavvio completo dell'app, sketch compreso. Da arduino-app-cli 0.15 `app restart` rifà
# solo i container cambiati, e con l'app bloccata non è cambiato niente: serve --force.
# ponytail: runuser non esiste sulla board, su da root non chiede password.
restart_app() {
	timeout 240 su -l arduino -c "arduino-app-cli app restart --force $APP_DIR"
}

# Fotografia del guasto, PRIMA di toccare qualcosa: dopo un riavvio le prove non ci sono
# più. I contatori rx/tx della seriale, letti due volte, dicono da che parte sta il
# problema: rx che sale = l'MCU risponde e Linux perde le risposte; rx fermo con tx che
# sale = l'MCU non risponde. /proc/tty/driver si legge solo da root.
snapshot() {
	mkdir -p "$DIAG_DIR"
	f="$DIAG_DIR/$(date +%Y%m%d-%H%M%S).txt"
	{
		echo "ultima lettura: ${last:-mai}"
		uptime
		echo "--- contatori seriale"
		grep -H '' "$PROC_TTY"/*
		sleep 20
		echo "--- contatori seriale dopo 20 s"
		grep -H '' "$PROC_TTY"/*
		echo "--- thread arduino-router (wchan)"
		cat /proc/"$(pidof arduino-router)"/task/*/wchan
		echo
		echo "--- kernel"
		dmesg | tail -40
		echo "--- router"
		journalctl -u arduino-router -n 30 --no-pager
		echo "--- batteria"
		cat "$APP_DIR/config/battery_state.json"
	} >"$f" 2>&1
	log "fotografia del guasto: $f"
	ls -1t "$DIAG_DIR"/*.txt | tail -n +21 | xargs rm -f
}

mkdir -p "$STATE"
now=$(date +%s)

# Nei primi GRACE secondi l'app non ha ancora avuto modo di parlare con l'MCU, quindi
# niente controllo del bridge. Con un'eccezione, il guasto 4: al boot arduino-app-cli
# prova UNA volta ad avviare l'app predefinita e, se fallisce, non riprova. Il 14/11/2026
# ha rinunciato dopo 22 s ("Failed to start default app ... exit status 1", Wi-Fi
# appena comparso) e l'impianto è rimasto fermo 11 minuti, finché il controllo del
# bridge non l'ha riavviata a fine GRACE. Si agisce solo dopo quel messaggio e a
# container fermo, così non ci si sovrappone a un avvio ancora in corso. Prima si salva
# cosa è successo: il servizio logga solo l'errore, non il perché.
if [ "$(cut -d. -f1 "$UPTIME_FILE")" -lt "$GRACE" ]; then
	if journalctl -b -u arduino-app-cli --no-pager 2>/dev/null | grep -q "Failed to start default app" &&
		! docker ps --format '{{.Names}}' 2>/dev/null | grep -qx "$CONTAINER"; then
		mkdir -p "$DIAG_DIR"
		f="$DIAG_DIR/boot-$(date +%Y%m%d-%H%M%S).txt"
		{
			uptime
			echo "--- arduino-app-cli"
			journalctl -b -u arduino-app-cli --no-pager -n 20
			echo "--- container"
			docker ps -a
			echo "--- rete"
			nmcli -t -f STATE,CONNECTIVITY general
			echo "--- avvio dal watchdog"
		} >"$f" 2>&1
		log "app non partita al boot: la avvio (diagnosi: $f)"
		restart_app >>"$f" 2>&1 ||
			log "avvio app fallito, riprovo al prossimo giro"
	fi
	exit 0
fi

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

# ── backup fuori dalla board ────────────────────────────────────────────────
# Il backup lo fa il Mac (board/backup-restore.sh, agente launchd) e a ogni archivio
# riuscito scrive l'ora in $BACKUP_STAMP. Se smettono di arrivare (Mac spento, fuori da
# Tailscale, job rotto) solo la board, sempre accesa, puo' accorgersene: lo storico dal
# 24/09 al 05/10/2026 e' andato perso perche' l'ultimo backup aveva tre settimane e
# nessuno lo sapeva. Con alert e non notify_once: quello tiene una chiave
# sola e alternandola con bridge/error manderebbe un messaggio ogni 5 minuti. Sta prima
# dei rami guasto perche' quelli escono, e un ERROR di ore lo terrebbe zitto.
bk=$(num "$BACKUP_STAMP")
if [ $((now - bk)) -gt "$BACKUP_MAX_AGE" ]; then
	if [ "$bk" -eq 0 ]; then age="nessun backup registrato"; else age="l'ultimo e' di $(((now - bk) / 86400)) giorni fa"; fi
	alert backup 1 0 "💾 Backup dell'impianto fermo: $age. Lo storico esiste solo sulla board finche' il Mac non torna su Tailscale (o lancia board/backup-restore.sh backup)."
else
	alert backup 0 0 "Backup dell'impianto ripreso."
fi

# ── guasto 3: Bluetooth bloccato → batteria non letta, ricarico il driver ────
# Il chip BT Qualcomm su UART si pianta: hci0 DOWN, nel kernel "Reading QCA version
# information failed (-110)". Successo il 27/06 e il 09/11/2026 (16 ore senza letture).
# Il lettore della batteria (cron di arduino) scrive solo errori nel suo log e la UI
# resta sui valori vecchi. Ricaricare hci_uart lo rimette in piedi senza reboot
# (verificato il 09/11). Gira prima del controllo del bridge, che esce dallo script.
BAT_FILE="$APP_DIR/config/battery_state.json"
if [ -f "$BAT_FILE" ]; then
	bat_ts=$(python3 -c 'import json, sys; print(int(json.load(open(sys.argv[1])).get("ts") or 0))' \
		"$BAT_FILE" 2>/dev/null || echo 0)
	bt_last=$(cat "$STATE/bt_last" 2>/dev/null || echo 0)
	if [ $((now - bat_ts)) -gt "$BT_STALE_SEC" ] && [ $((now - bt_last)) -ge "$BT_RETRY_SEC" ] &&
		hciconfig hci0 2>/dev/null | grep -q DOWN; then
		echo "$now" >"$STATE/bt_last"
		log "batteria ferma da $(((now - bat_ts) / 60)) min e hci0 DOWN: ricarico il driver Bluetooth"
		modprobe -r hci_uart
		modprobe hci_uart
		systemctl restart bluetooth
		hciconfig hci0 up
		if hciconfig hci0 2>/dev/null | grep -q 'UP RUNNING'; then
			log "Bluetooth ripartito"
			rm -f "$STATE/bt_failed"
		else
			log "Bluetooth ancora giù dopo aver ricaricato il driver"
			# Un solo avviso per serie: si riprova ogni ora, ma senza ripeterlo.
			[ -f "$STATE/bt_failed" ] ||
				notify "🔋 La batteria non si legge più: il Bluetooth della board è bloccato e ricaricare il driver non è bastato. Lo sblocca un riavvio della board." true
			touch "$STATE/bt_failed"
		fi
	fi
fi

# ── guasto 5: Wi-Fi caduta e mai ripresa ────────────────────────────────────
# Se il ricollegamento fallisce con motivo "no-secrets", NetworkManager smette di provare
# quella rete anche se la password è salvata. Il 19/12/2026 la board è rimasta fuori rete
# una settimana così; il 26/12 è bastato riattivarla a mano, senza ridare la password.
# `device connect` sceglie da sé una rete salvata e visibile: nessun SSID scritto qui. Si
# agisce solo su "disconnected": durante "connecting" NetworkManager ci sta già lavorando.
# LC_ALL=C perché nmcli traduce gli stati. Telegram parte per forza a rete tornata.
wifi_is() { LC_ALL=C nmcli -t -f DEVICE,STATE device 2>/dev/null | grep -qx "wlan0:$1"; }
if wifi_is disconnected; then
	if [ ! -f "$STATE/wifi_down" ]; then
		echo "$now" >"$STATE/wifi_down"
		log "Wi-Fi scollegata: la riattivo, e riprovo a ogni giro"
	fi
	nmcli --wait 60 device connect wlan0 >/dev/null 2>&1
fi
if [ -f "$STATE/wifi_down" ] && wifi_is connected; then
	mins=$(((now - $(cat "$STATE/wifi_down")) / 60))
	rm -f "$STATE/wifi_down"
	log "Wi-Fi tornata, era giù da almeno $mins min"
	notify "📶 La board era senza Wi-Fi da almeno $mins minuti: ora è di nuovo in rete." true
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
	# Una sola chiave alla volta: "bridge" e "reboot_cap" che si sovrascrivono a vicenda
	# manderebbero entrambi gli avvisi a ogni giro.
	[ "$(cat "$STATE/notified" 2>/dev/null || true)" = "reboot_cap" ] ||
		notify_once "bridge" "⚠️ Impianto: nessuna lettura dai sensori da $((WINDOW_SEC / 60))m. Il bridge verso l'MCU non risponde, provo a recuperare da solo (restart, poi reboot)."

	case "$fails" in
	1)
		snapshot
		log "gradino 1: restart app (riparte anche lo sketch)"
		restart_app >/dev/null 2>&1 ||
			log "restart app fallito"
		;;
	*)
		last=$(cat "$STATE/last_reboot" 2>/dev/null || echo 0)
		if [ $((now - last)) -lt "$REBOOT_COOLDOWN" ]; then
			log "ancora muto, ma reboot gia' fatto $(((now - last) / 60)) min fa: non riavvio"
			exit 0
		fi
		# ponytail: il file cresce di poche righe al giorno, non si pota
		recent=$(awk -v t=$((now - 86400)) '$1 > t { n++ } END { print n + 0 }' "$STATE/reboots" 2>/dev/null || echo 0)
		if [ "$recent" -ge "$MAX_REBOOTS_DAY" ]; then
			log "ancora muto, ma gia' $recent reboot in 24h: non riavvio"
			notify_once "reboot_cap" "🛑 Impianto ancora bloccato dopo $recent riavvii in 24 ore. Non riavvio più da solo: serve un intervento sul posto."
			exit 0
		fi
		log "gradino 2: restart inefficace, reboot"
		echo "$now" >"$STATE/last_reboot"
		echo "$now" >>"$STATE/reboots"
		notify "🔄 Impianto: il restart non è bastato, riavvio la board."
		do_reboot
		;;
	esac
	exit 0
fi

rm -f "$STATE/fails"

# ── guasto 6: database fermo ad app avviata → lo riavvio ────────────────────
# Il container non ha una politica di riavvio e l'app resta su: senza questo i dati si
# perderebbero fino al riavvio dopo. Solo dal secondo giro: il backup lo ferma per qualche
# secondo, e riavviarlo in quel momento rovinerebbe l'archivio.
db=$(docker inspect -f '{{.State.Health.Status}}' "$DB" 2>/dev/null)
case "$db" in
healthy) alert db 0 0 "Database dello storico di nuovo attivo." ;;
?*)
	if [ -f "$STATE/alert_db.since" ]; then
		log "database $db da due giri: lo riavvio"
		docker restart "$DB" >/dev/null 2>&1 || log "riavvio del database fallito"
	fi
	alert db 1 240 "🗄️ Database dello storico fermo: l'impianto continua, ma i dati non si salvano. Provo a riavviarlo da solo."
	;;
esac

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

# ── avvisi per chi cura l'impianto ──────────────────────────────────────────
# Python decide cosa è attivo, una riga per avviso; alert() decide quando scriverlo. Un
# dato che manca non produce la riga: l'avviso resta com'era, non "rientra". Con la
# bottiglia già segnalata, il pH o l'EC che ne dipende non fa un secondo messaggio.
# Un errore qui dentro resta nella pipe e non ferma la sorveglianza.
ST="$status" SE="$(curl -s -m 15 "${API%/*}/current_sensors" 2>/dev/null)" \
	LI="$(curl -s -m 15 "${API%/*}/liquids" 2>/dev/null)" \
	WAS_LOW="$([ -f "$STATE/alert_battery.since" ] && echo 1)" \
	python3 - 2>>"$LOG" <<'EOF' |
import json, os

# 15% = ~3 giorni di acido col consumo di dicembre. La batteria avvisa al 20% e rientra
# sopra il 30%, così non oscilla. pH/EC: fuori soglia da 3 ore di fila.
bottle_low, bat_low, bat_ok, range_sec = 15, 20, 30, 10800

def load(name):
    try:
        return json.loads(os.environ[name])
    except ValueError:
        return {}

def out(key, active, delay, text):
    print(key, int(active), delay, text.replace("|", "/").replace("\n", " "), sep="|")

st, se, li = load("ST"), load("SE"), load("LI")
low = set()
for bid, b in (li.get("bottles") or {}).items():
    pct, ml = b.get("level_pct"), b.get("current_level_ml")
    if pct is None or ml is None:
        continue
    text = f"{b.get('name') or bid}: {ml:.0f} ml ({pct:.0f}%)"
    if pct <= bottle_low:
        low.add(bid)
        days = (b.get("autonomy") or {}).get("days_remaining")
        text = (f"🧪 {text}" + (f", circa {days:.0f} giorni" if days else "") +
                ". Ricarica la bottiglia e registra il rabbocco nell'app.")
    out(f"bottle_{bid}", bid in low, 0, text)

bat = st.get("battery") or {}
# Lettura vecchia (Bluetooth fermo) = dato che manca.
if bat.get("soc") is not None and (bat.get("age_sec") or 0) < 1800:
    is_low = bat["soc"] <= (bat_ok if os.environ["WAS_LOW"] else bat_low)
    out("battery", is_low, 0, f"🔋 Batteria scarica: {bat['soc']}%. Se si spegne, l'impianto si ferma."
        if is_low else f"Batteria risalita al {bat['soc']}%.")

# Quello che l'app sa di sé e non può riparare: database fermo, sonda staccata, file rotto.
for key, name in (("files", "File di configurazione"), ("database", "Database"), ("probe", "Sonde")):
    if key in (st.get("alerts") or {}):
        msg = st["alerts"][key]
        out(key, bool(msg), 900, f"🛠️ {msg}" if msg else f"{name}: tornato a posto.")

# Solo ad acqua chiusa: altrimenti il livello basso lo gestisce il rabbocco, e se non
# riesce c'è l'avviso di ERROR. Due ore: dopo ogni irrigazione è basso finché non drena.
rf = st.get("refill") or {}
if rf.get("water_off"):
    h = rf.get("low_hours")
    out("water", h is not None, 7200, "Livello dell'acqua tornato a posto." if h is None else
        f"💧 Acqua bassa e rabbocco chiuso: aggiungi acqua a mano. Tra {max(0, rf['low_max_hours'] - h):.0f} "
        "ore l'impianto si ferma per non far girare le pompe a secco.")

th = se.get("thresholds") or {}
for key, name, bottle, side in (("ph", "pH", "ph_down", "max"), ("ec", "EC", "nutrients", "min")):
    v, lo, hi = se.get(key), th.get(key + "_min"), th.get(key + "_max")
    if None in (v, lo, hi):
        continue
    if bottle in low and (v > hi if side == "max" else v < lo):
        continue
    bad = not lo <= v <= hi
    out(key, bad, range_sec, f"📉 {name} {v:.2f} fuori soglia ({lo}-{hi}) da oltre {range_sec // 3600} ore."
        if bad else f"{name} rientrato in soglia: {v:.2f}.")
EOF
	while IFS='|' read -r key active delay text; do
		alert "$key" "$active" "$delay" "$text"
	done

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
