"""
pid_controller.py — Controllo PID dosaggio pH/EC (Fase 2).

Implementa due loop PID indipendenti (pH e EC) come descritto nella
sezione F del documento LIQUIDI_DESIGN.md. Il modulo è interamente lato
MPU (Python) — il microcontrollore continua a esporre soltanto le RPC
di accensione/spegnimento pompe esistenti.

Caratteristiche
---------------
- Formula PID discreta classica con anti-windup back-calculation.
- Deadband attorno al setpoint per evitare oscillazioni vicino al target.
- Hard cap per ciclo (DOSE_MAX_PER_CYCLE_ML) e somma rolling per ora
  (DOSE_MAX_PER_HOUR_ML) come safety net (sezione G #8 e #9).
- Lockout dopo `MAX_LOCKOUT` cicli rumorosi consecutivi → segnala FSM ERROR.
- Lockout dopo `MAX_INEFFECTIVE_CYCLES` correzioni "inutili" (errore non
  diminuisce o cambia segno in modo anomalo) — supervisor sezione G #11/#12.
- Modalità **dry-run** (`pid_enabled = False`): il PID calcola tutto
  (errore, output, durata pompa, allarmi, forecast effettivi) ma non
  attiva fisicamente la pompa. Default di sicurezza finché l'utente
  non ha calibrato volumetricamente le due pompe.

Il PID NON sostituisce il loop FSM esistente: viene CHIAMATO dalla FSM
quando `state == DOSING` e (se `pid_enabled`) prende il posto di
`start_dosing()`/`DOSING_SEC` fisso.

Persistenza: configurazione su `pid_config.json` (auto-creato al primo
avvio con i default consigliati nel design doc).
"""

from __future__ import annotations

import copy
import json
import math
import os
import threading
import time
from collections import deque
from typing import Optional


# ============================================================================
# Default config (vedi tabella sezione F del design doc)
# ============================================================================

DEFAULT_PID_CONFIG = {
    # SAFETY MASTER SWITCH — PID in dry-run finché l'utente non ha
    # eseguito la calibrazione volumetrica delle pompe.
    "pid_enabled": False,
    # Setpoint = media dei threshold min/max (calcolato a runtime da CFG)
    "ph": {
        "kp": 1.5,                           # ml per unità di errore
        "ki": 0.05,                          # ml per unità di errore per ciclo (vedi compute)
        "kd": 0.0,
        "deadband": 0.10,                    # |e| < 0.10 → no dose
        "dose_max_per_cycle_ml": 3.0,        # hard cap per dose
        "dose_max_per_hour_ml": 9.0,         # hard cap rolling 1h
        "dose_min_sec": 1,                   # clamp tempo pompa
        "dose_max_sec": 30,                  # safety hard cap secondi
        "min_improvement": 0.03,             # |e| deve calare almeno così per dirsi efficace
    },
    "ec": {
        "kp": 8.0,
        "ki": 0.30,
        "kd": 0.0,
        "deadband": 0.05,                    # mS/cm
        "dose_max_per_cycle_ml": 8.0,
        "dose_max_per_hour_ml": 24.0,
        "dose_min_sec": 1,
        "dose_max_sec": 30,
        "min_improvement": 0.02,             # mS/cm
    },
    # Guard rumore sensore (sezione F → Fallback sensore instabile)
    "sensor_noise_max_ph": 0.15,             # σ_3letture max accettabile
    "sensor_noise_max_ec": 0.05,
    "max_lockout_noisy": 5,                  # cicli consecutivi → ERROR
    "max_ineffective_cycles": 3,             # correzioni inefficaci consecutive
    # Soglia protezione dry-run: rifiuta la pompa se la bottiglia è sotto questi ml
    # (prima cablata in main.py come DRY_RUN_PROTECT_ML).
    "dry_run_protect_ml": 50.0,
    # Durate lockout (s): prima cablate in compute()/check_effectiveness().
    "lockout_noisy_sec": 1800,               # dopo troppi cicli rumorosi
    "lockout_ineffective_sec": 3600,         # dopo troppi cicli inefficaci
    # Modalità super-conservativa per il primo uso (override automatico se True)
    "ultra_conservative": True,              # divide kp/ki per 2, dimezza dose max
    "version": 1,
}


