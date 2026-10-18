#!/bin/bash
# Backup e ripristino di ciò che vive SOLO sulla board, in vista di un aggiornamento
# di sistema (App Lab → Settings → Update, o il flash in EDL mode: arduino-flasher-cli
# azzera anche /home/arduino, a meno di passare --preserve-user).
#
#   ./board/backup-restore.sh list      # cosa verrebbe salvato, senza toccare niente
#   ./board/backup-restore.sh backup    # scarica un .tgz in backups/
#   ./board/backup-restore.sh restore <file.tgz>
#   ./board/backup-restore.sh install-agent   # backup automatico dal Mac (launchd)
#
# KEEP=N (default 60) quanti backup tenere. Il backup automatico gira dal Mac e non
# dalla board, perché la copia deve stare fuori: la SD da sola non protegge da un
# guasto della board. install-agent installa un agente launchd che ogni ora lancia
# `auto` (backup solo se l'ultimo ha più di 20 ore) in ~/idro-backups, log in
# ~/Library/Logs/idro-backup.log. Se i backup smettono di arrivare (Mac spento, fuori
# da Tailscale) lo dice il watchdog della board su Telegram, dopo 3 giorni.
#
# Gira sul PC, non sulla board: è lui che si collega via ssh.
#
# Salva solo l'IRRIPRODUCIBILE:
#   - config/    configurazione viva + storici (fsm, dosaggi, refill, calibrazione pH)
#   - data/      InfluxDB, cioè tutto lo storico delle misure (bind mount, ~40M)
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
# BatchMode e ServerAlive: senza nessuno davanti (launchd) un link Tailscale caduto deve
# far fallire il giro in un paio di minuti, non appenderlo — launchd non rilancia un job
# che è ancora in corso, e un ssh appeso fermerebbe i backup per sempre.
SSH_OPTS="-o ConnectTimeout=15 -o BatchMode=yes -o ServerAliveInterval=30 -o ServerAliveCountMax=4"
SSH="ssh $SSH_OPTS"
SCP="scp -q $SSH_OPTS"
REMOTE_TGZ="/tmp/idro-backup.tgz"
# Ora dell'ultimo backup riuscito, letta dal watchdog. In /home e non in /tmp (sparisce
# al reboot) né in config/ (è dell'app).
STAMP="/home/arduino/.idro-last-backup"
LABEL="local.idroponica.backup"
# Si ferma SOLO InfluxDB, mai il container dell'app. Fermare `idroponica-main-1`
# fa perdere al router il canale su ttyHS1 e pianta il bridge MCU: successo davvero
# il 19/08/2026, il primo backup ha causato il guasto che il watchdog ha poi dovuto
# riparare con un reboot. L'app resta su e tollera il DB assente: ogni write è dentro
# un try/except che logga "[DB] ... write fail" e prosegue.
CONTAINERS="idroponica-dbstorage-influx-1"

# Path dell'app dentro il tar, relativi a / (li rimettiamo a posto noi al restore)
DATA_PATHS="home/arduino/ArduinoApps/idroponica/config home/arduino/ArduinoApps/idroponica/data"

