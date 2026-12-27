#include <Arduino_RouterBridge.h>

// Log su Monitor: 0 in produzione. Senza un client monitor collegato ogni
// print è un RPC (mon/connected) che aspetta la risposta senza timeout:
// get_sensor_data ne faceva ~22 per heartbeat (un float = una write per cifra),
// e se il seriale si impianta il thread resta fermo lì. Serial è un alias di
// Monitor: usarlo non cambia nulla. Definite prima di oled_display.h, che le usa.
#ifndef MCU_LOG
#  define MCU_LOG 0
#endif
#define LOG(...)   do { if (MCU_LOG) Monitor.print(__VA_ARGS__); } while (0)
#define LOGLN(...) do { if (MCU_LOG) Monitor.println(__VA_ARGS__); } while (0)

// Display guasto: con 0 lo sketch non tocca mai il bus I2C, anche a OLED collegato.
// Prova dal 02/11/2026 sui blocchi del bridge: col display perso il recupero I2C girava
// fino a una volta al minuto dentro le callback RPC e ogni 5 min in loop(), lo stesso
// thread che serve gli RPC. Rimettere 1 con un display funzionante.
#ifndef OLED_ENABLED
#  define OLED_ENABLED 0
#endif

// Contatto del galleggiante quando il livello è OK: 0 = aperto (cavo staccato = "OK", pompe a
// secco), 1 = chiuso (cavo staccato = livello basso). Cambiarlo solo insieme al contatto vero:
// se non corrispondono, vasca vuota si legge "OK" e vasca piena fa aprire il rabbocco.
#ifndef FLOAT_CLOSED_IS_OK
#  define FLOAT_CLOSED_IS_OK 0
#endif

#include <array>
#include <Wire.h>
#include "oled_display.h" // driver OLED SSD1306 128x64 I2C locale
#include "ds1302.h"       // mini driver RTC DS1302 (3-wire)
#include "ntc_temp.h"     // NTC 10k: lookup, EMA, media mobile
#include "ultrasonic_level.h" // sensore livello UART SEAFRONT (D0/D1, non bloccante)
// NOTA: watchdog hardware (IWDG) non disponibile: il build Zephyr della UNO Q
// non include un driver watchdog. L'unica protezione lato MCU è il supervisore
// attuatori qui sotto (workqueue di sistema).

bool lcdReady = false;

// =============================================================
// FAILSAFE WATCHDOG (MCU → attuatori)
// Le pompe/valvola sono active-LOW: se il processo Python (MPU) muore o si
// blocca mentre una pompa è accesa, il pin resta LOW e la pompa continua a
// girare → rischio allagamento / sovradosaggio acido. Python chiama
// get_sensor_data ad ogni ciclo della FSM (ogni `interval`, ora limitato a
// max 120s lato Python): è l'heartbeat, e SOLO lei lo rinnova (gli altri RPC
// no). Senza heartbeat per FAILSAFE_TIMEOUT_MS il supervisore spegne tutti gli
// attuatori (lo stato "spento" è quello sicuro); quando Python torna a
// rispondere sarà la sua FSM a riaccendere ciò che serve.
#ifndef FAILSAFE_TIMEOUT_MS
#  define FAILSAFE_TIMEOUT_MS 180000UL   // 180s > max sensor interval Python (120s)
#endif
// volatile: scritte dal thread che serve gli RPC, lette dal supervisore.
static volatile uint32_t _lastHeartbeatMs = 0;
static volatile bool     _heartbeatSeen   = false;  // armato solo dopo la 1a RPC da Python
static volatile bool     _failsafeTripped = false;

// =============================================================
// CONFIGURAZIONE HARDWARE
// =============================================================

namespace Config
{
  namespace Pins
  {
    const uint8_t SENSOR_TEMP = A2;
    const uint8_t SENSOR_PH = A0;
    const uint8_t SENSOR_EC = A1;
    const uint8_t SENSOR_FLOAT = 13;

