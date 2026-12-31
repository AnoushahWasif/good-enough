#!/usr/bin/env bash
# Asks a running service what the tests can't: a real server, over a real connection.
set -euo pipefail
url=http://127.0.0.1:8000
curl -fsS --retry 60 --retry-delay 1 --retry-all-errors "$url/health"

ask() { curl -sS -o /tmp/answer -w '%{http_code}' -H 'content-type: application/json' "$@" "$url/classify"; }
expect() { [ "$1" = "$2" ] || { echo "expected $2, got $1: $(cat /tmp/answer)"; exit 1; }; }

expect "$(ask -d '{"text": "SQL injection in the login form"}')" 200
grep -q '"cwe":"CWE-89"' /tmp/answer
expect "$(ask -d '{"text": ""}')" 422
head -c 40000 /dev/zero | tr '\0' ' ' > /tmp/large
expect "$(ask --data-binary @/tmp/large)" 413
expect "$(ask -H 'transfer-encoding: chunked' -d '{"text": "x"}')" 411
# Four were sent above, the limit is 60 a minute, and a new minute can start in between.
for _ in $(seq 130); do code=$(ask -d '{"text": "x"}'); [ "$code" = 429 ] && break; done
expect "$code" 429
echo "the service works"
