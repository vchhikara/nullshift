#!/usr/bin/env bash
# One command for the local review screen. Usage: scripts/dev.sh start|stop [--db]|status
# start: database, Keycloak (rootless dev mode), demo data, realm, review app on 127.0.0.1:8400.
# stop:  review app and Keycloak. The database stays up (other work may use it). `stop --db` stops it too.
set -euo pipefail
[ "$(id -u)" -ne 0 ] || { echo "refuse: do not run as root" >&2; exit 1; }
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
SEC="$ROOT/var/secrets"; KCDIR="$ROOT/.tools/keycloak-dl/keycloak-26.8.2"; KCLOG="$ROOT/var/kc/kc.log"
KC_URL="${NS_KC_URL:-http://127.0.0.1:8180}"; PORT="${NS_REVIEW_PORT:-8400}"
up() { curl -s -m 2 -o /dev/null -w '%{http_code}' "$1" 2>/dev/null || true; }
wait_for() { # url, expected-code-regex, seconds, label
  for _ in $(seq "$3"); do [[ "$(up "$1")" =~ $2 ]] && return 0; sleep 1; done
  echo "timeout: $4 did not start. See $5" >&2; exit 1; }
alive() { [ -s "$1" ] && kill -0 "$(cat "$1")" 2>/dev/null; }
kill_pid() { alive "$1" && { kill "$(cat "$1")"; for _ in $(seq 20); do alive "$1" || break; sleep .5; done; }; rm -f "$1"; }

case "${1:-}" in
start)
  umask 077; mkdir -p "$SEC" "$ROOT/var/kc"
  scripts/pg/pg.sh status >/dev/null 2>&1 || scripts/pg/pg.sh start
  [ -d "$KCDIR" ] || { echo "Keycloak is missing: see docs/evidence/keycloak-rootless.md" >&2; exit 1; }
  [ -s "$SEC/kcadmin" ] || openssl rand -hex 16 > "$SEC/kcadmin"
  if [ "$(up "$KC_URL/realms/master")" != 200 ]; then
    ( cd "$KCDIR"; export KC_BOOTSTRAP_ADMIN_USERNAME=admin KC_BOOTSTRAP_ADMIN_PASSWORD="$(cat "$SEC/kcadmin")"
      setsid nohup bin/kc.sh start-dev --http-host=127.0.0.1 --http-port=8180 >"$KCLOG" 2>&1 </dev/null &
      echo $! > "$ROOT/var/kc/kc.pid" )
    wait_for "$KC_URL/realms/master" '^200$' 120 Keycloak "$KCLOG"
  fi
  ids="$(uv run python scripts/dev_seed.py)"
  tenant="$(jq -r .tenant <<<"$ids")"; domain="$(jq -r .domain <<<"$ids")"
  # The realm is rebuilt on every start: new sign-in password, tenant and domain match the demo data.
  uv run python deploy/oidc/setup_realm.py "$KC_URL" "$(cat "$SEC/kcadmin")" "$tenant" "$domain" \
    | jq -r .password > "$SEC/kc_users"
  kill_pid var/review.pid  # a running app holds the old realm keys
  setsid nohup uv run python -m nullshift.review >"$ROOT/var/review.log" 2>&1 </dev/null &
  echo $! > var/review.pid
  wait_for "http://127.0.0.1:$PORT/signed-out" '^200$' 60 "review app" var/review.log
  echo "Review screen: http://127.0.0.1:$PORT/batches"
  echo "Sign in as rita (reviewer) or alan (approver). The password is in var/secrets/kc_users." ;;
stop)
  kill_pid var/review.pid; kill_pid var/kc/kc.pid
  [ "${2:-}" = "--db" ] && scripts/pg/pg.sh stop || true
  echo stopped ;;
status)
  echo "database : $(scripts/pg/pg.sh status >/dev/null 2>&1 && echo up || echo down)"
  echo "keycloak : $([ "$(up "$KC_URL/realms/master")" = 200 ] && echo up || echo down)  $KC_URL"
  echo "review   : $([ "$(up "http://127.0.0.1:$PORT/signed-out")" = 200 ] && echo up || echo down)  http://127.0.0.1:$PORT/batches" ;;
*) echo "usage: $0 start|stop [--db]|status" >&2; exit 2 ;;
esac
