"""
Cloud-side MQTT bridge (runs next to the broker and the registry API).

* Listens to every device:   devices/+/hello, devices/+/telemetry, devices/+/ack, devices/+/security
* Uses the registry to turn device_id -> plant_id, then stores or forwards the data
  (Component 2 reads telemetry from here; Component 1 calls send_plant_limit()).
* Sends signed curtailment commands to every device of a plant.

pip install "paho-mqtt>=2" requests cryptography
Needs a certificate with CN=platform-bridge:   ./make_certs.sh device platform-bridge
"""
import json, time, requests
import paho.mqtt.client as mqtt
from command_signing import new_limit_command, sign_command

BROKER, PORT = "192.168.1.50", 8883            # broker PC address
REGISTRY = "http://127.0.0.1:8000"
SIGNING_KEY = open("certs/ops_signing.key", "rb").read()
_plant_cache = {}                               # device_id -> plant_id

def plant_of(device_id):
    if device_id not in _plant_cache:
        r = requests.get(f"{REGISTRY}/devices/{device_id}", timeout=5)
        r.raise_for_status()
        _plant_cache[device_id] = r.json()["plant_id"]
    return _plant_cache[device_id]

def on_connect(client, userdata, flags, reason_code, properties):
    print("bridge connected:", reason_code)
    for t in ("hello", "telemetry", "ack", "security", "status"):
        client.subscribe(f"devices/+/{t}", qos=1)

def on_message(client, userdata, msg):
    _, device_id, kind = msg.topic.split("/", 2)          # the topic itself says which device sent it
    data = msg.payload.decode()
    try:
        if kind == "hello":
            body = json.loads(data)
            body["device_id"] = device_id                 # trust the topic (checked by broker ACL), not the payload
            print("hello ->", requests.post(f"{REGISTRY}/internal/hello", json=body, timeout=5).json())
        elif kind == "telemetry":
            t = json.loads(data)
            t["plant_id"] = plant_of(device_id)
            print("telemetry", device_id, "->", t["plant_id"], t.get("ac_power_w"), "W", t.get("limit_pct"), "%")
            # TODO: insert into TimescaleDB and/or forward to Component 2
        else:
            print(kind, device_id, data)
    except Exception as e:
        print("error handling", msg.topic, e)

_seq = int(time.time())
def send_plant_limit(client, plant_id, limit_pct, start, end, priority="normal"):
    """Called by Component 1's allocation result: one limit per plant."""
    global _seq
    devices = requests.get(f"{REGISTRY}/plants/{plant_id}/devices", timeout=5).json()
    for d in devices:
        _seq += 1
        cmd = sign_command(new_limit_command(d["device_id"], limit_pct, start, end, _seq, priority), SIGNING_KEY)
        client.publish(f"devices/{d['device_id']}/cmd/limit", json.dumps(cmd), qos=1)
        print("sent", cmd["cmd_id"], "to", d["device_id"], limit_pct, "%")

if __name__ == "__main__":
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="platform-bridge")
    c.tls_set(ca_certs="certs/ca.crt", certfile="certs/platform-bridge.crt", keyfile="certs/platform-bridge.key")
    c.on_connect, c.on_message = on_connect, on_message
    c.connect(BROKER, PORT)
    c.loop_start()
    time.sleep(2)
    # demo: limit plant P0017 to 70 % for the next 30 minutes
    now = int(time.time())
    send_plant_limit(c, "P0017", 70, now, now + 1800)
    while True:
        time.sleep(1)
