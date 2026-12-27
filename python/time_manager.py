# time_manager.py

import datetime
import socket
import struct
import time
from zoneinfo import ZoneInfo
import requests

tz = ZoneInfo("Europe/Rome")

bridge = None  # inizializzato da init()


def init(shared_bridge):
    """Deve essere chiamato da main.py per condividere lo stesso Bridge."""
    global bridge
    bridge = shared_bridge

# Tra un sync di rete e l'altro l'ora la dà l'RTC: lo scarto tollerato qui è l'errore della
# FSM. Con 5 minuti irrigava 2 minuti prima (27/12/2026). Non meno di qualche secondo: il
# DS1302 conta i secondi interi e la lettura passa dal bridge.
MAX_RTC_DRIFT_SEC = 30
NET_SYNC_INTERVAL_SEC = 10 * 60
RTC_SYNC_INTERVAL_SEC = 60
# Backoff dopo un sync internet fallito: senza questo, OGNI chiamata a
# get_current_time() ritentava l'intera catena bloccante (2 timeout NTP da
# 1.5s + 2s HTTP ≈ 5s) finché la rete non tornava — FSM e API congelate.
NET_RETRY_AFTER_FAIL_SEC = 60

_last_valid_dt: datetime.datetime | None = None
_last_valid_ts: float = 0.0           # time.time() quando _last_valid_dt è stato salvato
_last_net_sync_ts: float = 0.0
_last_net_fail_ts: float = 0.0
_last_rtc_sync_ts: float = 0.0
_rtc_reliable: bool = True  # False se l'RTC ha drift e scrittura fallita
_last_source: str = "none"  # ultima sorgente servita: net | rtc | extrapolated | system


def read_rtc_datetime() -> datetime.datetime | None:
    try:
        y, m, d, hh, mm, ss = bridge.call("rtc_get_datetime")
        y, m, d, hh, mm, ss = map(int, (y, m, d, hh, mm, ss))

        if not (2025 <= y <= 2100 and 1 <= m <= 12 and 1 <= d <= 31
                and 0 <= hh <= 23 and 0 <= mm <= 59 and 0 <= ss <= 59):
            _log_rtc_error_once(f"[RTC] Valori fuori range: {y}-{m}-{d} {hh}:{mm}:{ss}")
            return None

        dt_naive = datetime.datetime(y, m, d, hh, mm, ss)
        return dt_naive.replace(tzinfo=tz)

    except Exception as e:
        _log_rtc_error_once(f"[RTC] Errore lettura DS1302: {e}")
        return None


def write_rtc_datetime(dt: datetime.datetime) -> bool:
    """
    Scrive l'orario sull'RTC DS1302 e verifica il salvataggio.
    Ritorna True se la scrittura è verificata OK, False altrimenti.

    sleep ridotto a 200 ms: la scrittura DS1302 è sincrona via Bridge RPC,
    bridge.call() ritorna solo quando l'MCU ha completato ds1302_write().
    (fix bug #8: sleep(1) bloccava il thread FSM per 1 secondo intero)
    """
    try:
        dt_local = dt.astimezone(tz)
        bridge.call(
            "rtc_set_datetime",
            int(dt_local.year),
            int(dt_local.month),
            int(dt_local.day),
            int(dt_local.hour),
            int(dt_local.minute),
            int(dt_local.second),
        )
        print(f"[RTC] Inviato aggiornamento DS1302 a {dt_local.isoformat()}")

        # Breve attesa per garantire che l'oscillatore DS1302 sia stabile
        time.sleep(0.2)
        rtc_check = read_rtc_datetime()
        if rtc_check:
            delta = abs((rtc_check - dt_local).total_seconds())
            if delta < 5:
                print(f"[RTC] Verifica salvataggio OK — ora modulo: {rtc_check.isoformat()}")
                return True
            else:
                print(f"[RTC] ATTENZIONE: Salvataggio fallito o modulo bloccato. Differenza di {delta:.0f}s.")
                return False
        else:
            print("[RTC] ATTENZIONE: Impossibile rileggere l'RTC per la verifica.")
            return False

    except Exception as e:
        print(f"[RTC] Errore scrittura DS1302: {e}")
        return False


NTP_SERVERS = ("time.cloudflare.com", "pool.ntp.org")
NTP_EPOCH_OFFSET = 2208988800  # secondi tra 1900-01-01 e 1970-01-01


def get_ntp_time(timeout: float = 1.5) -> datetime.datetime | None:
    """
    Richiesta NTP (UDP/123) verso time.cloudflare.com con fallback pool.ntp.org.
    Nessuna dipendenza extra: pacchetto NTP v3 client via socket raw.
    """
    packet = b"\x1b" + 47 * b"\0"  # LI=0, VN=3, Mode=3 (client)
    for server in NTP_SERVERS:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.settimeout(timeout)
                s.sendto(packet, (server, 123))
                data, _ = s.recvfrom(48)
            secs = struct.unpack("!I", data[40:44])[0] - NTP_EPOCH_OFFSET
            frac = struct.unpack("!I", data[44:48])[0] / 2**32
            ts = secs + frac
            return datetime.datetime.fromtimestamp(ts, tz=tz)
        except Exception as e:
            _log_net_error_once(f"[NTP] {server} fallito: {e}")
    return None


def get_worldtime_time() -> datetime.datetime | None:
    """Fallback HTTP: worldtimeapi.org/api/ip restituisce datetime ISO + offset."""
    try:
        r = requests.get("http://worldtimeapi.org/api/ip", timeout=2)
        r.raise_for_status()
        data = r.json()
        return datetime.datetime.fromisoformat(data["datetime"]).astimezone(tz)
    except Exception as e:
        _log_net_error_once(f"[WORLDTIME] Errore: {e}")
        return None