    const uint8_t PUMP_PH_DOWN = 9;
    const uint8_t PUMP_NUTRIENTS = 5;
    const uint8_t PUMP_RECIRCULATION = 7;
    const uint8_t PUMP_IRRIGATION = 8;
    const uint8_t VALVE_REFILL = 6;
  }

  namespace Params
  {
    const float VOLTAGE_REFERENCE = 3.3f;
    const uint16_t ADC_MAX = 16383; // 14 bit
  }
}

// =============================================================
// OLED - INIT E CALLBACK BRIDGE
// =============================================================

void oledInit()
{
  if (OLED_ENABLED && oled_begin())
  {
    lcdReady = true;
    LOGLN("OLED OK (0x3C)");
  }
  else
  {
    lcdReady = false;
    LOGLN("[OLED] Init ERRORE: nessun dispositivo SSD1306 trovato.");
  }
}

static void oledEnsureReady(const char *ctx)
{
  if (lcdReady || !OLED_ENABLED)
    return;
  // Rate-limit: il re-init completo (recovery I2C + 2x begin con timeout HAL)
  // può bloccare per centinaia di ms DENTRO la callback RPC. Con l'OLED guasto
  // e lcd_show_status() chiamato ad ogni ciclo FSM, senza limite ogni RPC
  // pagava il costo dell'init fallito, degradando tutto il bridge.
  // Max un tentativo al minuto; il recovery di fondo resta in loop() (5 min).
  static uint32_t _lastReinitMs = 0;
  uint32_t now = millis();
  if (_lastReinitMs != 0 && (now - _lastReinitMs) < 60000UL)
    return;
  _lastReinitMs = now;
  LOG("[OLED] Non pronto, reinit (");
  LOG(ctx);
  LOGLN(")");
  oledInit();
}

// Aggiorna zona STATO (callback Bridge: "oled_set_state")
void oledShowState(int code)
{
  oledEnsureReady("state");
  if (lcdReady)
    oled_update_state(code);
}

// Riga 1 zona messaggi (callback Bridge: "oled_msg1")
void oledShowMsg1(String text)
{
  oledEnsureReady("msg1");
  if (lcdReady)
    oled_show_msg1(text);
}

// Riga 2 zona messaggi (callback Bridge: "oled_msg2")
void oledShowMsg2(String text)
{
  oledEnsureReady("msg2");
  if (lcdReady)
    oled_show_msg2(text);
}

// Riceve da Python i valori sensori GIÀ convertiti e li invia all'OLED
// array[0]: temp_c | array[1]: ph | array[2]: ec_us | array[3]: 1.0=OK 0.0=LOW
void oledPushSensors(std::array<float, 4> data)
{
  if (lcdReady)
    oled_update_sensors(data[0], data[1], data[2], data[3] >= 0.5f);
}

// =============================================================
// RTC - CALLBACK
// =============================================================

std::array<int32_t, 6> rtc_get_datetime()
{
  DS1302_Time t = ds1302_read();
  return {(int32_t)t.year, (int32_t)t.month, (int32_t)t.day,
          (int32_t)t.hour, (int32_t)t.minute, (int32_t)t.second};
}

void rtc_set_datetime(int32_t year, int32_t month, int32_t day,
                      int32_t hour, int32_t minute, int32_t second)
{
  if (year < 2000 || year > 2099)
  {
    LOG(F("[RTC] year fuori range: "));
    LOGLN(year);
    return;
  }
  if (month < 1 || month > 12)
  {
    LOG(F("[RTC] month fuori range: "));
    LOGLN(month);
    return;
  }
  if (day < 1 || day > 31)
  {
    LOG(F("[RTC] day fuori range: "));
    LOGLN(day);
    return;
  }
  if (hour < 0 || hour > 23)
  {
    LOG(F("[RTC] hour fuori range: "));
    LOGLN(hour);
    return;
  }
  if (minute < 0 || minute > 59)
  {
    LOG(F("[RTC] minute fuori range: "));
    LOGLN(minute);
    return;
  }
  if (second < 0 || second > 59)
  {
    LOG(F("[RTC] second fuori range: "));
    LOGLN(second);
    return;
  }

  LOG(F("[RTC] set: "));
  LOG(year);
  LOG('-');
  LOG(month);
  LOG('-');
  LOG(day);
  LOG(' ');
  LOG(hour);
  LOG(':');
  LOG(minute);
  LOG(':');
  LOGLN(second);

  DS1302_Time t = {(uint16_t)year, (uint8_t)month, (uint8_t)day,
                   (uint8_t)hour, (uint8_t)minute, (uint8_t)second};
  ds1302_write(t);
}

