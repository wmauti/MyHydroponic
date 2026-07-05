"""
predictive_model.py — Modello predittivo consumi liquidi (Fase 2).

Implementa la sezione E del documento LIQUIDI_DESIGN.md.

Algoritmi (deliberatamente semplici, spiegabili, senza ML pesante):

1. **Consumo medio giornaliero** — somma di `dispense_ml_<bid>` aggregata 1d
   sugli ultimi N giorni, divisa per N. (Già usato da
   `liquids_manager.estimate_autonomy_days`; qui esponiamo la serie completa.)

2. **Regressione lineare semplice**
   y = a + b·x dove x = indice giorno (0..N-1), y = ml/giorno.
   Stima per i prossimi `k` giorni: somma di `a + b·(x_i)` per i in [N..N+k-1].
   Banda di incertezza = ±2σ residui.

3. **Detection anomalia (z-score)**
   z = (consumo_oggi − μ_7d) / σ_7d.
   Se |z| > 2.5 → flag "consumo anomalo" (perdite, sensore guasto…).

4. **Efficacia dose**
   ΔpH (o ΔEC) medio per ml dosato, calcolato dalle coppie
   (dosing_*_before, dosing_*_after) negli ultimi N giorni. Restituisce
   il coefficiente correttivo `k_ph_per_ml` / `k_ec_per_ml` empirico,
   utile a calibrare il guadagno del PID (sezione J Step 2 del doc).

5. **Consumo per litro irrigato**
   ml_per_L_acqua = dispense_totali / L_irrigati
   Usa la measure `tank_irrigated_L` (introdotta in Fase 2).

Non scriviamo nulla nel DB qui — sola lettura. Il caching opzionale
`consumption_forecast_cache` può essere fatto a livello chiamante.
"""

from __future__ import annotations

import datetime
import math
import statistics
from typing import Optional

# Riferimento al TimeSeriesStore (iniettato da main.py)
_db = None


def init(db) -> None:
    """Aggancia il TimeSeriesStore InfluxDB."""
    global _db
    _db = db


# ============================================================================
# Helpers
# ============================================================================

def _ts_to_ms(ts) -> Optional[int]:
    """Normalizza il timestamp ritornato da read_samples in epoch-ms (int).

    Il MockTimeSeriesStore (SIM) ritorna già int ms, ma il TimeSeriesStore
    reale (InfluxDB App Lab) ritorna stringhe ISO-8601 (es. '2025-06-07T..Z').
    Senza questa normalizzazione `int(ts)` sollevava ValueError in produzione,
    rompendo forecast/autonomia/anomalie/efficacia. Ritorna None se non parsabile
    (il campione viene scartato dal chiamante)."""
    if isinstance(ts, bool):
        return None
    if isinstance(ts, (int, float)):
        return int(ts)
    if isinstance(ts, str):
        s = ts.strip()
        if s.isdigit():
            return int(s)
        try:
            return int(datetime.datetime.fromisoformat(
                s.replace("Z", "+00:00")).timestamp() * 1000)
        except ValueError:
            return None
    return None

def _read_daily_sum(measure: str, days: int) -> list:
    """Legge `measure` aggregata in finestre da 1 giorno, somma. Ritorna
    una lista [(ts_ms, value), ...] in ordine crescente, con value > 0 solo."""
    if _db is None:
        return []
    try:
        rows = _db.read_samples(
            measure=measure,
            start_from=f"-{int(days)}d",
            aggr_window="1d",
            aggr_func="sum",
            limit=int(days) + 5,
        ) or []
    except Exception as e:  # noqa: BLE001
        print(f"[FORECAST] read {measure} fail: {e}")
        return []
    out = []
    for s in rows:
        # s = (idx, ts, value)
        if len(s) < 3:
            continue
        ts, val = s[1], s[2]
        if val is None or (isinstance(val, float) and math.isnan(val)):
            continue
        if val < 0:
            continue
        ts_ms = _ts_to_ms(ts)
        if ts_ms is None:
            continue
        out.append((ts_ms, float(val)))
    return out


