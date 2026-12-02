# Instructions for humans — applying the fix

Step-by-step procedure. For the reasoning behind it, see
[`../Short Version Readme.pdf`](../Short Version Readme.pdf).

About 10 minutes. Every step is reversible; the removal procedure is at the end.

---

## What you are fixing

| # | Problem | What you see |
|:--|:--|:--|
| 1 | Dim image | Picture dark, glasses menu bright |
| 2 | Charging kills display | Black the moment power goes in |
| 3 | 3D reverts | Only with charger, with an EDID override active |

Problem 3 only appears once an EDID override is in use, and only with the charger connected.
3D mode works without one.

| State | 2D + charger | 3D + charger |
|:--|:--:|:--:|
| No fix | ✗ nothing | ✗ nothing |
| 90 Hz override | ✓ works | ✗ reverts |
| 60 Hz override | ✓ works | ✓ works |

The steps below produce the bottom row. A 90 Hz EDID override reproduces problem 3.

---

## Before you start

You need:

- The AYANEO Pocket EVO, with **USB debugging enabled**
- A USB-C cable to your PC
- The XREAL hub, the glasses, and a charger
- `adb` on your PC
- AYANEO's built-in root helper on the device. Confirm it exists:
  ```sh
  adb shell 'ls -la /product/bin/xsu'
  ```
  If that file is missing, this fix will not work.

### Root access

AYANEO ships a root helper in the firmware and exposes it in their own Settings app:

> **AYANEO System Settings → Device → Root Script**

That page runs a script as root. This fix uses the same mechanism, through the two binaries
behind it:

| Path | What it is |
|:--|:--|
| `/product/bin/xsud` | the root daemon |
| `/product/bin/xsu` | the client that sends it a command |

Both are present on a stock device.

### Important warnings

> **Never tap** Settings → Connected devices → USB → "USB controlled by". It flips the
> Type-C power role and breaks the display until you reboot.

> **The glasses and your PC share one USB-C port.** Do the adb steps first, then unplug the
> PC and plug in the glasses.

---

## Step 1 — brightness: read this before continuing

The glasses follow the handheld's brightness. There is no fix for that on this device; it is
listed under Known limitations. Raise the handheld brightness if you want a brighter image,
accepting that the panel goes bright too.

**Why it works:** Android applies the handheld's panel brightness to the DisplayPort output
as `out = setting + 19`. At 60 the glasses were only getting 31% of full brightness.

**Trade-off:** your internal screen is now also at maximum. There is no way to separate the
two on this platform.

---

## Step 2 — set up wireless adb (recommended)

The glasses use the only USB-C port, so set up adb over Wi-Fi first.

```sh
adb devices                        # note the serial shown here
adb -s <serial> tcpip 5555
adb connect <device-ip>:5555
adb devices                                   # confirm the Wi-Fi entry says "device"
```

Find the device IP with:

```sh
adb shell 'ip -4 addr show wlan0 | grep inet'
```

Wireless adb does **not** survive a reboot. You will need one USB connection to re-arm it
each time.

---

## Step 3 — install the app

The app is what makes the fix survive reboots. Source and build script are in
[`../app/`](../app/).

```sh
adb install -r ../app/build/xrealfix.apk
```

Or build it yourself:

```sh
cd ../app && ./build.sh
adb install -r build/xrealfix.apk
```

### Open it once — this is required

Android will not deliver boot broadcasts to an app that has never been launched. If you skip
this, **the fix will not come back after a reboot.**

```sh
adb shell am start -n dev.dsh.xrealfix/.MainActivity
```

A plain screen appears saying the fix is active. You can close it. **You only ever do this
once.**

> ### The two files that make this permanent
>
> The EDID override is kernel-memory only — a reboot wipes it. These two are what restore it:
>
> | File | Role | If you remove it |
> |:--|:--|:--|
> | `/sdcard/xreal_fix.sh` | writes the 60 Hz EDID | app has nothing to run |
> | app `dev.dsh.xrealfix` | runs it at boot + every 60 s | fix is lost at next reboot |
>
> Do not delete either one. There is no other boot hook on this device — every partition is
> read-only, so an app is the only option.

