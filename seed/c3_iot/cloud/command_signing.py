"""
Sign and verify curtailment commands (ECDSA P-256 + SHA-256).

The signature covers a fixed "canonical" string built from the fields in a fixed
order, so the ESP32 can rebuild exactly the same string without a JSON library
quirk changing the bytes:

    v1|cmd_id|device_id|limit_pct|start|end|issued_at|seq|priority|key_id

Times are Unix epoch seconds (UTC) - easy to compare on the ESP32.
pip install cryptography
"""
import base64, json, time, uuid
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

FIELDS = ["cmd_id", "device_id", "limit_pct", "start", "end", "issued_at", "seq", "priority", "key_id"]

def canonical(cmd: dict) -> bytes:
    return ("v1|" + "|".join(str(cmd[f]) for f in FIELDS)).encode()

def sign_command(cmd: dict, private_key_pem: bytes) -> dict:
    key = serialization.load_pem_private_key(private_key_pem, password=None)
    sig_der = key.sign(canonical(cmd), ec.ECDSA(hashes.SHA256()))   # DER, as mbedTLS expects
    return {**cmd, "sig": base64.b64encode(sig_der).decode()}

def verify_command(signed: dict, public_key_pem: bytes) -> bool:
    pub = serialization.load_pem_public_key(public_key_pem)
    try:
        pub.verify(base64.b64decode(signed["sig"]), canonical(signed), ec.ECDSA(hashes.SHA256()))
        return True
    except Exception:
        return False

def new_limit_command(device_id: str, limit_pct: int, start: int, end: int, seq: int,
                      priority: str = "normal", key_id: str = "ops-2026-01") -> dict:
    return {
        "cmd_id": "c-" + uuid.uuid4().hex[:12],
        "device_id": device_id,
        "limit_pct": int(limit_pct),
        "start": int(start),
        "end": int(end),
        "issued_at": int(time.time()),
        "seq": int(seq),
        "priority": priority,
        "key_id": key_id,
    }

if __name__ == "__main__":
    import sys
    # demo: python command_signing.py certs/ops_signing.key dev-24A1B2C3D4E5 70
    key_path, device_id, pct = sys.argv[1], sys.argv[2], int(sys.argv[3])
    now = int(time.time())
    cmd = new_limit_command(device_id, pct, now, now + 6 * 3600, seq=now)
    print(json.dumps(sign_command(cmd, open(key_path, "rb").read()), indent=2))
