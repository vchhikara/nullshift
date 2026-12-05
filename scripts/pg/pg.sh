#!/usr/bin/env bash
# Rootless PostgreSQL 18 for NullShift. Usage: scripts/pg/pg.sh install|init|roles|start|stop|status|env|basebackup|pitr
# A scratch cluster (restore drill) uses NS_PG_DATA, NS_PG_PORT, NS_SECRETS, NS_PG_TOOLS and NS_PG_WAL. Never point
# these at the main cluster for a drill.
set -euo pipefail
[ "$(id -u)" -ne 0 ] || { echo "refuse: do not run as root" >&2; exit 1; }
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TOOLS="${NS_PG_TOOLS:-$ROOT/.tools/pg}"; DATA="${NS_PG_DATA:-$ROOT/var/pgdata}"
SECRETS="${NS_SECRETS:-$ROOT/var/secrets}"; PORT="${NS_PG_PORT:-54329}"
WAL="${NS_PG_WAL:-$ROOT/var/wal-archive}"  # local WAL archive (G4), used only when NS_PG_WAL is set
VER=18.6-0ubuntu0.26.04.1
BIN="$TOOLS/usr/lib/postgresql/18/bin"
export LD_LIBRARY_PATH="$TOOLS/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
OPTS="-p $PORT -c unix_socket_directories='' -c listen_addresses=127.0.0.1"
# WAL archiving is opt-in: set NS_PG_WAL=<dir> when you start a cluster (archive_mode needs a restart to change).
# The archive grows without limit: prune it with pg_archivecleanup after each verified base backup.
if [ -n "${NS_PG_WAL:-}" ]; then
  OPTS="$OPTS -c archive_mode=on -c wal_level=replica -c archive_command='test ! -f \"$WAL/%f\" && cp \"%p\" \"$WAL/%f\"'"
fi
# Runtime roles never own tables and never bypass RLS. ns_backup is the only privileged reader (ADR-0005).
ROLES="ns_owner ns_ingestion ns_assessment ns_release ns_publisher ns_reconciler ns_gateway ns_training ns_backup ns_revoker"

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
start)  umask 077; [ -z "${NS_PG_WAL:-}" ] || mkdir -p "$WAL"; "$BIN/pg_ctl" -D "$DATA" -o "$OPTS" -l "$ROOT/var/pg.log" -w start ;;
stop)   "$BIN/pg_ctl" -D "$DATA" -m fast -w stop ;;
status) "$BIN/pg_ctl" -D "$DATA" status ;;
env)    echo "export NS_PG_BIN='$BIN' NS_PG_PORT=$PORT NS_SECRETS='$SECRETS' LD_LIBRARY_PATH='$LD_LIBRARY_PATH'" ;;
basebackup)  # basebackup DEST: a copy of the running cluster. The WAL needed to replay comes from the archive.
  [ -n "${2:-}" ] && [ ! -e "$2" ] || { echo "usage: $0 basebackup NEW_DIR" >&2; exit 2; }
  PGPASSWORD="$(pw nsadmin)" "$BIN/pg_basebackup" -h 127.0.0.1 -p $PORT -U nsadmin -D "$2" -X none -c fast
  chmod 700 "$2" ;;
pitr)  # pitr DIR 'TIMESTAMP': turn a base backup into a point-in-time recovery. Start it with NS_PG_DATA=DIR and a free NS_PG_PORT.
  [ -d "${2:-}" ] && [ -n "${3:-}" ] || { echo "usage: $0 pitr BASEBACKUP_DIR 'YYYY-MM-DD HH:MM:SS+00'" >&2; exit 2; }
  rm -f "$2/backup_label.old"
  cat >> "$2/postgresql.auto.conf" <<CONF
restore_command = 'cp "$WAL/%f" "%p"'
recovery_target_time = '$3'
recovery_target_action = 'promote'
archive_mode = off
CONF
  touch "$2/recovery.signal"; chmod 700 "$2" ;;
*) echo "usage: $0 install|init|roles|start|stop|status|env|basebackup|pitr" >&2; exit 2 ;;
esac
