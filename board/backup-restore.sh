#!/bin/bash
# Backup e ripristino di ciò che vive SOLO sulla board, in vista di un aggiornamento
# di sistema (App Lab → Settings → Update, o il flash in EDL mode: arduino-flasher-cli
# azzera anche /home/arduino, a meno di passare --preserve-user).
#
#   ./board/backup-restore.sh list      # cosa verrebbe salvato, senza toccare niente
#   ./board/backup-restore.sh backup    # scarica un .tgz in backups/
#   ./board/backup-restore.sh restore <file.tgz>
#
# KEEP=N (default 14) quanti backup tenere. Per il cron notturno servono path
# assoluti, il cron non ha la CWD del repo:
#   30 3 * * * BACKUP_DIR=$HOME/idro-backups /path/to/repo/board/backup-restore.sh backup >>$HOME/idro-backup.log 2>&1
#
# Gira sul PC, non sulla board: è lui che si collega via ssh.
#
# Salva solo l'IRRIPRODUCIBILE:
#   - config/    configurazione viva + storici (fsm, dosaggi, refill, calibrazione pH)
#   - data/      InfluxDB, cioè tutto lo storico delle misure (bind mount, ~35M)
#   - crontab di arduino       lettura batteria via BLE
#   - /etc/idro-watchdog.env   credenziali Telegram, SOLO se sudo passa senza password
#
# NON salva il resto perché è già ricreabile, e ricrearlo è più sicuro che ripristinarlo
# sopra un sistema aggiornato:
#   - il codice dell'app       → ./deploy.sh
#   - watchdog, cron.d, journald, override tailscaled, credenziali Telegram
#                              → board/install-board-fixes.sh
set -euo pipefail

BOARD="${BOARD:-arduino@100.83.148.42}"          # idroino via Tailscale
APP="/home/arduino/ArduinoApps/idroponica"
DEST="${BACKUP_DIR:-backups}"
SSH="ssh -o ConnectTimeout=15"
REMOTE_TGZ="/tmp/idro-backup.tgz"
# Si ferma SOLO InfluxDB, mai il container dell'app. Fermare `idroponica-main-1`
# fa perdere al router il canale su ttyHS1 e pianta il bridge MCU: successo davvero
# il 19/08/2026, il primo backup ha causato il guasto che il watchdog ha poi dovuto
# riparare con un reboot. L'app resta su e tollera il DB assente: ogni write è dentro
# un try/except che logga "[DB] ... write fail" e prosegue.
CONTAINERS="idroponica-dbstorage-influx-1"

# Path dell'app dentro il tar, relativi a / (li rimettiamo a posto noi al restore)
DATA_PATHS="home/arduino/ArduinoApps/idroponica/config home/arduino/ArduinoApps/idroponica/data"

usage() { sed -n '2,22p' "$0" | sed 's/^# \?//'; exit 1; }

cmd_list() {
	echo "→ cosa c'è da salvare su $BOARD"
	$SSH "$BOARD" "
		du -sh $APP/config $APP/data 2>/dev/null
		echo
		echo 'credenziali watchdog:'
		[ -e /etc/idro-watchdog.env ] && echo '  /etc/idro-watchdog.env presente' || echo '  ASSENTE'
		echo
		echo 'crontab di arduino:'
		crontab -l 2>/dev/null | grep -v '^#' | sed 's/^/  /' || echo '  (vuoto)'
	"
}

cmd_backup() {
	mkdir -p "$DEST"
	local out="$DEST/idro-backup-$(date +%Y%m%d-%H%M).tgz"

	# I container si fermano durante il tar: copiare i file di InfluxDB mentre scrive
	# darebbe un backup che sembra valido e non lo è. Si usa docker e non
	# `arduino-app-cli app restart`, che ricompilerebbe lo sketch (minuti invece di
	# secondi). Downtime ~1 minuto, irrilevante per l'impianto.
	echo "→ fermo InfluxDB (l'app resta su: fermarla pianterebbe il bridge MCU)"
	$SSH "$BOARD" "docker stop $CONTAINERS >/dev/null"

	echo "→ creo l'archivio sulla board"
	$SSH "$BOARD" "
		set -e
		rm -rf /tmp/idro-extra && mkdir -p /tmp/idro-extra
		crontab -l 2>/dev/null > /tmp/idro-extra/crontab-arduino.txt || : > /tmp/idro-extra/crontab-arduino.txt
		# Le credenziali stanno in /etc, root e 600. Se sudo non passa senza password
		# si prosegue lo stesso: TG_TOKEN e TG_CHAT si rimettono con install-board-fixes.sh.
		if sudo -n cp /etc/idro-watchdog.env /tmp/idro-extra/ 2>/dev/null; then
			sudo -n chown \$(id -u):\$(id -g) /tmp/idro-extra/idro-watchdog.env
		else
			echo '   nota: credenziali Telegram non incluse (servirebbe la password) — si ricreano con install-board-fixes.sh'
		fi
		tar czf $REMOTE_TGZ -C / $DATA_PATHS -C /tmp/idro-extra .
		rm -rf /tmp/idro-extra
	"

	echo "→ riavvio InfluxDB"
	$SSH "$BOARD" "docker start $CONTAINERS >/dev/null"

	echo "→ scarico l'archivio"
	scp -q "$BOARD:$REMOTE_TGZ" "$out"
	$SSH "$BOARD" "rm -f $REMOTE_TGZ"

	echo
	echo "Backup: $out ($(du -h "$out" | cut -f1))"
	tar tzf "$out" | grep -cE 'influx-data' | xargs -I{} echo "  file InfluxDB: {}"
	tar tzf "$out" | grep -E '^\./' | sed 's/^/  extra: /'
	echo "  file config:   $(tar tzf "$out" | grep -c 'idroponica/config/')"

	# Rotazione: si arriva qui solo a backup riuscito (set -e), quindi non si cancella
	# mai il vecchio prima di avere il nuovo. ponytail: ls|tail, niente find -mtime —
	# conta quanti backup hai, non quanti giorni fa (una board spenta una settimana
	# non deve azzerarti l'archivio).
	local keep="${KEEP:-14}"
	# `|| true`: al primo backup la dir e' vuota, `ls` esce 2 e con `set -euo pipefail`
	# abortirebbe lo script DOPO un backup riuscito (cron lo segnerebbe fallito).
	ls -1t "$DEST"/idro-backup-*.tgz 2>/dev/null | tail -n "+$((keep + 1))" |
		while read -r old_tgz; do
			echo "  rimuovo (oltre gli ultimi $keep): $(basename "$old_tgz")"
			rm -f "$old_tgz"
		done || true
}

