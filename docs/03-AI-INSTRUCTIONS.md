# Instructions for AI agents — applying the fix

> **Layout.** Human-facing documents are PDFs; this file is Markdown because agents read it
> directly. Markdown sources for every PDF live in `tools/source/` — after editing one, run
> `python tools/build_pdf.py`.
>
> Device: **AYANEO Pocket EVO, Snapdragon G3x Gen 2** (kalama / SM8550 family), Android 13,
> kernel 5.15.104. Glasses: **XREAL 1 Pro+**, USB `3318:0444`.

---

You are an AI agent asked to fix the display on an AYANEO Pocket EVO with XREAL One Pro+
glasses. Read this entire file before touching the device.

Everything here is verified on real hardware. Do not improvise around it.

---

## 0. What you are fixing

Three defects. Two share a root cause; the third is a side effect of an EDID override that
advertises the wrong refresh rate.

| # | Symptom | Cause |
|:--|:--|:--|
| 1 | Dim image | `out = brightness + 19` |
| 2 | Black when charging | AUX dies, EDID fails, 640x480 |
| 3 | 3D reverts (charging) | Needs 60 Hz, got 90 Hz |

State matrix:

| State | 2D + charger | 3D + charger | 3D, no charger |
|:--|:--:|:--:|:--:|
| No fix | ✗ nothing | ✗ nothing | ✓ works |
| 90 Hz override | ✓ works | ✗ reverts | ✓ works |
| 60 Hz override | ✓ works | ✓ works | ✓ works |

Defect 3 only appears once an EDID override is in use, and only with the charger connected.
A 90 Hz override causes it; the override must advertise 60 Hz.

---

## 1. Constraints

1. **Do not root the device.** Root is not needed. AYANEO ships `/product/bin/xsu` and
   exposes it through their own Settings app under Device → Root Script.
2. **Do not tap** `com.android.settings/.Settings$ConnectedDeviceDashboardActivity` →
   USB → "USB controlled by". It flips `power_role` to currently-source and breaks DP until
   reboot. Reading `power_role` is fine; the bracket marks the current role
   (`source [sink]` healthy, `[source] sink` broken).
3. **Do not force HPD in a loop.** Each forced hotplug resets 3D mode, and repeated forcing
   can wedge the port (symptom: `dp=disconnected` while `connected_node=1`).
4. **Do not write an invalid EDID.** It poisons the override to failsafe and only a reboot
   recovers.
5. **Do not leave `ucsi_glink` unbound.** `/sys/class/typec/port0` disappears and alt mode
   stops negotiating. If you unbind it for testing, rebind it or reboot.
6. **Do not `am force-stop` AYANEO system apps.** It can kill the shoulder-button daemon,
   which requires a reboot to restore.
7. **Log every state change** to a testing log with a revert command, as you make it.

---

## 2. Root access

```
/product/bin/xsu -c '<command>'    ->  uid=0(root) context=u:r:xsud:s0
```

Pre-installed by AYANEO, world-executable (`-rwxr-xr-x root shell`), daemon socket
`/dev/socket/xsud` is `srw-rw-rw-`. Any process, including a normal app, can use it.
SELinux is Permissive. All partitions are dm-verity read-only; there is no init.d, no
userinit. An app is the only boot hook available.

`/sys/class/typec/port0/*` and `/sys/kernel/debug/*` need `xsu`; plain `adb shell` gets
`Permission denied`.

---

## 3. Procedure

### Step 1 — do not change the brightness

The glasses follow the handheld's brightness and cannot be decoupled on this device. Do not
pin `screen_brightness` to 255; it drives the internal panel to maximum. This is a limitation,
not a defect to correct.

### Step 2 — re-arm wireless adb if needed

The glasses occupy the only USB-C port. Do this before connecting them.

```sh
adb -s <serial> tcpip 5555
adb connect <ip>:5555
```

### Step 3 — push the script, then install the app

Order matters. The app runs its shell command the moment it starts, and its failure path
retries every 15 seconds with no exit condition. Installing it before the script exists puts
it in that retry loop, which floods the audit log and has restarted the device.

```sh
adb push scripts/xreal_fix.sh /sdcard/xreal_fix.sh        # FIRST
adb install -r app/build/xrealfix.apk
adb shell am start -n dev.dsh.xrealfix/.MainActivity      # REQUIRED ONCE
```

Opening `MainActivity` clears `stopped=true`; without it Android never delivers
`BOOT_COMPLETED` and the app will not run after a reboot.

### Step 3a — both persistence files are mandatory

The EDID override is kernel-memory only and does not survive a reboot. **Both of these must
be in place or the fix silently disappears at the next boot:**

| File | Role |
|:--|:--|
| `/sdcard/xreal_fix.sh` | writes the 60 Hz EDID, retrains only when degraded |
| app `dev.dsh.xrealfix` | runs that script at boot and every 60 s |

There is no init service, `init.d`, or `userinit` on this device — all partitions are
dm-verity read-only — so an app is the only boot hook available.

**Do not skip opening the app once.** `am start -n dev.dsh.xrealfix/.MainActivity` clears
`stopped=true`; without it Android never delivers `BOOT_COMPLETED` and the fix is gone after
a reboot. Verify with:

