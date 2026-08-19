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
for c in systemctl sleep; do
	printf '#!/bin/sh\necho "%s $*" >>"%s/calls"\n' "$c" "$TMP" >"$TMP/bin/$c"
	chmod +x "$TMP/bin/$c"
done
cat >"$TMP/bin/docker" <<EOF
#!/bin/sh
case "\$1" in
logs) cat "$TMP/sensors" 2>/dev/null || true ;;
*) echo "docker \$*" >>"$TMP/calls" ;;
esac
EOF
# curl: verso Telegram registra il testo, verso l'API restituisce lo stato finto
cat >"$TMP/bin/curl" <<EOF
#!/bin/sh
for a in "\$@"; do
	case "\$a" in
	*telegram.org*) for b in "\$@"; do case "\$b" in text=*) echo "TG \${b#text=}" >>"$TMP/calls" ;; esac; done; exit 0 ;;
	esac
done
cat "$TMP/status.json" 2>/dev/null || true
EOF
chmod +x "$TMP/bin/docker" "$TMP/bin/curl"

status() { printf '{"state":"%s","state_elapsed_sec":%s,"state_detail_full":"%s"}' "$1" "$2" "${3:-}" >"$TMP/status.json"; }
run() {
	PATH="$TMP/bin:$PATH" STATE="$TMP/state" LOG="$TMP/log" UPTIME_FILE="$TMP/uptime" \
		ENV_FILE="$TMP/env" PAUSE_FILE="$TMP/pause" sh "$WD"
}
calls() { cat "$TMP/calls" 2>/dev/null || true; }
assert() { [ "$2" = "$3" ] || { echo "FAIL: $1 — atteso '$3', ottenuto '$2'"; echo "--- calls ---"; calls; exit 1; }; }

echo "[SENSOR] T=25.0" >"$TMP/sensors"
status IDLE 60
run
assert "sano: nessuna azione" "$(calls)" ""

# ── bridge muto ────────────────────────────────────────────────────────────
: >"$TMP/sensors"
run
assert "tick 1: riavvia il router" "$(calls | grep -c 'systemctl restart arduino-router')" "1"
assert "tick 1: niente reboot" "$(calls | grep -c 'systemctl reboot')" "0"
assert "tick 1: avvisa una volta" "$(calls | grep -c 'TG.*sensori')" "1"

run
assert "tick 2: attende" "$(calls | grep -c 'systemctl restart')" "1"
assert "tick 2: non rimanda lo stesso avviso" "$(calls | grep -c 'TG.*sensori')" "1"

run
assert "tick 3: riavvia la board con systemctl" "$(calls | grep -c 'systemctl reboot')" "1"
assert "tick 3: avvisa del reboot" "$(calls | grep -c 'TG.*riavvio la board')" "1"

run
assert "tick 4: cooldown, nessun secondo reboot" "$(calls | grep -c 'systemctl reboot')" "1"

# ── ritorno alla normalità ─────────────────────────────────────────────────
echo "[SENSOR] T=25.1" >"$TMP/sensors"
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
assert "ERROR: non riavvia niente" "$(calls | grep -c 'systemctl restart')" "1"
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
assert "pausa scaduta: torna a intervenire" "$(calls | grep -c 'systemctl restart arduino-router')" "2"
[ -f "$TMP/pause" ] && { echo "FAIL: il file di pausa scaduto andava rimosso"; exit 1; }

# File illeggibile: non deve valere come pausa infinita. Non si guardano le `calls`
# perché questo tick cade nel ramo "attendi un giro", che di proposito non esegue
# comandi: il segnale è che il watchdog ha ripreso a contare e ha buttato il file.
printf 'garbage' >"$TMP/pause"
prev=$(cat "$TMP/state/fails" 2>/dev/null || echo 0)
run
[ "$(cat "$TMP/state/fails" 2>/dev/null || echo 0)" -gt "$prev" ] ||
	{ echo "FAIL: pausa corrotta trattata come attiva"; exit 1; }
[ -f "$TMP/pause" ] && { echo "FAIL: file di pausa illeggibile andava rimosso"; exit 1; }

# ── grace period ───────────────────────────────────────────────────────────
: >"$TMP/sensors"
echo "300.0 0.0" >"$TMP/uptime"
before=$(calls | wc -l)
run
assert "grace period: nessuna azione durante il boot" "$(calls | wc -l)" "$before"

echo "OK — escalation, notifiche, antispam, ERROR e grace period si comportano come previsto."
