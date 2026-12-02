# Detailed issues and fixes

Full technical record: what breaks, why, the evidence, what was tried, and what actually
works.

---

## 0. Environment

```
Device        AYANEO Pocket EVO  (model Pocket_EVO, device PocketEVO)
Build         01.00_20250708_private_user
Android       13 (API 33)
Kernel        5.15.104-android13-8-g05d70b033fc6
SoC           Snapdragon G3x Gen 2 (kalama / SM8550 family), Adreno 740
Glasses       XREAL 1 Pro+   (reports as "XREAL 1 Pro+", USB 3318:0444)
Hub           XREAL hub bundled with the One series
```

### Root access — AYANEO's built-in "Root Script" helper

AYANEO ships a root helper in the firmware and exposes it through their own Settings app:

> **AYANEO System Settings → Device → Root Script**

That page takes a shell script, typed in or picked from a file, and runs it as root.

It is powered by two binaries that are already present at the factory:

```
/product/bin/xsud      root daemon, listens on /dev/socket/xsud
/product/bin/xsu       client that sends a command to that daemon
```

```
/product/bin/xsu -c '<command>'    ->  uid=0(root) context=u:r:xsud:s0
```

`/dev/socket/xsud` is world-writable (`srw-rw-rw-`), so any process — including an ordinary
app — can use `xsu` to run a command as root. That is what makes the bundled app in `app/`
able to apply this fix without the user doing anything.

SELinux is `Permissive`. All partitions (`/system`, `/vendor`, `/system_ext`, `/product`,
`/odm`) are dm-verity read-only, so no init service can be added and there is no `init.d`
or `userinit` hook.

---

## 1. Defect: dim mirrored image

### Symptom
The mirrored desktop is very dark on the glasses. Raising brightness on the handheld does
not fix it. The glasses' own on-screen menu (OSD) is bright.

### Why the OSD is bright
The OSD is rendered inside the glasses by the XREAL X1 chip and never travels over USB-C.
A bright OSD therefore proves the panels and glasses brightness are fine, and the fault is
entirely in what the handheld sends.

### Measured behaviour
Captured the external display framebuffer with `screencap -p -d <displayId>` on a light
surface while sweeping `screen_brightness`:

| `screen_brightness` | max channel | mean luma |
|---|---|---|
| 60  | 79  | 74.5 |
| 100 | 115 | 107.9 |
| 140 | 151 | 142.1 |
| 180 | 187 | 176.1 |
| 220 | 223 | 209.8 |
| 255 | 255 | 239.8 |

The captured maximum tracks the setting; at 60 the glasses received 31% of full scale.

### Cause
Android's `DisplayManager` applies the internal panel brightness to external DisplayPort
outputs. This is platform behaviour rather than an AYANEO change; it is noticeable here
because the internal panel is typically set well below maximum.

### Not fixable on this device
Raising `screen_brightness` to 255 makes the glasses bright, but it drives the internal
panel to maximum as well. The two cannot be separated:

| Route tested | Result |
|---|---|
| `panel0-backlight/brightness` | writes accepted, no visual effect; `actual_brightness` reads 0, `scale` is `unknown` — a stub |
| DSI panel sysfs | `hdr_switch`, `modalias`, `modes`, `panel_reverse`, `power` — no dimming node |
| `DisplayManager.setBrightness(0, 0.25)` | dimmed both displays to 84 |
| `DisplayManager.setBrightness(2, 1.0)` | no effect on content |
| `SurfaceControl` colour transform | only overload takes a `SurfaceControl`, not a display |
| `dim_screen` | no effect on either display |
| AYANEO settings APK | no dimming or brightness-mask feature |

The panel has no hardware brightness control, so brightness is applied by attenuating the
signal, and the glasses receive that same attenuated signal. Documented as a limitation
rather than shipped as a fix.

### Ruled out
`dim_screen=1` and `display_color_mode=256` are vendor-correct and unrelated; the linear
scaling above rules them out. HDR was not active (`mIsHdrLayerPresent=false`).

### Verified in both modes
| Mode | max channel |
|---|---|
| 2D, no hub | 255 |
| 2D, hub + charger | 255 |
| 3D, hub + charger | 255 |

---

