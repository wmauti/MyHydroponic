#!/bin/sh
# Mitigazioni di sistema per idroino. Idempotente: rilanciabile per aggiornare il watchdog.
#
#   scp board/*.sh arduino@idroino:/tmp/
#   ssh -t arduino@idroino "sudo /tmp/install-board-fixes.sh"
#
# Non tocca /etc/idro-watchdog.env se esiste già: lì dentro ci sono le credenziali
# Telegram e un rilancio dell'installer non deve cancellarle.
set -eu

[ "$(id -u)" = 0 ] || { echo "serve root: ssh -t arduino@idroino \"sudo $0\""; exit 1; }

SRC=$(dirname "$(readlink -f "$0")")
ENV_FILE=/etc/idro-watchdog.env

echo "→ watchdog impianto (cron ogni 5 min)"
install -m 755 "$SRC/idro-watchdog.sh" /usr/local/sbin/idro-watchdog
cat >/etc/cron.d/idro-watchdog <<'EOF'
# Watchdog impianto — sorgente in <repo>/board/idro-watchdog.sh
*/5 * * * * root /usr/local/sbin/idro-watchdog
EOF
chmod 644 /etc/cron.d/idro-watchdog

if [ -f /tmp/idro-watchdog.env ]; then
	# Credenziali preparate a parte e caricate via scp: così il token non passa dalla
	# riga di comando (finirebbe nella history e nella lista processi).
	echo "→ credenziali Telegram: installo quelle caricate in /tmp"
	install -m 600 /tmp/idro-watchdog.env "$ENV_FILE"
	rm -f /tmp/idro-watchdog.env
elif [ -f "$ENV_FILE" ]; then
	echo "→ credenziali Telegram: $ENV_FILE già presente, lasciato com'è"
else
	echo "→ credenziali Telegram: creo $ENV_FILE da compilare"
	cat >"$ENV_FILE" <<'EOF'
# Notifiche Telegram del watchdog. Finché TG_TOKEN è vuoto il watchdog resta muto
# (fa tutto il resto lo stesso). Per compilarlo:
#   1. su Telegram scrivi a @BotFather, comando /newbot, segui le istruzioni
#   2. BotFather ti dà il token → mettilo in TG_TOKEN
#   3. scrivi un messaggio qualsiasi al tuo bot
#   4. apri https://api.telegram.org/bot<IL_TUO_TOKEN>/getUpdates e copia
#      result[0].message.chat.id → mettilo in TG_CHAT
TG_TOKEN=
TG_CHAT=
EOF
	chmod 600 "$ENV_FILE"
fi

echo "→ retention journal → 200M (era 50M = ~1 giorno di storia)"
if grep -q '^ *#\? *SystemMaxUse=' /etc/systemd/journald.conf; then
	sed -i 's/^ *#\? *SystemMaxUse=.*/SystemMaxUse=200M/' /etc/systemd/journald.conf
else
	sed -i '/^\[Journal\]/a SystemMaxUse=200M' /etc/systemd/journald.conf
fi
systemctl restart systemd-journald

echo "→ silenzio i log info di tailscaled (6k righe/giorno)"
mkdir -p /etc/systemd/system/tailscaled.service.d
cat >/etc/systemd/system/tailscaled.service.d/quiet.conf <<'EOF'
[Service]
LogLevelMax=notice
EOF
systemctl daemon-reload
# ponytail: niente restart di tailscaled, ci taglierebbe la sessione SSH sotto i piedi.
# L'override parte al prossimo riavvio.

echo "→ cron batteria da 1 a 5 minuti"
crontab -u arduino -l 2>/dev/null |
	sed 's|^\* \* \* \* \* \(.*litime_host_read\.py\)|*/5 * * * * \1|' |
	crontab -u arduino -

echo "→ retention InfluxDB → 1 anno (il brick la lascia a 168h: lo storico spariva ogni settimana)"
INFLUX=idroponica-dbstorage-influx-1
RETENTION=8760h
if docker inspect "$INFLUX" >/dev/null 2>&1; then
	TOKEN=$(docker inspect "$INFLUX" --format '{{range .Config.Env}}{{println .}}{{end}}' |
		sed -n 's/^INFLUXDB_ADMIN_TOKEN=//p')
	# Per NOME e non per ID: dopo un flash EDL il bucket viene ricreato con un ID nuovo,
	# e un ID cablato farebbe fallire il fix in silenzio proprio quando serve di più.
	ROW=$(docker exec "$INFLUX" influx bucket list --org arduino --token "$TOKEN" 2>/dev/null |
		awk '$2=="arduinostorage"{print $1, $3}')
	if [ -z "$ROW" ]; then
		echo "  ATTENZIONE: bucket arduinostorage non trovato — retention NON applicata"
	elif [ "${ROW#* }" = "8760h0m0s" ] || [ "${ROW#* }" = "0s" ]; then
		# 0s = infinita. Accorciarla a 1 anno sarebbe la stessa perdita silenziosa
		# di dati che questo blocco esiste per impedire.
		echo "  già a ${ROW#* }, lascio com'è"
	else
		# Non fatale: un fallimento qui non deve abortire l'installer (set -e) all'ultimo passo
		# NB: `bucket update` NON accetta --org (a differenza di `bucket list`):
		# il bucket e' gia' individuato dall'--id.
		if docker exec "$INFLUX" influx bucket update --id "${ROW%% *}" \
			--token "$TOKEN" --retention "$RETENTION" >/dev/null 2>&1; then
			echo "  ${ROW#* } → $RETENTION"
		else
			echo "  ATTENZIONE: update della retention fallito — lo storico continua a scadere a ${ROW#* }"
		fi
	fi
else
	echo "  ATTENZIONE: container $INFLUX assente (app spenta?) — retention NON applicata"
fi

echo "→ contatori seriale: tx e rx devono salire tra le due letture (li usa il watchdog)"
grep -H '' /proc/tty/driver/* | grep 'tx:' | cut -c1-100
sleep 20
grep -H '' /proc/tty/driver/* | grep 'tx:' | cut -c1-100

echo
echo "Installato. Watchdog attivo, prossimo tick entro 5 minuti."
grep -q '^TG_TOKEN=.\+' "$ENV_FILE" || echo "NOTA: $ENV_FILE non ha ancora il token: le notifiche Telegram restano spente."
