# IoT starter kit – Secure IoT Inverter Controller

Follow the step-by-step guide in the "Build steps" tab of the IoT Component Guide doc.

```
simulator/
  sunspec_sim.py        SunSpec inverter simulator (Modbus TCP or RS-485)      [tested]
  test_client.py        reads the simulator and applies a 60 % limit           [tested]
cloud/
  make_certs.sh         CA, broker, device and command-signing keys (OpenSSL)  [tested]
  mosquitto.conf        broker with mutual TLS                                  [tested]
  acl.conf              each device may only use its own topics                [tested]
  registry_api.py       plants, devices, inverters, commissioning (FastAPI)    [tested]
  command_signing.py    sign / verify curtailment commands (ECDSA P-256)       [tested]
  mqtt_bridge.py        device_id -> plant_id, telemetry in, signed limits out [tested]
firmware/
  platformio.ini        ESP32-S3 project (VS Code + PlatformIO)
  src/main.cpp          starter firmware                                        [NOT compiled yet]
  src/secrets_example.h copy to secrets.h and fill in (never commit it)
```

Python: use a virtual environment.

```
python -m venv .venv
.venv\Scripts\activate          (Windows)   |   source .venv/bin/activate   (Linux/Mac)
pip install "pymodbus[serial]==3.8.6" fastapi uvicorn "paho-mqtt>=2" requests cryptography
```

Note: keep pymodbus at 3.8.6 – newer releases changed the simulator API.

"Tested" means the part was run end to end on a Linux machine (simulator + client, certificates,
broker with ACLs, registry, bridge, and two simulated devices). The firmware could not be compiled
there, so expect small fixes on the first PlatformIO build.

Security: never commit certs/*.key, ops_signing.key or firmware/src/secrets.h. Add them to .gitignore.
