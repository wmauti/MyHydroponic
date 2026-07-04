#include <Arduino_RouterBridge.h>
#include <array>
#include <Wire.h>
#include "oled_display.h" // driver OLED SSD1306 128x64 I2C locale
#include "ds1302.h"       // mini driver RTC DS1302 (3-wire)
#include "ntc_temp.h"     // NTC 10k: lookup, EMA, media mobile
#include "ultrasonic_level.h" // sensore livello UART SEAFRONT (D0/D1, non bloccante)
// NOTA: watchdog hardware (IWDG) non accessibile da userspace Zephyr su UNO Q.
// Uso software watchdog lato Python (vedi main.py: MCU_HEALTH_TIMEOUT_SEC).

bool lcdReady = false;

// =============================================================
// FAILSAFE WATCHDOG (MCU → attuatori)
// Le pompe/valvola sono active-LOW: se il processo Python (MPU) muore o si
// blocca mentre una pompa è accesa, il pin resta LOW e la pompa continua a
// girare → rischio allagamento / sovradosaggio acido. Python chiama
// get_sensor_data ad ogni ciclo della FSM (ogni `interval`, ora limitato a
// max 120s lato Python): la usiamo come heartbeat. Se non arriva NESSUNA RPC
// entro FAILSAFE_TIMEOUT_MS l'MCU spegne TUTTI gli attuatori in autonomia
// (lo stato "spento" è quello sicuro). Quando Python torna a rispondere il
// flag si resetta; sarà la FSM Python a riaccendere ciò che serve.
#ifndef FAILSAFE_TIMEOUT_MS
#  define FAILSAFE_TIMEOUT_MS 180000UL   // 180s > max sensor interval Python (120s)
#endif
static uint32_t _lastHeartbeatMs = 0;
static bool     _heartbeatSeen   = false;  // armato solo dopo la 1a RPC da Python
static bool     _failsafeTripped = false;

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
  if (oled_begin())
  {
    lcdReady = true;
    Monitor.println("OLED OK (0x3C)");
  }
  else
  {
    lcdReady = false;
    Monitor.println("[OLED] Init ERRORE: nessun dispositivo SSD1306 trovato.");
  }
}

static void oledEnsureReady(const char *ctx)
{
  if (lcdReady)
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
  Monitor.print("[OLED] Non pronto, reinit (");
  Monitor.print(ctx);
  Monitor.println(")");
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

// Pulisce zona messaggi (callback Bridge: "oled_clear_msg")
void oledClearMsg()
{
  oledEnsureReady("clear");
  if (lcdReady)
    oled_clear_msg();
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
    Monitor.print(F("[RTC] year fuori range: "));
    Monitor.println(year);
    return;
  }
  if (month < 1 || month > 12)
  {
    Monitor.print(F("[RTC] month fuori range: "));
    Monitor.println(month);
    return;
  }
  if (day < 1 || day > 31)
  {
    Monitor.print(F("[RTC] day fuori range: "));
    Monitor.println(day);
    return;
  }
  if (hour < 0 || hour > 23)
  {
    Monitor.print(F("[RTC] hour fuori range: "));
    Monitor.println(hour);
    return;
  }
  if (minute < 0 || minute > 59)
  {
    Monitor.print(F("[RTC] minute fuori range: "));
    Monitor.println(minute);
    return;
  }
  if (second < 0 || second > 59)
  {
    Monitor.print(F("[RTC] second fuori range: "));
    Monitor.println(second);
    return;
  }

  Monitor.print(F("[RTC] set: "));
  Monitor.print(year);
  Monitor.print('-');
  Monitor.print(month);
  Monitor.print('-');
  Monitor.print(day);
  Monitor.print(' ');
  Monitor.print(hour);
  Monitor.print(':');
  Monitor.print(minute);
  Monitor.print(':');
  Monitor.println(second);

  DS1302_Time t = {(uint16_t)year, (uint8_t)month, (uint8_t)day,
                   (uint8_t)hour, (uint8_t)minute, (uint8_t)second};
  ds1302_write(t);
}

// =============================================================
// POMPE / VALVOLA - CALLBACK
// =============================================================

