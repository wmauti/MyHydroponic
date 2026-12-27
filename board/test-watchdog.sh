#!/bin/sh
# Self-check di idro-watchdog.sh: escalation, notifiche e antispam con docker/systemctl/
# reboot/curl finti. Un bug qui significa reboot in loop sull'impianto o una raffica di
# messaggi Telegram ogni 5 minuti, quindi il test c'e'.
#   sh board/test-watchdog.sh
set -eu

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
WD=$(dirname "$(readlink -f "$0")")/idro-watchdog.sh

mkdir -p "$TMP/bin" "$TMP/state"
echo "999999.0 0.0" >"$TMP/uptime"
printf 'TG_TOKEN=fake\nTG_CHAT=42\n' >"$TMP/env"

# NB: si stubba solo `systemctl` e `sleep`. NON si stubba `reboot`: su questa board quel
# binario non esiste, e stubbarlo aveva mascherato il bug del 17/08 (watchdog che
# notificava riavvii mai avvenuti). Il riavvio deve passare da `systemctl reboot`.
for c in systemctl sleep modprobe; do
	printf '#!/bin/sh\necho "%s $*" >>"%s/calls"\n' "$c" "$TMP" >"$TMP/bin/$c"
	chmod +x "$TMP/bin/$c"
done
# timeout: registra la chiamata ed esegue davvero il comando dato a `su -c`, contro un
# arduino-app-cli finto, che scrive ogni riavvio in $TMP/restarted.
cat >"$TMP/bin/timeout" <<EOF
#!/bin/sh
echo "timeout \$*" >>"$TMP/calls"
for a in "\$@"; do :; done
sh -c "\$a"
EOF
cat >"$TMP/bin/arduino-app-cli" <<EOF
#!/bin/sh
echo "\$*" >>"$TMP/restarted"
EOF
chmod +x "$TMP/bin/timeout" "$TMP/bin/arduino-app-cli"
mkdir -p "$TMP/proc"
echo "1: uart:QCOM tx:100 rx:200" >"$TMP/proc/qcom_geni_uart"
# `logs --since` risponde come la board dal 13/09/2026: errore sul log corrotto e nessuna
# riga. Se il watchdog tornasse a dipendere da --since, il caso di regressione in fondo
# fallirebbe.
cat >"$TMP/bin/docker" <<EOF
#!/bin/sh
case "\$1" in
logs)
	case "\$*" in
	*--since*) echo "error from daemon in stream: Error grabbing logs: invalid character looking for beginning of value" ;;
	*) cat "$TMP/sensors" 2>/dev/null || true ;;
	esac ;;
ps) cat "$TMP/ps" 2>/dev/null || echo idroponica-main-1 ;; # file vuoto = container fermo
inspect) cat "$TMP/db" 2>/dev/null || echo healthy ;;   # salute di InfluxDB
*) echo "docker \$*" >>"$TMP/calls" ;;
esac
EOF
# journalctl: il journal di arduino-app-cli del boot corrente sta in $TMP/journal
printf '#!/bin/sh\ncat "%s/journal" 2>/dev/null || true\n' "$TMP" >"$TMP/bin/journalctl"
chmod +x "$TMP/bin/journalctl"
# `date -d` e' GNU (la board). Su macOS lo si imita SOLO nella forma usata dal watchdog,
# `date -d <RFC3339> +%s`; il resto va al date vero. Sulla board lo stub non si installa:
# li' il test deve esercitare il `date -d` reale.
if ! date -d @0 +%s >/dev/null 2>&1; then
	cat >"$TMP/bin/date" <<'EOF'
#!/bin/sh
if [ "${1:-}" = "-d" ]; then
	exec python3 -c 'import sys, datetime as d
try:
    t = d.datetime.strptime(sys.argv[1][:19], "%Y-%m-%dT%H:%M:%S")
except ValueError:
    sys.exit(1)
print(int(t.replace(tzinfo=d.timezone.utc).timestamp()))' "$2"
fi
exec /bin/date "$@"
EOF
	chmod +x "$TMP/bin/date"
