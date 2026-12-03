#!/usr/bin/env bash
# Checks a running LAN stack (scripts/dev.sh start --lan) with curl. Prints each check and its result.
# Usage: scripts/lan_check.sh [lan-ip]   (default: the address in var/dev.mode)
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
IP="${1:-$(cat var/dev.mode 2>/dev/null)}"; [[ "$IP" =~ ^[0-9.]+$ ]] || { echo "no LAN address: start with scripts/dev.sh start --lan" >&2; exit 2; }
UI="http://$IP:8500"; KC="http://$IP:8180"; FAIL=0
code() { curl -s -m 4 -o /dev/null -w '%{http_code}' "$@" 2>/dev/null; }
check() { # label, expected, actual
  if [ "$2" = "$3" ]; then echo "PASS  $1 ($3)"; else echo "FAIL  $1 (expected $2, got $3)"; FAIL=1; fi; }
closed() { # label, port: the connect must fail
  out="$(curl -s -m 3 -o /dev/null -w '%{http_code}' "http://$IP:$2/" 2>&1; echo "curl exit $?")"
  rc="${out##*curl exit }"
  if [ "$rc" != 0 ]; then echo "PASS  $1 refused on $IP:$2 (curl exit $rc)"; else echo "FAIL  $1 answers on $IP:$2"; FAIL=1; fi; }

echo "== open on $IP =="
check "UI sign-out page" 200 "$(code "$UI/signed-out")"
check "Keycloak realm" 200 "$(code "$KC/realms/nullshift")"
loc="$(curl -s -m 4 -o /dev/null -w '%{redirect_url}' "$UI/login")"
case "$loc" in "$KC/realms/nullshift/protocol/openid-connect/auth?"*) echo "PASS  sign-in redirect uses the LAN host";; *) echo "FAIL  sign-in redirect: $loc"; FAIL=1;; esac
case "$loc" in *"redirect_uri=http%3A%2F%2F$IP%3A8500%2Fcallback"*) echo "PASS  callback URI uses the LAN host";; *) echo "FAIL  callback URI: $loc"; FAIL=1;; esac
issuer="$(curl -s -m 4 "$KC/realms/nullshift/.well-known/openid-configuration" | jq -r .issuer)"
check "token issuer" "$KC/realms/nullshift" "$issuer"

echo "== Host header =="
check "UI wrong Host refused" 421 "$(code -H 'Host: evil.example:8500' "$UI/batches")"
check "UI loopback Host refused in LAN mode" 421 "$(code -H 'Host: 127.0.0.1:8500' "$UI/batches")"
check "Keycloak wrong Host refused" 421 "$(code -H 'Host: evil.example:8180' "$KC/realms/nullshift")"

echo "== admin console and other paths on the Keycloak filter =="
for p in /admin/ /admin/master/console/ /realms/master /realms/master/protocol/openid-connect/certs /metrics /health/ready /%61dmin/realms //admin/realms /realms/nullshift/../master; do
  check "blocked $p" 403 "$(code --path-as-is "$KC$p")"; done
check "password grant refused" 403 "$(code -X POST -d 'grant_type=password&client_id=nullshift-api&username=rita&password=x' "$KC/realms/nullshift/protocol/openid-connect/token")"

echo "== closed on $IP =="
closed "review app" 8400
closed "database" 54329
echo "== listening sockets =="
ss -ltnH 2>/dev/null | awk '{print $4}' | grep -E ':(8400|8500|8180|54329)$' | sort
ss -ltnH 2>/dev/null | awk '{print $4}' | grep -E '^(0\.0\.0\.0|\*|\[::\]):(8400|8500|8180|54329)$' && { echo "FAIL  a port listens on all addresses"; FAIL=1; } || echo "PASS  no port listens on 0.0.0.0"
[ "$FAIL" = 0 ] && echo "ALL PASS" || { echo "SOME CHECKS FAILED"; exit 1; }
