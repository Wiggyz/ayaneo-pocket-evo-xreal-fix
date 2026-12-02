# Device change log — AYANEO Pocket EVO

Every change made to the operator's device, when, and how to undo it. Updated as changes are
made, not retrospectively. This file exists because changes were previously made without a
record and could not be traced afterwards.

Device: AYANEO Pocket EVO, adb over Wi-Fi.

---

## Persistent changes (survive reboot)

| # | Change | Original | Current | Undo | Date |
|:--|:--|:--|:--|:--|:--|
| 1 | `settings system screen_brightness` | `60` (unconfirmed) | `108` | set to the operator's preferred value | 2026-12-01 |
| 2 | App `dev.dsh.xrealfix` installed | absent | installed, currently **force-stopped** | `adb uninstall dev.dsh.xrealfix` | 2026-12-01 |
| 3 | `/sdcard/xreal_fix.sh` | absent | renamed `/sdcard/xreal_fix.sh.disabled` | `mv` back, or delete | 2026-12-01 |
| 4 | `/sdcard/reboot.log` | absent | logcat capture, ~2.4 MB | `rm /sdcard/reboot.log*` | 2026-12-02 |
| 5 | `cmd uimode night` | `no` (light) | `yes` (dark) | `cmd uimode night no` | 2026-12-01 |
| 6 | `tcpip 5555` | off | on | `adb usb` | 2026-12-01 |

## PC-side changes (not on the device)

| # | Change | Undo |
|:--|:--|:--|
| 7 | Static ARP entry `<device-ip> → 66-ab-75-03-e3-96` on "Motherboard Ethernet" | `netsh interface ip delete neighbors 'Motherboard Ethernet' <device-ip>` |
| 8 | Git credential helper for github.com in global git config | `git config --global --unset-all credential.https://github.com.helper` |
| 9 | `~/.dsh/bin/github-api` and `~/.dsh/bin/git-credential-github` | delete the files |
| 10 | `~/.dsh/.github-token` | delete the file |

## Runtime-only (cleared by reboot)

| # | Change | Notes |
|:--|:--|:--|
| 11 | debugfs mounted at `/sys/kernel/debug` | mounted by the app or manually |
| 12 | DP EDID override written to `drm_dp/edid` | the 60 Hz EDID; cleared on reboot |
| 13 | Forced HPD cycles | many, during diagnosis |
| 14 | `disconnect_delay_ms` = 3000, `skip_uevent` = Y | **both reverted and verified** |

---

## RESOLVED: device rebooted ~10 s after the USB cable was unplugged

**Cause: the bundled app `dev.dsh.xrealfix`.**

`HealService` ran `xsu -c 'sh /sdcard/xreal_fix.sh'` in a loop with no failure limit:

```java
try { exec(xsu ...); p.waitFor(); Thread.sleep(60000L); }
catch (Throwable t) { Thread.sleep(15000L); }     // retries forever
```

At some point SELinux began refusing the `xsu` execution:

```
avc: denied { execute } for comm="Thread-2" name="xsu" scontext=u:r:untrusted_app
```

That put the service into a permanent 15-second retry loop. Each attempt forked a process and
flooded auditd, which was already reporting `audit: rate limit exceeded` / `audit_lost`. The log
ends at `00:44:15.418`, immediately after the denial at `00:44:14.897` — the same second uptime
places the boot. Unplugging USB was the trigger that tipped an already-thrashing path over.

**Fix: the app was uninstalled** and `/sdcard/xreal_fix.sh` deleted. Verified: unplugging USB no
longer reboots the device.

**What made this take too long to find**

- `am force-stop` does **not** survive a reboot. The app re-registered on `BOOT_COMPLETED` and
  restarted itself, so an "app stopped" test was not actually clean. Always verify with
  `pm list packages` and `ps -A`, not just `force-stop`.
- The first log capture used `-b all`, which filled with thermal sensor spam and hid the signal.
  `-b events -b system` is the right buffer set for lifecycle work.
- `logcat -f` writes the existing buffer first, so early lines predate the capture start.

**Design fault to fix if the app is ever rebuilt**

A retry loop needs a failure cap and a terminal state. Retrying forever with a 15 s backoff turns
a benign permission failure into a permanent process-and-audit storm. Cap consecutive failures
(3 is enough), back off exponentially, then stop and surface the failure instead of looping.

---

## Brightness — closed as a limitation

The glasses follow the handheld's brightness and cannot be decoupled on this device. Every
route was tested and none works:

| Route | Result |
|:--|:--|
| `panel0-backlight/brightness` | writes accepted, no visual effect; `actual_brightness` reads 0, `scale` is `unknown` — a stub |
| DSI panel sysfs | `hdr_switch`, `modalias`, `modes`, `panel_reverse`, `power` — no dimming node |
| `DisplayManager.setBrightness(0, 0.25)` | dimmed both displays to 84 |
| `DisplayManager.setBrightness(2, 1.0)` | no effect on content |
| `SurfaceControl` colour transform | only overload takes a `SurfaceControl`, not a display |
| `dim_screen` | no effect on either display |
| AYANEO settings APK | no dimming or brightness-mask feature |

The panel has no hardware brightness control, so brightness attenuates the signal and the
glasses receive that same signal. A phone behaves correctly because it dims its backlight and
leaves the signal full.

The `screen_brightness 255` workaround was removed from every document: it makes the glasses
bright but drives the panel to maximum.

## Device state — final

Everything used during diagnosis has been removed.

| Item | State |
|:--|:--|
| `dev.dsh.xrealfix` | uninstalled |
| `/sdcard/xreal_fix.sh` | deleted |
| `/data/local/tmp/sdb.dex`, `dim.dex` | deleted |
| `/sdcard` captures and `reboot.log` | deleted |
| debugfs | unmounted |
| `dim_screen` | `1` — original value restored |
| `panel0-backlight` | `8191` — original value restored |
| `screen_brightness` | set by the operator |

Remaining deliberate change: `service.adb.tcp.port=5555`, so adb works over Wi-Fi while the
glasses occupy the USB-C port. Undo with `adb usb`.