fi
# curl: verso Telegram registra il testo, verso l'API restituisce lo stato finto
cat >"$TMP/bin/curl" <<EOF
#!/bin/sh
for a in "\$@"; do
	case "\$a" in
	*telegram.org*) [ -f "$TMP/tg_down" ] && case "\$1" in -*f*) exit 22 ;; *) exit 0 ;; esac; for b in "\$@"; do case "\$b" in text=*) echo "TG \${b#text=}" >>"$TMP/calls" ;; esac; done; exit 0 ;;
	esac
done
case "\$*" in
*/current_sensors*) cat "$TMP/values.json" 2>/dev/null || true ;;
*/liquids*) cat "$TMP/liquids.json" 2>/dev/null || true ;;
*) cat "$TMP/status.json" 2>/dev/null || true ;;
esac
EOF
# hciconfig: lo stato di hci0 sta in $TMP/hci (assente = UP RUNNING). `hciconfig hci0 up`
# lo rimette su solo se esiste $TMP/hci_fixable, cioè se il driver ricaricato riparte.
cat >"$TMP/bin/hciconfig" <<EOF
#!/bin/sh
if [ "\${2:-}" = "up" ]; then
	echo "hciconfig \$*" >>"$TMP/calls"
	[ -f "$TMP/hci_fixable" ] && echo "UP RUNNING" >"$TMP/hci"
	exit 0
fi
printf 'hci0:\tType: Primary  Bus: UART\n\t%s\n' "\$(cat "$TMP/hci" 2>/dev/null || echo 'UP RUNNING')"
EOF
# nmcli: lo stato di wlan0 sta in $TMP/wifi (assente = connected). `device connect` lo
# ricollega solo se esiste $TMP/wifi_visible, cioè se una rete salvata è a portata.
cat >"$TMP/bin/nmcli" <<EOF
#!/bin/sh
case "\$*" in
*"device connect wlan0"*)
	echo "nmcli \$*" >>"$TMP/calls"
	[ -f "$TMP/wifi_visible" ] || exit 4
	echo connected >"$TMP/wifi" ;;
*) printf 'wlan0:%s\np2p-dev-wlan0:disconnected\n' "\$(cat "$TMP/wifi" 2>/dev/null || echo connected)" ;;
esac
EOF
chmod +x "$TMP/bin/docker" "$TMP/bin/curl" "$TMP/bin/hciconfig" "$TMP/bin/nmcli"

status() { printf '{"state":"%s","state_elapsed_sec":%s,"state_detail_full":"%s"}' "$1" "$2" "${3:-}" >"$TMP/status.json"; }
run() {
	PATH="$TMP/bin:$PATH" STATE="$TMP/state" LOG="$TMP/log" UPTIME_FILE="$TMP/uptime" \
		ENV_FILE="$TMP/env" PAUSE_FILE="$TMP/pause" DIAG_DIR="$TMP/diag" PROC_TTY="$TMP/proc" \
		APP_DIR="$TMP/app" BACKUP_STAMP="$TMP/backup-stamp" sh "$WD"
}
calls() { cat "$TMP/calls" 2>/dev/null || true; }
# Righe come le produce `docker logs --timestamps`. Conta l'eta', non la presenza.
fresh() { echo "$(date -u +%Y-%m-%dT%H:%M:%S).123456789Z [SENSOR] T=${1:-25.0}" >"$TMP/sensors"; }
stale() {
	t=$(date -u -v-1H +%Y-%m-%dT%H:%M:%S 2>/dev/null || date -u -d '-1 hour' +%Y-%m-%dT%H:%M:%S)
	echo "$t.123456789Z [SENSOR] T=25.0" >"$TMP/sensors"
}
assert() { [ "$2" = "$3" ] || { echo "FAIL: $1 — atteso '$3', ottenuto '$2'"; echo "--- calls ---"; calls; exit 1; }; }

date +%s >"$TMP/backup-stamp"   # backup recente: il controllo resta muto fino alla sua sezione
fresh 25.0
status IDLE 60
run
assert "sano: nessuna azione" "$(calls)" ""

