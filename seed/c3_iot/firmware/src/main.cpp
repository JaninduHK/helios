/*
 * Secure IoT inverter controller - STARTER FIRMWARE (ESP32-S3, Arduino framework)
 * ---------------------------------------------------------------------------
 * What it does now:
 *   1. Prints its device ID (from the chip's factory MAC address)
 *   2. Connects to Wi-Fi, gets the time (NTP), connects to MQTT over mutual TLS
 *   3. Finds the SunSpec models in the inverter over Modbus TCP and reads its serial number
 *   4. Publishes "hello" (its inverters) and telemetry every 5 s
 *   5. Receives signed limit commands, checks them, applies them to the inverter on schedule,
 *      and replies with an ack (accepted / rejected + reason)
 * Not yet included (later phases): RS-485, on-device ML, safe-mode state machine, secure boot.
 * This code has NOT been compiled by the guide's author - expect small fixes on first build.
 */
#include <Arduino.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <ModbusIP_ESP8266.h>      // emelianov/modbus-esp8266 (also for ESP32)
#include <Preferences.h>
#include <time.h>
#include "mbedtls/pk.h"
#include "mbedtls/md.h"
#include "mbedtls/base64.h"
#include "secrets.h"

static const char* FW_VERSION = "0.1.0";

// ---------- globals ----------
String DEV_ID;                                   // e.g. dev-24A1B2C3D4E5
WiFiClientSecure tls;
PubSubClient mqtt(tls);
ModbusIP mb;
IPAddress invIp(INVERTER_IP);
Preferences prefs;

uint16_t m1 = 0, mInv = 0, m123 = 0;              // SunSpec model start addresses
String invMfr, invModel, invSerial;
Modbus::ResultCode lastResult;

struct Limit { bool has = false; bool applied = false; String cmdId; int pct = 100; uint32_t start = 0, end = 0; } active;
uint32_t lastSeq = 0, lastAcceptedAt = 0, lastTelemetry = 0;

// ---------- helpers ----------
String deviceId() {
  uint64_t mac = ESP.getEfuseMac();               // unique, burned in at the factory
  char buf[24];
  snprintf(buf, sizeof(buf), "dev-%012llX", (unsigned long long)mac);
  return String(buf);
}
String topic(const char* leaf) { return "devices/" + DEV_ID + "/" + leaf; }
uint32_t nowUtc() { return (uint32_t)time(nullptr); }
double pow10i(int16_t sf) { return pow(10.0, sf); }

bool cbResult(Modbus::ResultCode event, uint16_t, void*) { lastResult = event; return true; }

bool readRegs(uint16_t addr, uint16_t* buf, uint16_t n) {
  if (!mb.isConnected(invIp) && !mb.connect(invIp, INVERTER_PORT)) return false;
  lastResult = Modbus::EX_TIMEOUT;
  uint16_t tr = mb.readHreg(invIp, addr, buf, n, cbResult, INVERTER_UNIT);
  uint32_t t0 = millis();
  while (mb.isTransaction(tr) && millis() - t0 < 3000) { mb.task(); delay(5); }
  return lastResult == Modbus::EX_SUCCESS;
}

bool writeReg(uint16_t addr, uint16_t value) {
  if (!mb.isConnected(invIp) && !mb.connect(invIp, INVERTER_PORT)) return false;
  lastResult = Modbus::EX_TIMEOUT;
  uint16_t tr = mb.writeHreg(invIp, addr, value, cbResult, INVERTER_UNIT);
  uint32_t t0 = millis();
  while (mb.isTransaction(tr) && millis() - t0 < 3000) { mb.task(); delay(5); }
  return lastResult == Modbus::EX_SUCCESS;
}

String regsToText(const uint16_t* r, int n) {
  String s;
  for (int i = 0; i < n; i++) {
    char a = r[i] >> 8, b = r[i] & 0xFF;
    if (a) s += a;
    if (b) s += b;
  }
  s.trim();
  return s;
}

// ---------- SunSpec discovery ----------
bool discoverSunSpec() {
  uint16_t r[2];
  if (!readRegs(40000, r, 2) || r[0] != 0x5375 || r[1] != 0x6E53) return false;   // "SunS"
  uint16_t addr = 40002;
  for (int i = 0; i < 30; i++) {                  // walk the model chain
    if (!readRegs(addr, r, 2)) return false;
    if (r[0] == 0xFFFF) break;                    // end marker
    if (r[0] == 1) m1 = addr;
    if (r[0] == 101 || r[0] == 103) mInv = addr;
    if (r[0] == 123) m123 = addr;
    addr += 2 + r[1];
  }
  if (!m1 || !mInv || !m123) return false;
  uint16_t txt[16];
  if (readRegs(m1 + 2 + 0, txt, 16))  invMfr = regsToText(txt, 16);     // Mn
  if (readRegs(m1 + 2 + 16, txt, 16)) invModel = regsToText(txt, 16);   // Md
  if (readRegs(m1 + 2 + 48, txt, 16)) invSerial = regsToText(txt, 16);  // SN
  Serial.printf("SunSpec found: M1@%u Inv@%u M123@%u  %s %s SN=%s\n", m1, mInv, m123,
                invMfr.c_str(), invModel.c_str(), invSerial.c_str());
  return true;
}

