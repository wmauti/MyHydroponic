#include <ArduinoBLE.h>

static const char* TARGET_NAME        = "L-12100BNNH19-C00235";
static const char* SERVICE_UUID_FULL  = "0000ffe0-0000-1000-8000-00805f9b34fb";
static const char* NOTIFY_UUID_FULL   = "0000ffe1-0000-1000-8000-00805f9b34fb";
static const char* WRITE_UUID_FULL    = "0000ffe2-0000-1000-8000-00805f9b34fb";

static const char* SERVICE_UUID_SHORT = "FFE0";
static const char* NOTIFY_UUID_SHORT  = "FFE1";
static const char* WRITE_UUID_SHORT   = "FFE2";

static const uint8_t QUERY_CMD[] = {0x00, 0x00, 0x04, 0x01, 0x13, 0x55, 0xAA, 0x17};

BLEDevice batteryDevice;
BLECharacteristic notifyChar;
BLECharacteristic writeChar;

unsigned long lastQuery = 0;
const unsigned long queryInterval = 3000;

void dumpHex(const uint8_t* data, int len) {
  Serial.print("HEX: ");
  for (int i = 0; i < len; i++) {
    if (data[i] < 16) Serial.print('0');
    Serial.print(data[i], HEX);
    Serial.print(' ');
  }
  Serial.println();
}

void printDevice(BLEDevice d) {
  Serial.println("----------------------------");
  Serial.print("Address: ");
  Serial.println(d.address());
  Serial.print("Local name: ");
  if (d.hasLocalName()) {
    Serial.println(d.localName());
  } else {
    Serial.println("(none)");
  }
  Serial.print("RSSI: ");
  Serial.println(d.rssi());

  if (d.hasAdvertisedServiceUuid()) {
    Serial.print("Advertised service UUIDs: ");
    for (int i = 0; i < d.advertisedServiceUuidCount(); i++) {
      Serial.print(d.advertisedServiceUuid(i));
      Serial.print(" ");
    }
    Serial.println();
  }
}

bool scanByUuid(unsigned long timeoutMs) {
  Serial.println("Scan #1: scanForUuid(FFE0)");
  BLE.stopScan();
  delay(300);
  BLE.scanForUuid(SERVICE_UUID_SHORT);

  unsigned long start = millis();
  while (millis() - start < timeoutMs) {
    BLEDevice d = BLE.available();
    if (d) {
      batteryDevice = d;
      BLE.stopScan();
      printDevice(d);
      return true;
    }
    delay(50);
  }

  BLE.stopScan();
  return false;
}

bool scanByName(unsigned long timeoutMs) {
  Serial.print("Scan #2: scanForName(");
  Serial.print(TARGET_NAME);
  Serial.println(")");
  BLE.stopScan();
  delay(300);
  BLE.scanForName(TARGET_NAME);

  unsigned long start = millis();
  while (millis() - start < timeoutMs) {
    BLEDevice d = BLE.available();
    if (d) {
      batteryDevice = d;
      BLE.stopScan();
      printDevice(d);
      return true;
    }
    delay(50);
  }

  BLE.stopScan();
  return false;
}

bool findBattery() {
  if (scanByUuid(10000)) return true;
  if (scanByName(10000)) return true;
  return false;
}

bool connectBattery() {
  BLE.stopScan();
  delay(500);

  Serial.println("Connessione al dispositivo...");
  if (!batteryDevice.connect()) {
    Serial.println("Connessione fallita.");
    return false;
  }

  Serial.println("Connesso.");
  Serial.println("Scopro gli attributi...");
  if (!batteryDevice.discoverAttributes()) {
    Serial.println("discoverAttributes() fallita.");
    batteryDevice.disconnect();
    return false;
  }

  notifyChar = batteryDevice.characteristic(NOTIFY_UUID_FULL);
  if (!notifyChar) notifyChar = batteryDevice.characteristic(NOTIFY_UUID_SHORT);

  writeChar = batteryDevice.characteristic(WRITE_UUID_FULL);
  if (!writeChar) writeChar = batteryDevice.characteristic(WRITE_UUID_SHORT);

  if (!notifyChar) {
    Serial.println("Caratteristica notify FFE1 non trovata.");
    batteryDevice.disconnect();
    return false;
  }
  if (!writeChar) {
    Serial.println("Caratteristica write FFE2 non trovata.");
    batteryDevice.disconnect();
    return false;
  }

  Serial.println("Caratteristica notify FFE1 trovata.");
  Serial.println("Caratteristica write FFE2 trovata.");
  // property: 0x04=WriteNoResp 0x08=Write 0x10=Notify (utile se la write fallisce)
  Serial.print("FFE2 properties = 0x"); Serial.println(writeChar.properties(), HEX);

  if (notifyChar.canSubscribe()) {
    Serial.println(notifyChar.subscribe() ? "Subscribe OK." : "Subscribe fallita.");
  } else {
    Serial.println("FFE1 non supporta subscribe.");
  }

  return true;
}