# ── bridge muto ────────────────────────────────────────────────────────────
: >"$TMP/sensors"
run
assert "tick 1: riavvia l'app" "$(calls | grep -c 'timeout .*arduino-app-cli app restart')" "1"
assert "tick 1: niente reboot" "$(calls | grep -c 'systemctl reboot')" "0"
assert "tick 1: avvisa una volta" "$(calls | grep -c 'TG.*sensori')" "1"
assert "app-cli 0.15: un solo riavvio, completo" "$(cat "$TMP/restarted")" "app restart --force $TMP/app"
# La fotografia va presa PRIMA del restart: dopo le prove non ci sono più.
assert "tick 1: una fotografia del guasto" "$(ls "$TMP/diag" | wc -l | tr -d ' ')" "1"
assert "tick 1: i contatori sono letti due volte" "$(cat "$TMP"/diag/*.txt | grep -c 'rx:200')" "2"
assert "tick 1: fotografia prima del restart" "$(calls | grep -n 'sleep 20\|app restart' | head -1 | grep -c 'sleep 20')" "1"

run
assert "tick 2: riavvia la board con systemctl" "$(calls | grep -c 'systemctl reboot')" "1"
assert "tick 2: avvisa del reboot" "$(calls | grep -c 'TG.*riavvio la board')" "1"
assert "tick 2: non rimanda lo stesso avviso" "$(calls | grep -c 'TG.*sensori')" "1"
assert "tick 2: nessuna seconda fotografia" "$(ls "$TMP/diag" | wc -l | tr -d ' ')" "1"

run
assert "tick 3: cooldown, nessun secondo reboot" "$(calls | grep -c 'systemctl reboot')" "1"

# Un'ora dopo il reboot che non ha risolto si riprova: con il vecchio cooldown da 6h
# cinque episodi sono costati 36 ore di fermo.
echo $(($(date +%s) - 3700)) >"$TMP/state/last_reboot"
run
assert "dopo 1h: secondo reboot" "$(calls | grep -c 'systemctl reboot')" "2"

# Il tetto protegge da un watchdog che sbaglia, come il 15/09 su una board sana.
now=$(date +%s)
for i in 1 2 3 4 5 6; do echo $((now - 3600 * i)); done >"$TMP/state/reboots"
echo $((now - 3700)) >"$TMP/state/last_reboot"
run
assert "6 reboot in 24h: non riavvia" "$(calls | grep -c 'systemctl reboot')" "2"
assert "6 reboot in 24h: chiede un intervento" "$(calls | grep -c 'TG.*intervento sul posto')" "1"
run
assert "6 reboot in 24h: non ripete l'avviso" "$(calls | grep -c 'TG.*intervento sul posto')" "1"
: >"$TMP/state/reboots"

# ── ritorno alla normalità ─────────────────────────────────────────────────
fresh 25.1
run
assert "recupero: avvisa che è tornato su" "$(calls | grep -c 'TG.*tornato operativo')" "1"
run
assert "recupero: non lo ripete" "$(calls | grep -c 'TG.*tornato operativo')" "1"

# ── FSM in ERROR ───────────────────────────────────────────────────────────
status ERROR 300 "Rabbocco fallito."
run
assert "ERROR recente: non disturba ancora" "$(calls | grep -c 'TG.*ERRORE')" "0"

status ERROR 3600 "Rabbocco fallito, galleggiante LOW."
run
assert "ERROR prolungato: avvisa" "$(calls | grep -c 'TG.*ERRORE')" "1"
assert "ERROR: include il dettaglio dell'API" "$(calls | grep -c 'galleggiante LOW')" "1"
assert "ERROR: non riavvia niente" "$(calls | grep -c 'app restart')" "1"
run
assert "ERROR: non ripete l'avviso" "$(calls | grep -c 'TG.*ERRORE')" "1"

status IDLE 30
run
assert "dopo l'ERROR risolto: avvisa il rientro" "$(calls | grep -c 'TG.*tornato operativo')" "2"