## 1a. What makes the fix survive a reboot

The EDID override lives in kernel memory. A reboot clears it, and debugfs is not mounted at
boot, so nothing re-applies it by itself.

**Two files are required, and both must be present:**

| File | Role | If removed |
|:--|:--|:--|
| `/sdcard/xreal_fix.sh` | Writes the 60 Hz EDID; retrains only when degraded | the app has nothing to execute |
| app `dev.dsh.xrealfix` | Runs that script on `BOOT_COMPLETED` and every 60 s | fix is lost at the next reboot |

There is no alternative boot hook on this device. Every partition (`/system`, `/vendor`,
`/system_ext`, `/product`, `/odm`) is dm-verity read-only, so no init service, `init.d`, or
`userinit` entry can be added. A boot-start app is the only mechanism available.

Android will not deliver `BOOT_COMPLETED` to an app that has never been launched
(`stopped=true`, `notLaunched=true`). **The app must be opened once after install**, or it
will never start on its own.

The brightness fix is independent: it is a stored Android setting and needs neither file.

---

## 2. Defect: glasses go black when the hub is powered

### Symptom
Works plugged directly into the handheld, and works through the hub unpowered. As soon as a
charger is connected to the hub, the image disappears and the glasses' buttons stop
responding.

### The captured timeline
Sampled every 2 seconds across a power-plug event:

```
20:16:49  DP=connected    EDID=128  AC=false  1920x1080@90   healthy
20:16:51  DP=disconnected EDID=0    AC=false                <-- link dies FIRST
20:16:53  DP=disconnected EDID=0    AC=true                 <-- charging starts after
20:16:58  DP=connected    EDID=0    AC=true   640x480        <-- failsafe
```

**The display dies about two seconds before charging begins**, which rules out a
power-delivery fault. The trigger is the PD negotiation that precedes charging.

### Healthy vs broken

| Property | Healthy | Broken |
|:--|:--|:--|
| DP status | connected | connected |
| EDID bytes | 128 | **0** |
| uniqueId | hardware ID | `local:5` |
| product info | XREAL 1 Pro+ | **null** |
| modes | 1080p @ 90, 60 | **only 640x480** |
| dp_debug res | 1920x1080@90 | 640x480@60 |
| dp_debug bpp | 24 | 18 (sometimes) |

### Cause
The DP sink stops answering **I2C-over-AUX** once PD negotiates. Kernel log at the moment
of power:

```
dp_display_send_hpd_event [name=DP-1]:[status=disconnected]
aux err: DP_AUX_ERR_TOUT                      (repeats)
dp_panel_read_sink_caps [msm-dp-err] panel dpcd read failed/incorrect, set default params
dp_panel_read_edid      [msm-dp-err] EDID read failed
dp_panel_read_sink_caps [msm-dp-err] panel edid read failed, set failsafe mode
```

Then the link trains — but only for the failsafe mode:

```
dp_ctrl_link_train [msm-dp-info] link training #1 successful
dp_ctrl_link_train [msm-dp-info] link training #2 successful
dp_display_send_hpd_event [name=DP-1]:[status=connected]
dp_panel_resolution_info 640(48|16|96|0)x480(33|10|2|0)@60fps 24bpp 25200Khz 6LR 4Ln
```

Healthy for comparison:

```
1920(148|88|44|0)x1080(36|4|5|0)@90fps 24bpp 222750Khz 10LR 4Ln
```

### Why link training succeeding matters
Link training reads DPCD over AUX. If AUX were fully dead, training could not succeed. So
AUX is **marginal**, not dead: it works often enough to train the link but fails often
enough that the EDID read gives up.

### Approaches that did not resolve it

| Attempt | Outcome |
|:--|:--|
| Reboot | Clears a stuck role, does not prevent it |
| Unbind `ucsi_glink` | Link improved, EDID still 0 |
| Forced HPD cycles | Retrains, EDID still fails |
| Limit PD voltage | Node is read-only |
| Physical replug | No effect while charging |