# Limiti dei parametri per-loop accettati da update_config (default: >= 0).
_LOOP_LIMITS = {"dose_min_sec": (1, 120), "dose_max_sec": (1, 120)}

# Dopo questa pausa senza calcoli PID l'integrale riparte da zero: una sequenza
# di correzioni sono cicli consecutivi (cooldown 15 min), un buco di ore è un
# episodio nuovo — irrigazioni e rabbocchi hanno cambiato la soluzione.
INTEGRAL_STALE_SEC = 2 * 3600


# ============================================================================
# Stato interno (per-loop)
# ============================================================================

class _PIDLoop:
    """Stato runtime di un singolo loop PID (pH oppure EC)."""

    __slots__ = (
        "name", "integral", "last_error", "last_ts",
        "last_u_ml", "last_dose_ts", "hourly_doses",
        "noisy_count", "ineffective_count", "lockout_until_ts",
        "last_sigma", "pending_integral",
    )

    def __init__(self, name: str):
        self.name = name
        self.integral = 0.0
        # Integrale calcolato dall'ultimo compute(): diventa `integral` solo se
        # la dose parte davvero (commit_integral). Vedi compute().
        self.pending_integral: Optional[float] = None
        self.last_error: Optional[float] = None
        self.last_ts: Optional[float] = None
        self.last_u_ml: Optional[float] = None
        self.last_dose_ts: Optional[float] = None
        # Rolling window 1h: deque di (ts_sec, ml_dispensed)
        self.hourly_doses: deque = deque()
        self.noisy_count = 0
        self.ineffective_count = 0
        self.lockout_until_ts: Optional[float] = None
        self.last_sigma: Optional[float] = None

    def reset(self) -> None:
        """Reset integratore + memoria errore (chiamare quando PID viene
        ri-abilitato dopo lungo stop, come specificato in sezione L)."""
        self.integral = 0.0
        self.pending_integral = None
        self.last_error = None
        self.last_ts = None

    def hourly_sum_ml(self, now_sec: float) -> float:
        """Somma rolling ml dispensati nell'ultima ora."""
        cutoff = now_sec - 3600.0
        while self.hourly_doses and self.hourly_doses[0][0] < cutoff:
            self.hourly_doses.popleft()
        return sum(d[1] for d in self.hourly_doses)

    def record_dose(self, now_sec: float, ml: float) -> None:
        self.hourly_doses.append((now_sec, float(ml)))
        self.last_dose_ts = now_sec
        self.last_u_ml = float(ml)

    def snapshot(self) -> dict:
        now = time.time()
        return {
            "name": self.name,
            "integral": round(self.integral, 4),
            "last_error": self.last_error,
            "last_u_ml": self.last_u_ml,
            "hourly_dispensed_ml": round(self.hourly_sum_ml(now), 3),
            "noisy_count": self.noisy_count,
            "ineffective_count": self.ineffective_count,
            "lockout_until_ts": self.lockout_until_ts,
            "in_lockout": (self.lockout_until_ts is not None
                           and now < self.lockout_until_ts),
            "last_sigma": self.last_sigma,
        }


# ============================================================================
# Modulo singleton
# ============================================================================

_lock = threading.RLock()
_cfg: dict = copy.deepcopy(DEFAULT_PID_CONFIG)
_path: Optional[str] = None
_ph_loop = _PIDLoop("ph")
_ec_loop = _PIDLoop("ec")

# Setpoint correnti (dipendono dalle soglie del config principale → settati dal main)
_setpoints = {"ph": 6.0, "ec": 1.5}


# ============================================================================
# Persistenza
# ============================================================================

def _deep_merge(base, override):
    out = copy.deepcopy(base)
    if not isinstance(override, dict):
        return out
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def _save_unlocked() -> None:
    if _path is None:
        return
    tmp = _path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(_cfg, f, indent=2)
    os.replace(tmp, _path)