# ── pausa manuale (aggiornamenti di sistema) ───────────────────────────────
# È il caso che protegge la board da un reboot a metà di un apt upgrade.
: >"$TMP/sensors"   # impianto "guasto": senza pausa il watchdog agirebbe
rm -f "$TMP/state/fails" "$TMP/state/notified"
before=$(calls | wc -l)
date -v+1H +%s 2>/dev/null >"$TMP/pause" || date -d '+1 hour' +%s >"$TMP/pause"
run
assert "in pausa: non tocca niente" "$(calls | wc -l)" "$before"
assert "in pausa: non conta i fallimenti" "$(cat "$TMP/state/fails" 2>/dev/null || echo 0)" "0"

echo "1" >"$TMP/pause"   # scadenza nel 1970 = pausa finita
run
assert "pausa scaduta: torna a intervenire" "$(calls | grep -c 'app restart')" "2"
[ -f "$TMP/pause" ] && { echo "FAIL: il file di pausa scaduto andava rimosso"; exit 1; }

# File illeggibile: non deve valere come pausa infinita. Il segnale è che il watchdog ha
# ripreso a contare e ha buttato il file.
printf 'garbage' >"$TMP/pause"
prev=$(cat "$TMP/state/fails" 2>/dev/null || echo 0)
run
[ "$(cat "$TMP/state/fails" 2>/dev/null || echo 0)" -gt "$prev" ] ||
	{ echo "FAIL: pausa corrotta trattata come attiva"; exit 1; }
[ -f "$TMP/pause" ] && { echo "FAIL: file di pausa illeggibile andava rimosso"; exit 1; }

# ── regressione 13/09/2026 ─────────────────────────────────────────────────
# Log pieno di letture fresche ma `--since` rotto: il watchdog le vedeva come zero e
# riavviava ogni 6h una board sana.
rm -f "$TMP/state/fails" "$TMP/state/notified" "$TMP/state/last_reboot"
fresh
before=$(calls | wc -l)
run
assert "letture fresche con --since rotto: nessuna azione" "$(calls | wc -l)" "$before"
assert "letture fresche con --since rotto: nessun fallimento" "$(cat "$TMP/state/fails" 2>/dev/null || echo 0)" "0"

# Il rovescio: [SENSOR] nel log c'e', ma di un'ora fa. Presenza non e' salute.
stale
run
assert "lettura vecchia = bridge muto" "$(cat "$TMP/state/fails" 2>/dev/null || echo 0)" "1"

# ── Bluetooth bloccato (09/11/2026) ────────────────────────────────────────
rm -f "$TMP/state/fails" "$TMP/state/notified"
fresh
status IDLE 60
mkdir -p "$TMP/app/config"
bat() { printf '{"soc": 67, "ts": %s}' "$1" >"$TMP/app/config/battery_state.json"; }
reloads() { calls | grep -c 'modprobe hci_uart' || true; }
now=$(date +%s)

bat "$now"
echo "DOWN" >"$TMP/hci"
run
assert "batteria fresca: non tocca il Bluetooth" "$(reloads)" "0"

bat $((now - 3600))
echo "UP RUNNING" >"$TMP/hci"
run
assert "batteria ferma ma hci0 su: non tocca il Bluetooth" "$(reloads)" "0"

echo "DOWN" >"$TMP/hci"
touch "$TMP/hci_fixable"
run
assert "hci0 giù: ricarica il driver" "$(reloads)" "1"
assert "hci0 giù: lo rialza" "$(calls | grep -c 'hciconfig hci0 up')" "1"
assert "recupero riuscito: nessun avviso" "$(calls | grep -c 'TG.*Bluetooth')" "0"
assert "recupero riuscito: lo scrive nel log" "$(grep -c 'Bluetooth ripartito' "$TMP/log")" "1"