def _linear_regression(daily_values: list) -> Optional[dict]:
    """Regressione lineare OLS su (x=indice, y=valore).

    Returns dict con a (intercetta), b (slope), sigma (deviazione std residui),
    r2 (coefficiente determinazione). None se < 3 punti."""
    n = len(daily_values)
    if n < 3:
        return None
    xs = list(range(n))
    ys = list(daily_values)
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    num = sum((xs[i] - mean_x) * (ys[i] - mean_y) for i in range(n))
    den = sum((xs[i] - mean_x) ** 2 for i in range(n))
    if den == 0:
        return {"a": mean_y, "b": 0.0, "sigma": 0.0, "r2": 1.0}
    b = num / den
    a = mean_y - b * mean_x
    # Residui
    residuals = [ys[i] - (a + b * xs[i]) for i in range(n)]
    sigma = (sum(r * r for r in residuals) / max(1, n - 2)) ** 0.5
    # R^2
    ss_tot = sum((y - mean_y) ** 2 for y in ys)
    ss_res = sum(r * r for r in residuals)
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 0.0
    return {"a": a, "b": b, "sigma": sigma, "r2": r2}


# ============================================================================
# Pubblico
# ============================================================================

def consumption_series(bottle_id: str, days: int = 30) -> dict:
    """Serie temporale consumi giornalieri + forecast lineare.

    Args:
        bottle_id: "ph_down" | "nutrients"
        days: finestra storica giorni.

    Returns:
        {
          "bottle_id": ...,
          "history": [{"ts": ms, "ml": ...}],
          "avg_ml_per_day": float | None,
          "regression": {"a": ..., "b": ..., "sigma": ..., "r2": ...} | None,
          "forecast": [{"day_offset": i, "ml": expected, "ml_low": ..., "ml_high": ...}],
          "samples": N,
        }
    """
    days = max(2, min(int(days), 365))
    rows = _read_daily_sum(f"dispense_ml_{bottle_id}", days)
    history = [{"ts": ts, "ml": round(ml, 2)} for ts, ml in rows]
    daily_vals = [ml for _, ml in rows]
    out = {
        "bottle_id": bottle_id,
        "history": history,
        "avg_ml_per_day": None,
        "regression": None,
        "forecast": [],
        "samples": len(daily_vals),
    }
    if not daily_vals:
        return out
    out["avg_ml_per_day"] = round(sum(daily_vals) / len(daily_vals), 2)
    reg = _linear_regression(daily_vals)
    if reg is None:
        return out
    out["regression"] = {
        "a": round(reg["a"], 4),
        "b": round(reg["b"], 4),
        "sigma": round(reg["sigma"], 4),
        "r2": round(reg["r2"], 4),
    }
    n = len(daily_vals)
    forecast_days = 7
    forecast = []
    for k in range(1, forecast_days + 1):
        x_i = n - 1 + k
        y = reg["a"] + reg["b"] * x_i
        band = 2.0 * reg["sigma"]
        forecast.append({
            "day_offset": k,
            "ml": round(max(0.0, y), 2),
            "ml_low": round(max(0.0, y - band), 2),
            "ml_high": round(max(0.0, y + band), 2),
        })
    out["forecast"] = forecast
    return out


def estimate_autonomy(bottle_id: str, current_level_ml: float,
                      days_window: int = 7) -> Optional[dict]:
    """Stima giorni residui usando la media mobile + intervallo basato su σ.

    Args:
        bottle_id: id bottiglia.
        current_level_ml: livello attuale (dal liquids_manager).
        days_window: giorni storia.

    Returns:
        dict con days_remaining / days_low / days_high, o None se dati scarsi.
    """
    if current_level_ml is None or current_level_ml <= 0:
        return None
    days_window = max(2, int(days_window))
    rows = _read_daily_sum(f"dispense_ml_{bottle_id}", days_window)
    daily = [ml for _, ml in rows]
    if not daily:
        return None
    avg = sum(daily) / len(daily)
    if avg <= 0:
        return None
    # Banda usando σ campionario (se >1 punto)
    if len(daily) > 1:
        sigma = statistics.pstdev(daily)
    else:
        sigma = 0.0
    days_central = current_level_ml / avg
    avg_low  = max(0.001, avg - 2 * sigma)
    avg_high = max(0.001, avg + 2 * sigma)
    days_low  = current_level_ml / avg_high   # caso "consumo alto" → meno giorni
    days_high = current_level_ml / avg_low
    return {
        "bottle_id": bottle_id,
        "current_level_ml": round(float(current_level_ml), 2),
        "avg_ml_per_day": round(avg, 2),
        "sigma_ml_per_day": round(sigma, 3),
        "days_remaining": round(days_central, 1),
        "days_low": round(days_low, 1),
        "days_high": round(days_high, 1),
        "samples_used": len(daily),
        "window_days": days_window,
    }


