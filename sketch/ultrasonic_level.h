#pragma once
#include <Arduino.h>

// =============================================================
// Sensore di livello a ultrasuoni UART (SEAFRONT)
// Protocollo: 9600 baud 8N1, pacchetti da 4 byte.
//   byte[0] = 0xFF (start)
//   byte[1] = distanza_mm high
//   byte[2] = distanza_mm low
//   byte[3] = checksum = (byte0+byte1+byte2) & 0xFF
// Range valido: 3 ~ 450 cm. Il sensore misura un trigger 0x55.
//
// Lettura NON bloccante: a differenza dell'esempio UNO R4 (che fa
// `while (Serial1.available() < 4)` bloccando fino a 500 ms), qui il loop
// MCU non deve mai fermarsi (gestisce OLED, RTC, bridge). Per questo:
//   - ultrasonic_loopUpdate() invia il trigger ogni TRIGGER_INTERVAL_MS
//     e consuma i byte disponibili senza attendere;
//   - il parser si auto-risincronizza sul byte di start 0xFF;
//   - l'ultima distanza valida è messa in cache e ritornata da
//     ultrasonic_getDistance() (−1.0 se non c'è lettura fresca).
//
// ⚠️ PORTA SERIALE — VERIFICARE PRIMA DELL'UPLOAD
//   Su UNO Q `Serial1` è RISERVATO al router bridge MPU↔MCU: NON usarlo
//   (causa deadlock del bridge). L'esempio R4 usava Serial1 sui pin 0/1;
//   VERIFICATO (core arduino:zephyr:unoq 0.55.0): le righe sopra erano
//   SBAGLIATE/invertite. Realta': Serial2 = lpuart1 (PG7/PG8 interni) =
//   ROUTER BRIDGE -> MAI usarlo. Serial1 = usart1 (PB6/PB7 = D1/D0) =
//   LIBERO -> e' QUI che va il sensore (vedi serials/arduino,router-serial
//   nel variant overlay). Default corretto qui sotto: Serial1.
//
// ⚠️ LIVELLI ELETTRICI — il sensore lavora a 5 V e il suo TX emette logica
//   a 5 V. Il pin RX dell'MCU (STM32U585) è nel dominio 3.3 V e potrebbe
//   NON essere 5V-tolerant: interporre un partitore (es. 1k in serie +
//   2k verso GND, oppure level shifter) sul ramo SENSORE_TX → MCU_RX.
//   Il ramo MCU_TX (3.3 V) → SENSORE_RX è normalmente accettato dal sensore.
// =============================================================

#ifndef ULTRASONIC_SERIAL
#  define ULTRASONIC_SERIAL     Serial1   // usart1 = PB6(TX D1)/PB7(RX D0). NON Serial2 (=bridge!)
#endif
#ifndef ULTRASONIC_BAUD
#  define ULTRASONIC_BAUD       9600
#endif
#ifndef ULTRASONIC_TRIGGER_MS
#  define ULTRASONIC_TRIGGER_MS 200UL     // ogni quanto inviare il trigger 0x55
#endif
#ifndef ULTRASONIC_STALE_MS
#  define ULTRASONIC_STALE_MS   3000UL    // dopo quanto una lettura è "vecchia"
#endif
#ifndef ULTRASONIC_MIN_CM
#  define ULTRASONIC_MIN_CM     3.0f
#endif
#ifndef ULTRASONIC_MAX_CM
#  define ULTRASONIC_MAX_CM     450.0f
#endif

// ---- INTERRUTTORE ABILITAZIONE ----------------------------------------
// 0 = sensore ultrasuoni COMPLETAMENTE disattivato: ultrasonic_init() NON apre
//     Serial2 e ultrasonic_loopUpdate() è un no-op. ultrasonic_getDistance()
//     resta -1.0 → Python usa il solo galleggiante (fallback già previsto).
//     Serve a ISOLARE un eventuale hard-fault/boot-loop della USART su D0/D1:
//     se con questo a 0 gli RPC del bridge tornano vivi, la causa era Serial2.
// 1 = sensore attivo. Riabilitato: la porta è ora Serial1 (usart1, D0/D1),
//     non più Serial2 (=bridge). Se servisse ri-diagnosticare, rimetti a 0.
#ifndef ULTRASONIC_ENABLED
#  define ULTRASONIC_ENABLED    1
#endif

