#!/usr/bin/env bash
# Generate a throwaway CA and a localhost TLS certificate for Pocket ID.
#
# TREK refuses a plain-HTTP OIDC issuer when NODE_ENV=production (the image
# default), so Pocket ID serves HTTPS with this certificate and TREK trusts the
# CA through NODE_EXTRA_CA_CERTS. Files land in ./certs (gitignored) and are
# only (re)generated when missing.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")"
mkdir -p certs
cd certs

if [[ -s ca.pem && -s localhost.pem && -s localhost-key.pem ]]; then
    echo "certs already present in $(pwd)"
    exit 0
fi

openssl req -x509 -newkey rsa:2048 -nodes -days 3650 \
    -subj "/CN=hatrek-e2e test CA" \
    -addext "basicConstraints=critical,CA:TRUE" \
    -addext "keyUsage=critical,keyCertSign,cRLSign" \
    -keyout ca-key.pem -out ca.pem 2>/dev/null

openssl req -newkey rsa:2048 -nodes -subj "/CN=localhost" \
    -keyout localhost-key.pem -out localhost.csr 2>/dev/null

cat >localhost.ext <<'EOF'
basicConstraints=CA:FALSE
keyUsage=critical,digitalSignature,keyEncipherment
extendedKeyUsage=serverAuth
subjectAltName=DNS:localhost,IP:127.0.0.1
EOF

openssl x509 -req -in localhost.csr -CA ca.pem -CAkey ca-key.pem -CAcreateserial \
    -days 3650 -extfile localhost.ext -out localhost.pem 2>/dev/null

rm -f localhost.csr localhost.ext ca.srl
# Both containers run as non-root users; the key is test-only.
chmod 0644 ./*.pem
echo "generated test certificates in $(pwd)"