// =============================================================
// POMPE / VALVOLA - CALLBACK
// =============================================================

// Ogni scrittura sui pin degli attuatori passa da actuatorSet(): così `on` e
// `sinceMs` sono sempre veri e il supervisore sa cosa è acceso e da quanto.
// maxOnMs: tetto di accensione CONTINUA, sopra i massimi che Python valida
// (dose 120 s; irrigazione, ricircolo/mixing, impulso e budget rabbocco 1800 s).
// L'heartbeat dice che Python è vivo, non che la pompa debba essere accesa: un
// OFF perso (RPC fallita, stop manuale non riuscito) la lasciava girare.
struct Actuator
{
  uint8_t pin;
  uint32_t maxOnMs;
  volatile bool on;
  volatile uint32_t sinceMs;
};
enum { ACT_PH_DOWN, ACT_NUTRIENTS, ACT_RECIRC, ACT_IRRIGATION, ACT_REFILL, ACT_COUNT };
static Actuator _act[ACT_COUNT] = {
    {Config::Pins::PUMP_PH_DOWN, 130000UL, false, 0},
    {Config::Pins::PUMP_NUTRIENTS, 130000UL, false, 0},
    {Config::Pins::PUMP_RECIRCULATION, 1900000UL, false, 0},
    {Config::Pins::PUMP_IRRIGATION, 1900000UL, false, 0},
    {Config::Pins::VALVE_REFILL, 1900000UL, false, 0},
};
static volatile uint8_t _capTrippedMask = 0; // bit i: attuatore i spento per tempo max (lo consuma loop())
// Stessi interventi per Python (6a voce di get_sensor_data). Maschera separata:
// loop() azzera la sua ogni ~5 ms, Python legge ogni ≤120 s e non vedrebbe nulla.
// La azzera solo cut_ack, non la lettura: con la risposta persa il taglio spariva.
// bit i = attuatore i spento dal supervisore; CUT_FAILSAFE_BIT = causa heartbeat
// perso (senza: tempo max di accensione).
#define CUT_FAILSAFE_BIT 0x80u
static volatile uint8_t _cutRpcMask = 0;

// Ordine voluto, il supervisore può interrompere a metà: ON scrive il pin e POI
// segna `on` (al peggio viene visto al tick dopo), OFF scrive il pin e poi
// azzera. Un ON ripetuto mentre è già acceso non riparte da zero.
static void actuatorSet(uint8_t i, bool on)
{
  Actuator &a = _act[i];
  digitalWrite(a.pin, on ? LOW : HIGH); // active-LOW
  if (!on)
    a.on = false;
  else if (!a.on)
  {
    a.sinceMs = millis();
    a.on = true;
  }
}

// Supervisore: gira ogni 1 s sulla workqueue di sistema. Prima il failsafe
// stava in loop(), che può restare fermo per sempre in un print su Monitor o in
// un RPC servito dal thread principale: l'unico watchdog spariva proprio quando
// serviva. La workqueue ha priorità cooperativa (-1, CPU singola): prelaziona il
// thread principale e quello del bridge, quindi gira anche con loop() bloccato.
// Qui SOLO digitalWrite e flag — niente Monitor/I2C/bridge, che bloccherebbero
// tutto il sistema; il report lo fa loop(). Niente latch: a ogni tick si
// rivaluta, quindi un ON arrivato senza heartbeat viene rispento.
static struct k_work_delayable _supervisorWork;