The `ucsi_glink` unbind is the workaround from armada issue
[#949](https://github.com/armada-os/armada/issues/949). It improves the link from
`162000/1 lane` to `270000/4 lanes` and stops the AUX errors, but the EDID still reads 0, so
it is **not sufficient on this device**.

### Upstream context
Two upstream issues describe closely related failures on other ARM handhelds:

| Issue | Device | Symptom |
|:--|:--|:--|
| [#949](https://github.com/armada-os/armada/issues/949) | AYN Odin 3 | XREAL One DP/USB fails intermittently, `wcd939x-usbss` mode-switch race |
| [#943](https://github.com/armada-os/armada/issues/943) | AYN Thor | XREAL One Pro gets no signal, DPU mixer reservation fails in a loop |

**#949 is the closest match.** Its reported cause is that UCSI sends a bare
`TYPEC_STATE_USB` to the mux after
`pmic_glink_altmode` sets DP pins, `qmp_combo_typec_mux_set()` powers down the combo PHY,
and because the DP **AUX PHY lives inside that combo PHY**, AUX dies right after the EDID
read.

This device has the identical driver graph:

```
ucsi_glink        28672  2 fsa4480_i2c,wcd_usbss_i2c
wcd_usbss_i2c     40960  5 msm_drm,machine_dlkm,wcd939x_dlkm,mbhc_dlkm,dwc3_msm
phy_msm_ssusb_qmp 20480  3
msm_qmp           28672  7
altmode_glink     24576  1 msm_drm
```

The unbind improves the link but the EDID read still fails, so on this firmware the fault is
**not purely** the UCSI mux race. The AUX path degrades for a further reason that was not
identified and is not reachable from userspace on a stock kernel.

### Fix: remove the dependency on the failing read
Since the read is what fails, and the driver only needs *an* EDID to program a mode, the fix
is to pre-load the correct EDID into the driver's debugfs override. The driver then uses the
stored EDID when the sink read fails.

```sh
mount -t debugfs none /sys/kernel/debug
printf '<256 hex chars>' > /sys/kernel/debug/drm_dp/edid
```

Then one hotplug cycle so the link retrains at full rate (see below).

### Verified behaviour
```
20:31:58  ac=0  edid=128  1920x1080@90   (unpowered)
20:32:01  ac=1  edid=0    0x0@0Hz        (power in, AUX fails)
20:32:07  ac=1  edid=128                 (stored EDID takes over)
20:32:16  ac=1  edid=128  1920x1080@90   (working while charging)
```

### The retrain is required
Without a hotplug cycle the link can stay trained at **1 lane / RBR**
(`link_rate=162000, num_lanes=1`), which cannot carry 1080p, leaving `0x0@0Hz`. One cycle
fixes it.

But an **unconditional** retrain is harmful: the app runs the script every 60 s, and each
forced hotplug glitches the display and resets 3D mode. So the script only retrains when the
link is degraded (`resolution == 0` or `bpp < 24`).

---

## 3. Defect: 3D mode refuses to engage with the charger connected

### State matrix

3D mode is not broken on its own; it works without an EDID override in use.

| State | 2D + charger | 3D + charger | 3D, no charger |
|:--|:--:|:--:|:--:|
| No fix | ✗ nothing | ✗ nothing | ✓ works |
| Wrong fix (90 Hz) | ✓ works | ✗ reverts | ✓ works |
| Correct fix (60 Hz) | ✓ works | ✓ works | ✓ works |

So defect 3 is **not an independent fault**. It only appears once an EDID override is in
use, and only when the charger is connected. Two distinct failure modes exist and they
should not be conflated:

- **No fix + charger** → the EDID read fails, the driver falls back to failsafe 640x480, and
  the glasses show nothing at all. Neither 2D nor 3D appears.
- **90 Hz override + charger** → the static 90 Hz EDID keeps 2D alive, but 3D cannot engage because
  the glasses want 60 Hz while the source keeps sending 90 Hz. The display drops and the
  glasses return to 2D.

### Symptom
Enabling 3D turns the screen off and the glasses return to 2D on their own. Without the
charger connected, 3D works normally.

### The EDID changes in 3D
Captured the glasses' EDID in 2D and again in 3D mode. **They are different:**

| Property | 2D mode | 3D mode |
|:--|:--|:--|
| Modes | 1080p @ 90, 60, 120 | **1080p @ 60 only** |
| Bytes 72-107 | real descriptors | zeros, tag **0x00** |
| Checksum | 0x30 | 0x84 |

```
2D:  03 57 80 18 71 38 2d 40 ...   <- 90 Hz  (pclk 222750)
3D:  02 3a 80 18 71 38 2d 40 ...   <- 60 Hz  (pclk 148500)
```

### Why a 90 Hz override breaks 3D
An override built from the **2D** capture advertises 90 Hz first. With the override active
the driver never re-reads the sink, so while charging the handheld keeps sending 90 Hz and
3D cannot engage. This is a side effect of the fix for defect 2, not a separate problem —
3D works fine without an override, and it still works unplugged because no override is
needed there.

Kernel evidence of the failed toggle:

```
211.9  connected    1920x1080@90 24bpp
220.6  disconnected            <- 3D toggle drops HPD
222.2  link training #1/#2 successful
222.4  connected    1920x1080@90 24bpp   <- wrong rate
223.2  disconnected            <- and again
224.9  connected    1920x1080@90 24bpp
```

No AUX errors, EDID reads fine, mode correct on every reconnect — but always 90 Hz, so the
glasses abandon the switch.

### Two constraints on the fix

**The glasses' 3D EDID is malformed.**
Bytes 72-107 use descriptor tag `0x00`, but the EDID specification requires dummy
descriptors to use tag `0x10`. Writing that EDID verbatim makes the kernel parse the block
but reject the mode list, leaving `dp_debug` at `0x0@0Hz` and then
`dp_display_send_hpd_notification connect timeout`.

A **valid** 60 Hz EDID must be constructed: 60 Hz timing first, two proper `0x10` dummies,
the `XREAL 1 Pro+` name descriptor retained, checksum recomputed.
`tools/make_fix_script.py` does this and validates it.

**The retrain must be conditional.** See above.

### Fix
Use a **valid 60 Hz** EDID as the override. A 60 Hz EDID is valid for 2D as well, so one
EDID serves both modes:

- 2D runs at 60 Hz instead of 90 Hz
- 3D works, because 60 Hz is what the glasses expect in 3D
- Charging works, because the override is present to cover the failed read

### Verified
3D enabled, hub connected, charger connected, glasses displaying.

---

## 4. Detection research — why 90 Hz in 2D is not available

A reliable 3D detector would let the app switch the EDID between 90 Hz (2D) and 60 Hz (3D).
Every accessible channel was tested:

| Channel | Result |
|:--|:--|
| Full snapshot diff | ✗ only CRCs differ |
| Vendor HID `/dev/hidraw1` | ✗ silent until asked |
| TCP `169.254.2.1:52999` | ✗ kernel refuses |
| debugfs `drm_dp/edid` | ✗ write-only |
| The glasses' EDID | ✓ changes — but masked |

Detail for each:

- **Full snapshot diff** — captured every DP debugfs node, the EDID, all USB descriptors
  for `3318:0444`, HID devices, input devices, network interfaces and dmesg, in 2D and again
  in 3D. Only frame CRCs and dmesg timing noise differ.
- **Vendor HID** — `/dev/hidraw1` is the XREAL control interface. Its report descriptor is
  vendor-defined (usage page `0xFF00`) with 128 input and 128 output reports of 8 bytes.
  It emits **nothing unsolicited**, even while 3D is toggled, so it must be queried — which
  needs XREAL's One-series command bytes.
- **Link-local TCP** — the glasses create `eth0 169.254.2.10/24` and `eth1 169.254.1.10/24`,
  and ARP resolves the glasses at `169.254.2.1`. But every connect fails with `EMSGSIZE`,
  even at reduced MTU — the CDC-NCM driver on this build.
- **debugfs EDID** — write-only. `cat` returns `Invalid argument`; there is no live AUX read.
- **The glasses' EDID** — the only real signal, and the override is what hides it.

The override makes charging work and also hides the only 3D signal, and no second channel
exists.

The override also **cannot be cleared at runtime** — writing an invalid EDID poisons it to
failsafe (`640x480`) and only a reboot resets it. So an AC-state-based scheme
(90 Hz unplugged, 60 Hz charging) is not possible: after the first charger connection the
override persists until reboot.

### The two 3D features are distinct
- **3D Mode (OSD)** — displays SBS / half-SBS content, splitting left and right to each eye.
- **REAL 3D** — the X1 chip's 2D→3D conversion, up to 60 fps on the 1 Pro+ (30 fps on the
  One Pro). This is the mode described in this document.

XREAL's [ControlGlasses](https://docs.xreal.com/Tools/ControlGlasses) is the official tool
for switching glasses into 3D mode, and documents that refresh rate depends on three
factors: phone display rate, the **glasses' own refresh-rate setting**, and application
configuration.

---

## 5. Actions that break the display

| ✗ Do not | Why |
|:--|:--|
| Touch USB "controlled by" | Breaks DP until reboot |
| Leave `ucsi_glink` unbound | Port disappears |
| Force HPD in a loop | Resets 3D, can wedge port |
| Write an invalid EDID | Poisons override to failsafe |
| `force-stop` AYANEO apps | Kills shoulder-button daemon |

Notes:

- **USB "controlled by"** — Settings → Connected devices → USB. Tapping it flips
  `power_role` to currently-source; DP trains then dies with `connect timeout` until reboot.
  Recovering from this requires a reboot.
- **`ucsi_glink` unbound** — `/sys/class/typec/port0` disappears and alt mode stops
  negotiating. Rebinding works; a reboot is cleaner.
- **`force-stop` AYANEO apps** — can kill the shoulder-button daemon
  `com.ayaneo.ayaarmhelper`, which requires a reboot to restore.

### Reading the Type-C role correctly
```
cat /sys/class/typec/port0/power_role
```
The **bracket marks the current role**:

| Value | Meaning |
|---|---|
| `source [sink]` | currently sink — healthy |
| `[source] sink` | currently source — broken |

---

## 6. Useful inspection commands

```sh
# root
/product/bin/xsu -c '<cmd>'

# DP link state
cat /sys/class/drm/card0-DP-1/status           # connected / disconnected
wc -c < /sys/class/drm/card0-DP-1/edid         # 128 healthy, 0 = AUX dead

# full link diagnostics
/product/bin/xsu -c 'cat /sys/kernel/debug/drm_dp/dp_debug'
#   state=0x20a5  link_rate=270000  num_lanes=4  resolution=1920x1080@60Hz  bpp=24

# debugfs nodes of interest (under /sys/kernel/debug/drm_dp/)
#   edid          write a hex EDID override (the fix)
#   edid_modes    active mode string (read)
#   hpd           force a hotplug cycle (echo 0 then 1)
#   connected     1 when the driver considers the sink attached
#   disconnect_delay_ms, connect_notification_delay_ms, skip_uevent
#   max_bw_code   30 = 0x1E = HBR3 capable
#   lane_count, link_bw_code, widebus_mode

# charging
dumpsys battery | grep -E 'AC powered|Max charging'

# kernel DP events
dmesg | grep -E 'dp_display_send_hpd|dp_ctrl_link_train|panel edid|aux err|connect timeout'

# which displays exist
dumpsys SurfaceFlinger --display-id

# capture one display's framebuffer
screencap -p -d <displayId> /sdcard/x.png

# external display mode override (no root)
cmd display get-displays
cmd display set-user-preferred-display-mode 1920 1080 60 <displayId>
cmd display clear-user-preferred-display-mode <displayId>
# NOTE: displayId is a small int (3, 5, 21, 26...), NOT the SurfaceFlinger uniqueId.
# The global form without an id throws SecurityException.
```

### AYANEO System Settings menu map
`com.ayaneo.settings/.ui.global.MainActivity`

```
Account
Performance   -> Eco / Balanced / Streaming / Gaming / Max, Fan Mode, CPU scheduling
Controller    -> RGB Effects, Joystick Calibration, Controller Mode, Custom Keys
Device        -> Root Script, Device Spoofing, Screen Settings,
                 Virtual memory management, Fan Settings, Casting Settings
Custom        -> System Wallpaper, Performance Mode Prompt, ...
General       -> System Language, Input Method, Server
System Update
About
```

- **Screen Settings**: Refresh Rate, Dimming Mode (Flicker-Free), Color Mode, Auto Sleep
- **Casting Settings → Display settings**: "Display on both handheld and external monitor",
  "Display only on external monitor"
- **Casting Settings → Resolution settings**: detected modes only (collapses to
  `640x480 60Hz` when the link is in failsafe)
- **Root Script**: free-text script dialog plus a file picker, runs via `xsu`. Does **not**
  remember the last file. Does **not** run at boot.

**There is no OTG power-sharing toggle and no USB display-output permission on this device.**
Verified across every menu above, the full string pools of
`com.ayaneo.settings`, `com.ayaneo.gamewindow`, `com.ayaneo.home`,
`com.ayaneo.ayaarmhelper`, `com.aya.gsset` and `com.boogoob.factory`, all Android properties,
and all `settings` namespaces.

---

## 7. Wireless adb

Does not survive a reboot. One physical USB connection is required to re-arm, and the USB
port is the same one the glasses use:

```sh
adb -s <serial> tcpip 5555
adb connect <device-ip>:5555
```

---

## 8. Investigation notes

Order in which the causes were ruled out.

1. Confirmed the dim image is source-side: the glasses' OSD is bright, so the panels and the
   glasses' own brightness are fine and the fault is in what the source sends.
2. Swept `screen_brightness` and confirmed the captured maximum tracks the setting.
3. Sampled the power-plug event at 2-second intervals and caught the link dying **before**
   `AC powered` flips — which is what rules out a brownout.
4. Ruled out Vbus conflict, HDR (`mIsHdrLayerPresent=false`), colour mode, and extra-dim.
5. Established that no OTG power-sharing or USB-display-output setting exists anywhere on
   this device — see section 6.
6. Found upstream armada [#949](https://github.com/armada-os/armada/issues/949) with the same
   driver graph and applied the UCSI unbind. The link improved but the EDID still failed, so
   that is not the whole cause.
7. Found `/product/bin/xsu` in AYANEO's own settings dex (`TcRootShell` invokes `xsu`), which
   gives root as a stock feature. That made the debugfs `edid` override reachable.
8. Captured the glasses' real EDID unpowered and wrote it as the override — charging and
   display worked together.
9. Diffing the glasses' EDID in 2D against 3D revealed that they change it, which explained
   why a 90 Hz override broke 3D.
10. Rebuilt a valid 60 Hz EDID (the glasses' own has malformed dummies) and made the retrain
    conditional. 3D and charging then worked together.
11. Verified across a full reboot with hub, charger, and glasses attached.

---

## 9. What the fix changes, and how to undo it

### Changes the fix makes

| Change | Persistence | How to undo |
|:--|:--|:--|
| `screen_brightness` set to 255 | permanent | `settings put system screen_brightness 60` |
| App `dev.dsh.xrealfix` installed | permanent | `adb uninstall dev.dsh.xrealfix` |
| `/sdcard/xreal_fix.sh` written | permanent | `rm /sdcard/xreal_fix.sh` |
| debugfs mounted | until reboot | `umount /sys/kernel/debug` |
| EDID written to `drm_dp/edid` | until reboot | reboot |

Nothing else is touched. **No system partition, boot image, recovery, or vendor app is
modified.**

### Full removal

```sh
adb shell settings put system screen_brightness 60
adb uninstall dev.dsh.xrealfix
adb shell 'rm -f /sdcard/xreal_fix.sh'
adb reboot
```

After the reboot the device is back to stock behaviour.

### Actions that break the display

These will break the display if performed:

1. **Tapping the USB role page** flips `power_role` and kills DP until a reboot. Read-only
   inspection of `/sys/class/typec/port0/power_role` is safe; writing is not.
2. **Leaving `ucsi_glink` unbound** makes `/sys/class/typec/port0` disappear and alt mode
   stops negotiating. If you unbind it for testing, rebind it or reboot.
3. **Forcing HPD repeatedly** wedges the link and resets 3D mode every time. Only retrain
   when the link is actually degraded.
4. **Writing an invalid EDID** poisons the override to failsafe and only a reboot clears it.
5. **A 90 Hz EDID override breaks 3D.** The override must advertise 60 Hz.
6. **`am force-stop` on AYANEO system apps** can kill the shoulder-button daemon and needs a
   reboot to restore.