// ---- DEBUG HARDWARE ---------------------------------------------------
// 1 = stampa su Monitor i byte grezzi ricevuti (hex) + un riepilogo/sec.
//     Serve a capire SE arrivano byte sulla RX (PB7/D0) e con che formato:
//       • "rx/s=0"           → NESSUN byte: alimentazione/cablaggio/livelli/baud
//       • byte ma mai 0xFF / "rx/s" alto di garbage → baud errato o segnale invertito
//       • si vedono "FF .. .. .." e "cm=.." valido  → tutto ok
//     Le stampe avvengono nel contesto loop() → sicure (non in provide()).
#ifndef ULTRASONIC_DEBUG
#  define ULTRASONIC_DEBUG     0   // 0 in produzione: ogni byte stampato in hex sono
                                   // decine di Monitor.print/s sullo STESSO canale
                                   // seriale del bridge (quello che si wedgia).
                                   // Rimetti a 1 per ri-diagnosticare il cablaggio RX.
#endif

// ---- stato interno -----------------------------------------------------
static float    _us_distance_cm   = -1.0f;  // ultima distanza valida (cm)
static uint32_t _us_lastValidMs   = 0;       // millis() dell'ultima lettura valida
static uint32_t _us_lastTriggerMs = 0;
static uint8_t  _us_buf[4];
static uint8_t  _us_idx            = 0;
static uint32_t _us_dbgRxCount    = 0;       // byte ricevuti nella finestra debug
static uint32_t _us_dbgValidCount = 0;       // pacchetti validi nella finestra debug
static uint32_t _us_dbgWinMs      = 0;       // inizio finestra riepilogo (1s)

inline void ultrasonic_init() {
#if ULTRASONIC_ENABLED
  ULTRASONIC_SERIAL.begin(ULTRASONIC_BAUD);
#endif
  _us_distance_cm   = -1.0f;
  _us_lastValidMs   = 0;
  _us_lastTriggerMs = 0;
  _us_idx           = 0;
}

// Tenta di completare un pacchetto coi byte in arrivo (auto-resync su 0xFF).
inline void _ultrasonic_drainSerial() {
  while (ULTRASONIC_SERIAL.available() > 0) {
    uint8_t b = (uint8_t)ULTRASONIC_SERIAL.read();
#if ULTRASONIC_DEBUG
    _us_dbgRxCount++;
    Monitor.print(' ');
    if (b < 0x10) Monitor.print('0');
    Monitor.print(b, HEX);
#endif

    if (_us_idx == 0) {
      // In attesa dello start byte: scarta tutto finché non arriva 0xFF.
      if (b != 0xFF) continue;
      _us_buf[0] = b;
      _us_idx = 1;
      continue;
    }

    _us_buf[_us_idx++] = b;
    if (_us_idx < 4) continue;

    // Pacchetto completo: valida checksum e range.
    _us_idx = 0;  // pronto per il prossimo, qualunque sia l'esito
    uint8_t checksum = (uint8_t)(_us_buf[0] + _us_buf[1] + _us_buf[2]);
    if (checksum != _us_buf[3]) continue;  // pacchetto corrotto

    int distance_mm = ((int)_us_buf[1] << 8) | (int)_us_buf[2];
    float cm = distance_mm / 10.0f;
    if (cm < ULTRASONIC_MIN_CM || cm > ULTRASONIC_MAX_CM) continue;  // fuori range

    _us_distance_cm = cm;
    _us_lastValidMs = millis();
#if ULTRASONIC_DEBUG
    _us_dbgValidCount++;
#endif
  }
}

// Da chiamare in ogni loop(): invia trigger periodico + consuma i byte.
inline void ultrasonic_loopUpdate() {
#if ULTRASONIC_ENABLED
  uint32_t now = millis();
  if (now - _us_lastTriggerMs >= ULTRASONIC_TRIGGER_MS) {
    ULTRASONIC_SERIAL.write((uint8_t)0x55);
    _us_lastTriggerMs = now;
  }
  _ultrasonic_drainSerial();
#if ULTRASONIC_DEBUG
  if (now - _us_dbgWinMs >= 1000) {
    Monitor.print("\n[US] rx/s=");
    Monitor.print(_us_dbgRxCount);
    Monitor.print(" valid/s=");
    Monitor.print(_us_dbgValidCount);
    Monitor.print(" last_cm=");
    Monitor.println(_us_distance_cm, 1);
    _us_dbgRxCount = 0;
    _us_dbgValidCount = 0;
    _us_dbgWinMs = now;
  }
#endif
#endif
}

// True se esiste una lettura valida e fresca (entro ULTRASONIC_STALE_MS).
inline bool ultrasonic_isValid() {
  if (_us_distance_cm < 0.0f) return false;
  return (millis() - _us_lastValidMs) <= ULTRASONIC_STALE_MS;
}

// Distanza in cm dalla superficie dell'acqua, oppure -1.0 se non disponibile.
inline float ultrasonic_getDistance() {
  return ultrasonic_isValid() ? _us_distance_cm : -1.0f;
}
