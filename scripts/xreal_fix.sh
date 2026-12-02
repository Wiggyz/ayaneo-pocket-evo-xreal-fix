#!/system/bin/sh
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

printf "%s" "00ffffffffffff0036471141000000003122010380e28d780ee2f5a75449992310505400000001010101010101010101010101010101023a801871382d40582c450080387400001e000000100000000000000000000000000000000000100000000000000000000000000000000000fc00585245414c20312050726f2b0a0064" > $D/edid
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
