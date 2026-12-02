# AYANEO Pocket EVO + XREAL One Pro+ — Issue and Fix

Short version. Full technical detail in [`docs/01-DETAILED-ISSUES.pdf`](docs/01-DETAILED-ISSUES.pdf).

---

## Hardware

| Item | Detail |
|:--|:--|
| Handheld | AYANEO Pocket EVO |
| Android | 13 (API 33) |
| Kernel | 5.15.104-android13 |
| SoC | Snapdragon G3x Gen 2 (kalama) |
| Glasses | XREAL 1 Pro+ |
| Glasses USB | `3318:0444` |
| Hub | XREAL hub (One series bundle) |

---

## What goes wrong

| # | Problem | When |
|:--|:--|:--|
| 1 | Mirrored image is very dim | Always |
| 2 | Glasses go black | Charger plugged in |
| 3 | 3D refuses, reverts to 2D | Charger plugged in, with an EDID override active |

Problems 1 and 2 are independent faults. Problem 3 only occurs once an EDID override is in
use, and only with the charger connected.

---

## Problem 1 — dim image

The glasses' own menu is bright, but the mirrored picture is dark.

**Cause:** Android applies the handheld's panel brightness to the DisplayPort output.

```
output_max = screen_brightness + 19
```

At brightness 60 the glasses received **79 of 255** — 31% of full scale.

The glasses draw their menu internally, so it never travels over the cable. That places the
fault in what the source sends.

**Fix:** one Android setting. No root. Persists on its own.

```sh
settings put system screen_brightness 255
```

---

## Problem 2 — charger kills the display

The glasses work unpowered. The moment a charger goes into the hub, the picture disappears.

**Cause:** USB-PD negotiation makes the DisplayPort sink stop answering I2C-over-AUX. The
EDID read fails, the driver falls back to failsafe **640x480**, which the glasses cannot
display.

The link dies before power is applied, so this is not a power-delivery fault. Measured
timeline:

```
20:16:49   connected      EDID 128   no power    1920x1080@90
20:16:51   disconnected   EDID 0     no power                <- dies first
20:16:53   disconnected   EDID 0     charging                <- power starts after
20:16:58   connected      EDID 0     charging    640x480      <- failsafe
```

The link dies **two seconds before** charging begins.

**Fix:** pre-load the glasses' real EDID so the failing read never matters, plus one
conditional retrain. Needs root, which AYANEO's built-in **Root Script** helper provides
(System Settings → Device → Root Script). No rooting or modification of the device is needed.

---

## Problem 3 — 3D refuses with the charger connected

3D mode works out of the box. It only fails once an EDID override is in use that advertises
**90 Hz**, because the glasses present a **60 Hz-only** EDID in 3D.

| State | 2D + charger | 3D + charger |
|:--|:--:|:--:|
| No fix | ✗ nothing | ✗ nothing |
| Wrong fix (90 Hz) | ✓ works | ✗ reverts |
| Correct fix (60 Hz) | ✓ works | ✓ works |

**Fix:** the EDID must advertise **60 Hz**, not 90 Hz. A 60 Hz EDID is valid for 2D too, so
one EDID serves both modes.

---

## What has to stay on the device

The EDID override lives in kernel memory only — a reboot clears it, and debugfs is not even
mounted at boot. **Two files make the fix survive a reboot, and both are required:**

| File | Role | Remove it and... |
|:--|:--|:--|
| `/sdcard/xreal_fix.sh` | Writes the 60 Hz EDID, retrains if degraded | the app has nothing to run |
| app `dev.dsh.xrealfix` | Runs that script at boot and every 60 s | the fix is lost on the next reboot |

Neither can be replaced by a normal boot hook: every partition is dm-verity read-only, so no
init service, `init.d`, or `userinit` can be added. A boot-start app is the only mechanism
available on this device.

> **After installing, open the app once.** Android does not deliver boot broadcasts to an app
> that has never been launched. Until you do, the fix will not come back after a reboot.
>
> ```sh
> adb shell am start -n dev.dsh.xrealfix/.MainActivity
> ```

The brightness fix is separate and needs neither file — it is a stored Android setting.

---

## Verified result

| Check | Value |
|:--|:--|
| `screen_brightness` | 255 |
| Resolution | 1920x1080@60Hz |
| Colour depth | 24 bpp |
| Link | 270000, 4 lanes (HBR) |
| Charging | active |
| 3D mode | enabled, displaying |

Confirmed across a full reboot with hub, charger, and glasses all connected.

---

## Same failure reported on other handhelds

Two upstream issues in the armada project describe closely related failures with the same
XREAL glasses on other ARM handhelds:

| Issue | Device | Symptom |
|:--|:--|:--|
| [#949](https://github.com/armada-os/armada/issues/949) | AYN Odin 3 | XREAL One DP/USB fails intermittently |
| [#943](https://github.com/armada-os/armada/issues/943) | AYN Thor | XREAL One Pro no signal, DPU mixer loop |

**#949 is the closest match.** Its documented cause is a `wcd939x-usbss` mode-switch race:
UCSI sends a bare `TYPEC_STATE_USB` to the mux after `pmic_glink_altmode` sets the DP pins,
which powers down the combo PHY — and the DP AUX PHY lives inside that PHY.

Applying that workaround improves the link — 1 lane to 4 lanes, AUX errors stop — but does
not restore the EDID read. On this firmware the AUX path degrades for a further reason that
was not identified. See `docs/01-DETAILED-ISSUES.pdf` section 2.

---

## Known limitation

> **2D runs at 60 Hz, not 90 Hz.**
>
> The glasses present a 60 Hz-only EDID in 3D, and one EDID must serve both modes. Restoring
> 90 Hz in 2D would need a reliable 3D detector — every accessible channel was tested and
> none works. See the detailed document, section 4.

---

## Contents

| File | What it is |
|:--|:--|
| `Short Version Readme.pdf` | This summary |
| `Full Detailed Readme.pdf` | All documents in one file |
| `docs/01-DETAILED-ISSUES.pdf` | Full detail, evidence, dead ends |
| `docs/02-HUMAN-INSTRUCTIONS.pdf` | Step by step for a person |
| `docs/03-AI-INSTRUCTIONS.md` | Step by step for an AI agent (Markdown) |
| `app/` | Android boot app: source, build script, APK |
| `scripts/` | Fix script, apply script, EDID capture |
| `assets/` | The 60 Hz EDID and raw captures |
| `tools/` | Rebuilds the PDFs and the fix script |