def init(path: str = "pid_config.json",
         ph_setpoint: float = 6.0,
         ec_setpoint: float = 1.5) -> dict:
    """Carica config da disco (o crea default). Imposta setpoint correnti.

    `pid_enabled` resta False finché non viene esplicitamente settato a True
    dall'API `/api/pid/config`. Questo è il dry-run di sicurezza richiesto.
    """
    global _cfg, _path
    with _lock:
        _path = path
        if not os.path.exists(path):
            print(f"[PID] {path} non esiste, creo con default (dry-run)")
            _cfg = copy.deepcopy(DEFAULT_PID_CONFIG)
            try:
                _save_unlocked()
            except (PermissionError, OSError) as e:
                print(f"[PID] impossibile creare {path} ({e}), uso default in-memory")
        else:
            try:
                with open(path, "r") as f:
                    loaded = json.load(f)
                _cfg = _deep_merge(DEFAULT_PID_CONFIG, loaded)
            except (json.JSONDecodeError, ValueError, OSError) as e:
                print(f"[PID] {path} corrotto ({e}), uso default in-memory")
                _cfg = copy.deepcopy(DEFAULT_PID_CONFIG)
        _setpoints["ph"] = float(ph_setpoint)
        _setpoints["ec"] = float(ec_setpoint)
        # All'avvio resetta integratori (lezione L del design doc)
        _ph_loop.reset()
        _ec_loop.reset()
        return copy.deepcopy(_cfg)


def update_setpoints(ph_min: float, ph_max: float,
                     ec_min: float, ec_max: float) -> None:
    """Aggiorna setpoint come media min/max (chiamato quando UI cambia soglie)."""
    with _lock:
        _setpoints["ph"] = (float(ph_min) + float(ph_max)) / 2.0
        _setpoints["ec"] = (float(ec_min) + float(ec_max)) / 2.0


def update_config(fields: dict) -> dict:
    """Aggiorna parametri PID (Kp/Ki/Kd, deadband, dose max, abilitazione…).

    Body atteso, schema flessibile:
      {
        "pid_enabled": true|false,
        "ph": {"kp": ..., "ki": ..., "kd": ..., "deadband": ..., "dose_max_per_cycle_ml": ...},
        "ec": {...},
        "ultra_conservative": true|false,
        "max_lockout_noisy": 5
      }
    """
    if not isinstance(fields, dict):
        return copy.deepcopy(_cfg)
    with _lock:
        # Whitelist top-level
        for k in ("pid_enabled", "ultra_conservative",
                  "sensor_noise_max_ph", "sensor_noise_max_ec",
                  "max_lockout_noisy", "max_ineffective_cycles",
                  "dry_run_protect_ml",
                  "lockout_noisy_sec", "lockout_ineffective_sec"):
            if k in fields:
                if k in ("pid_enabled", "ultra_conservative"):
                    _cfg[k] = bool(fields[k])
                else:
                    try:
                        v = type(_cfg[k])(fields[k])
                    except (TypeError, ValueError):
                        continue
                    # Negativi rifiutati: dry_run_protect_ml < 0 spegneva la
                    # protezione bottiglia vuota, max_* = 0 il supervisor.
                    if v >= (1 if k.startswith("max_") else 0):
                        _cfg[k] = v
        for loop_name in ("ph", "ec"):
            patch = fields.get(loop_name)
            if not isinstance(patch, dict):
                continue
            for k, v in patch.items():
                if k not in _cfg[loop_name]:
                    continue
                try:
                    v = type(_cfg[loop_name][k])(v)
                except (TypeError, ValueError):
                    continue
                # kp/ki negativi invertono il controllo; dose_*_sec fuori
                # [1, 120] toglieva il tetto di sicurezza (stesso limite di dosing_sec).
                lo, hi = _LOOP_LIMITS.get(k, (0, float("inf")))
                if math.isfinite(v) and v >= lo:
                    _cfg[loop_name][k] = type(v)(min(v, hi))
            p = _cfg[loop_name]
            p["dose_min_sec"] = min(p["dose_min_sec"], p["dose_max_sec"])
        # Se PID viene riabilitato → reset integratori (sezione L)
        if fields.get("pid_enabled") is True:
            _ph_loop.reset()
            _ec_loop.reset()
            _ph_loop.lockout_until_ts = None
            _ec_loop.lockout_until_ts = None
        # NB: la config è già applicata in memoria sopra. Se la scrittura su
        # disco fallisce ri-solleviamo: il chiamante (on_pid_config) deve
        # segnalarlo alla UI invece di mentire con "ok".
        try:
            _save_unlocked()
        except (PermissionError, OSError) as e:
            print(f"[PID] persist fail: {e}")
            raise
        return copy.deepcopy(_cfg)