static void supervisorTick(struct k_work *)
{
  uint32_t now = millis();
  bool hbLost = _heartbeatSeen && (now - _lastHeartbeatMs > FAILSAFE_TIMEOUT_MS);
  if (hbLost)
    _failsafeTripped = true;
  for (uint8_t i = 0; i < ACT_COUNT; i++)
  {
    if (_act[i].on && (hbLost || now - _act[i].sinceMs > _act[i].maxOnMs))
    {
      actuatorSet(i, false);
      _cutRpcMask |= (1u << i) | (hbLost ? CUT_FAILSAFE_BIT : 0u);
      if (!hbLost)
        _capTrippedMask |= (1u << i);
    }
  }
  k_work_schedule(&_supervisorWork, K_MSEC(1000));
}

void startIrrigation()
{
  actuatorSet(ACT_IRRIGATION, true);
  LOGLN("Irrigation ON");
}
void stopIrrigation()
{
  actuatorSet(ACT_IRRIGATION, false);
  LOGLN("Irrigation OFF");
}
void phDownOn()
{
  actuatorSet(ACT_PH_DOWN, true);
  LOGLN("pH-down ON");
}
void phDownOff()
{
  actuatorSet(ACT_PH_DOWN, false);
  LOGLN("pH-down OFF");
}
void nutrientsOn()
{
  actuatorSet(ACT_NUTRIENTS, true);
  LOGLN("Nutrients ON");
}
void nutrientsOff()
{
  actuatorSet(ACT_NUTRIENTS, false);
  LOGLN("Nutrients OFF");
}
void recirculationOn()
{
  actuatorSet(ACT_RECIRC, true);
  LOGLN("Recirc ON");
}
void recirculationOff()
{
  actuatorSet(ACT_RECIRC, false);
  LOGLN("Recirc OFF");
}
void refillValveOn()
{
  actuatorSet(ACT_REFILL, true);
  LOGLN("Refill ON");
}
void refillValveOff()
{
  actuatorSet(ACT_REFILL, false);
  LOGLN("Refill OFF");
}

// =============================================================
// SENSORI - CALLBACK
// =============================================================

// Debounce hardware float switch con hysteresis: 10 letture x 500 µs = 5 ms totali.
// Transizioni richiedono 8/10 campioni concordi → rigetta burst EMI su cavi lunghi.
// Stato iniziale OK (vaso pieno).
// (fix bug #10: ridotto da 5000 µs a 500 µs per minimizzare il blocco del loop MCU,
//  da 50 ms totali a 5 ms totali — sufficiente per debounce meccanico del galleggiante)
static bool _readFloatDebounced()
{
  static bool lastState = true;
  uint8_t ok_count = 0;
  for (uint8_t i = 0; i < 10; i++)
  {
    if (digitalRead(Config::Pins::SENSOR_FLOAT) == (FLOAT_CLOSED_IS_OK ? LOW : HIGH))
      ok_count++;
    delayMicroseconds(500);
  }
  if (lastState && ok_count <= 2)
  {
    lastState = false; // OK→basso: servono ≥8/10 letture basse
  }
  else if (!lastState && ok_count >= 8)
  {
    lastState = true; // basso→OK: servono ≥8/10 letture OK
  }
  return lastState;
}

// Media di 16 letture ADC: stesso valore, meno rumore (il PID scarta le letture rumorose).
static float _readVolts(uint8_t pin)
{
  uint32_t sum = 0;
  for (uint8_t i = 0; i < 16; i++)
    sum += analogRead(pin);
  return sum / 16.0f * (Config::Params::VOLTAGE_REFERENCE / (float)Config::Params::ADC_MAX);
}