rm -f "$TMP/hci_fixable" "$TMP/state/bt_last"
echo "DOWN" >"$TMP/hci"
run
assert "driver che non riparte: riprova" "$(reloads)" "2"
assert "driver che non riparte: avvisa" "$(calls | grep -c 'TG.*Bluetooth')" "1"
run
assert "entro l'ora: non ricarica di nuovo" "$(reloads)" "2"
echo $((now - 3700)) >"$TMP/state/bt_last"
run
assert "dopo un'ora: riprova" "$(reloads)" "3"
assert "dopo un'ora: non ripete l'avviso" "$(calls | grep -c 'TG.*Bluetooth')" "1"
rm -f "$TMP/app/config/battery_state.json" "$TMP/hci"

# ── Wi-Fi caduta e mai ripresa (19/12/2026) ────────────────────────────────
joins() { calls | grep -c 'device connect wlan0' || true; }
wifi_tg() { calls | grep -c 'TG.*Wi-Fi' || true; }

run
assert "Wi-Fi collegata: non la tocca" "$(joins)" "0"
echo "connecting (configuring)" >"$TMP/wifi"
run
assert "NetworkManager ci sta già provando: non la tocca" "$(joins)" "0"

echo disconnected >"$TMP/wifi"
run
run
assert "Wi-Fi giù, nessuna rete a portata: riprova a ogni giro" "$(joins)" "2"
assert "Wi-Fi giù: una riga sola nel log" "$(grep -c 'Wi-Fi scollegata' "$TMP/log")" "1"
assert "Wi-Fi giù: nessun avviso, non arriverebbe" "$(wifi_tg)" "0"

echo $(($(date +%s) - 7200)) >"$TMP/state/wifi_down"
touch "$TMP/wifi_visible"
: >"$TMP/sensors" # anche a bridge muto: quel ramo esce dallo script
run
assert "rete a portata: la ricollega" "$(joins)" "3"
assert "Wi-Fi tornata: avvisa con la durata" "$(calls | grep -c 'TG.*Wi-Fi da almeno 120 minuti')" "1"
fresh
run
assert "Wi-Fi tornata: non tocca più niente" "$(joins)" "3"
assert "Wi-Fi tornata: non ripete l'avviso" "$(wifi_tg)" "1"

echo $(($(date +%s) - 600)) >"$TMP/state/wifi_down"
run
assert "tornata da sola: avvisa senza riattivarla" "$(joins)-$(wifi_tg)" "3-2"
rm -f "$TMP/wifi" "$TMP/wifi_visible"

# ── backup fuori dalla board ───────────────────────────────────────────────
# Stato a parte da notify_once: con ERROR e backup vecchio insieme una chiave sola si
# alternerebbe, un messaggio ogni 5 minuti, e farebbe scattare "tornato operativo".
rm -f "$TMP/state/fails" "$TMP/state/notified" "$TMP/state/last_reboot"
fresh
status ERROR 3600 "Rabbocco fallito."
err_before=$(calls | grep -c 'TG.*ERRORE')
echo 1 >"$TMP/backup-stamp" # 1970
run
assert "backup vecchio: avvisa" "$(calls | grep -c 'TG.*Backup.*fermo')" "1"
assert "backup vecchio + ERROR: avvisa anche l'ERROR" "$(calls | grep -c 'TG.*ERRORE')" "$((err_before + 1))"
run
run
assert "backup vecchio: non ripete" "$(calls | grep -c 'TG.*Backup.*fermo')" "1"
assert "backup vecchio + ERROR: niente alternanza" "$(calls | grep -c 'TG.*ERRORE')" "$((err_before + 1))"

ok_before=$(calls | grep -c 'TG.*tornato operativo')
status IDLE 30
run
run
assert "il backup non tocca il rientro dall'ERROR" "$(calls | grep -c 'TG.*tornato operativo')" "$((ok_before + 1))"

date +%s >"$TMP/backup-stamp"
run
assert "backup arrivato: avvisa una volta" "$(calls | grep -c 'TG.*Backup.*ripreso')" "1"
run
assert "backup arrivato: non ripete" "$(calls | grep -c 'TG.*Backup.*ripreso')" "1"

