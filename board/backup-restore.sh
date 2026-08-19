#!/bin/bash
# Backup e ripristino di ciò che vive SOLO sulla board, in vista di un aggiornamento
# di sistema (Settings → Update, o il flash in EDL mode che azzera tutto tranne
# /home/arduino).
#
#   ./board/backup-restore.sh list      # cosa verrebbe salvato, senza toccare niente
#   ./board/backup-restore.sh backup    # scarica un .tgz in backups/
#   ./board/backup-restore.sh restore <file.tgz>
#
# Salva solo l'IRRIPRODUCIBILE:
#   - config/    configurazione viva + storici (fsm, dosaggi, refill, calibrazione pH)
#   - data/      InfluxDB, cioè tutto lo storico delle misure (bind mount, ~35M)
#   - /etc/idro-watchdog.env   credenziali Telegram del watchdog
#   - crontab di arduino       lettura batteria via BLE
#
# NON salva il resto perché è già ricreabile, e ricrearlo è più sicuro che ripristinarlo
# sopra un sistema aggiornato:
#   - il codice dell'app        → ./deploy.sh
#   - watchdog, cron.d, journald, override tailscaled → board/install-board-fixes.sh
set -euo pipefail

BOARD="${BOARD:-arduino@100.83.148.42}"          # idroino via Tailscale
APP="/home/arduino/ArduinoApps/idroponica"
DEST="${BACKUP_DIR:-backups}"
SSH="ssh -o ConnectTimeout=15"
REMOTE_TGZ="/tmp/idro-backup.tgz"

# Path DENTRO il tar, relativi a / (tar -C / li rimette al posto giusto al restore)
PATHS="home/arduino/ArduinoApps/idroponica/config
home/arduino/ArduinoApps/idroponica/data
etc/idro-watchdog.env"

usage() { sed -n '2,20p' "$0" | sed 's/^# \?//'; exit 1; }

cmd_list() {
	echo "→ cosa c'è da salvare su $BOARD"
	$SSH "$BOARD" "
		du -sh $APP/config $APP/data 2>/dev/null
		echo
		echo 'credenziali watchdog:'
		[ -e /etc/idro-watchdog.env ] && echo '  /etc/idro-watchdog.env presente (serve sudo per leggerlo)' || echo '  ASSENTE'
		echo
		echo 'crontab di arduino:'
		crontab -l 2>/dev/null | grep -v '^#' | sed 's/^/  /' || echo '  (vuoto)'
	"
}

cmd_backup() {
	mkdir -p "$DEST"
	local out="$DEST/idro-backup-$(date +%Y%m%d-%H%M).tgz"

	# I container si fermano durante il tar: copiare i file di InfluxDB mentre scrive
	# darebbe un backup potenzialmente incoerente. Si usa docker e non
	# `arduino-app-cli app restart`, che ricompilerebbe lo sketch (minuti invece di
	# secondi). Downtime ~1 minuto, irrilevante per l'impianto.
	echo "→ fermo i container per un backup coerente"
	$SSH "$BOARD" "docker stop idroponica-main-1 idroponica-dbstorage-influx-1 >/dev/null"

	echo "→ creo l'archivio sulla board (serve la password per /etc/idro-watchdog.env)"
	# shellcheck disable=SC2029  # espansione locale voluta: la lista path è definita qui
	ssh -t "$BOARD" "
		crontab -l 2>/dev/null > /tmp/crontab-arduino.txt || : > /tmp/crontab-arduino.txt
		sudo tar czf $REMOTE_TGZ -C / $(echo $PATHS | tr '\n' ' ') -C /tmp crontab-arduino.txt
		sudo chown arduino $REMOTE_TGZ
		rm -f /tmp/crontab-arduino.txt
	"

	echo "→ riavvio i container"
	$SSH "$BOARD" "docker start idroponica-dbstorage-influx-1 idroponica-main-1 >/dev/null"

	echo "→ scarico l'archivio"
	scp -q "$BOARD:$REMOTE_TGZ" "$out"
	$SSH "$BOARD" "rm -f $REMOTE_TGZ"

	echo
	echo "Backup: $out ($(du -h "$out" | cut -f1))"
	echo "Contenuto:"
	tar tzf "$out" | awk -F/ '{print $1"/"$2"/"$3}' | sort -u | sed 's/^/  /' | head -8
	echo
	echo "Verifica che l'impianto sia ripartito:"
	echo "  $SSH $BOARD 'docker logs --since 2m idroponica-main-1 | grep -c \"^\\[SENSOR\\]\"'"
}

cmd_restore() {
	local tgz="${1:-}"
	[ -f "$tgz" ] || { echo "ERRORE: passa il file di backup — ./board/backup-restore.sh restore <file.tgz>"; exit 1; }

	echo "Sto per SOVRASCRIVERE sulla board:"
	tar tzf "$tgz" | awk -F/ '{print $1"/"$2"/"$3}' | sort -u | sed 's/^/  /' | head -8
	printf "Procedo? [scrivi 'si'] "
	read -r ans
	[ "$ans" = "si" ] || { echo "annullato"; exit 1; }

	echo "→ carico l'archivio"
	scp -q "$tgz" "$BOARD:$REMOTE_TGZ"

	echo "→ fermo i container"
	$SSH "$BOARD" "docker stop idroponica-main-1 idroponica-dbstorage-influx-1 >/dev/null 2>&1 || true"

	echo "→ ripristino (serve la password)"
	ssh -t "$BOARD" "
		set -e
		# Il DB va sostituito, non fuso: un update potrebbe aver lasciato un InfluxDB
		# vergine e mischiarci sopra i vecchi file darebbe uno stato incoerente.
		sudo rm -rf $APP/data
		sudo tar xzf $REMOTE_TGZ -C /
		sudo chown -R arduino:arduino $APP/config $APP/data
		sudo chmod 600 /etc/idro-watchdog.env 2>/dev/null || true
		[ -s /crontab-arduino.txt ] && crontab /crontab-arduino.txt && sudo rm -f /crontab-arduino.txt
		rm -f $REMOTE_TGZ
	"

	echo "→ riavvio i container"
	$SSH "$BOARD" "docker start idroponica-dbstorage-influx-1 idroponica-main-1 >/dev/null 2>&1 || true"

	cat <<'NEXT'

Dati ripristinati. Restano due passi, in quest'ordine:

  1. ./deploy.sh                                            (rimette il codice dell'app)
  2. ssh -t arduino@idroino "sudo /tmp/install-board-fixes.sh"
     (prima: scp board/*.sh arduino@idroino:/tmp/)          (rimette watchdog e mitigazioni)

Poi controlla che arrivi il messaggio Telegram di rientro e che l'impianto legga i sensori.
NEXT
}

case "${1:-}" in
list) cmd_list ;;
backup) cmd_backup ;;
restore) shift; cmd_restore "$@" ;;
*) usage ;;
esac