```sh
adb shell 'dumpsys package dev.dsh.xrealfix | grep -o "stopped=[a-z]*"'   # want stopped=false
```

### Step 4 — verify the deployed EDID is the 60 Hz one

This is the check that prevents breaking 3D.

```sh
python tools/make_fix_script.py     # validates header, checksum, and that timing 1 is 60 Hz
grep -o 'printf "%s" "[0-9a-f]*"' scripts/xreal_fix.sh
```

The hex must decode to a 128-byte EDID whose **first** detailed timing is
**1920x1080 @ 60 Hz**, with `0x10` dummy descriptors in slots 2 and 3 and a checksum that
sums to 0 mod 256. `assets/xreal_edid.bin` is the known-good file.

**Do not** use `assets/xreal_edid_3d_raw.hex` — that is the glasses' own 3D EDID and its
dummy descriptors use tag `0x00`, which the kernel rejects.

### Step 5 — connect hardware and verify

Order: glasses → hub → handheld, then charger into the hub.

```sh
adb shell '/product/bin/xsu -c "cat /sys/kernel/debug/drm_dp/dp_debug | grep -E \"resolution|bpp|link_rate|num_lanes\""'
```

Required result:

```
resolution=1920x1080@60Hz
bpp=24
link_rate=270000
num_lanes=4
```

Failure signatures:

| Observed | Meaning | Action |
|:--|:--|:--|
| `0x0@0Hz`, 1 lane | link at RBR/1 | conditional retrain |
| `640x480@60Hz` | override not loaded | apply script |
| `status=disconnected` | no sink / wedged | check cable, else reboot |

### Step 6 — verify 3D

Have the user enable 3D with the charger still connected. The display must stay on. The
link should remain `1920x1080@60Hz`, `bpp=24`.

If it drops, the override is the wrong rate — go back to step 4.

### Step 7 — verify reboot persistence

```sh
adb reboot
```

The app must start itself and apply the fix with no manual step. Confirm with the step-5
command. This has been verified passing on real hardware.

---

## 4. What the fix actually does

`scripts/xreal_fix.sh`:

```sh
mount -t debugfs none /sys/kernel/debug
printf '<256 hex chars>' > /sys/kernel/debug/drm_dp/edid
# only if degraded (resolution == 0 or bpp < 24):
echo 0 > /sys/kernel/debug/drm_dp/hpd ; sleep 1 ; echo 1 > /sys/kernel/debug/drm_dp/hpd
```

The conditional retrain matters. The app runs this every 60 s; an unconditional retrain
would glitch the display and reset 3D every minute.

---

## 5. Verification commands you will need

```sh
# link state
/product/bin/xsu -c 'cat /sys/kernel/debug/drm_dp/dp_debug'
/product/bin/xsu -c 'cat /sys/class/drm/card0-DP-1/status'
/product/bin/xsu -c 'wc -c < /sys/class/drm/card0-DP-1/edid'      # 128 healthy, 0 = AUX dead

# charging
dumpsys battery | grep -E 'AC powered|Max charging'

# app alive
dumpsys activity services dev.dsh.xrealfix | grep isForeground
ps -A | grep xrealfix

# kernel DP events
dmesg | grep -E 'dp_display_send_hpd|dp_ctrl_link_train|panel edid|aux err|connect timeout'
```

---

## 6. If you are asked to restore 90 Hz in 2D

**Do not attempt it without reading section 4 of `docs/01-DETAILED-ISSUES.pdf`.** The glasses
present a 60 Hz-only EDID in 3D, the override is what makes charging work, and the override
is what hides the 3D signal. Every detection channel was tested and none works:

- vendor HID `/dev/hidraw1` — emits nothing unsolicited, command-response only
- link-local TCP `169.254.2.1:52999` — kernel refuses connect (`EMSGSIZE`)
- debugfs `drm_dp/edid` read — write-only, returns `Invalid argument`
- full sysfs/USB/HID/net snapshot diff — only frame CRCs differ

The override also cannot be cleared at runtime; only a reboot resets it.

A "reactive" detector that watches for hotplug toggles is technically possible but
**unreliable** — hotplugs also occur on replug, on charger insertion, and on AUX failure, so
it produces false positives, and it is always one step late, causing a visible flash on every
3D toggle. It is not implemented.

---

## 7. If the glasses are replaced

The EDID is per-model. Re-capture with the charger **disconnected**:

```sh
scripts/capture_edid.sh
python tools/make_fix_script.py     # validates and refuses a bad EDID
scripts/apply_fix.sh
adb push scripts/xreal_fix.sh /sdcard/xreal_fix.sh
```

Then confirm the first timing is 60 Hz. If the new glasses present something else in 3D,
re-derive the correct override from their 2D and 3D EDIDs rather than guessing.

---

## 8. Reporting

When you finish, report:

- the three commands' output showing `resolution=1920x1080@60Hz`, `bpp=24`, `num_lanes=4`
- whether 3D works with the charger connected
- whether the reboot test passed
- anything you changed that is not part of the documented fix, with its revert command

Do not claim success without the `dp_debug` output and the reboot result.
