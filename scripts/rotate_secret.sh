#!/usr/bin/env bash
# Rotate the password of one database login (operator task, see runbooks/rotate-secrets.md).
# Usage: scripts/rotate_secret.sh <role> [secrets-dir]      e.g. scripts/rotate_secret.sh ns_publisher
# It sets a new random password in PostgreSQL, then writes the new password file (mode 0600) in one step.
# Restart the services that use the login afterwards. A service that is still running keeps its open
# connections, and fails on its next new connection until it is restarted.
set -euo pipefail
[ "$(id -u)" -ne 0 ] || { echo "refuse: do not run as root" >&2; exit 1; }
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ROLE="${1:-}"; [ -n "$ROLE" ] || { echo "usage: $0 <role> [secrets-dir]" >&2; exit 2; }
SEC="${2:-${NS_SECRETS:-$ROOT/var/secrets}}"
[[ "$ROLE" =~ ^[a-z][a-z0-9_]{1,40}$ ]] || { echo "refuse: bad role name" >&2; exit 2; }
[ -f "$SEC/$ROLE" ] || { echo "refuse: no secret file $SEC/$ROLE" >&2; exit 2; }
[ "$ROLE" != nsadmin ] || { echo "refuse: rotate nsadmin by hand (runbooks/rotate-secrets.md)" >&2; exit 2; }
BIN="$ROOT/.tools/pg/usr/lib/postgresql/18/bin"; export LD_LIBRARY_PATH="$ROOT/.tools/pg/usr/lib/x86_64-linux-gnu"
umask 077
new="$(openssl rand -hex 24)"
tmp="$(mktemp "$SEC/.rot.XXXXXX")"; trap 'rm -f "$tmp"' EXIT
printf '%s\n' "$new" > "$tmp"; chmod 600 "$tmp"   # the new file exists before the database changes
# The password goes through stdin, so it never appears in the process list.
printf "ALTER ROLE \"%s\" PASSWORD '%s';\n" "$ROLE" "$new" | PGPASSWORD="$(cat "$SEC/nsadmin")" \
  "$BIN/psql" -h 127.0.0.1 -p "${NS_PG_PORT:-54329}" -U nsadmin -X -q -v ON_ERROR_STOP=1 postgres -f - >/dev/null
mv -f "$tmp" "$SEC/$ROLE"
echo "rotated $ROLE. New file: $SEC/$ROLE (mode $(stat -c %a "$SEC/$ROLE")). Restart the services that use it."
