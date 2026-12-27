"""
sim/bridge.py — MockBridge (reactive)
Simula il Bridge RPC verso l'MCU Arduino (arduino.app_utils.Bridge).
Usato quando SIM_MODE=1: produce dati sensoriali realistici con deriva
sinusoidale + rumore gaussiano, e stampa a console ogni comando attuatore.

NOVITA': modello fisico semplificato della vasca (≈20L). I sensori reagiscono
ai dosaggi di nutrienti/acido, all'irrigazione (diluizione) e alla deriva
naturale (assorbimento vegetale / perdita CO2).
"""
import math
import os
import random
import time


class MockBridge:
    """Sostituto di arduino.app_utils.Bridge senza hardware reale."""

    # ── parametri della vasca simulata ──────────────────────────────────
    TANK_VOLUME_L = 20.0          # volume vasca in litri
    PUMP_FLOW_ML_PER_SEC = 30.0 / 60.0   # 30 ml/min

    # effetto chimico per 1 ml dosato in 20 L
    NUTRIENT_EC_BOOST_PER_ML = 0.006     # mS/cm  per ml
    NUTRIENT_PH_DROP_PER_ML  = 0.001     # pH     per ml (lieve acidità)
    PH_DOWN_DROP_PER_ML      = 0.040     # pH     per ml

    # deriva naturale (pH sale per consumo vegetale / CO2; EC scende)
    NATURAL_PH_RISE_PER_HOUR = 0.08      # pH/h
    NATURAL_EC_DROP_PER_HOUR = 0.02      # mS/cm/h

    # irrigazione: diluizione con acqua di rubinetto
    IRRIGATION_REPLACE_RATIO = 0.25      # 25% acqua nuova per ciclo irrigazione
    TAP_PH = 7.0
    TAP_EC = 0.2

    def __init__(self):
        self._t0 = time.time()

        # stato chimico della vasca (valori "veri" prima del rumore)
        self._tank_ph = float(os.environ.get("SIM_PH", 5.15))
        self._tank_ec = 0.70

        # stato attuatori
        self._nutrients_on = False
        self._ph_down_on = False
        self._irrigation_on = False
        self._refill_on = False
        self._last_update = time.time()

        # livello vasca simulato: distanza (cm) dalla superficie misurata
        # dall'ultrasuoni. Pieno ≈ 8 cm, vuoto ≈ 30 cm. Parte appena sopra "pieno".
        # SIM_LEVEL_CM parte da un livello scelto (>=28 → galleggiante LOW) e
        # SIM_REFILL_BROKEN=1 finge una valvola che non porta acqua: servono a
        # esercitare il rabbocco a impulsi senza aspettare l'evaporazione.
        self._level_cm = float(os.environ.get("SIM_LEVEL_CM", 12.0))
        self._refill_broken = os.environ.get("SIM_REFILL_BROKEN") == "1"
        # Supervisore MCU (6a voce di get_sensor_data): SIM_CUTOFF_MASK (bit = ordine
        # ACT_* dello sketch, 0x80 = failsafe) scatta UNA volta dopo SIM_CUTOFF_AT_SEC, non
        # alla lettura di avvio: così la UI aperta la vede. Si ripete fino a cut_ack.
        self._cutoff_mask = int(os.environ.get("SIM_CUTOFF_MASK", "0"), 0)
        self._cut = 0
        self._cutoff_at = self._t0 + float(os.environ.get("SIM_CUTOFF_AT_SEC", 60))
        # Bridge a metà: da SIM_BRIDGE_MUTE_AT_SEC, per SIM_BRIDGE_MUTE_FOR_SEC, le letture
        # vanno in timeout ma i comandi arrivano ancora (risposte perse).
        _mute_at = os.environ.get("SIM_BRIDGE_MUTE_AT_SEC")
        self._mute_from = self._t0 + float(_mute_at) if _mute_at else None
        self._mute_for = float(os.environ.get("SIM_BRIDGE_MUTE_FOR_SEC", 60))

        # SIM_LOST_REPLY="ph_down_on:2,refill_off:1": quelle RPC vengono ESEGUITE, ma le
        # prime n risposte si perdono (timeout), come sulla board col bridge in crisi.
        self._lost = {k: int(n) for k, n in (x.split(":") for x in
                      os.environ.get("SIM_LOST_REPLY", "").split(",") if x)}

    # ── modello fisico ──────────────────────────────────────────────────
    def _update_physics(self):
        """Aggiorna pH ed EC in base al tempo trascorso, dosaggi attivi
e deriva naturale. Chiamato automaticamente da ogni RPC."""
        now = time.time()
        dt = now - self._last_update
        if dt <= 0:
            return
        self._last_update = now

        # 1) effetto continuo dosaggio (se pompe attive)
        if self._nutrients_on:
            ml = dt * self.PUMP_FLOW_ML_PER_SEC
            self._tank_ec += ml * self.NUTRIENT_EC_BOOST_PER_ML
            self._tank_ph -= ml * self.NUTRIENT_PH_DROP_PER_ML

        if self._ph_down_on:
            ml = dt * self.PUMP_FLOW_ML_PER_SEC
            self._tank_ph -= ml * self.PH_DOWN_DROP_PER_ML

        # 2) deriva naturale
        self._tank_ph += (self.NATURAL_PH_RISE_PER_HOUR / 3600.0) * dt
        # EC non scende sotto 0.05 (acqua pura residua)
        self._tank_ec = max(
            0.05,
            self._tank_ec - (self.NATURAL_EC_DROP_PER_HOUR / 3600.0) * dt,
        )

        # 2.b) livello vasca (distanza ultrasuoni): refill abbassa la distanza
        # (acqua sale), irrigazione + evaporazione la alzano (acqua scende).
        if self._refill_on and not self._refill_broken:
            self._level_cm -= 0.5 * dt          # ~0.5 cm/s → riempie in ~45 s
        if self._irrigation_on:
            self._level_cm += 0.03 * dt         # leggero calo durante l'irrigazione
        self._level_cm += (0.5 / 3600.0) * dt   # evaporazione naturale ~0.5 cm/h
        self._level_cm = max(6.0, min(32.0, self._level_cm))

        # 3) irrigazione = diluizione continua
        if self._irrigation_on:
            # assumiamo 180s di irrigazione totale per sostituire 25%
            replace_per_sec = self.IRRIGATION_REPLACE_RATIO / 180.0
            r = replace_per_sec * dt
            r = min(r, 1.0)
            self._tank_ph = self._tank_ph * (1 - r) + self.TAP_PH * r
            self._tank_ec = self._tank_ec * (1 - r) + self.TAP_EC * r

    def _fmt_state(self):
        return f"[tank: pH={self._tank_ph:.2f} EC={self._tank_ec:.3f}]"

    # ── RPC entry point ─────────────────────────────────────────────────
    def call(self, name, *args, timeout=10):
        out = self._call(name, *args)
        if self._lost.get(name, 0) > 0:
            self._lost[name] -= 1
            time.sleep(timeout)
            raise TimeoutError(f"Request '{name}' timed out after {timeout}s")
        return out

    def _call(self, name, *args):
        # evoluzione fisica ad ogni interazione (anche tra letture sensori)
        self._update_physics()

        # ── Sensori ──────────────────────────────────────────────────────
        if name == "get_sensor_data":
            if self._mute_from and 0 <= time.time() - self._mute_from < self._mute_for:
                raise TimeoutError("Request 'get_sensor_data' timed out after 10s")
            elapsed = time.time() - self._t0

            # pH → mV: approssimazione DFRobot (1500mV @ pH 7, ~170 mV/pH)
            ph_mv = (
                1500.0 + (7.0 - self._tank_ph) * 170.0 + random.gauss(0, 5)
            )
            # EC → V: lineare 0V = 0mS/cm, 2.5V = 1.5mS/cm  =>  V = EC/0.6
            ec_v = self._tank_ec / 0.6 + random.gauss(0, 0.010)
            # Temperatura: variazione diurna su 2h
            temp_c = 22.8 + 1.8 * math.sin(elapsed / 7200) + random.gauss(0, 0.08)
            # Galleggiante = safety coarse: LOW solo quando la vasca è quasi vuota
            float_ok = 0.0 if self._level_cm >= 28.0 else 1.0
            # Ultrasuoni: distanza in cm + piccolo rumore di misura
            level_cm = self._level_cm + random.gauss(0, 0.15)

            if self._cutoff_mask and time.time() >= self._cutoff_at:
                self._cut, self._cutoff_mask = self._cutoff_mask, 0
                for bit, attr in ((0, "_ph_down_on"), (1, "_nutrients_on"),
                                  (3, "_irrigation_on"), (4, "_refill_on")):
                    if self._cut & (1 << bit):
                        setattr(self, attr, False)

            return [temp_c, ec_v, ph_mv, float_ok, round(level_cm, 1), float(self._cut)]

        elif name == "cut_ack":
            self._cut &= ~args[0]
            return None

        # ── RTC ──────────────────────────────────────────────────────────
        elif name == "rtc_get_datetime":
            now = time.localtime()
            return [now.tm_year, now.tm_mon, now.tm_mday,
                    now.tm_hour, now.tm_min, now.tm_sec]

        elif name == "rtc_set_datetime":
            if len(args) >= 6:
                y, mo, d, h, mi, s = args[:6]
                print(
                    f"[SIM][RTC] set → {y:04d}-{mo:02d}-{d:02d} "
                    f"{h:02d}:{mi:02d}:{s:02d}"
                )
            return None

        # ── Attuatori (con stato tank visibile) ──────────────────────────
        elif name == "nutrients_on":
            self._nutrients_on = True
            print(f"[SIM][ACT] {name}()  {self._fmt_state()}")
            return None

        elif name == "nutrients_off":
            self._nutrients_on = False
            print(f"[SIM][ACT] {name}()  {self._fmt_state()}")
            return None

        elif name == "ph_down_on":
            self._ph_down_on = True
            print(f"[SIM][ACT] {name}()  {self._fmt_state()}")
            return None

        elif name == "ph_down_off":
            self._ph_down_on = False
            print(f"[SIM][ACT] {name}()  {self._fmt_state()}")
            return None

        elif name == "start_irrigation":
            self._irrigation_on = True
            print(f"[SIM][ACT] {name}()  {self._fmt_state()}")
            return None

        elif name == "stop_irrigation":
            self._irrigation_on = False
            print(f"[SIM][ACT] {name}()  {self._fmt_state()}")
            return None

        elif name == "refill_on":
            self._refill_on = True
            print(f"[SIM][ACT] {name}()  [level: {self._level_cm:.1f} cm]")
            return None

        elif name == "refill_off":
            self._refill_on = False
            print(f"[SIM][ACT] {name}()  [level: {self._level_cm:.1f} cm]")
            return None

        elif name in (
            "start_recirculation",
            "stop_recirculation",
        ):
            print(f"[SIM][ACT] {name}()")
            return None

        # ── OLED ─────────────────────────────────────────────────────────
        elif name == "oled_set_state":
            _LABELS = {
                0: "IDLE", 1: "IRRIGATING", 2: "DOSING", 3: "MIXING",
                4: "RECIRCULATING", 5: "REFILLING", 6: "ERROR", 7: "DRAINING",
            }
            code = args[0] if args else "?"
            print(f"[SIM][OLED] state → {_LABELS.get(code, code)}")
            return None

        elif name == "oled_msg1":
            print(f"[SIM][OLED] msg1: {args[0] if args else ''}")
            return None

        elif name == "oled_msg2":
            print(f"[SIM][OLED] msg2: {args[0] if args else ''}")
            return None

        elif name == "oled_push_sensors":
            vals = args[0] if args else []
            if len(vals) >= 4:
                print(
                    f"[SIM][OLED] T={vals[0]:.1f}°C  pH={vals[1]:.2f}  "
                    f"EC={vals[2]:.0f}µS  lvl={'OK' if vals[3] >= 0.5 else 'LOW'}"
                )
            return None

        # ── Fallback ─────────────────────────────────────────────────────
        else:
            print(f"[SIM][BRIDGE] call non gestita: {name}({args}) → None")
            return None