def detect_anomaly(bottle_id: str, days_window: int = 7,
                   z_threshold: float = 2.5) -> dict:
    """Detection consumo anomalo (z-score).

    Confronta il consumo dell'ultimo giorno con μ ± σ sulla finestra
    precedente (escluso il giorno corrente per evitare data leak).
    """
    days_window = max(3, int(days_window))
    # Leggiamo days_window+1 giorni: l'ultimo è "oggi", i precedenti la baseline
    rows = _read_daily_sum(f"dispense_ml_{bottle_id}", days_window + 1)
    if len(rows) < 4:
        return {
            "bottle_id": bottle_id,
            "anomaly": False,
            "reason": "dati insufficienti",
            "samples": len(rows),
        }
    today_ml = rows[-1][1]
    baseline = [ml for _, ml in rows[:-1]]
    if not baseline:
        return {"bottle_id": bottle_id, "anomaly": False,
                "reason": "baseline vuota"}
    mu = sum(baseline) / len(baseline)
    sigma = statistics.pstdev(baseline) if len(baseline) > 1 else 0.0
    if sigma == 0:
        return {
            "bottle_id": bottle_id,
            "anomaly": False,
            "today_ml": round(today_ml, 2),
            "mu_baseline": round(mu, 2),
            "sigma_baseline": 0.0,
            "z_score": 0.0,
            "reason": "σ baseline = 0",
        }
    z = (today_ml - mu) / sigma
    anomaly = abs(z) > float(z_threshold)
    return {
        "bottle_id": bottle_id,
        "anomaly": anomaly,
        "today_ml": round(today_ml, 2),
        "mu_baseline": round(mu, 2),
        "sigma_baseline": round(sigma, 2),
        "z_score": round(z, 2),
        "z_threshold": float(z_threshold),
        "direction": "high" if z > 0 else "low",
        "samples": len(rows),
    }


def consumption_per_liter_irrigated(bottle_id: str, days: int = 30) -> dict:
    """ml di concentrato dispensato per litro di acqua irrigata, finestra N gg.

    Richiede la measure `tank_irrigated_L` (volume cumulato in L).
    Se assente, ritorna None nel campo `ml_per_l`.
    """
    days = max(1, min(int(days), 365))
    # Disp totale dal periodo
    rows_disp = _read_daily_sum(f"dispense_ml_{bottle_id}", days)
    total_ml = sum(ml for _, ml in rows_disp)
    rows_irr = _read_daily_sum("tank_irrigated_L", days)
    total_l = sum(v for _, v in rows_irr)
    out = {
        "bottle_id": bottle_id,
        "window_days": days,
        "total_dispensed_ml": round(total_ml, 2),
        "total_irrigated_l": round(total_l, 2),
        "ml_per_l": None,
        "samples_disp": len(rows_disp),
        "samples_irr": len(rows_irr),
    }
    if total_l > 0:
        out["ml_per_l"] = round(total_ml / total_l, 4)
    return out


# ============================================================================
# Efficacia dose (sezione I → /api/liquids/efficacy)
# ============================================================================

def _pair_before_after(measure_before: str, measure_after: str,
                       days: int, aggr_min: int = 2) -> list:
    """Accoppia coppie (before, after) per la stessa serie di dosaggi.

    Riproduce la logica di pairing di `on_dosaggio` (sezione I).
    Ritorna [(ts_before, val_before, val_after), ...]."""
    if _db is None:
        return []
    days = max(1, min(int(days), 365))
    start = f"-{days}d"
    aggr  = f"{aggr_min}m"
    lim = days * 1440 // max(1, aggr_min) + 20
    try:
        rows_b = _db.read_samples(measure=measure_before, start_from=start,
                                  aggr_window=aggr, aggr_func="mean",
                                  limit=lim) or []
        rows_a = _db.read_samples(measure=measure_after, start_from=start,
                                  aggr_window=aggr, aggr_func="mean",
                                  limit=lim) or []
    except Exception as e:  # noqa: BLE001
        print(f"[FORECAST] pair before/after fail: {e}")
        return []
    after_map = {s[1]: s[2] for s in rows_a
                 if s[2] is not None and not (isinstance(s[2], float)
                                              and math.isnan(s[2]))}
    after_ts = sorted(after_map.keys())
    pairs = []
    # Two-pointer O(n) come in _build_dosaggio: entrambe le serie sono in
    # ordine cronologico, l'indice sugli after avanza solo in avanti (prima
    # si riscandiva l'intera lista per ogni before: O(n²)).
    a_idx = 0
    n_after = len(after_ts)
    for s in sorted(rows_b, key=lambda r: r[1]):
        bts, bval = s[1], s[2]
        if bval is None or (isinstance(bval, float) and math.isnan(bval)):
            continue
        while a_idx < n_after and after_ts[a_idx] <= bts:
            a_idx += 1
        if a_idx >= n_after:
            break
        nxt = after_ts[a_idx]
        # Stesso tetto di _build_dosaggio: in un ciclo reale l'after arriva
        # ~DOSING+MIXING dopo il before (minuti). Un gap maggiore = tentativo
        # bloccato (after NaN scartato): salta il before SENZA consumare
        # l'after, che appartiene a un ciclo successivo. Senza tetto, i
        # tentativi a bottiglia vuota inquinavano k_per_ml con cicli fantasma.
        b_ms = _ts_to_ms(bts)
        a_ms = _ts_to_ms(nxt)
        if b_ms is None or a_ms is None or (a_ms - b_ms) > 30 * 60_000:
            continue
        a_idx += 1
        pairs.append((bts, float(bval), float(after_map[nxt])))
    return pairs