---

## Step 4 — push the fix script

```sh
adb push ../scripts/xreal_fix.sh /sdcard/xreal_fix.sh
```

The app runs this file at boot and every 60 seconds. Do not rename it.

---

## Step 5 — connect the hardware and verify

1. Unplug the PC USB cable.
2. Plug the glasses into the **hub**.
3. Plug the hub into the handheld.
4. Plug the **charger** into the hub.

The display should come up. Now verify from adb:

```sh
adb shell '/product/bin/xsu -c "cat /sys/kernel/debug/drm_dp/dp_debug | grep -E \"resolution|bpp|link_rate|num_lanes\""'
```

Expected output:

```
resolution=1920x1080@60Hz
bpp=24
link_rate=270000
num_lanes=4
```

If you see `resolution=0x0@0Hz` or `640x480`, the override is not loaded — see
troubleshooting below.

### Confirm 3D works

Enable 3D mode on the glasses. The display should **stay on** and 3D should engage, with the
charger still connected.

---

## Step 6 — confirm it survives a reboot

Reboot **with the hub, charger, and glasses still connected**:

```sh
adb reboot
```

After it boots, the app should start itself, mount debugfs, and apply the EDID with no input
from you. Verify with the same command as step 5.

If it does not come up on its own, the most likely cause is that the app was never opened
(step 3) or was force-stopped.

---

## Troubleshooting

### Display is black, but `dp_debug` shows `640x480` or `0x0@0Hz`

The override is not applied. Apply it manually:

```sh
adb shell '/product/bin/xsu -c "sh /sdcard/xreal_fix.sh"'
```

If that fails, check the app is running:

```sh
adb shell 'dumpsys activity services dev.dsh.xrealfix | grep isForeground'
adb shell 'am start -n dev.dsh.xrealfix/.MainActivity'
```

### Display is black and `/sys/class/drm/card0-DP-1/status` says `disconnected`

The link is down entirely. Check the cable and hub seating. If you recently touched the USB
role settings, **reboot** — that is the only non-root recovery.

### 3D mode turns itself off

Something is forcing hotplugs. Check nothing is looping:

```sh
adb shell 'ps -A | grep -E "heal|xreal"'
```

The bundled app does not force hotplugs; it only writes the EDID. Remove any leftover script:

```sh
adb shell 'rm -f /data/local/tmp/xreal_heal.sh /sdcard/xreal_heal.sh'
```

### The image is dim

The glasses track the handheld's brightness and cannot be separated from it. Raise the
handheld brightness; see Known limitations.

### `cat /sys/class/drm/card0-DP-1/edid` returns 0 bytes

The glasses are not presenting an EDID — usually a cable or hub problem, or the glasses are
powered down. This is also normal when no glasses are connected.

### Reset to a known state

1. Reboot the handheld (restores the Type-C role and clears all runtime state).
2. Re-arm wireless adb over USB.
3. Open the app once: `adb shell am start -n dev.dsh.xrealfix/.MainActivity`
4. Connect glasses → hub → charger, in that order.
5. Verify with the step 5 command.

---

## How to undo everything

```sh
# restore the previous brightness
adb shell settings put system screen_brightness 60

# remove the app
adb uninstall dev.dsh.xrealfix

# remove the script
adb shell 'rm -f /sdcard/xreal_fix.sh'

# clear the runtime EDID override
adb reboot
```

After the reboot the device is exactly as it was before you started.

---

## Known limitation

**2D runs at 60 Hz, not 90 Hz.** The glasses present a 60 Hz-only EDID when 3D is active, and
the same EDID override must cover both modes. This is a deliberate trade: 60 Hz in 2D in
exchange for 3D working reliably, including while charging.

There is no way to get 90 Hz in 2D and keep 3D, because the override is what makes charging
work and it is also what hides the glasses' 3D signal. See
[`01-DETAILED-ISSUES.pdf`](01-DETAILED-ISSUES.pdf) section 4 for everything that was tested.