def get_config() -> dict:
    with _lock:
        return copy.deepcopy(_cfg)


def is_enabled() -> bool:
    """True se il PID può attivare fisicamente le pompe.

    Returns False finché l'utente non ha esplicitamente abilitato il PID
    dall'API /api/pid/config (dry-run di sicurezza)."""
    with _lock:
        return bool(_cfg.get("pid_enabled", False))


def get_dry_run_protect_ml() -> float:
    """Soglia (ml) sotto la quale la pompa viene bloccata (bottiglia quasi vuota).
    Letta live dalla config PID così l'aggiornamento da UI ha effetto immediato."""
    with _lock:
        return float(_cfg.get("dry_run_protect_ml", 50.0))


# ============================================================================
# Effective parameters (con override "ultra_conservative")
# ============================================================================

def _effective_params(loop_name: str) -> dict:
    """Parametri effettivi del loop, applicando l'override ultra_conservative
    (kp/ki dimezzati, dose max dimezzato — modalità super-prudente per il
    primo uso, evita overshoot prima che il sistema sia ben calibrato)."""
    base = copy.deepcopy(_cfg[loop_name])
    if _cfg.get("ultra_conservative", True):
        base["kp"] = base["kp"] * 0.5
        base["ki"] = base["ki"] * 0.5
        base["dose_max_per_cycle_ml"] = base["dose_max_per_cycle_ml"] * 0.5
    return base


# ============================================================================
# Computation core
# ============================================================================

def _select_loop(kind: str):
    return _ph_loop if kind == "ph" else _ec_loop


def _compute_error(kind: str, measured: float) -> float:
    """Errore con segno coerente con "u positivo = aumenta dose pompa".

    pH: setpoint = 6.0, leggo 7.0 → e = +1 → dose pH down positiva
        (e_pH = pH_misurato - setpoint, sezione F del doc)
    EC: setpoint = 1.5, leggo 1.0 → e = +0.5 → dose nutrienti positiva
        (e_EC = setpoint - EC_misurato)"""
    sp = _setpoints[kind]
    if kind == "ph":
        return float(measured) - sp
    return sp - float(measured)


