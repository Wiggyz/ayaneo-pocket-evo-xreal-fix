#!/bin/bash
# Apply the EDID fix to a connected AYANEO Pocket EVO.
#
# Usage:
#   ./apply_fix.sh                  # push script and run it
#   ./apply_fix.sh <adb-serial>     # target a specific device
#
# The device must be reachable over adb (USB or wireless) and must have
# /product/bin/xsu (AYANEO's factory root helper). No Magisk required.

set -e

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
ADB="${ADB:-adb}"
SERIAL="${1:-}"

if [ -n "$SERIAL" ]; then
    A=("$ADB" -s "$SERIAL")
else
    A=("$ADB")
fi

echo "== pushing fix script =="
"${A[@]}" push "$ROOT/scripts/xreal_fix.sh" /sdcard/xreal_fix.sh

echo "== verifying xsu is present =="
"${A[@]}" shell 'ls -la /product/bin/xsu'

echo "== applying =="
"${A[@]}" shell "/product/bin/xsu -c 'sh /sdcard/xreal_fix.sh'"

echo "== state =="
"${A[@]}" shell "/product/bin/xsu -c '
  echo \"dp=\$(cat /sys/class/drm/card0-DP-1/status)\"
  echo \"edid=\$(wc -c < /sys/class/drm/card0-DP-1/edid)\"
  cat /sys/kernel/debug/drm_dp/dp_debug | grep -E \"resolution|bpp|link_rate|num_lanes\"
'"

echo
echo "Expected when the glasses are connected:"
echo "  edid=128   resolution=1920x1080@90Hz   bpp=24"