cmd_restore() {
	local tgz="${1:-}"
	[ -f "$tgz" ] || { echo "ERRORE: passa il file — ./board/backup-restore.sh restore <file.tgz>"; exit 1; }

	echo "Sto per sostituire config/ e data/ (InfluxDB) sulla board con il contenuto di:"
	echo "  $tgz  ($(du -h "$tgz" | cut -f1))"
	printf "Procedo? [scrivi 'si'] "
	read -r ans
	[ "$ans" = "si" ] || { echo "annullato"; exit 1; }

	echo "→ carico l'archivio"
	scp -q "$tgz" "$BOARD:$REMOTE_TGZ"

	# Il watchdog va messo a tacere prima di fermare l'app, o al terzo tick riavvia
	# la board nel mezzo del ripristino. La pausa scade da sola dopo 30 minuti.
	echo "→ metto in pausa il watchdog per 30 minuti"
	$SSH "$BOARD" "date -d '+30 minutes' +%s > /tmp/idro-watchdog-pause"

	# Qui invece si ferma tutto: si sta sostituendo il DB sotto i piedi dell'app.
	# Il bridge può piantarsi, ma la procedura di restore prevede comunque deploy.sh
	# (che riavvia l'app) e il watchdog copre il resto.
	echo "→ fermo i container"
	$SSH "$BOARD" "docker stop idroponica-main-1 idroponica-dbstorage-influx-1 >/dev/null 2>&1 || true"

	# Si estrae in una dir temporanea e poi si sposta: estrarre direttamente in / con
	# un tar che contiene anche path di sistema è un modo comodo per rovinare la board.
	echo "→ ripristino dati"
	$SSH "$BOARD" "
		set -e
		rm -rf /tmp/idro-restore && mkdir -p /tmp/idro-restore
		tar xzf $REMOTE_TGZ -C /tmp/idro-restore
		# Il DB va sostituito, non fuso: un update può aver lasciato un InfluxDB vergine
		# e mischiarci sopra i vecchi file darebbe uno stato incoerente.
		rm -rf $APP/data $APP/config
		cp -a /tmp/idro-restore/home/arduino/ArduinoApps/idroponica/config $APP/config
        cp -a /tmp/idro-restore/home/arduino/ArduinoApps/idroponica/data   $APP/data
		[ -s /tmp/idro-restore/crontab-arduino.txt ] && crontab /tmp/idro-restore/crontab-arduino.txt && echo '   crontab ripristinato'
		if [ -f /tmp/idro-restore/idro-watchdog.env ]; then
			sudo -n install -m 600 -o root -g root /tmp/idro-restore/idro-watchdog.env /etc/idro-watchdog.env 2>/dev/null \
				&& echo '   credenziali Telegram ripristinate' \
				|| cp /tmp/idro-restore/idro-watchdog.env /tmp/idro-watchdog.env
		fi
		rm -rf /tmp/idro-restore $REMOTE_TGZ
	"

	echo "→ riavvio i container"
	$SSH "$BOARD" "docker start idroponica-dbstorage-influx-1 idroponica-main-1 >/dev/null 2>&1 || true"

	cat <<'NEXT'

Dati ripristinati. Restano due passi, in quest'ordine:

  1. ./deploy.sh                             (rimette il codice e ricompila lo sketch)
  2. scp board/*.sh arduino@idroino:/tmp/
     ssh -t arduino@idroino "sudo /tmp/install-board-fixes.sh"
     (rimette watchdog, cron, journald, e le credenziali Telegram se erano
      finite in /tmp/idro-watchdog.env)

Poi verifica letture sensori e il messaggio Telegram di rientro.

Il watchdog e' in pausa per 30 minuti e riparte da solo. Per riattivarlo subito:
  ssh arduino@idroino "rm -f /tmp/idro-watchdog-pause"
NEXT
}

case "${1:-}" in
list) cmd_list ;;
backup) cmd_backup ;;
restore) shift; cmd_restore "$@" ;;
*) usage ;;
esac
