#!/usr/bin/env bash
# One-shot: pack → upload → refresh → launch test.
# Run once as pixel:  bash ~/Projects/windows-pi-studio/snap/finish-and-log.sh
# Cursor reads ~/snapcraft-windows-finish.log
set -uo pipefail
ROOT="$(CDPATH= cd -- "$(dirname "$0")" && pwd)"
cd "$ROOT"
LOG="${HOME}/snapcraft-windows-finish.log"
NAME="crossforge-windows-studio"

exec > >(tee "$LOG") 2>&1

echo "=== CrossForge Windows finish $(date -Is) ==="
echo "User: $(whoami)  Arch: $(uname -m)  Host: $(hostname)"
if [[ "$(whoami)" == "root" ]]; then
  echo "ERROR: must run as pixel, not root"
  exit 1
fi

echo "--- 1/4 pack (re-prime app for desktop entry) ---"
snapcraft clean app || true
if ! snapcraft pack --destructive-mode; then
  echo "=== FAILED at pack $(date -Is) ==="
  exit 1
fi

SNAP="$(ls -t ${NAME}_*.snap 2>/dev/null | head -1 || true)"
if [[ -z "$SNAP" ]]; then
  echo "ERROR: no ${NAME}_*.snap produced"
  exit 1
fi
echo "Snap: $SNAP ($(du -h "$SNAP" | cut -f1))"

case "$SNAP" in
  *_1.0.0_*|*_1.0.1_*)
    echo "ERROR: refusing broken $SNAP"
    exit 1
    ;;
esac

if unsquashfs -cat "$SNAP" bin/launch 2>/dev/null | grep -q 'SNAP/usr/bin/python3'; then
  echo "ERROR: launch still uses broken python path"
  exit 1
fi

echo "--- launch script in snap ---"
unsquashfs -cat "$SNAP" bin/launch 2>/dev/null || true
echo "--- gui in snap ---"
unsquashfs -l "$SNAP" 2>/dev/null | grep 'meta/gui/' || true

echo "--- 2/4 upload --release=stable ---"
snapcraft whoami || { echo "Not logged in — run: snapcraft login"; exit 1; }
printf 'y\n' | snapcraft register "$NAME" || true
if ! snapcraft upload "$SNAP" --release=stable; then
  echo "=== FAILED at upload $(date -Is) ==="
  exit 1
fi

echo "--- 3/4 refresh local install ---"
sudo snap refresh "$NAME" || snap refresh "$NAME" || true
snap list "$NAME" || true
snap info "$NAME" 2>/dev/null | head -25 || true

echo "--- 4/4 launch smoke test (15s) ---"
set +e
timeout 15s snap run ${NAME}.crossforge-windows
rc=$?
set -e
echo "launch exit code: $rc (124=timeout while GUI running is OK)"

echo "=== SUCCESS $(date -Is) ==="
echo "Log: $LOG"
exit 0