// array[0]: temp_c | array[1]: EC raw V | array[2]: pH raw mV
// array[3]: 1.0=galleggiante OK 0.0=LOW | array[4]: distanza ultrasuoni cm (-1.0 se non valida)
// array[5]: attuatori spenti dal supervisore e non ancora confermati da Python con
//           cut_ack (_cutRpcMask; bit = ordine ACT_*, 0x80 = per heartbeat perso)
std::array<float, 6> get_sensor_data()
{
  // Heartbeat failsafe: Python è vivo e sta interrogando i sensori.
  _lastHeartbeatMs = millis();
  _heartbeatSeen   = true;
  _failsafeTripped = false; // il report del ripristino lo fa loop()

  float temp_c = ntc_getAverage();
  bool rawFloat = _readFloatDebounced();
  float rawECVoltage = _readVolts(Config::Pins::SENSOR_EC);
  float rawPHVoltage = _readVolts(Config::Pins::SENSOR_PH) * 1000.0f;
  float levelCm = ultrasonic_getDistance(); // cache aggiornata in loop() (non bloccante)

  LOG("T:");
  LOG(temp_c);
  LOG(" EC:");
  LOG(rawECVoltage, 3);
  LOG(" pH_mV:");
  LOG(rawPHVoltage, 1);
  LOG(" Float:");
  LOG(rawFloat ? "OK" : "LOW");
  LOG(" Level_cm:");
  if (levelCm < 0.0f)
    LOGLN("n/d");
  else
    LOGLN(levelCm, 1);

  return {temp_c, rawECVoltage, rawPHVoltage, rawFloat ? 1.0f : 0.0f, levelCm, (float)_cutRpcMask};
}

// Solo i bit ricevuti: un taglio arrivato nel frattempo resta da segnalare.
void cutAck(int32_t mask)
{
  __atomic_fetch_and(&_cutRpcMask, (uint8_t)~mask, __ATOMIC_RELAXED);
}

// =============================================================
// SETUP
// =============================================================

void setup()
{
  // Prima di tutto il resto: Bridge.begin() aspetta la risposta del router senza timeout.
  // Tutto spento all'avvio (logica attiva-bassa). pinMode(OUTPUT) nel core
  // Zephyr configura il pin già LOW = acceso: OFF subito dopo ogni pinMode,
  // non dopo averli configurati tutti.
  for (uint8_t i = 0; i < ACT_COUNT; i++)
  {
    pinMode(_act[i].pin, OUTPUT);
    actuatorSet(i, false);
  }

  // Supervisore attivo prima di registrare gli RPC: nessun ON senza tetto.
  k_work_init_delayable(&_supervisorWork, supervisorTick);
  k_work_schedule(&_supervisorWork, K_MSEC(1000));

  Bridge.begin();
  Monitor.begin(9600);

  ds1302_init();
  if (ds1302_isHalted())
  {
    LOGLN("[RTC] Clock Halt rilevato, avvio clock.");
    ds1302_start();
  }
  else
  {
    LOGLN("[RTC] OK");
  }

  analogReadResolution(14);

  pinMode(Config::Pins::SENSOR_FLOAT, INPUT_PULLUP);

  // Inizializza NTC a 25 °C e prima lettura immediata
  ntc_init(250);
  ntc_update(Config::Pins::SENSOR_TEMP);

  // Registra le callback RPC verso Python SUBITO, PRIMA degli init periferici
  // più lenti/rischiosi (ultrasuoni UART su Serial1, OLED I2C). Se uno di
  // questi si bloccasse o andasse in fault, il contratto del bridge è già
  // soddisfatto e gli RPC restano disponibili. A questo punto sensori (NTC,
  // ADC, float) e RTC hanno già stato valido; ultrasonic_getDistance()
  // ritorna -1.0 finché non inizializzato (→ Python fa fallback al galleggiante).
  Bridge.provide_safe("get_sensor_data", get_sensor_data);
  Bridge.provide_safe("cut_ack", cutAck);
  Bridge.provide_safe("ph_down_on", phDownOn);
  Bridge.provide_safe("ph_down_off", phDownOff);
  Bridge.provide_safe("nutrients_on", nutrientsOn);
  Bridge.provide_safe("nutrients_off", nutrientsOff);
  Bridge.provide_safe("start_recirculation", recirculationOn);
  Bridge.provide_safe("stop_recirculation", recirculationOff);
  Bridge.provide_safe("refill_on", refillValveOn);
  Bridge.provide_safe("refill_off", refillValveOff);
  Bridge.provide_safe("start_irrigation", startIrrigation);
  Bridge.provide_safe("stop_irrigation", stopIrrigation);
  Bridge.provide_safe("oled_set_state", oledShowState);
  Bridge.provide_safe("oled_msg1", oledShowMsg1);
  Bridge.provide_safe("oled_msg2", oledShowMsg2);
  Bridge.provide_safe("oled_push_sensors", oledPushSensors);
  Bridge.provide_safe("rtc_get_datetime", rtc_get_datetime);
  Bridge.provide_safe("rtc_set_datetime", rtc_set_datetime);
  LOGLN("[Bridge] Callback RPC registrate.");

  // Sensore livello a ultrasuoni (UART su D0/D1 — vedi ultrasonic_level.h)
  ultrasonic_init();

  // Stabilizzazione rail 3.3V + I2C pull-up prima di toccare il display
  delay(300);

  oledInit();
  if (lcdReady)
  {
    oled_splash("Hydro System", "Avvio...");
    delay(1500);
    oled_clear(); // ridisegna il frame con le slide
  }

  LOGLN("[Sistema] Pronto.");
}