// ---------- inverter control ----------
bool applyLimit(int pct) {
  uint16_t sfReg;
  if (!readRegs(m123 + 2 + 21, &sfReg, 1)) return false;               // WMaxLimPct_SF
  int16_t sf = (int16_t)sfReg;
  uint16_t raw = (uint16_t)lround(pct / pow10i(sf));
  bool ok = writeReg(m123 + 2 + 3, raw) && writeReg(m123 + 2 + 7, 1);   // WMaxLimPct, WMaxLim_Ena
  Serial.printf("apply limit %d%% -> %s\n", pct, ok ? "OK" : "FAILED");
  return ok;
}
bool releaseLimit() {
  bool ok = writeReg(m123 + 2 + 7, 0);                                   // WMaxLim_Ena = 0
  Serial.printf("release limit -> %s\n", ok ? "OK" : "FAILED");
  return ok;
}

// ---------- security: signature check ----------
bool verifySignature(const String& msg, const char* sigB64) {
  uint8_t sig[160]; size_t sigLen = 0;
  if (mbedtls_base64_decode(sig, sizeof(sig), &sigLen, (const uint8_t*)sigB64, strlen(sigB64)) != 0) return false;
  uint8_t hash[32];
  const mbedtls_md_info_t* md = mbedtls_md_info_from_type(MBEDTLS_MD_SHA256);
  if (mbedtls_md(md, (const uint8_t*)msg.c_str(), msg.length(), hash) != 0) return false;
  mbedtls_pk_context pk; mbedtls_pk_init(&pk);
  int rc = mbedtls_pk_parse_public_key(&pk, (const uint8_t*)OPS_PUBLIC_KEY_PEM, strlen(OPS_PUBLIC_KEY_PEM) + 1);
  if (rc == 0) rc = mbedtls_pk_verify(&pk, MBEDTLS_MD_SHA256, hash, sizeof(hash), sig, sigLen);
  mbedtls_pk_free(&pk);
  return rc == 0;
}

void sendAck(const String& cmdId, bool accepted, const char* reason) {
  JsonDocument d;
  d["cmd_id"] = cmdId; d["accepted"] = accepted; d["reason"] = reason; d["time"] = nowUtc();
  String out; serializeJson(d, out);
  mqtt.publish(topic("ack").c_str(), out.c_str());
  if (!accepted) mqtt.publish(topic("security").c_str(), out.c_str());
  Serial.printf("ack %s %s (%s)\n", cmdId.c_str(), accepted ? "ACCEPTED" : "REJECTED", reason);
}

// Checks run in this order; the first failure rejects the command.
void handleLimitCommand(const char* payload, unsigned int len) {
  JsonDocument c;
  if (deserializeJson(c, payload, len)) { sendAck("?", false, "bad_json"); return; }
  String cmdId = c["cmd_id"] | "?";
  String devId = c["device_id"] | "";
  String priority = c["priority"] | "";
  String keyId = c["key_id"] | "";
  int pct = c["limit_pct"] | -1;
  uint32_t start = c["start"] | 0, end = c["end"] | 0, issued = c["issued_at"] | 0, seq = c["seq"] | 0;
  const char* sig = c["sig"] | "";

  if (devId != DEV_ID)                                        { sendAck(cmdId, false, "wrong_device"); return; }
  // canonical string - MUST match command_signing.py exactly
  String canon = "v1|" + cmdId + "|" + devId + "|" + String(pct) + "|" + String(start) + "|" + String(end) + "|" +
                 String(issued) + "|" + String(seq) + "|" + priority + "|" + keyId;
  if (!verifySignature(canon, sig))                           { sendAck(cmdId, false, "bad_signature"); return; }
  uint32_t now = nowUtc();
  if ((issued > now ? issued - now : now - issued) > 300)     { sendAck(cmdId, false, "stale_or_future"); return; }
  if (seq <= lastSeq)                                         { sendAck(cmdId, false, "replay"); return; }
  if (pct < 0 || pct > 100)                                   { sendAck(cmdId, false, "out_of_range"); return; }
  if (end <= start || end <= now)                             { sendAck(cmdId, false, "bad_window"); return; }
  bool emergency = (priority == "emergency");
  if (!emergency && end - start > 12UL * 3600)                { sendAck(cmdId, false, "too_long"); return; }
  if (!emergency && lastAcceptedAt && now - lastAcceptedAt < 60) { sendAck(cmdId, false, "rate_limit"); return; }
  // TODO (phase 7): schedule-consistency check + on-device ML anomaly score here

  lastSeq = seq; prefs.putUInt("seq", lastSeq); lastAcceptedAt = now;
  active.has = true; active.applied = false; active.cmdId = cmdId; active.pct = pct; active.start = start; active.end = end;
  sendAck(cmdId, true, "ok");
}

