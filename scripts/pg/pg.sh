#!/usr/bin/env bash
# Rootless PostgreSQL 18 for NullShift. Usage: scripts/pg/pg.sh install|init|roles|start|stop|status|env
set -euo pipefail
[ "$(id -u)" -ne 0 ] || { echo "refuse: do not run as root" >&2; exit 1; }
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TOOLS="$ROOT/.tools/pg"; DATA="$ROOT/var/pgdata"; SECRETS="$ROOT/var/secrets"; PORT=54329
VER=18.6-0ubuntu0.26.04.1
BIN="$TOOLS/usr/lib/postgresql/18/bin"
export LD_LIBRARY_PATH="$TOOLS/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
OPTS="-p $PORT -c unix_socket_directories='' -c listen_addresses=127.0.0.1"
# Runtime roles never own tables and never bypass RLS. ns_backup is the only privileged reader (ADR-0005).
ROLES="ns_owner ns_ingestion ns_assessment ns_release ns_publisher ns_reconciler ns_gateway ns_training ns_backup"

pw() { cat "$SECRETS/$1"; }
psql_admin() { PGPASSWORD="$(pw nsadmin)" "$BIN/psql" -h 127.0.0.1 -p $PORT -U nsadmin -X -q -v ON_ERROR_STOP=1 "$@"; }

case "${1:-}" in
install)
  tmp="$(mktemp -d)"; trap 'rm -rf "$tmp"' EXIT
  (cd "$tmp" && apt-get download "postgresql-18=$VER" "postgresql-client-18=$VER" >/dev/null &&
    sha256sum -c "$ROOT/scripts/pg/SHA256SUMS")
  mkdir -p "$TOOLS"; for d in "$tmp"/*.deb; do dpkg -x "$d" "$TOOLS"; done
  "$BIN/postgres" --version ;;
init)
  [ ! -e "$DATA" ] || { echo "already initialized: $DATA"; exit 0; }
  umask 077; mkdir -p "$SECRETS"
  openssl rand -hex 24 > "$SECRETS/nsadmin"
  "$BIN/initdb" -D "$DATA" -U nsadmin --auth=scram-sha-256 --pwfile="$SECRETS/nsadmin" >/dev/null
  "$0" start
  for r in $ROLES; do
    openssl rand -hex 24 > "$SECRETS/$r"
    attr="NOSUPERUSER NOCREATEDB NOCREATEROLE LOGIN"; [ "$r" = ns_backup ] && attr="$attr BYPASSRLS" || attr="$attr NOBYPASSRLS"
    psql_admin -d postgres -v pw="$(pw $r)" <<SQL
CREATE ROLE $r $attr PASSWORD :'pw';
SQL
  done
  psql_admin -d postgres -c "GRANT pg_read_all_data TO ns_backup"
  "$0" roles  # applies the limits on ns_training
  echo "initialized $DATA; role passwords in $SECRETS (mode 0600)" ;;
roles)  # create any runtime role that is missing (idempotent, needs a running server)
  umask 077; mkdir -p "$SECRETS"
  for r in $ROLES; do
    [ -e "$SECRETS/$r" ] && continue
    openssl rand -hex 24 > "$SECRETS/$r"
    attr="NOSUPERUSER NOCREATEDB NOCREATEROLE LOGIN"; [ "$r" = ns_backup ] && attr="$attr BYPASSRLS" || attr="$attr NOBYPASSRLS"
    psql_admin -d postgres -v pw="$(pw $r)" <<SQL
CREATE ROLE $r $attr PASSWORD :'pw';
SQL
    echo "created role $r"
  done
  # Training is resource-limited at the database too (OPSML-04). Runs every time, idempotent.
  psql_admin -d postgres -c "ALTER ROLE ns_training CONNECTION LIMIT 3" -c "ALTER ROLE ns_training SET statement_timeout = '60s'" ;;
start)  "$BIN/pg_ctl" -D "$DATA" -o "$OPTS" -l "$ROOT/var/pg.log" -w start ;;
stop)   "$BIN/pg_ctl" -D "$DATA" -m fast -w stop ;;
status) "$BIN/pg_ctl" -D "$DATA" status ;;
env)    echo "export NS_PG_BIN='$BIN' NS_PG_PORT=$PORT NS_SECRETS='$SECRETS' LD_LIBRARY_PATH='$LD_LIBRARY_PATH'" ;;
*) echo "usage: $0 install|init|roles|start|stop|status|env" >&2; exit 2 ;;
esac