// =============================================================
// LOOP
// =============================================================

void loop()
{
  ntc_loopUpdate(Config::Pins::SENSOR_TEMP);

  // Aggiorna il sensore livello a ultrasuoni (trigger periodico + parsing UART)
  ultrasonic_loopUpdate();

  // Report degli interventi del supervisore (lo spegnimento l'ha già fatto lui,
  // anche con loop() bloccato): qui solo log e OLED, che il supervisore non può
  // toccare.
  static bool _failsafeReported = false;
  if (_failsafeTripped && !_failsafeReported)
  {
    _failsafeReported = true;
    LOGLN("[FAILSAFE] Nessun heartbeat da Python oltre il timeout: attuatori OFF.");
    if (lcdReady)
    {
      oled_show_msg1("FAILSAFE");
      oled_show_msg2("MPU non risponde");
    }
  }
  else if (!_failsafeTripped && _failsafeReported)
  {
    _failsafeReported = false;
    LOGLN("[FAILSAFE] Heartbeat ripristinato: MPU di nuovo attivo.");
    if (lcdReady)
      oled_clear_msg(); // "MPU non risponde" ora sarebbe falso
  }
  uint8_t capped = __atomic_exchange_n(&_capTrippedMask, 0, __ATOMIC_RELAXED);
  if (capped)
  {
    LOG("[FAILSAFE] Tempo max di accensione superato, OFF mask=0x");
    LOGLN(capped, HEX);
    if (lcdReady)
    {
      oled_show_msg1("POMPA OFF");
      oled_show_msg2("tempo max superato");
    }
  }

  // Sincronizza ora RTC sul display ogni secondo
  static uint32_t _rtcSyncMs = 0;
  if (millis() - _rtcSyncMs >= 1000)
  {
    if (lcdReady)
    {
      DS1302_Time t = ds1302_read();
      oled_set_rtc_time(t.hour, t.minute, t.second);
    }
    _rtcSyncMs = millis();
  }

  // Health check OLED proattivo ogni 5 minuti
  // Verifica che I2C risponda anche se lcdReady è true (rileva bus lockup)
  static uint32_t _oledCheckMs = 0;
  if (OLED_ENABLED && millis() - _oledCheckMs >= 300000UL)
  { // ogni 5 min
    _oledCheckMs = millis();
    if (lcdReady)
    {
      // Verifica proattiva: il bus I2C è ancora vivo?
      if (!oled_healthCheck())
      {
        lcdReady = false;
        LOGLN("[OLED] Health check fallito, display perso.");
      }
    }
    else
    {
      // Display già perso: recovery I2C + re-init
      LOGLN("[OLED] Tentativo re-init periodico...");
      _recoverI2C();
      oledInit();
    }
  }

  // Gestisce rotazione e animazione slide OLED
  if (lcdReady)
    oled_tick();

  // Piccola pausa per non sovraccaricare la CPU
  delay(5);
}