def compute(kind: str, measured: float,
            sigma: Optional[float] = None,
            now_sec: Optional[float] = None) -> dict:
    """Esegue un tick PID per il loop richiesto.

    Args:
        kind: "ph" oppure "ec".
        measured: valore corrente del sensore (pH unità oppure EC mS/cm).
        sigma: deviazione standard delle ultime N letture (per guard rumore).
               Se None, salta il check rumore.
        now_sec: time.time() iniettabile per test; default time.time().

    Returns:
        Dict serializzabile con:
          - allow_dose (bool): la FSM dovrebbe attivare la pompa?
          - reason (str): motivo se !allow_dose
          - u_ml (float): output PID grezzo in ml (anche se in dry-run)
          - dose_ml (float): output dopo clip + safety hourly + ultra_cons
          - duration_sec (int): durata pompa corrispondente (su pump_flow)
          - error (float), integral (float), in_deadband (bool)
          - lockout (bool), noisy (bool), ineffective (bool)
          - dry_run (bool): se pid_enabled è False
          - in_lockout (bool): se siamo dentro la finestra di lockout
    """
    if kind not in ("ph", "ec"):
        raise ValueError("kind deve essere 'ph' o 'ec'")
    if now_sec is None:
        now_sec = time.time()

    out: dict = {
        "kind": kind,
        "measured": float(measured),
        "setpoint": _setpoints[kind],
        "allow_dose": False,
        "reason": "",
        "u_ml": 0.0,
        "dose_ml": 0.0,
        "duration_sec": 0,
        "error": 0.0,
        "integral": 0.0,
        "in_deadband": False,
        "noisy": False,
        "ineffective": False,
        "lockout": False,
        "in_lockout": False,
        "dry_run": False,
        "hourly_dispensed_ml": 0.0,
        "ts": now_sec,
    }

    with _lock:
        params = _effective_params(kind)
        loop = _select_loop(kind)
        cfg_snapshot = copy.deepcopy(_cfg)

    out["dry_run"] = not cfg_snapshot["pid_enabled"]

    # read_PH() ritorna NaN con calibrazione degenere: senza questo guard il NaN
    # entrava nell'integratore (NaN per sempre) e il loop smetteva di dosare
    # in silenzio fino al riavvio.
    if not math.isfinite(out["measured"]):
        out["reason"] = "lettura sensore non valida"
        return out

    # Lockout attivo? blocca preventivamente
    if loop.lockout_until_ts is not None and now_sec < loop.lockout_until_ts:
        out["in_lockout"] = True
        out["reason"] = "lockout attivo"
        return out
    if loop.lockout_until_ts is not None and now_sec >= loop.lockout_until_ts:
        loop.lockout_until_ts = None

    # Guard rumore sensore (sezione F → Fallback sensore instabile)
    noise_max = (cfg_snapshot["sensor_noise_max_ph"] if kind == "ph"
                 else cfg_snapshot["sensor_noise_max_ec"])
    if sigma is not None:
        loop.last_sigma = float(sigma)
        if sigma > noise_max:
            loop.noisy_count += 1
            out["noisy"] = True
            out["reason"] = f"sensore rumoroso (σ={sigma:.3f} > {noise_max:.3f})"
            if loop.noisy_count >= cfg_snapshot["max_lockout_noisy"]:
                # Lockout (durata da config), segnala ERROR al chiamante
                loop.lockout_until_ts = now_sec + float(cfg_snapshot.get("lockout_noisy_sec", 1800))
                out["lockout"] = True
                out["reason"] = (f"LOCKOUT: {loop.noisy_count} letture rumorose "
                                 f"consecutive (max={cfg_snapshot['max_lockout_noisy']})")
            return out
        else:
            loop.noisy_count = 0  # reset count se segnale tornato pulito

    # Calcolo errore + deadband
    error = _compute_error(kind, measured)
    out["error"] = round(error, 4)
    deadband = float(params["deadband"])

    # Episodio vecchio: la memoria integrale/derivativa non descrive più la vasca.
    if loop.last_ts is not None and now_sec - loop.last_ts > INTEGRAL_STALE_SEC:
        loop.integral = 0.0
        loop.last_error = None
    loop.pending_integral = None

    if abs(error) < deadband:
        out["in_deadband"] = True
        out["reason"] = f"|e|={abs(error):.3f} < deadband={deadband:.3f}"
        loop.last_error = error
        loop.last_ts = now_sec
        # Obiettivo raggiunto: azzera l'integrale (con una sola pompa per loop
        # non c'è un'uscita "di mantenimento" da tenere: residuo = windup) e
        # il contatore inefficaci.
        loop.integral = 0.0
        loop.ineffective_count = 0
        return out

    # Controllo segno: il PID corregge solo nella direzione "utile"
    # (acido down se pH alto, nutrienti se EC basso). Errore di segno contrario
    # → non possiamo correggerlo con queste due pompe (no pH-up, no EC-down).
    if error <= 0:
        out["reason"] = ("errore di segno opposto: nessuna pompa adatta "
                         "(serve pH-up o diluizione EC)")
        loop.last_error = error
        loop.last_ts = now_sec
        loop.integral = 0.0   # overshoot: l'integrale spingerebbe ancora nella direzione sbagliata
        return out

    # PID discreto, un passo = un ciclo di dosaggio (Δt = 1). Prima Δt erano i
    # SECONDI dall'ultimo tick: con tick a 15 min–ore di distanza e·Δt valeva
    # centinaia, l'uscita saturava al secondo tick e l'anti-windup congelava
    # l'integrale lì per sempre — il termine I non contribuiva in modo sensato.
    # Ora Ki è "ml per unità di errore per ciclo inefficace".
    #
    # L'integrale avanza solo se la dose parte davvero (commit_integral): compute()
    # gira anche in dry-run, per il loop messo in coda e per quello non scelto,
    # e ogni chiamata lo avrebbe fatto crescere senza alcuna dose.
    provisional_integral = loop.integral + error
    p_term = params["kp"] * error
    i_term = params["ki"] * provisional_integral
    d_term = 0.0
    if params["kd"] > 0 and loop.last_error is not None:
        d_term = params["kd"] * (error - loop.last_error)
    u_pre = p_term + i_term + d_term
    out["u_ml"] = round(u_pre, 4)

    # Hard cap per ciclo + dose minima
    dose_max_cycle = float(params["dose_max_per_cycle_ml"])
    dose_max_hour  = float(params["dose_max_per_hour_ml"])
    dose_min_sec   = int(params["dose_min_sec"])
    dose_max_sec   = int(params["dose_max_sec"])

    u_clipped = max(0.0, min(u_pre, dose_max_cycle))

    # Cap rolling 1h: non superare residuo orario
    hourly_used = loop.hourly_sum_ml(now_sec)
    hourly_residual = max(0.0, dose_max_hour - hourly_used)
    u_final = min(u_clipped, hourly_residual)

    out["hourly_dispensed_ml"] = round(hourly_used, 3)

    # Anti-windup: se l'output è stato saturato, congela l'integratore
    # (back-calculation: rimuove l'incremento di errore che ha portato sat.)
    saturated = (u_clipped < u_pre) or (u_final < u_clipped)
    loop.pending_integral = loop.integral if saturated else provisional_integral

    out["integral"] = round(loop.pending_integral, 4)

    # Aggiorna memoria errore (per termine D al prossimo tick)
    loop.last_error = error
    loop.last_ts = now_sec

    # Se hourly cap esaurito → no dose
    if u_final <= 0:
        out["reason"] = (f"hourly cap raggiunto: usato {hourly_used:.2f} ml / "
                         f"max {dose_max_hour:.2f} ml/h")
        return out

    # Converti in tempo pompa (richiede portata calibrata letta dal liquids_manager).
    # NB: la conversione finale ml → sec viene fatta dal chiamante che ha
    # accesso al pump_flow_ml_min specifico della bottiglia. Qui mettiamo il
    # default 30 ml/min come placeholder — il chiamante (main.py) può sovrascrivere.
    # Per comodità della UI, calcoliamo comunque un duration_sec preliminare
    # usando pump_flow=30 ml/min — il chiamante deve passare il flow reale via
    # apply_pump_flow().
    placeholder_flow_ml_min = 30.0
    t_on = u_final / placeholder_flow_ml_min * 60.0
    t_on = max(dose_min_sec, min(round(t_on), dose_max_sec))

    out["dose_ml"] = round(u_final, 4)
    out["duration_sec"] = int(t_on)
    out["allow_dose"] = True
    out["reason"] = "ok"

    # IMPORTANTE: in dry-run il chiamante NON deve attivare la pompa, ma
    # deve comunque chiamare register_executed_dose() solo se ha attivato
    # davvero. Quindi qui non incrementiamo hourly_doses.
    return out


