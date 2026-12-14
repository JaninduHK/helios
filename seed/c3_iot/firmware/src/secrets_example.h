// Copy this file to secrets.h and fill it in. NEVER commit secrets.h to GitHub
// (add "firmware/src/secrets.h" to .gitignore).
#pragma once

// ---- Wi-Fi ----
#define WIFI_SSID     "your-wifi"
#define WIFI_PASSWORD "your-password"

// ---- MQTT broker (the laptop running Mosquitto) ----
#define MQTT_HOST "192.168.1.50"      // must match the broker certificate (make_certs.sh broker <this>)
#define MQTT_PORT 8883

// ---- Inverter (Modbus TCP simulator for now) ----
#define INVERTER_IP   192, 168, 1, 50  // PC running sunspec_sim.py --tcp
#define INVERTER_PORT 5020
#define INVERTER_UNIT 1

// ---- Certificates (paste the full PEM text, including BEGIN/END lines) ----
// certs/ca.crt
static const char CA_CERT[] = R"PEM(
-----BEGIN CERTIFICATE-----
...paste certs/ca.crt here...
-----END CERTIFICATE-----
)PEM";

// certs/<device-id>.crt   (create it AFTER the device has printed its ID once)
static const char DEVICE_CERT[] = R"PEM(
-----BEGIN CERTIFICATE-----
...paste certs/dev-XXXXXXXXXXXX.crt here...
-----END CERTIFICATE-----
)PEM";

// certs/<device-id>.key
static const char DEVICE_KEY[] = R"PEM(
-----BEGIN EC PRIVATE KEY-----
...paste certs/dev-XXXXXXXXXXXX.key here...
-----END EC PRIVATE KEY-----
)PEM";

// certs/ops_signing.pub  (public key used to CHECK command signatures)
static const char OPS_PUBLIC_KEY_PEM[] = R"PEM(
-----BEGIN PUBLIC KEY-----
...paste certs/ops_signing.pub here...
-----END PUBLIC KEY-----
)PEM";
