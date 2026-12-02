# Device change log — AYANEO Pocket EVO

Every change made to the operator's device, when, and how to undo it. Updated as changes are
made, not retrospectively. This file exists because changes were previously made without a
record and could not be traced afterwards.

Device: AYANEO Pocket EVO, serial `0071AWHE01002034`, wireless adb `192.168.0.77:5555`.
Local copy of the project: `C:\Projects\Deepseek Workspace\AYANEO-Pocket-EVO-XREAL-Fix`.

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
| 7 | Static ARP entry `192.168.0.77 → 66-ab-75-03-e3-96` on "Motherboard Ethernet" | `netsh interface ip delete neighbors 'Motherboard Ethernet' 192.168.0.77` |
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

## Unresolved: brightness fix is wrong

`settings put system screen_brightness 255` makes the glasses bright but forces the handheld's
own panel to maximum, which the operator does not want and which drains battery.

The operator reports that changing handheld brightness never affected the glasses, yet setting it
to 255 did fix them — so the mechanism is not simple brightness coupling and needs to be
identified before any fix is shipped. `screencap` is itself dimmed by the brightness setting,
which invalidated earlier measurements; do not trust that method without cross-checking.

Relevant AYANEO strings found in `com.ayaneo.settings`:

```
off_brightness_when_dp_connected   (currently null)
aya_brightness                     (currently null)
brightness_mask                    (currently 1)
```

`off_brightness_when_dp_connected` is the most promising lead — it is AYANEO's own switch for
panel behaviour when DisplayPort is connected.
