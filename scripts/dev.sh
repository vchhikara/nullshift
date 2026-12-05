#!/usr/bin/env bash
# One command for the local review screen. Usage: scripts/dev.sh start [--ui] [--lan]|stop [--db]|status
# start:       database, Keycloak (rootless dev mode), demo data, realm, review app on 127.0.0.1:8400.
# start --ui:  also the Rust UI on 127.0.0.1:8500.
# start --lan: LAN mode (opt-in). Also the Rust UI (8500) and a filter in front of Keycloak (8180), both bound to
#              ONE private address: the address of the default-route interface, or NS_LAN_IP. Never 0.0.0.0.
#              The review app (8400), the database and Keycloak itself stay on 127.0.0.1. See runbooks/review-launch.md.
# stop:        all of the above except the database. `stop --db` stops it too.
set -euo pipefail
[ "$(id -u)" -ne 0 ] || { echo "refuse: do not run as root" >&2; exit 1; }
ROOT="$(cd "$(dirname "$0")/.." && pwd)"; cd "$ROOT"
SEC="$ROOT/var/secrets"; KCDIR="$ROOT/.tools/keycloak-dl/keycloak-26.8.2"; KCLOG="$ROOT/var/kc/kc.log"
KC_ADMIN="http://127.0.0.1:8180"  # Keycloak itself: loopback only. The launcher and the filter use this.
KC_URL="${NS_KC_URL:-$KC_ADMIN}"; PORT="${NS_REVIEW_PORT:-8400}"; UIPORT=8500
up() { curl -s -m 2 -o /dev/null -w '%{http_code}' "$1" 2>/dev/null || true; }
wait_for() { # url, expected-code-regex, seconds, label, log
  for _ in $(seq "$3"); do [[ "$(up "$1")" =~ $2 ]] && return 0; sleep 1; done
  echo "timeout: $4 did not start. See $5" >&2; exit 1; }
alive() { [ -s "$1" ] && kill -0 "$(cat "$1")" 2>/dev/null; }
kill_pid() { alive "$1" && { kill "$(cat "$1")"; for _ in $(seq 20); do alive "$1" || break; sleep .5; done; }; rm -f "$1"; }

case "${1:-}" in
start)
  mkdir -p "$ROOT/var"; chmod 700 "$ROOT/var"  # logs, pid files and artifacts are closed to other users
  shift; LAN="${NS_LAN_IP:-}"; UI=0
  for a in "$@"; do case "$a" in
    --lan) [ -n "$LAN" ] || LAN="$(ip -4 route get 1.1.1.1 2>/dev/null | sed -n 's/.* src \([0-9.]*\).*/\1/p' | head -1)"
           [ -n "$LAN" ] || { echo "refuse: no default-route address found. Set NS_LAN_IP=<private address>." >&2; exit 1; } ;;
    --ui) UI=1 ;;
    *) echo "usage: $0 start [--ui] [--lan]" >&2; exit 2 ;; esac; done
  UIHOST=127.0.0.1; KC_ADMIN_URL="$KC_URL"
  if [ -n "$LAN" ]; then  # only a private (RFC 1918) IPv4 address is accepted
    LAN="$(NS_CHK="$LAN" uv run python -c "import os; from nullshift.review.kc_gate import lan_address as f; print(f(os.environ['NS_CHK']))" 2>/dev/null)" \
      || { echo "refuse: the address is not a private LAN address (10/8, 172.16/12, 192.168/16)." >&2; exit 1; }
    KC_URL="http://$LAN:8180"; KC_ADMIN_URL="$KC_ADMIN"; UI=1; UIHOST="$LAN"
  fi
  umask 077; mkdir -p "$SEC" "$ROOT/var/kc"
  kill_pid var/ui.pid; kill_pid var/kcgate.pid; rm -f var/dev.mode
  scripts/pg/pg.sh status >/dev/null 2>&1 || scripts/pg/pg.sh start
  [ -d "$KCDIR" ] || { echo "Keycloak is missing: see docs/evidence/keycloak-rootless.md" >&2; exit 1; }
  [ -s "$SEC/kcadmin" ] || openssl rand -hex 16 > "$SEC/kcadmin"
  [ -s "$SEC/artifact_key" ] || uv run python scripts/make_artifact_key.py  # artifacts are encrypted by default (G5)
  if [ "$(up "$KC_ADMIN_URL/realms/master")" != 200 ]; then
    ( cd "$KCDIR"; export KC_BOOTSTRAP_ADMIN_USERNAME=admin KC_BOOTSTRAP_ADMIN_PASSWORD="$(cat "$SEC/kcadmin")"
      setsid nohup bin/kc.sh start-dev --http-host=127.0.0.1 --http-port=8180 >"$KCLOG" 2>&1 </dev/null &
      echo $! > "$ROOT/var/kc/kc.pid" )
    wait_for "$KC_ADMIN_URL/realms/master" '^200$' 120 Keycloak "$KCLOG"
  fi
  ids="$(uv run python scripts/dev_seed.py)"
  tenant="$(jq -r .tenant <<<"$ids")"; domain="$(jq -r .domain <<<"$ids")"
  # The realm is rebuilt on every start: new sign-in password, tenant and domain match the demo data.
  # With NS_LAN_IP set it also registers the exact redirect URIs of the LAN host (no wildcards).
  NS_LAN_IP="$LAN" uv run python deploy/oidc/setup_realm.py "$KC_ADMIN_URL" "$(cat "$SEC/kcadmin")" "$tenant" "$domain" \
    | jq -r .password > "$SEC/kc_users"
  kill_pid var/review.pid  # a running app holds the old realm keys
  if [ -n "$LAN" ]; then  # the filter: the only way to Keycloak from the LAN. It refuses the admin console.
    NS_LAN_IP="$LAN" NS_KC_UPSTREAM="$KC_ADMIN" setsid nohup uv run python -m nullshift.review.kc_gate >"$ROOT/var/kcgate.log" 2>&1 </dev/null &
    echo $! > var/kcgate.pid
    wait_for "$KC_URL/realms/nullshift" '^200$' 30 "Keycloak filter" var/kcgate.log
  fi
  NS_KC_URL="$KC_URL" setsid nohup uv run python -m nullshift.review >"$ROOT/var/review.log" 2>&1 </dev/null &
  echo $! > var/review.pid
  wait_for "http://127.0.0.1:$PORT/signed-out" '^200$' 60 "review app" var/review.log
  if [ "$UI" = 1 ]; then
    ( cd ui-rs && cargo build --release -p ns-ui -q )
    NS_LAN_IP="${LAN:-127.0.0.1}" NS_KC_URL="$KC_URL" setsid nohup ui-rs/target/release/ns-ui >"$ROOT/var/ui.log" 2>&1 </dev/null &
    echo $! > var/ui.pid
    wait_for "http://$UIHOST:$UIPORT/signed-out" '^200$' 30 "Rust UI" var/ui.log
  fi
  echo "${LAN:-loopback}" > var/dev.mode
  echo "Review screen (Python): http://127.0.0.1:$PORT/batches"
  [ "$UI" = 1 ] && echo "Review screen (Rust):   http://$UIHOST:$UIPORT/batches"
  echo "Sign in as rita (reviewer) or alan (approver). The password is in var/secrets/kc_users."
  if [ -n "$LAN" ]; then cat <<WARN