void onMqtt(char* t, byte* payload, unsigned int len) {
  String tp(t);
  if (tp == topic("cmd/limit")) handleLimitCommand((const char*)payload, len);
}

// ---------- MQTT ----------
void publishHello() {
  JsonDocument d;
  d["fw_version"] = FW_VERSION;
  JsonArray invs = d["inverters"].to<JsonArray>();
  JsonObject inv = invs.add<JsonObject>();
  inv["modbus_unit"] = INVERTER_UNIT; inv["manufacturer"] = invMfr; inv["model"] = invModel;
  inv["serial_no"] = invSerial; inv["rated_w"] = 0;
  String out; serializeJson(d, out);
  mqtt.publish(topic("hello").c_str(), out.c_str());
}

void ensureMqtt() {
  if (mqtt.connected()) return;
  String will = topic("status");
  Serial.print("MQTT connecting... ");
  if (mqtt.connect(DEV_ID.c_str(), will.c_str(), 1, true, "offline")) {
    Serial.println("connected");
    mqtt.publish(will.c_str(), "online", true);
    mqtt.subscribe(topic("cmd/#").c_str(), 1);
    if (invSerial.length()) publishHello();
  } else {
    Serial.printf("failed, state=%d (check certs, broker IP, time)\n", mqtt.state());
    delay(3000);
  }
}

void publishTelemetry() {
  uint16_t b[38];
  if (!readRegs(mInv + 2, b, 38)) { Serial.println("telemetry read failed"); return; }
  JsonDocument d;
  d["time"] = nowUtc();
  d["inverter_serial"] = invSerial;
  d["ac_power_w"]   = (int16_t)b[12] * pow10i((int16_t)b[13]);
  d["ac_voltage_v"] = b[8]  * pow10i((int16_t)b[11]);
  d["freq_hz"]      = b[14] * pow10i((int16_t)b[15]);
  d["dc_current_a"] = b[25] * pow10i((int16_t)b[26]);
  d["dc_voltage_v"] = b[27] * pow10i((int16_t)b[28]);
  d["state"]        = b[36];
  d["limit_pct"]    = (active.has && active.applied) ? active.pct : 100;
  d["cmd_id"]       = active.has ? active.cmdId : "";
  String out; serializeJson(d, out);
  mqtt.publish(topic("telemetry").c_str(), out.c_str());
  Serial.println(out);
}

// ---------- setup / loop ----------
void setup() {
  Serial.begin(115200);
  delay(1500);
  DEV_ID = deviceId();
  Serial.printf("\n=== Device ID: %s  (firmware %s) ===\n", DEV_ID.c_str(), FW_VERSION);

  prefs.begin("ctl", false);
  lastSeq = prefs.getUInt("seq", 0);

  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  while (WiFi.status() != WL_CONNECTED) { delay(500); Serial.print("."); }
  Serial.printf("\nWi-Fi OK, IP %s\n", WiFi.localIP().toString().c_str());

  configTime(0, 0, "pool.ntp.org", "time.google.com");   // UTC; TLS and replay checks need correct time
  while (nowUtc() < 1700000000) { delay(500); Serial.print("t"); }
  Serial.println(" time OK");

  mb.client();
  while (!discoverSunSpec()) { Serial.println("inverter not found, retrying..."); delay(3000); }

  tls.setCACert(CA_CERT);
  tls.setCertificate(DEVICE_CERT);
  tls.setPrivateKey(DEVICE_KEY);
  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setBufferSize(1024);
  mqtt.setCallback(onMqtt);
}

void loop() {
  ensureMqtt();
  mqtt.loop();
  mb.task();

  uint32_t now = nowUtc();
  if (active.has && !active.applied && now >= active.start && now < active.end) active.applied = applyLimit(active.pct);
  if (active.has && now >= active.end) { releaseLimit(); active.has = false; active.applied = false; }

  if (millis() - lastTelemetry > 5000) { lastTelemetry = millis(); publishTelemetry(); }
}