def dose_efficacy(bottle_id: str, days: int = 30) -> dict:
    """ΔpH (o ΔEC) per ml dosato — coefficiente correttivo empirico.

    Args:
        bottle_id: "ph_down" o "nutrients".
        days: finestra giorni.

    Returns:
        {
          "bottle_id": ...,
          "samples": N,
          "delta_avg": media ΔpH/ΔEC per ciclo,
          "ml_avg": ml medi dispensati per ciclo,
          "k_per_ml": coefficiente sensore/ml (es. ΔpH per ml),
          "k_per_ml_sigma": deviazione std,
          "cycles": [{"ts": ..., "delta": ..., "ml": ..., "k": ...}, ...]
        }
    """
    if bottle_id == "ph_down":
        measure_b, measure_a = "dosing_ph_before", "dosing_ph_after"
        sign = -1.0   # pH down → ΔpH atteso negativo. Convertiamo a positivo per k.
    elif bottle_id == "nutrients":
        measure_b, measure_a = "dosing_ec_before", "dosing_ec_after"
        sign = +1.0   # EC sale dopo nutrienti → ΔEC positivo
    else:
        return {"bottle_id": bottle_id, "error": "bottiglia non supportata"}

    pairs = _pair_before_after(measure_b, measure_a, days)
    disp_rows = _read_daily_sum(f"dispense_ml_{bottle_id}", days)
    # NB: per associare ml ↔ ciclo si userebbe l'evento per-dose; in mancanza
    # di pairing esatto stimiamo ml/ciclo come media giornaliera ml / cicli/gg.
    # Approssimazione conservativa (sezione K roadmap → coefficienti).
    cycles_per_day_avg = max(1.0, len(pairs) / max(1, days))
    daily_avg_ml = (sum(ml for _, ml in disp_rows) / max(1, len(disp_rows))
                    if disp_rows else 0.0)
    ml_per_cycle_avg = daily_avg_ml / cycles_per_day_avg if cycles_per_day_avg > 0 else 0.0

    cycles = []
    ks = []
    for ts, vb, va in pairs:
        delta = va - vb
        # Per pH down ΔpH è negativo (pH scende). Per nutrienti positivo.
        signed = delta * sign  # sempre positivo se la dose è "efficace"
        if ml_per_cycle_avg > 0:
            k = signed / ml_per_cycle_avg
        else:
            k = None
        cycles.append({
            "ts": ts,
            "before": round(vb, 3),
            "after": round(va, 3),
            "delta": round(delta, 3),
            "ml_est": round(ml_per_cycle_avg, 3),
            "k_per_ml": round(k, 5) if k is not None else None,
        })
        if k is not None and abs(k) < 5:  # filtro outlier crudo
            ks.append(k)

    delta_avg = (sum(c["delta"] for c in cycles) / len(cycles)) if cycles else None
    k_avg = (sum(ks) / len(ks)) if ks else None
    k_sigma = statistics.pstdev(ks) if len(ks) > 1 else 0.0

    return {
        "bottle_id": bottle_id,
        "window_days": days,
        "samples": len(cycles),
        "delta_avg": round(delta_avg, 4) if delta_avg is not None else None,
        "ml_avg": round(ml_per_cycle_avg, 3),
        "k_per_ml": round(k_avg, 5) if k_avg is not None else None,
        "k_per_ml_sigma": round(k_sigma, 5),
        "cycles": cycles[-50:],  # ultime 50 per non sforare payload
    }