WARNING: LAN mode is on. Anyone on this network can reach http://$LAN:$UIPORT and http://$LAN:8180.
 - It uses plain HTTP. The sign-in password crosses the network in clear text. Use it on a network you trust.
 - Keycloak runs in dev mode (embedded database, no TLS). A filter on :8180 refuses the admin console,
   the master realm, metrics, health and the password grant. This filter is not a full web firewall.
 - Open on $LAN: 8500 (Rust UI) and 8180 (Keycloak filter). Closed: 8400 (review app), the database, Keycloak itself.
 - Cookies have no Secure flag (HTTP). They keep HttpOnly and SameSite=Lax.
 - Stop it: scripts/dev.sh stop
WARN
  fi ;;
stop)
  kill_pid var/ui.pid; kill_pid var/kcgate.pid; kill_pid var/review.pid; kill_pid var/kc/kc.pid; rm -f var/dev.mode
  [ "${2:-}" = "--db" ] && scripts/pg/pg.sh stop || true
  echo stopped ;;
status)
  mode="$(cat var/dev.mode 2>/dev/null || echo unknown)"; echo "mode     : $mode"
  echo "database : $(scripts/pg/pg.sh status >/dev/null 2>&1 && echo up || echo down)"
  echo "keycloak : $([ "$(up "$KC_ADMIN/realms/master")" = 200 ] && echo up || echo down)  $KC_ADMIN (loopback)"
  echo "review   : $([ "$(up "http://127.0.0.1:$PORT/signed-out")" = 200 ] && echo up || echo down)  http://127.0.0.1:$PORT/batches"
  if [ "$mode" != unknown ] && [ "$mode" != loopback ]; then
    echo "kc filter: $(alive var/kcgate.pid && echo up || echo down)  http://$mode:8180"
    echo "rust ui  : $([ "$(up "http://$mode:$UIPORT/signed-out")" = 200 ] && echo up || echo down)  http://$mode:$UIPORT/batches"
  else echo "rust ui  : $([ "$(up "http://127.0.0.1:$UIPORT/signed-out")" = 200 ] && echo up || echo down)  http://127.0.0.1:$UIPORT/batches"; fi ;;
*) echo "usage: $0 start [--ui] [--lan]|stop [--db]|status" >&2; exit 2 ;;
esac
