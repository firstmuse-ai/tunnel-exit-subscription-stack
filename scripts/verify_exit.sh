#!/bin/bash
# Verify a deployed chain the way a phone would use it.
# Prereqs: a temporary xray client config pointing at the deployed
# subscription (same host, port, path, UUID), listening on a local
# SOCKS port <CLIENT_SOCKS_PORT>.
# Usage: CLIENT_SOCKS_PORT=<port> ./verify_exit.sh
set -u
SOCKS="127.0.0.1:${CLIENT_SOCKS_PORT:-<CLIENT_SOCKS_PORT>}"
FAIL=0

echo "== generate_204 x3 via deployed chain =="
for i in 1 2 3; do
  code=$(curl -s -m 15 --socks5-hostname "$SOCKS" -o /dev/null -w '%{http_code}' http://www.gstatic.com/generate_204)
  echo "try $i: $code"
  [ "$code" = "204" ] || FAIL=1
done

echo "== exit attribution =="
# Replace with your preferred IP-info endpoint; check ASN and the
# hosting/proxy flags against the expected exit before delivering.
curl -s -m 15 --socks5-hostname "$SOCKS" https://ipinfo.io/json || FAIL=1
echo

echo "== real-site HTTPS + certificate sanity =="
# A 204 pass with a broken cert chain here means the exit intercepts TLS:
# dead end D2 in README, do not deliver as a general node.
for url in https://example.com https://www.wikipedia.org; do
  code=$(curl -s -m 20 --socks5-hostname "$SOCKS" -o /dev/null -w '%{http_code}' "$url")
  echo "$url -> $code"
  [ "$code" = "200" ] || FAIL=1
done

[ "$FAIL" = "0" ] && echo "VERIFY OK" || { echo "VERIFY FAILED"; exit 1; }