void startIrrigation()
{
  digitalWrite(Config::Pins::PUMP_IRRIGATION, LOW);
  Monitor.println("Irrigation ON");
}
void stopIrrigation()
{
  digitalWrite(Config::Pins::PUMP_IRRIGATION, HIGH);
  Monitor.println("Irrigation OFF");
}
void phDownOn()
{
  digitalWrite(Config::Pins::PUMP_PH_DOWN, LOW);
  Monitor.println("pH-down ON");
}
void phDownOff()
{
  digitalWrite(Config::Pins::PUMP_PH_DOWN, HIGH);
  Monitor.println("pH-down OFF");
}
void nutrientsOn()
{
  digitalWrite(Config::Pins::PUMP_NUTRIENTS, LOW);
  Monitor.println("Nutrients ON");
}
void nutrientsOff()
{
  digitalWrite(Config::Pins::PUMP_NUTRIENTS, HIGH);
  Monitor.println("Nutrients OFF");
}
void recirculationOn()
{
  digitalWrite(Config::Pins::PUMP_RECIRCULATION, LOW);
  Monitor.println("Recirc ON");
}
void recirculationOff()
{
  digitalWrite(Config::Pins::PUMP_RECIRCULATION, HIGH);
  Monitor.println("Recirc OFF");
}
void refillValveOn()
{
  digitalWrite(Config::Pins::VALVE_REFILL, LOW);
  Monitor.println("Refill ON");
}
void refillValveOff()
{
  digitalWrite(Config::Pins::VALVE_REFILL, HIGH);
  Monitor.println("Refill OFF");
}

// Spegne TUTTI gli attuatori (stato sicuro). Usato dal failsafe watchdog.
static void allActuatorsOff()
{
  digitalWrite(Config::Pins::PUMP_PH_DOWN, HIGH);
  digitalWrite(Config::Pins::PUMP_NUTRIENTS, HIGH);
  digitalWrite(Config::Pins::PUMP_RECIRCULATION, HIGH);
  digitalWrite(Config::Pins::PUMP_IRRIGATION, HIGH);
  digitalWrite(Config::Pins::VALVE_REFILL, HIGH);
}

// =============================================================
// SENSORI - CALLBACK
// =============================================================

// Debounce hardware float switch con hysteresis: 10 letture x 500 µs = 5 ms totali.
// Transizioni richiedono 8/10 campioni concordi → rigetta burst EMI su cavi lunghi.
// Stato iniziale HIGH (vaso pieno) — assume livello OK al boot.
// (fix bug #10: ridotto da 5000 µs a 500 µs per minimizzare il blocco del loop MCU,
//  da 50 ms totali a 5 ms totali — sufficiente per debounce meccanico del galleggiante)
static bool _readFloatDebounced()
{
  static bool lastState = true;
  uint8_t high_count = 0;
  for (uint8_t i = 0; i < 10; i++)
  {
    if (digitalRead(Config::Pins::SENSOR_FLOAT) == HIGH)
      high_count++;
    delayMicroseconds(500);
  }
  if (lastState && high_count <= 2)
  {
    lastState = false; // HIGH→LOW: servono ≥8/10 letture LOW
  }
  else if (!lastState && high_count >= 8)
  {
    lastState = true; // LOW→HIGH: servono ≥8/10 letture HIGH
  }
  return lastState;
}

// array[0]: temp_c | array[1]: EC raw V | array[2]: pH raw mV
// array[3]: 1.0=galleggiante OK 0.0=LOW | array[4]: distanza ultrasuoni cm (-1.0 se non valida)
std::array<float, 5> get_sensor_data()
{
  // Heartbeat failsafe: Python è vivo e sta interrogando i sensori.
  _lastHeartbeatMs = millis();
  _heartbeatSeen   = true;
  if (_failsafeTripped)
  {
    _failsafeTripped = false;
    Monitor.println("[FAILSAFE] Heartbeat ripristinato: MPU di nuovo attivo.");
  }

  float temp_c = ntc_getAverage();
  bool rawFloat = _readFloatDebounced();
  float rawECVoltage = analogRead(Config::Pins::SENSOR_EC) * (Config::Params::VOLTAGE_REFERENCE / (float)Config::Params::ADC_MAX);
  float rawPHVoltage = analogRead(Config::Pins::SENSOR_PH) * (Config::Params::VOLTAGE_REFERENCE / (float)Config::Params::ADC_MAX) * 1000.0f;
  float levelCm = ultrasonic_getDistance(); // cache aggiornata in loop() (non bloccante)

  Monitor.print("T:");
  Monitor.print(temp_c);
  Monitor.print(" EC:");
  Monitor.print(rawECVoltage, 3);
  Monitor.print(" pH_mV:");
  Monitor.print(rawPHVoltage, 1);
  Monitor.print(" Float:");
  Monitor.print(rawFloat ? "OK" : "LOW");
  Monitor.print(" Level_cm:");
  if (levelCm < 0.0f)
    Monitor.println("n/d");
  else
    Monitor.println(levelCm, 1);

  return {temp_c, rawECVoltage, rawPHVoltage, rawFloat ? 1.0f : 0.0f, levelCm};
}