def apply_pump_flow(result: dict, pump_flow_ml_min: float) -> dict:
    """Ricalcola duration_sec usando la portata pompa reale della bottiglia.

    Da chiamare dopo compute() per ottenere la durata effettiva."""
    if not result.get("allow_dose") or pump_flow_ml_min <= 0:
        return result
    dose_ml = float(result["dose_ml"])
    kind = result["kind"]
    with _lock:
        params = _effective_params(kind)
    t_on = dose_ml / float(pump_flow_ml_min) * 60.0
    t_on = max(int(params["dose_min_sec"]),
               min(round(t_on), int(params["dose_max_sec"])))
    result["duration_sec"] = int(t_on)
    result["pump_flow_ml_min"] = float(pump_flow_ml_min)
    # Arrotondamento/clamp dei secondi cambiano i ml che escono davvero: il cap
    # orario va contato su quelli (0.2 ml chiesti → 1 s minimo → 0.5 ml a 30 ml/min).
    result["dose_ml"] = round(t_on * float(pump_flow_ml_min) / 60.0, 4)
    return result


def commit_integral(kind: str) -> None:
    """Chiamato quando la pompa decisa dal PID parte davvero: l'integrale
    calcolato da compute() diventa lo stato del loop (vedi compute)."""
    loop = _select_loop(kind)
    with _lock:
        if loop.pending_integral is not None:
            loop.integral = loop.pending_integral
            loop.pending_integral = None