def get_internet_time() -> datetime.datetime | None:
    """Chain: NTP cloudflare → worldtimeapi.org HTTP fallback."""
    dt = get_ntp_time()
    if dt is not None:
        return dt
    return get_worldtime_time()


def get_current_time() -> datetime.datetime:
    global _last_valid_dt, _last_valid_ts, _last_net_sync_ts, _last_net_fail_ts, \
           _last_rtc_sync_ts, _rtc_reliable, _last_source

    now_local = datetime.datetime.now(tz)
    now_ts = time.time()

    # 1) prova sync internet ogni NET_SYNC_INTERVAL_SEC
    #    (ma dopo un fallimento aspetta NET_RETRY_AFTER_FAIL_SEC prima di ritentare:
    #     la catena NTP+HTTP è bloccante fino a ~5s)
    if (now_ts - _last_net_sync_ts > NET_SYNC_INTERVAL_SEC
            and now_ts - _last_net_fail_ts > NET_RETRY_AFTER_FAIL_SEC):
        net_dt = get_internet_time()
        if net_dt is not None:
            _last_net_sync_ts = now_ts
            _last_valid_dt = net_dt
            _last_valid_ts = now_ts

            # sync RTC se serve
            rtc_dt = read_rtc_datetime()
            if rtc_dt is not None:
                delta = abs((net_dt - rtc_dt).total_seconds())
                if delta > MAX_RTC_DRIFT_SEC:
                    print(f"[TIME] Drift RTC {delta:.0f}s → aggiorno DS1302")
                    # write_rtc_datetime() verifica internamente e ritorna True/False
                    # (fix bug #7: rimossa doppia lettura RTC ridondante)
                    if write_rtc_datetime(net_dt):
                        _rtc_reliable = True
                        print("[TIME] RTC aggiornato con successo, lo considero affidabile")
                    else:
                        _rtc_reliable = False
                        print("[TIME] RTC NON aggiornato → lo ignoro fino al prossimo sync internet")
                else:
                    _rtc_reliable = True  # RTC allineato, è affidabile
            else:
                # Log only once or rarely for broken RTC
                _log_rtc_error_once("[TIME] RTC non leggibile, imposto ora internet")
                _rtc_reliable = False
                write_rtc_datetime(net_dt)

            _last_source = "net"
            return net_dt
        else:
            _last_net_fail_ts = now_ts
            _log_net_error_once("[NETTIME] Sync fallito")

    # 2) Sync RTC se serve (ogni RTC_SYNC_INTERVAL_SEC) — solo se RTC è affidabile
    if _rtc_reliable and (_last_valid_dt is None or (now_ts - _last_rtc_sync_ts > RTC_SYNC_INTERVAL_SEC)):
        rtc_dt = read_rtc_datetime()
        if rtc_dt is not None:
            _last_valid_dt = rtc_dt
            _last_valid_ts = now_ts
            _last_rtc_sync_ts = now_ts
            _last_source = "rtc"
            return rtc_dt

    # 3) fallback: ultima valida + tempo trascorso
    if _last_valid_dt is not None:
        elapsed = now_ts - _last_valid_ts
        _last_source = "extrapolated"
        return _last_valid_dt + datetime.timedelta(seconds=elapsed)

    # 4) fallback finale: system time
    _log_fallback_once("[TIME] Nessuna sorgente affidabile → uso system time")
    _last_source = "system"
    return now_local


def get_cached_time() -> datetime.datetime:
    """
    Ora corrente SENZA alcun I/O (niente rete, niente RPC verso l'MCU):
    ultima sorgente valida + tempo trascorso, altrimenti system time.
    Da usare negli handler HTTP (es. /api/system_status) dove un sync
    bloccante congelerebbe la risposta per secondi.
    """
    if _last_valid_dt is not None:
        return _last_valid_dt + datetime.timedelta(seconds=time.time() - _last_valid_ts)
    return datetime.datetime.now(tz)


def debug_status() -> dict:
    """Stato interno per /api/debug/time (solo lettura, nessun side effect)."""
    now_ts = time.time()
    return {
        "rtc_reliable": _rtc_reliable,
        "last_source": _last_source,
        "last_valid_dt": _last_valid_dt.isoformat() if _last_valid_dt else None,
        "last_valid_age_sec": round(now_ts - _last_valid_ts) if _last_valid_dt else None,
        "last_net_sync_age_sec": round(now_ts - _last_net_sync_ts) if _last_net_sync_ts else None,
        "last_net_fail_age_sec": round(now_ts - _last_net_fail_ts) if _last_net_fail_ts else None,
        "net_sync_interval_sec": NET_SYNC_INTERVAL_SEC,
        "net_retry_after_fail_sec": NET_RETRY_AFTER_FAIL_SEC,
    }

# Simple rate-limiting for errors
_last_rtc_err_time = 0
_last_net_err_time = 0
_last_fallback_msg = ""
_last_fallback_time = 0

def _log_rtc_error_once(msg: str):
    global _last_rtc_err_time
    # Print max once every 10 minutes
    if time.time() - _last_rtc_err_time > 600:
        print(msg)
        _last_rtc_err_time = time.time()

def _log_net_error_once(msg: str):
    global _last_net_err_time
    if time.time() - _last_net_err_time > 600:
        print(msg)
        _last_net_err_time = time.time()

def _log_fallback_once(msg: str):
    global _last_fallback_msg, _last_fallback_time
    # Print if message changed significantly or time passed
    if msg != _last_fallback_msg or (time.time() - _last_fallback_time > 600):
        print(msg)
        _last_fallback_msg = msg
        _last_fallback_time = time.time()