rm -f "$TMP/backup-stamp"
run
assert "nessun backup mai registrato: avvisa" "$(calls | grep -c 'TG.*nessun backup registrato')" "1"

# ── avvisi per chi cura l'impianto ─────────────────────────────────────────
date +%s >"$TMP/backup-stamp"
run
tg() { calls | grep -c "TG.*$1" || true; }
liq() { printf '{"bottles":{"ph_down":{"name":"pH Down","current_level_ml":%s0,"level_pct":%s,"autonomy":{"days_remaining":2.8}},"nutrients":{"name":"Nutrienti EC","current_level_ml":%s0,"level_pct":%s,"autonomy":null}}}' "$1" "$1" "$2" "$2" >"$TMP/liquids.json"; }
val() { printf '{"ph":%s,"ec":%s,"thresholds":{"ph_min":5.5,"ph_max":6.3,"ec_min":1.5,"ec_max":2.0}}' "$1" "$2" >"$TMP/values.json"; }
soc() { printf '{"state":"IDLE","state_elapsed_sec":60,"battery":{"soc":%s,"age_sec":%s}}' "$1" "${2:-60}" >"$TMP/status.json"; }
ago() { echo $(($(date +%s) - $2)) >"$TMP/state/alert_$1"; }

liq 50 50; val 5.9 1.7; soc 80
before=$(calls | wc -l)
run
assert "tutto in ordine: nessun avviso" "$(calls | wc -l)" "$before"

liq 50 4; val 5.9 0.7
touch "$TMP/tg_down"
run
assert "Telegram rifiuta: lo scrive nel log" "$(grep -c 'notifica Telegram fallita (curl 22)' "$TMP/log")" "1"
rm -f "$TMP/tg_down"
run
assert "bottiglia bassa: ritenta e avvisa" "$(tg 'Nutrienti EC: 40 ml (4%)')" "1"
run
assert "bottiglia bassa: non ripete" "$(tg 'Nutrienti EC: 40')" "1"
run
assert "EC bassa per bottiglia vuota: un messaggio solo" "$(ls "$TMP/state" | grep -c alert_ec)-$(tg 'EC 0.70')" "0-0"
ago bottle_nutrients.sent 90000
run
assert "bottiglia ancora bassa dopo un giorno: lo ricorda" "$(tg 'Nutrienti EC: 40')" "2"

liq 12 95
run
assert "acido basso: avvisa coi giorni" "$(tg 'pH Down: 120 ml (12%), circa 3 giorni')" "1"
assert "bottiglia ricaricata: lo conferma" "$(tg '✅ Nutrienti EC: 950 ml')" "1"
liq 50 95

val 6.8 1.7
run
assert "pH fuori soglia da poco: aspetta" "$(tg 'pH 6.80')" "0"
ago ph.since 10900
run
run
assert "pH fuori soglia da 3 ore: avvisa una volta" "$(tg 'pH 6.80 fuori soglia')" "1"
: >"$TMP/values.json"
run
assert "lettura assente: non vale come rientro" "$(tg 'pH rientrato')" "0"
val 5.9 1.7
run
assert "pH rientrato: lo dice" "$(tg 'pH rientrato in soglia: 5.90')" "1"
val 6.8 1.7
run
ago ph.since 9000
val 6.0 1.7
run
assert "rientro prima delle 3 ore: silenzio" "$(tg 'pH rientrato')" "1"

soc 15 7200
run
assert "batteria con lettura vecchia: non avvisa" "$(tg 'Batteria scarica')" "0"
soc 20
run
soc 25
run
assert "batteria scarica: avvisa una volta" "$(tg 'Batteria scarica: 20%')-$(tg 'Batteria')" "1-1"
soc 31
run
assert "batteria risalita: lo dice" "$(tg 'Batteria risalita al 31%')" "1"

