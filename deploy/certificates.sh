#!/usr/bin/env bash
# Makes an authority that only this setup trusts, and one certificate for the four names behind Nginx.
set -euo pipefail
mkdir -p "$(dirname "$0")/certificates" && cd "$(dirname "$0")/certificates"
[ -f server.crt ] && exit 0
export MSYS_NO_PATHCONV=1
openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj "/CN=Late Check-in test authority" -keyout ca.key -out own-ca.crt 2>/dev/null
openssl req -newkey rsa:2048 -nodes -subj "/CN=hooks.kelp-lane.example" -keyout server.key -out server.csr 2>/dev/null
printf 'subjectAltName=DNS:hooks.kelp-lane.example,DNS:api.hostaway.com,DNS:api.airtable.com' > names.ext
openssl x509 -req -in server.csr -CA own-ca.crt -CAkey ca.key -CAcreateserial -days 30 -extfile names.ext -out server.crt 2>/dev/null
cp own-ca.crt ca.crt
rm -f ca.key server.csr names.ext ./*.srl
chmod 644 ./*