def register_executed_dose(kind: str, dose_ml: float,
                           now_sec: Optional[float] = None) -> None:
    """Chiamato dalla FSM DOPO che ha attivato fisicamente la pompa.

    Aggiorna rolling window per il cap orario. NON chiamare in dry-run."""
    if now_sec is None:
        now_sec = time.time()
    loop = _select_loop(kind)
    with _lock:
        loop.record_dose(now_sec, dose_ml)


def check_effectiveness(kind: str, error_before: float,
                        error_after: float) -> dict:
    """Supervisor sezione G #11/#12: dopo un ciclo dose+mixing, verifica che
    l'errore sia diminuito. Se peggiora o cambia segno in modo anomalo,
    incrementa il contatore "ineffective"; oltre soglia → lockout.

    Returns dict con flag `ineffective`, `sign_changed`, `lockout`.
    """
    out = {
        "kind": kind,
        "error_before": float(error_before),
        "error_after": float(error_after),
        "ineffective": False,
        "sign_changed": False,
        "lockout": False,
    }
    loop = _select_loop(kind)
    with _lock:
        max_ineff = int(_cfg["max_ineffective_cycles"])
        lockout_sec = float(_cfg.get("lockout_ineffective_sec", 3600))
        min_impr = float(_cfg[kind].get("min_improvement", 0.0))
        deadband = float(_cfg[kind]["deadband"])
    # Inefficace se |e| non cala almeno di min_improvement (e non è entrato in
    # deadband). Col solo "non peggiorato", a pompa che non fa nulla il rumore
    # dava un falso successo ~1 ciclo su 2 e azzerava il contatore: ~14 cicli
    # (~4.5 h) prima del lockout invece di max_ineffective_cycles.
    if abs(error_before) - abs(error_after) < min_impr and abs(error_after) >= deadband:
        loop.ineffective_count += 1
        out["ineffective"] = True
        # Cambio segno = sintomo di overshoot grave
        if (error_before > 0) != (error_after > 0) and abs(error_after) > 0.05:
            out["sign_changed"] = True
        if loop.ineffective_count >= max_ineff:
            loop.lockout_until_ts = time.time() + lockout_sec
            out["lockout"] = True
    else:
        loop.ineffective_count = 0  # successo → resetta
    return out


def is_in_lockout(kind: str) -> bool:
    """True se il loop è in lockout per cicli inefficaci/rumorosi.

    compute() lo verifica già al suo interno, ma il dosaggio a soglia classica
    non passa da compute(): serve a start_dosing() per rispettare lo stesso
    lockout invece di continuare a dosare al buio.
    """
    loop = _select_loop(kind)
    return (loop.lockout_until_ts is not None
            and time.time() < loop.lockout_until_ts)


# ============================================================================
# Snapshot per UI (/api/pid/status)
# ============================================================================

