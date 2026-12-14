#!/usr/bin/env bash
# Creates a private certificate authority (CA), a broker certificate and one
# certificate per IoT device. Run on the laptop that hosts the broker.
#
#   ./make_certs.sh ca                      # once: create the CA
#   ./make_certs.sh broker 192.168.1.50     # once: broker cert (use the broker PC's IP or hostname)
#   ./make_certs.sh device dev-24A1B2C3D4E5 # once per ESP32 (use the device ID it prints)
#
# Keep certs/ca.key secret. Never commit *.key files to GitHub.
set -euo pipefail
mkdir -p certs && cd certs

case "${1:-}" in
  ca)
    openssl ecparam -name prime256v1 -genkey -noout -out ca.key
    openssl req -x509 -new -key ca.key -sha256 -days 1825 -subj "/CN=SolarRP Root CA" -out ca.crt
    echo "CA created: certs/ca.crt" ;;
  broker)
    HOST="${2:?give the broker IP or hostname}"
    if [[ "$HOST" =~ ^[0-9.]+$ ]]; then SAN="IP:$HOST"; else SAN="DNS:$HOST"; fi
    openssl ecparam -name prime256v1 -genkey -noout -out broker.key
    openssl req -new -key broker.key -subj "/CN=$HOST" -out broker.csr
    printf "subjectAltName=%s\nextendedKeyUsage=serverAuth\n" "$SAN" > broker.ext
    openssl x509 -req -in broker.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 825 -sha256 -extfile broker.ext -out broker.crt
    echo "Broker cert created for $HOST" ;;
  device)
    DEV="${2:?give the device ID, e.g. dev-24A1B2C3D4E5}"
    openssl ecparam -name prime256v1 -genkey -noout -out "$DEV.key"
    openssl req -new -key "$DEV.key" -subj "/CN=$DEV" -out "$DEV.csr"
    printf "extendedKeyUsage=clientAuth\n" > client.ext
    openssl x509 -req -in "$DEV.csr" -CA ca.crt -CAkey ca.key -CAcreateserial -days 825 -sha256 -extfile client.ext -out "$DEV.crt"
    echo "Device cert created: certs/$DEV.crt (CN=$DEV)"
    echo "SHA-256 fingerprint (store in the device registry):"
    openssl x509 -in "$DEV.crt" -noout -fingerprint -sha256 ;;
  ops-key)
    # key pair the platform uses to SIGN curtailment commands (separate from TLS)
    openssl ecparam -name prime256v1 -genkey -noout -out ops_signing.key
    openssl ec -in ops_signing.key -pubout -out ops_signing.pub
    echo "Command-signing keys created: ops_signing.key (secret), ops_signing.pub (goes into the firmware)" ;;
  *) echo "usage: $0 ca | broker <host> | device <device-id> | ops-key"; exit 1 ;;
esac
