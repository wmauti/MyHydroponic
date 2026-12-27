"""
sim/tsstore.py — MockTimeSeriesStore
Sostituto SQLite di TimeSeriesStore (InfluxDB App Lab).
Interfaccia identica: write_sample() / read_samples().
I dati vengono salvati in data/sim_tsdata.db nella root del progetto.
"""
import os
import sqlite3
import threading
import time


def _parse_start_ms(start_from: str) -> int:
    """Converte '-7d', '-2h', '-30m' in timestamp epoch ms di inizio finestra."""
    now_ms = int(time.time() * 1000)
    s = start_from.lstrip("-").strip()
    if s.endswith("d"):
        return now_ms - int(s[:-1]) * 86_400_000
    elif s.endswith("h"):
        return now_ms - int(s[:-1]) * 3_600_000
    elif s.endswith("m"):
        return now_ms - int(s[:-1]) * 60_000
    return now_ms - 7 * 86_400_000  # default 7 giorni


def _parse_bucket_ms(aggr_window: str) -> int:
    """Converte '5m', '1h', '2m', '1s' in millisecondi per bucket di aggregazione."""
    s = aggr_window.strip()
    if s.endswith("ms"):
        return max(1, int(s[:-2]))
    elif s.endswith("s"):
        return int(s[:-1]) * 1_000
    elif s.endswith("m"):
        return int(s[:-1]) * 60_000
    elif s.endswith("h"):
        return int(s[:-1]) * 3_600_000
    elif s.endswith("d"):
        return int(s[:-1]) * 86_400_000
    return 60_000  # default 1 minuto


class MockTimeSeriesStore:
    """
    Sostituto di arduino.app_bricks.dbstorage_tsstore.TimeSeriesStore.
    Persiste su SQLite; thread-safe tramite lock + check_same_thread=False.

    Formato di ritorno di read_samples: lista di tuple (0, ts_ms, value)
    dove l'indice 0 è un placeholder ignorato da main.py (compatibile con
    il formato reale di TimeSeriesStore).
    """

    def __init__(self, retention_days: int = 7):  # firma del brick; SQLite non scade
        # Percorso preferito: <root>/data/sim_tsdata.db
        _here = os.path.dirname(os.path.abspath(__file__))
        _root = os.path.dirname(os.path.dirname(_here))
        _preferred = os.path.join(_root, "data", "sim_tsdata.db")

        self._lock = threading.Lock()
        self._conn = self._open_db(_preferred)
        # SIM_DB_DOWN_FOR_SEC: come il brick con InfluxDB fermo all'avvio, dà errore
        # finché qualcuno non richiama start() a database tornato su.
        _down = float(os.environ.get("SIM_DB_DOWN_FOR_SEC", "0"))
        self._up_at = time.time() + _down
        self._up = _down <= 0

    def start(self):
        if time.time() < self._up_at:
            raise RuntimeError("Error connecting to InfluxDB (SIM)")
        self._up = True

    def _open_db(self, preferred_path: str) -> sqlite3.Connection:
        """
        Tenta di aprire SQLite in preferred_path; se fallisce per problemi
        di filesystem (FUSE, permessi, file corrotto) usa /tmp come fallback,
        e infine :memory: come ultima risorsa.
        """
        candidates = [preferred_path, "/tmp/sim_tsdata.db", ":memory:"]
        for path in candidates:
            try:
                if path != ":memory:":
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                conn = sqlite3.connect(path, check_same_thread=False)
                # MEMORY journal: evita file -journal/-wal su filesystem non-standard
                conn.execute("PRAGMA journal_mode=MEMORY")
                conn.execute("PRAGMA synchronous=OFF")
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS samples ("
                    "  measure TEXT    NOT NULL,"
                    "  ts_ms   INTEGER NOT NULL,"
                    "  value   REAL"
                    ")"
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_mt ON samples (measure, ts_ms)"
                )
                conn.commit()
                label = path if path != ":memory:" else "RAM (in-memory, non persistente)"
                print(f"[SIM][DB] SQLite aperto: {label}")
                return conn
            except Exception as e:
                print(f"[SIM][DB] {path} non disponibile ({e}), provo fallback...")
        raise RuntimeError("[SIM][DB] Impossibile aprire SQLite in nessuna location")

    def write_sample(self, measure: str, value, ts_ms: int):
        if not self._up:
            raise RuntimeError("Error writing sample to InfluxDB (SIM)")
        try:
            v = float(value) if value is not None else None
            with self._lock:
                self._conn.execute(
                    "INSERT INTO samples (measure, ts_ms, value) VALUES (?, ?, ?)",
                    (measure, int(ts_ms), v),
                )
                self._conn.commit()
        except Exception as e:
            print(f"[SIM][DB] write_sample fail ({measure}): {e}")

    def read_samples(
        self,
        measure: str,
        start_from: str = "-7d",
        aggr_window: str = "5m",
        aggr_func: str = "mean",
        limit: int = 500,
    ):
        """
        Legge campioni aggregati per bucket temporale.
        Ritorna lista di tuple (0, ts_ms_centro_bucket, valore_aggregato).
        """
        if not self._up:
            raise RuntimeError("Error reading samples from InfluxDB (SIM)")
        _AGG = {
            "mean": "AVG(value)",
            "max":  "MAX(value)",
            "min":  "MIN(value)",
            "sum":  "SUM(value)",
        }
        # Come il brick vero, che rifiuta il resto con un'eccezione: un mock che
        # accettava "last" ha lasciato passare in SIM un export rotto sulla board.
        if aggr_func not in _AGG:
            raise ValueError(f"Invalid aggregation function: {aggr_func}. "
                             f"Must be one of 'mean', 'max', 'min' or 'sum'.")
        try:
            start_ms  = _parse_start_ms(start_from)
            bucket_ms = _parse_bucket_ms(aggr_window)
            agg_expr = _AGG[aggr_func]

            sql = f"""
                SELECT
                    0,
                    (ts_ms / ?) * ? + ? / 2   AS bucket_ts,
                    {agg_expr}
                FROM samples
                WHERE measure = ? AND ts_ms >= ?
                GROUP BY ts_ms / ?
                ORDER BY bucket_ts
                LIMIT ?
            """
            with self._lock:
                cur = self._conn.execute(
                    sql,
                    (bucket_ms, bucket_ms, bucket_ms,
                     measure, start_ms,
                     bucket_ms, limit),
                )
                return cur.fetchall()
        except Exception as e:
            print(f"[SIM][DB] read_samples fail ({measure}): {e}")
            return []