water() { printf '{"state":"IDLE","state_elapsed_sec":60,"refill":{"water_off":%s,"low_max_hours":72.0,"low_hours":%s}}' "$1" "$2" >"$TMP/status.json"; }
water false 5
run
assert "livello basso ma acqua aperta: ci pensa il rabbocco" "$(ls "$TMP/state" | grep -c alert_water)" "0"
water true 0.1
run
assert "acqua chiusa, basso da poco: aspetta" "$(tg 'Acqua bassa')" "0"
ago water.since 7300
water true 2.1
run
run
assert "acqua chiusa, basso da 2 ore: avvisa una volta" "$(tg 'Acqua bassa.*Tra 70 ore')" "1"
water true null
run
assert "livello risalito: lo dice" "$(tg 'Livello dell.acqua tornato')" "1"

sys() { printf '{"state":"IDLE","state_elapsed_sec":60,"alerts":{"files":"File illeggibile","database":%s}}' "$1" >"$TMP/status.json"; }
sys '"Database fermo"'
run
ago database.since 1000
run
run
assert "guasto che l'app sa di avere: avvisa una volta" "$(tg 'Database fermo')" "1"
assert "un altro guasto ha i suoi tempi" "$(tg 'File illeggibile')" "0"
sys null
run
assert "guasto rientrato: lo dice" "$(tg 'Database: tornato a posto')" "1"

# Database: un giro fermo può essere il backup, al secondo si riavvia.
echo unhealthy >"$TMP/db"
run
assert "database fermo da un giro: aspetta" "$(calls | grep -c 'docker restart')-$(tg 'Database dello storico')" "0-0"
ago db.since 300
run
assert "al secondo giro lo riavvia e avvisa" "$(calls | grep -c 'docker restart idroponica-dbstorage-influx-1')-$(tg 'Database dello storico fermo')" "1-1"
: >"$TMP/db"
run
assert "docker non risponde: non è un guasto del database" "$(calls | grep -c 'docker restart')" "1"
rm "$TMP/db"
run
assert "database ripartito: lo dice" "$(tg 'Database dello storico di nuovo attivo')" "1"

# Un file di stato troncato da uno spegnimento non deve zittire gli avvisi né il resto.
liq 50 4
: >"$TMP/state/alert_bottle_nutrients.sent"
printf 'non json' >"$TMP/values.json"
run
assert "stato troncato e risposta rotta: avvisa lo stesso" "$(tg 'Nutrienti EC: 40')" "3"
rm -f "$TMP/state"/alert_* "$TMP/liquids.json" "$TMP/values.json"

# ── grace period ───────────────────────────────────────────────────────────
: >"$TMP/sensors"
echo "300.0 0.0" >"$TMP/uptime"
before=$(calls | wc -l)
run
assert "grace period: nessuna azione durante il boot" "$(calls | wc -l)" "$before"

# ── app non partita al boot (14/11/2026) ───────────────────────────────────
# Dentro il GRACE si interviene solo se arduino-app-cli ha già rinunciato E il
# container è fermo: altrimenti ci si sovrapporrebbe a un avvio in corso.
restarts() { calls | grep -c 'app restart' || true; }
r0=$(restarts)
rb0=$(calls | grep -c 'systemctl reboot')
: >"$TMP/ps"
run
assert "boot, app-cli non ha ancora rinunciato: aspetta" "$(restarts)" "$r0"
echo 'ERROR Failed to start default app error="failed to start app: exit status 1"' >"$TMP/journal"
echo "idroponica-main-1" >"$TMP/ps"
run
assert "boot, errore vecchio ma container su: non tocca niente" "$(restarts)" "$r0"
: >"$TMP/ps"
run
assert "boot, app-cli ha rinunciato e container fermo: avvia l'app" "$(restarts)" "$((r0 + 1))"
assert "boot: salva la diagnosi" "$(ls "$TMP"/diag/boot-*.txt 2>/dev/null | wc -l | tr -d ' ')" "1"
assert "boot: nessun reboot" "$(calls | grep -c 'systemctl reboot')" "$rb0"
rm -f "$TMP/ps" "$TMP/journal"

echo "OK — escalation, notifiche, antispam, ERROR, Bluetooth, Wi-Fi, backup fermo, avvisi, avvio al boot e grace period si comportano come previsto."