usage() { sed -n '2,30p' "$0" | sed 's/^# \?//'; exit 1; }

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
	rm -f "$DEST"/idro-backup-*.tgz.part # resti di un giro interrotto
	local out="$DEST/idro-backup-$(date +%Y%m%d-%H%M).tgz"

	# I container si fermano durante il tar: copiare i file di InfluxDB mentre scrive
	# darebbe un backup che sembra valido e non lo è. Si usa docker e non
	# `arduino-app-cli app restart`, che ricompilerebbe lo sketch (minuti invece di
	# secondi). Downtime ~1 minuto, irrilevante per l'impianto.
	#
	# Stop, tar e start in UNA sessione ssh. Con tre sessioni separate una connessione
	# caduta dopo lo stop (Tailscale su hotspot, backup automatico senza nessuno davanti)
	# lasciava InfluxDB fermo fino al giro dopo. Il trap EXIT lo riavvia anche se il tar
	# fallisce; ignorare HUP/PIPE porta il comando in fondo anche se il Mac sparisce
	# (provato il 18/10/2026: sotto Tailscale SSH il comando remoto sopravvive al kill
	# del client).
	echo "→ fermo InfluxDB, creo l'archivio, lo riavvio (l'app resta su: fermarla pianterebbe il bridge MCU)"
	$SSH "$BOARD" "
		trap '' HUP PIPE
		trap 'docker start $CONTAINERS >/dev/null' EXIT
		set -e
		docker stop $CONTAINERS >/dev/null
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

	echo "→ scarico e verifico l'archivio"
	$SCP "$BOARD:$REMOTE_TGZ" "$out.part"
	$SSH "$BOARD" "rm -f $REMOTE_TGZ"
	# `tar tzf` legge tutto il gzip: un archivio troncato fallisce qui (set -e) e resta
	# .part, fuori dalla rotazione e dal controllo "backup recente" di `auto`.
	local list n_influx n_config
	list=$(tar tzf "$out.part")
	n_influx=$(grep -c 'idroponica/data/influx-data/' <<<"$list" || true)
	n_config=$(grep -c 'idroponica/config/' <<<"$list" || true)
	if [ "$n_influx" -eq 0 ] || [ "$n_config" -eq 0 ]; then
		echo "ERRORE: archivio incompleto (file InfluxDB: $n_influx, config: $n_config), lasciato in $out.part"
		exit 1
	fi
	mv "$out.part" "$out"

	# L'ora va sulla board perché è il watchdog, sempre acceso, ad accorgersi se i backup
	# smettono di arrivare. Non fatale: l'archivio c'è già.
	$SSH "$BOARD" "date +%s > $STAMP" ||
		echo "  nota: ora del backup non registrata sulla board, il watchdog potrebbe avvisare a torto"

	echo
	echo "Backup: $out ($(du -h "$out" | cut -f1))"
	echo "  file InfluxDB: $n_influx"
	grep -E '^\./' <<<"$list" | sed 's/^/  extra: /' || true
	echo "  file config:   $n_config"

	# Rotazione: si arriva qui solo a backup riuscito (set -e), quindi non si cancella
	# mai il vecchio prima di avere il nuovo. ponytail: ls|tail, niente find -mtime —
	# conta quanti backup hai, non quanti giorni fa (una board spenta una settimana
	# non deve azzerarti l'archivio). 60 e non 14: ogni archivio è uno snapshot completo,
	# e se la retention di InfluxDB tornasse a 7 giorni in silenzio (successo il 10/10)
	# 14 backup giornalieri sarebbero tutti già troncati prima che qualcuno se ne accorga.
	local keep="${KEEP:-60}"
	# `|| true`: al primo backup la dir e' vuota, `ls` esce 2 e con `set -euo pipefail`
	# abortirebbe lo script DOPO un backup riuscito (cron lo segnerebbe fallito).
	ls -1t "$DEST"/idro-backup-*.tgz 2>/dev/null | tail -n "+$((keep + 1))" |
		while read -r old_tgz; do
			echo "  rimuovo (oltre gli ultimi $keep): $(basename "$old_tgz")"
			rm -f "$old_tgz"
		done || true
}

# Lanciato da launchd ogni ora. Un orario fisso salterebbe il giro a Mac spento o fuori
# da Tailscale; così invece il backup arriva appena il Mac torna raggiungibile.
cmd_auto() {
	# $(...) e non `find | grep -q`: con pipefail il SIGPIPE di find farebbe sembrare
	# "nessun backup recente" e rifarebbe il backup ogni ora.
	[ -n "$(find "$DEST" -name 'idro-backup-*.tgz' -mmin -1200 2>/dev/null)" ] && return 0
	echo "== $(date '+%F %T') backup automatico"
	trap '[ $? = 0 ] || echo "== $(date "+%F %T") FALLITO, riprova al prossimo giro"' EXIT
	cmd_backup
}

# Il Mac protegge ~/Documents (TCC): un agente launchd che legge lo script dal repo o
# scrive in backups/ fallisce con "Operation not permitted", senza che nessuno lo veda.
# Quindi lo script si copia in Application Support e i backup vanno in ~/idro-backups.
# backups/ del repo resta ai backup manuali: lì ci sono gli unici archivi con lo storico
# prima del 05/10/2026, e la rotazione giornaliera li cancellerebbe in due mesi (quella
# manuale solo dopo altri 60 backup a mano). Rilanciabile per aggiornare.
cmd_install_agent() {
	local home="$HOME/Library/Application Support/idro-backup"
	local plist="$HOME/Library/LaunchAgents/$LABEL.plist"
	mkdir -p "$home" "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
	install -m 755 "$0" "$home/backup-restore.sh"
	cat >"$plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>Label</key><string>$LABEL</string>
	<key>ProgramArguments</key>
	<array>
		<string>/bin/bash</string>
		<string>$home/backup-restore.sh</string>
		<string>auto</string>
	</array>
	<key>EnvironmentVariables</key>
	<dict>
		<key>BACKUP_DIR</key><string>$HOME/idro-backups</string>
	</dict>
	<key>StartInterval</key><integer>3600</integer>
	<key>RunAtLoad</key><true/>
	<key>StandardOutPath</key><string>$HOME/Library/Logs/idro-backup.log</string>
	<key>StandardErrorPath</key><string>$HOME/Library/Logs/idro-backup.log</string>
</dict>
</plist>
EOF
	launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
	launchctl bootstrap "gui/$(id -u)" "$plist"
	echo "Agente $LABEL installato: parte subito e poi ogni ora (backup se l'ultimo ha più di 20 ore)."
	echo "  backup: $HOME/idro-backups"
	echo "  log:    $HOME/Library/Logs/idro-backup.log"
	echo "  forza un giro: launchctl kickstart -k gui/$(id -u)/$LABEL"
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
	$SCP "$tgz" "$BOARD:$REMOTE_TGZ"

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
auto) cmd_auto ;;
install-agent) cmd_install_agent ;;
restore) shift; cmd_restore "$@" ;;
*) usage ;;
esac