uint32_t le32(const uint8_t* p, int i) {
  return (uint32_t)p[i] | ((uint32_t)p[i+1] << 8) | ((uint32_t)p[i+2] << 16) | ((uint32_t)p[i+3] << 24);
}
uint16_t le16(const uint8_t* p, int i) { return (uint16_t)p[i] | ((uint16_t)p[i+1] << 8); }

void parsePacket(const uint8_t* p, int len) {
  if (len < 105) { Serial.print("Frame corto: "); Serial.println(len); return; }

  // checksum: somma byte 0..103 (mod 256) == byte 104
  uint8_t sum = 0;
  for (int i = 0; i < 104; i++) sum += p[i];
  if (sum != p[104]) {
    Serial.print("CHECKSUM KO: calc=0x"); Serial.print(sum, HEX);
    Serial.print(" atteso=0x"); Serial.println(p[104], HEX);
    return;   // frame corrotto, scarta
  }

  float totalV  = (int32_t)le32(p, 8)  / 1000.0f;
  float cellSum = (int32_t)le32(p, 12) / 1000.0f;
  float current = -(int32_t)le32(p, 48) / 1000.0f;  // segno come l'app: + carica, - scarica
  float capFull = le16(p, 62) / 100.0f;             // Ah
  float capRem  = le16(p, 64) / 100.0f;             // Ah
  uint8_t  soc  = p[90];                            // %
  uint8_t  soh  = p[92];                            // % (?)
  uint16_t cyc  = le16(p, 100);                     // cicli (?)
  int t1 = le16(p, 52), t2 = le16(p, 54);           // temperature (?)

  Serial.println("=== BMS DATA ===");
  Serial.print("Tensione:    "); Serial.print(totalV, 3);  Serial.println(" V");
  Serial.print("Somma celle: "); Serial.print(cellSum, 3); Serial.println(" V");
  Serial.print("Corrente:    "); Serial.print(current, 3); Serial.println(" A");
  Serial.print("Potenza:     "); Serial.print(totalV * current, 1); Serial.println(" W");
  Serial.print("SOC:         "); Serial.print(soc); Serial.println(" %");
  Serial.print("Capacita:    "); Serial.print(capRem, 2); Serial.print(" / ");
  Serial.print(capFull, 2); Serial.println(" Ah");
  Serial.print("SOH (?):     "); Serial.print(soh); Serial.println(" %");
  Serial.print("Cicli (?):   "); Serial.println(cyc);
  Serial.print("Temp (?):    "); Serial.print(t1); Serial.print(" / "); Serial.println(t2);

  Serial.println("Celle:");
  for (int i = 16, c = 1; i <= 46; i += 2, c++) {
    uint16_t mv = le16(p, i);
    if (!mv) continue;
    Serial.print("  C"); Serial.print(c); Serial.print(": ");
    Serial.print(mv / 1000.0f, 3); Serial.println(" V");
  }
  Serial.println("================");
}

void readNotifications() {
  if (!batteryDevice.connected() || !notifyChar) return;

  if (notifyChar.valueUpdated()) {
    uint8_t buffer[256];   // largo: vediamo la lunghezza VERA del frame, non tagliata a 64
    int len = notifyChar.readValue(buffer, sizeof(buffer));
    Serial.print("NOTIFY len="); Serial.println(len);
    dumpHex(buffer, len);
    parsePacket(buffer, len);
  }
}

void sendQuery() {
  if (!batteryDevice.connected() || !writeChar) return;
  if (millis() - lastQuery < queryInterval) return;

  lastQuery = millis();

  bool ok = writeChar.writeValue(QUERY_CMD, sizeof(QUERY_CMD));
  Serial.print("Invio query FFE2: ");
  Serial.println(ok ? "OK" : "FAIL");
}

void reconnectIfNeeded() {
  if (batteryDevice && batteryDevice.connected()) return;

  Serial.println("Connessione persa. Riprovo...");
  if (batteryDevice) batteryDevice.disconnect();
  delay(1000);

  if (!findBattery())   { Serial.println("Batteria non trovata."); delay(3000); return; }
  if (!connectBattery()){ Serial.println("Reconnect fallita.");    delay(3000); return; }

  lastQuery = 0;
}

void setup() {
  Serial.begin(115200);
  delay(1500);
  Serial.println("==== LiTime BLE Reader - UNO Q ====");

  if (!BLE.begin()) {
    Serial.println("BLE.begin() fallita.");
    while (1) delay(1000);
  }
  if (!findBattery()) {
    Serial.println("Batteria non trovata.");
    while (1) delay(1000);
  }
  if (!connectBattery()) {
    Serial.println("CONNECT FAIL");
    while (1) delay(1000);
  }
}

void loop() {
  BLE.poll();
  reconnectIfNeeded();
  readNotifications();
  sendQuery();
}