// =============================================================
// SETUP
// =============================================================

void setup()
{
  Bridge.begin();
  Monitor.begin(9600);

  ds1302_init();
  if (ds1302_isHalted())
  {
    Monitor.println("[RTC] Clock Halt rilevato, avvio clock.");
    ds1302_start();
  }
  else
  {
    Monitor.println("[RTC] OK");
  }

  analogReadResolution(14);

  pinMode(Config::Pins::SENSOR_FLOAT, INPUT_PULLUP);
  pinMode(Config::Pins::PUMP_PH_DOWN, OUTPUT);
  pinMode(Config::Pins::PUMP_NUTRIENTS, OUTPUT);
  pinMode(Config::Pins::PUMP_RECIRCULATION, OUTPUT);
  pinMode(Config::Pins::PUMP_IRRIGATION, OUTPUT);
  pinMode(Config::Pins::VALVE_REFILL, OUTPUT);

  // Tutto spento all'avvio (logica attiva-bassa)
  digitalWrite(Config::Pins::PUMP_PH_DOWN, HIGH);
  digitalWrite(Config::Pins::PUMP_NUTRIENTS, HIGH);
  digitalWrite(Config::Pins::PUMP_RECIRCULATION, HIGH);
  digitalWrite(Config::Pins::PUMP_IRRIGATION, HIGH);
  digitalWrite(Config::Pins::VALVE_REFILL, HIGH);

  // Inizializza NTC a 25 °C e prima lettura immediata
  ntc_init(250);
  ntc_update(Config::Pins::SENSOR_TEMP);

  // Registra le callback RPC verso Python SUBITO, PRIMA degli init periferici
  // più lenti/rischiosi (ultrasuoni UART su Serial2, OLED I2C). Se uno di
  // questi si bloccasse o andasse in fault, il contratto del bridge è già
  // soddisfatto e gli RPC restano disponibili. A questo punto sensori (NTC,
  // ADC, float) e RTC hanno già stato valido; ultrasonic_getDistance()
  // ritorna -1.0 finché non inizializzato (→ Python fa fallback al galleggiante).
  Bridge.provide_safe("get_sensor_data", get_sensor_data);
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
  Bridge.provide_safe("oled_clear_msg", oledClearMsg);
  Bridge.provide_safe("oled_push_sensors", oledPushSensors);
  Bridge.provide_safe("rtc_get_datetime", rtc_get_datetime);
  Bridge.provide_safe("rtc_set_datetime", rtc_set_datetime);
  Monitor.println("[Bridge] Callback RPC registrate.");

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

  Monitor.println("[Sistema] Pronto.");
}

// =============================================================
// LOOP
// =============================================================

void loop()
{
  ntc_loopUpdate(Config::Pins::SENSOR_TEMP);

  // Aggiorna il sensore livello a ultrasuoni (trigger periodico + parsing UART)
  ultrasonic_loopUpdate();

  // Failsafe watchdog: se Python (MPU) non interroga i sensori entro il timeout,
  // spegni tutti gli attuatori in autonomia (vedi nota in cima al file).
  if (_heartbeatSeen && !_failsafeTripped &&
      (millis() - _lastHeartbeatMs > FAILSAFE_TIMEOUT_MS))
  {
    allActuatorsOff();
    _failsafeTripped = true;
    Monitor.println("[FAILSAFE] Nessuna RPC da Python oltre il timeout: attuatori OFF.");
    if (lcdReady)
    {
      oled_show_msg1("FAILSAFE");
      oled_show_msg2("MPU non risponde");
    }
  }

  // Sincronizza ora RTC sul display ogni secondo
  static uint32_t _rtcSyncMs = 0;
  if (millis() - _rtcSyncMs >= 1000)
  {
    DS1302_Time t = ds1302_read();
    if (lcdReady)
      oled_set_rtc_time(t.hour, t.minute, t.second);
    _rtcSyncMs = millis();
  }

  // Health check OLED proattivo ogni 5 minuti
  // Verifica che I2C risponda anche se lcdReady è true (rileva bus lockup)
  static uint32_t _oledCheckMs = 0;
  if (millis() - _oledCheckMs >= 300000UL)
  { // ogni 5 min
    _oledCheckMs = millis();
    if (lcdReady)
    {
      // Verifica proattiva: il bus I2C è ancora vivo?
      if (!oled_healthCheck())
      {
        lcdReady = false;
        Monitor.println("[OLED] Health check fallito, display perso.");
      }
    }
    else
    {
      // Display già perso: recovery I2C + re-init
      Monitor.println("[OLED] Tentativo re-init periodico...");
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
