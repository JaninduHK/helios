"""
Device registry: how the cloud knows which device belongs to which plant and inverter.

Identity chain:   owner -> plant (plant_id) -> IoT device (device_id) -> inverter(s) (inverter_id)
  * device_id  = "dev-" + the ESP32's factory MAC address (unique, burned into the chip)
  * the device proves it IS that device_id with its TLS client certificate (CN = device_id)
  * plant_id   = given by the platform when a plant is registered (e.g. "P0017")
  * inverter_id = built from the inverter's own serial number read over Modbus (SunSpec model 1)

Lifecycle:
  1. REGISTERED   - after flashing: device_id + certificate fingerprint + claim code stored
  2. COMMISSIONED - installer links the device to a plant using the claim code (QR sticker)
  3. ONLINE       - device connects over mutual TLS and reports its inverters ("hello")

Run:   pip install fastapi uvicorn
       uvicorn registry_api:app --reload
Docs:  http://127.0.0.1:8000/docs
"""
import hashlib, secrets, sqlite3, time
from contextlib import closing
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

DB = "registry.db"
app = FastAPI(title="Solar curtailment - device registry")

SCHEMA = """
CREATE TABLE IF NOT EXISTS plants (
  plant_id TEXT PRIMARY KEY, name TEXT, owner_name TEXT, ceb_account_no TEXT,
  plant_type TEXT CHECK (plant_type IN ('rooftop','ground')), capacity_kw REAL,
  tariff_lkr_kwh REAL, district TEXT, feeder_id TEXT, lat REAL, lon REAL);
CREATE TABLE IF NOT EXISTS devices (
  device_id TEXT PRIMARY KEY, cert_fingerprint TEXT UNIQUE, claim_hash TEXT,
  plant_id TEXT REFERENCES plants(plant_id), status TEXT, fw_version TEXT,
  registered_at INTEGER, commissioned_at INTEGER, last_seen INTEGER);
CREATE TABLE IF NOT EXISTS inverters (
  inverter_id TEXT PRIMARY KEY, device_id TEXT REFERENCES devices(device_id),
  plant_id TEXT REFERENCES plants(plant_id), modbus_unit INTEGER,
  manufacturer TEXT, model TEXT, serial_no TEXT, rated_w INTEGER);
"""

def db():
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    return con

def h(code: str) -> str:
    return hashlib.sha256(code.encode()).hexdigest()

class PlantIn(BaseModel):
    plant_id: str; name: str; owner_name: str; ceb_account_no: str
    plant_type: str; capacity_kw: float; tariff_lkr_kwh: float
    district: str = ""; feeder_id: str = ""; lat: float = 0; lon: float = 0

class DeviceIn(BaseModel):
    device_id: str; cert_fingerprint: str; fw_version: str = "0.1.0"

class CommissionIn(BaseModel):
    device_id: str; claim_code: str; plant_id: str

class InverterIn(BaseModel):
    modbus_unit: int; manufacturer: str; model: str; serial_no: str; rated_w: int = 0

class HelloIn(BaseModel):
    device_id: str; fw_version: str; inverters: list[InverterIn]

@app.post("/admin/plants")
def add_plant(p: PlantIn):
    with closing(db()) as con, con:
        con.execute("INSERT INTO plants VALUES (:plant_id,:name,:owner_name,:ceb_account_no,:plant_type,"
                    ":capacity_kw,:tariff_lkr_kwh,:district,:feeder_id,:lat,:lon)", p.model_dump())
    return {"ok": True, "plant_id": p.plant_id}

@app.post("/admin/devices")
def register_device(d: DeviceIn):
    """Step 1 - done by the team right after flashing and creating the device certificate."""
    claim = secrets.token_hex(4).upper()          # 8 characters, printed on the QR sticker
    with closing(db()) as con, con:
        con.execute("INSERT INTO devices (device_id, cert_fingerprint, claim_hash, status, fw_version, registered_at)"
                    " VALUES (?,?,?,?,?,?)", (d.device_id, d.cert_fingerprint, h(claim), "REGISTERED",
                                             d.fw_version, int(time.time())))
    return {"device_id": d.device_id, "claim_code": claim,
            "qr_text": f"SOLARRP|{d.device_id}|{claim}"}

@app.post("/commission")
def commission(c: CommissionIn):
    """Step 2 - the installer scans the QR sticker and chooses the plant."""
    with closing(db()) as con, con:
        dev = con.execute("SELECT * FROM devices WHERE device_id=?", (c.device_id,)).fetchone()
        if not dev or dev["claim_hash"] != h(c.claim_code):
            raise HTTPException(403, "unknown device or wrong claim code")
        if dev["status"] != "REGISTERED":
            raise HTTPException(409, "device already commissioned")
        if not con.execute("SELECT 1 FROM plants WHERE plant_id=?", (c.plant_id,)).fetchone():
            raise HTTPException(404, "unknown plant")
        con.execute("UPDATE devices SET plant_id=?, status='COMMISSIONED', commissioned_at=? WHERE device_id=?",
                    (c.plant_id, int(time.time()), c.device_id))
    return {"ok": True, "device_id": c.device_id, "plant_id": c.plant_id}

@app.post("/internal/hello")
def hello(m: HelloIn):
    """Step 3 - called by the MQTT bridge when a device publishes devices/<id>/hello.
    The broker has already checked the certificate, so device_id is trusted here."""
    with closing(db()) as con, con:
        dev = con.execute("SELECT * FROM devices WHERE device_id=?", (m.device_id,)).fetchone()
        if not dev or dev["status"] not in ("COMMISSIONED", "ONLINE"):
            raise HTTPException(403, "device not commissioned")
        for inv in m.inverters:
            inv_id = f"inv-{inv.manufacturer}-{inv.serial_no}".replace(" ", "")
            con.execute("INSERT OR REPLACE INTO inverters VALUES (?,?,?,?,?,?,?,?)",
                        (inv_id, m.device_id, dev["plant_id"], inv.modbus_unit, inv.manufacturer,
                         inv.model, inv.serial_no, inv.rated_w))
        con.execute("UPDATE devices SET status='ONLINE', fw_version=?, last_seen=? WHERE device_id=?",
                    (m.fw_version, int(time.time()), m.device_id))
    return {"ok": True, "plant_id": dev["plant_id"]}

@app.get("/plants/{plant_id}/devices")
def plant_devices(plant_id: str):
    """Used by Component 1's dispatcher: which devices must receive this plant's limit?"""
    with closing(db()) as con:
        rows = con.execute("SELECT device_id, status FROM devices WHERE plant_id=?", (plant_id,)).fetchall()
    return [dict(r) for r in rows]

@app.get("/devices/{device_id}")
def device_info(device_id: str):
    """Used by the telemetry bridge: which plant and inverters does this device belong to?"""
    with closing(db()) as con:
        dev = con.execute("SELECT * FROM devices WHERE device_id=?", (device_id,)).fetchone()
        if not dev:
            raise HTTPException(404, "unknown device")
        invs = con.execute("SELECT * FROM inverters WHERE device_id=?", (device_id,)).fetchall()
    d = dict(dev); d.pop("claim_hash")
    return {**d, "inverters": [dict(i) for i in invs]}
