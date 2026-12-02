#!/bin/bash
# Re-capture the XREAL glasses' EDID from a connected AYANEO Pocket EVO.
#
# IMPORTANT: the capture only works with the CHARGER DISCONNECTED.
# When the hub is powered, the DP sink stops answering AUX and the EDID
# reads as 0 bytes. This script waits for a readable EDID, then saves it.
#
# Usage:
#   ./capture_edid.sh [adb-serial]
#
# Output:
#   assets/xreal_edid.bin   (128 bytes)
#   assets/xreal_edid.hex   (256 hex chars)
#
# After capturing, regenerate scripts/xreal_fix.sh from the new hex.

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

echo "Waiting for a readable EDID (unplug the charger from the hub if it is connected)..."
echo

SAVED=0
for i in $(seq 1 300); do
    N=$("${A[@]}" shell 'wc -c < /sys/class/drm/card0-DP-1/edid 2>/dev/null' 2>/dev/null | tr -d '\r\n ')
    if [ "$N" = "128" ] || [ "$N" = "256" ] || [ "$N" = "384" ]; then
        echo "EDID readable: $N bytes"

        "${A[@]}" shell "/product/bin/xsu -c 'cat /sys/class/drm/card0-DP-1/edid > /data/local/tmp/xreal_edid.bin; chmod 644 /data/local/tmp/xreal_edid.bin'"
        "${A[@]}" pull /data/local/tmp/xreal_edid.bin "$ROOT/assets/xreal_edid.bin" >/dev/null

        python - "$ROOT/assets/xreal_edid.bin" "$ROOT/assets/xreal_edid.hex" <<'PY'
import sys
data = open(sys.argv[1], 'rb').read()
open(sys.argv[2], 'w').write(data.hex() + "\n")
print(f"captured {len(data)} bytes -> {sys.argv[1]}")
print(f"hex -> {sys.argv[2]}")
PY

        echo
        echo "Sanity check of the captured EDID:"
        python - "$ROOT/assets/xreal_edid.bin" <<'PY'
import sys
d = open(sys.argv[1], 'rb').read()
if d[:8] != bytes([0, 255, 255, 255, 255, 255, 255, 0]):
    print("  WARNING: EDID header is not valid!")
mfg = (d[8] << 8) | d[9]
name = ''.join(chr(((mfg >> s) & 0x1f) + 64) for s in (10, 5, 0))
print(f"  manufacturer: {name}")
print(f"  product:      0x{d[11] << 8 | d[10]:04x}")
print(f"  year:         {1990 + d[17]}")
for i in range(54, 126, 18):
    b = d[i:i + 18]
    if b[0] == 0 and b[1] == 0:
        continue
    pclk = (b[0] | b[1] << 8) * 10
    hact = b[2] | ((b[4] & 0xf0) << 4)
    hbl = b[3] | ((b[4] & 0x0f) << 8)
    vact = b[5] | ((b[7] & 0xf0) << 4)
    vbl = b[6] | ((b[7] & 0x0f) << 8)
    ht, vt = hact + hbl, vact + vbl
    print(f"  mode: {hact}x{vact} @ {pclk * 1000 / (ht * vt):.0f} Hz")
PY

        SAVED=1
        break
    fi
    sleep 1
done

if [ "$SAVED" != "1" ]; then
    echo "Timed out waiting for an EDID."
    echo "Check that the glasses are connected and the charger is unplugged."
    exit 1
fi

echo
echo "Now regenerate scripts/xreal_fix.sh with the new hex, then redeploy:"
echo "  python tools/make_fix_script.py"
echo "  ./scripts/apply_fix.sh"
