#!/usr/bin/env python3
"""Regenerate scripts/xreal_fix.sh from assets/xreal_edid.hex.

Run this after capture_edid.sh if the glasses (or their EDID) change.

The EDID written must be the 60 Hz variant. The glasses present a 60 Hz-only EDID when
3D mode is enabled, and the handheld must match that or 3D is refused. A 60 Hz EDID is
also perfectly valid for 2D use, so one EDID covers both modes.
"""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
HEX_PATH = os.path.join(ROOT, "assets", "xreal_edid.hex")
BIN_PATH = os.path.join(ROOT, "assets", "xreal_edid.bin")
OUT_PATH = os.path.join(ROOT, "scripts", "xreal_fix.sh")

TEMPLATE = '''#!/system/bin/sh
# XREAL One Pro+ DisplayPort EDID override for AYANEO Pocket EVO
#
# Two problems this solves:
#
# 1. When a charger is connected to the XREAL hub, the DP sink stops answering
#    I2C-over-AUX. The EDID read fails and the driver falls back to failsafe 640x480,
#    which the glasses cannot display.
#
# 2. 3D mode. The glasses present a 60 Hz-only EDID while 3D is active. If the source
#    keeps sending 90 Hz, the glasses refuse 3D and revert to 2D.
#
# Solution: pre-load a VALID 60 Hz-only EDID so the driver never needs the failing read,
# and so the link rate matches what 3D requires.
#
# Run as root:  /product/bin/xsu -c 'sh /sdcard/xreal_fix.sh'
#
# This does NOT survive a reboot. The bundled app re-applies it automatically.

D=/sys/kernel/debug/drm_dp

mount -t debugfs none /sys/kernel/debug 2>/dev/null
sleep 1

printf "%s" "{hexdata}" > $D/edid
sync

# Only force a hotplug cycle when the link is actually degraded. Forcing it
# unconditionally would glitch the display (and reset 3D mode) every time this
# script runs, which is every 60 s while the app is alive.
#
# Degraded means: no resolution, or fewer than 24 bits per pixel. A healthy link is
# 1920x1080 at 24 bpp on 4 lanes.
RES=$(cat $D/dp_debug 2>/dev/null | grep resolution | tr -dc '0-9')
BPP=$(cat $D/dp_debug 2>/dev/null | grep bpp | tr -dc '0-9')
if [ -z "$RES" ] || [ "$RES" = "0" ] || [ -z "$BPP" ] || [ "$BPP" -lt 24 ] 2>/dev/null; then
  echo 0 > $D/hpd 2>/dev/null
  sleep 1
  echo 1 > $D/hpd 2>/dev/null
  sleep 4
fi

if [ -n "$XREAL_FIX_LOG" ]; then
  echo "$(date +%H:%M:%S) ran uid=$(id -u) edid=$(wc -c < /sys/class/drm/card0-DP-1/edid)" >> "$XREAL_FIX_LOG"
fi
'''


def main():
    if not os.path.exists(HEX_PATH):
        sys.exit(f"missing {HEX_PATH}")

    hexdata = open(HEX_PATH).read().strip().lower()
    if len(hexdata) != 256:
        sys.exit(f"expected 256 hex chars, got {len(hexdata)}")
    if any(c not in "0123456789abcdef" for c in hexdata):
        sys.exit("hex contains non-hex characters")

    raw = bytes.fromhex(hexdata)
    if len(raw) != 128:
        sys.exit("expected a 128-byte EDID")

    # sanity: header, checksum, and that the first timing is 60 Hz
    if raw[:8] != bytes([0, 255, 255, 255, 255, 255, 255, 0]):
        sys.exit("EDID header is invalid")
    if sum(raw) % 256 != 0:
        sys.exit("EDID checksum is invalid (all 128 bytes must sum to 0 mod 256)")
    pclk = (raw[54] | raw[55] << 8) * 10
    hact = raw[56] | ((raw[58] & 0xF0) << 4)
    hbl = raw[57] | ((raw[58] & 0x0F) << 8)
    vact = raw[59] | ((raw[61] & 0xF0) << 4)
    vbl = raw[60] | ((raw[61] & 0x0F) << 8)
    hz = pclk * 1000 / ((hact + hbl) * (vact + vbl))
    if abs(hz - 60.0) > 1.0:
        sys.exit(f"first timing is {hz:.1f} Hz, expected ~60 Hz for 3D compatibility")

    with open(OUT_PATH, "w", newline="\n") as f:
        f.write(TEMPLATE.replace("{hexdata}", hexdata))

    print(f"wrote {OUT_PATH}")
    print(f"  EDID {len(raw)} bytes, {hact}x{vact} @ {hz:.0f} Hz, checksum OK")


if __name__ == "__main__":
    main()