def status_snapshot() -> dict:
    """Snapshot completo per la UI: stato + parametri + ultimo output."""
    with _lock:
        return {
            "enabled": bool(_cfg["pid_enabled"]),
            "dry_run": not _cfg["pid_enabled"],
            "ultra_conservative": bool(_cfg.get("ultra_conservative", True)),
            "setpoints": copy.deepcopy(_setpoints),
            "ph": {
                "params": _effective_params("ph"),
                "raw_params": copy.deepcopy(_cfg["ph"]),
                "state": _ph_loop.snapshot(),
            },
            "ec": {
                "params": _effective_params("ec"),
                "raw_params": copy.deepcopy(_cfg["ec"]),
                "state": _ec_loop.snapshot(),
            },
            "max_lockout_noisy": _cfg["max_lockout_noisy"],
            "max_ineffective_cycles": _cfg["max_ineffective_cycles"],
        }


def force_reset_lockouts() -> None:
    """API di emergenza: pulisce lockout su entrambi i loop."""
    with _lock:
        _ph_loop.lockout_until_ts = None
        _ph_loop.noisy_count = 0
        _ph_loop.ineffective_count = 0
        _ec_loop.lockout_until_ts = None
        _ec_loop.noisy_count = 0
        _ec_loop.ineffective_count = 0


def _demo():
    """Self-check: `python3 pid_controller.py`. Integrale per ciclo, commit solo
    su dose reale, reset su deadband/pausa lunga, guard NaN, ml reali dopo il
    clamp dei secondi, limiti di update_config."""
    import tempfile
    init(os.path.join(tempfile.mkdtemp(), "pid.json"), ph_setpoint=6.0, ec_setpoint=1.5)
    update_config({"pid_enabled": True, "ultra_conservative": False,
                   "ph": {"kp": 1.0, "ki": 0.5, "deadband": 0.1,
                          "dose_max_per_cycle_ml": 10, "dose_max_per_hour_ml": 100}})
    t0 = 1_000_000.0
    assert abs(compute("ph", 6.5, now_sec=t0)["u_ml"] - 0.75) < 1e-9          # 1*0.5 + 0.5*0.5
    assert abs(compute("ph", 6.5, now_sec=t0 + 900)["u_ml"] - 0.75) < 1e-9    # niente commit
    commit_integral("ph")
    assert abs(compute("ph", 6.5, now_sec=t0 + 1800)["u_ml"] - 1.0) < 1e-9    # 0.5 + 0.5*1.0
    commit_integral("ph")
    assert compute("ph", 6.05, now_sec=t0 + 2700)["in_deadband"] and _ph_loop.integral == 0.0
    _ph_loop.integral = 3.0
    assert abs(compute("ph", 6.5, now_sec=t0 + 2700 + 3 * 3600)["u_ml"] - 0.75) < 1e-9  # >2h
    assert not compute("ph", float("nan"), now_sec=t0 + 20000)["allow_dose"]
    r = apply_pump_flow(compute("ph", 6.2, now_sec=t0 + 20100), 30.0)          # 0.3 ml → 1 s
    assert r["duration_sec"] == 1 and abs(r["dose_ml"] - 0.5) < 1e-9
    update_config({"ph": {"kp": -1, "dose_max_sec": 999}})
    assert get_config()["ph"]["kp"] == 1.0 and get_config()["ph"]["dose_max_sec"] == 120
    # Efficacia: un calo sotto min_improvement (0.03) è rumore, non successo
    assert check_effectiveness("ph", 0.5, 0.49)["ineffective"] and _ph_loop.ineffective_count == 1
    assert not check_effectiveness("ph", 0.5, 0.40)["ineffective"] and _ph_loop.ineffective_count == 0
    assert not check_effectiveness("ph", 0.12, 0.09)["ineffective"]           # entrato in deadband
    assert check_effectiveness("ph", 0.3, -0.4)["sign_changed"]               # overshoot
    print("pid_controller self-check OK")


if __name__ == "__main__":
    _demo()
