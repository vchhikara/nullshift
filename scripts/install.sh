#!/usr/bin/env bash
# One command install of the NullShift user services (no root, no Docker).
# Usage: scripts/install.sh [--enable]   (without --enable the units are written but not started)
#        scripts/install.sh --uninstall
# It writes ~/.config/systemd/user/nullshift-*.{service,timer} and ~/.config/nullshift/env (kept if it exists).
set -euo pipefail
[ "$(id -u)" -ne 0 ] || { echo "refuse: do not run as root" >&2; exit 1; }
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
UNITS="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"; CONF="${XDG_CONFIG_HOME:-$HOME/.config}/nullshift"
case "${1:-}" in
--uninstall)
  systemctl --user disable --now nullshift-backup.timer nullshift-ui nullshift-postgres nullshift-review nullshift-publish nullshift-reconcile 2>/dev/null || true
  rm -f "$UNITS"/nullshift-*.service "$UNITS"/nullshift-*.timer; systemctl --user daemon-reload
  echo "units removed. $CONF/env and var/ are kept."; exit 0 ;;
""|--enable) ;;
*) echo "usage: $0 [--enable|--uninstall]" >&2; exit 2 ;; esac

[ -x "$ROOT/.venv/bin/python" ] || (cd "$ROOT" && uv sync)
[ -x "$ROOT/ui-rs/target/release/ns-ui" ] || (cd "$ROOT/ui-rs" && cargo build --release -p ns-ui)
mkdir -p "$UNITS" "$CONF" "$ROOT/var/run" "$ROOT/var/artifacts"; chmod 700 "$CONF" "$ROOT/var" "$ROOT/var/run"
if [ ! -e "$CONF/env" ]; then
  umask 077; sed "s#@ROOT@#$ROOT#g" "$ROOT/deploy/env.example" > "$CONF/env"
  echo "wrote $CONF/env (mode 0600). Edit it before you enable the workers: NS_WORKER_TENANTS is empty."
fi
for f in "$ROOT"/deploy/systemd/*; do sed "s#@ROOT@#$ROOT#g" "$f" > "$UNITS/$(basename "$f")"; done
systemd-analyze --user verify "$UNITS"/nullshift-*.service "$UNITS"/nullshift-*.timer 2>&1 | grep -i nullshift && { echo "unit check failed" >&2; exit 1; } || true
systemctl --user daemon-reload
echo "installed: $(ls "$UNITS" | grep -c '^nullshift-') unit files in $UNITS"
if [ "${1:-}" = "--enable" ]; then
  systemctl --user enable --now nullshift-postgres nullshift-review nullshift-ui nullshift-backup.timer
  echo "started: postgres, review app, UI, nightly backup. Workers: enable them after you set NS_WORKER_TENANTS:"
  echo "  systemctl --user enable --now nullshift-publish nullshift-reconcile"
fi
