/**
 * GRIDGUARD AI — ESP32 + PZEM-004T Energy Monitoring Client
 *
 * Reads Voltage (V), Current (A), Active Power (W), Energy (kWh),
 * Frequency (Hz), and Power Factor from PZEM-004T v3.0 over UART2
 * and posts authenticated JSON telemetry to FastAPI /api/v1/iot/readings.
 *
 * Security:
 * - Never hardcode production API keys in shared repositories.
 * - Register this device in GRIDGUARD AI -> IoT Devices to obtain X-Device-Key.
 * - Use HTTPS in production (WiFiClientSecure with root CA certificate).
 */

#include <WiFi.h>
#include <HTTPClient.h>
#include <PZEM004Tv30.h>
#include <time.h>

// --- Wi-Fi & Backend Configuration ---
const char* WIFI_SSID     = "YOUR_WIFI_SSID";
const char* WIFI_PASSWORD = "YOUR_WIFI_PASSWORD";
const char* API_ENDPOINT  = "http://YOUR_BACKEND_HOST:8000/api/v1/iot/readings";

// --- Registered Device Identity ---
const char* DEVICE_ID     = "ESP32_001";
const char* METER_ID      = "MTR001";
const char* DEVICE_KEY    = "YOUR_GENERATED_GG_DEV_API_KEY";

// PZEM-004T v3.0 on ESP32 HardwareSerial2 (RX=16, TX=17)
PZEM004Tv30 pzem(Serial2, 16, 17);

const unsigned long POST_INTERVAL_MS = 10000;
unsigned long lastPostAt = 0;

String getIsoTimestamp() {
  struct tm timeinfo;
  if (!getLocalTime(&timeinfo)) {
    return "";
  }
  char buf[32];
  strftime(buf, sizeof(buf), "%Y-%m-%dT%H:%M:%SZ", &timeinfo);
  return String(buf);
}

void setup() {
  Serial.begin(115200);
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  Serial.print("Connecting to Wi-Fi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nWi-Fi connected: " + WiFi.localIP().toString());
  configTime(0, 0, "pool.ntp.org", "time.nist.gov");
}

void loop() {
  if (millis() - lastPostAt < POST_INTERVAL_MS) {
    delay(100);
    return;
  }
  lastPostAt = millis();

  float voltage = pzem.voltage();
  float current = pzem.current();
  float power   = pzem.power();
  float energy  = pzem.energy();
  float freq    = pzem.frequency();
  float pf      = pzem.pf();

  if (isnan(voltage) || isnan(current) || isnan(power) || isnan(energy)) {
    Serial.println("PZEM-004T read failed; skipping telemetry cycle.");
    return;
  }

  String ts = getIsoTimestamp();
  String payload = "{";
  payload += "\"device_id\":\"" + String(DEVICE_ID) + "\",";
  payload += "\"meter_id\":\"" + String(METER_ID) + "\",";
  payload += "\"voltage\":" + String(voltage, 2) + ",";
  payload += "\"current\":" + String(current, 3) + ",";
  payload += "\"power\":" + String(power, 2) + ",";
  payload += "\"energy_kwh\":" + String(energy, 4);
  if (!isnan(pf))   payload += ",\"power_factor\":" + String(pf, 3);
  if (!isnan(freq)) payload += ",\"frequency_hz\":" + String(freq, 2);
  if (ts.length() > 0) payload += ",\"timestamp\":\"" + ts + "\"";
  payload += "}";

  if (WiFi.status() == WL_CONNECTED) {
    HTTPClient http;
    http.begin(API_ENDPOINT);
    http.addHeader("Content-Type", "application/json");
    http.addHeader("X-Device-ID", DEVICE_ID);
    http.addHeader("X-Device-Key", DEVICE_KEY);

    int statusCode = http.POST(payload);
    String body = http.getString();
    Serial.printf("POST %d -> %s\n", statusCode, body.c_str());
    http.end();
  }
}
