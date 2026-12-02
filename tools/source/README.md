# XREAL One Pro+ on AYANEO Pocket EVO — dim screen, black screen when charging, 3D mode

Fixes for three display defects when using **XREAL One Pro+** AR glasses with an **AYANEO
Pocket EVO** Android handheld over USB-C DisplayPort alt mode.

All three are caused by how this handheld drives the DisplayPort output, not by a fault in
the glasses. The 3D defect and the charging defect interact: read the state matrix before
applying either fix.

---

## Symptoms

| What you see | When |
|:--|:--|
| Mirrored picture is very dark; the glasses' own menu is bright | Always |
| Glasses go black, buttons stop responding | Charger plugged into the hub |
| 3D mode turns off and reverts to 2D by itself | Charger plugged in, with an EDID override active |

---

## The three defects

| # | Problem | Cause |
|:--|:--|:--|
| 1 | Dim image | Android applies the internal panel brightness to the DisplayPort output |
| 2 | Black screen when charging | The DP sink stops answering I2C-over-AUX; the EDID read fails and the driver falls back to 640x480 |
| 3 | 3D reverts | The glasses present a 60 Hz-only EDID in 3D; a 90 Hz override makes them refuse |

Defect 3 only occurs once an EDID override is in use, and only with the charger connected.
Without an override, 3D works normally.

| State | 2D + charger | 3D + charger | 3D, no charger |
|:--|:--:|:--:|:--:|
| No fix | ✗ nothing | ✗ nothing | ✓ works |
| 90 Hz override | ✓ works | ✗ reverts | ✓ works |
| 60 Hz override | ✓ works | ✓ works | ✓ works |

---

## The fixes

**1. Brightness — not fixed; see the limitation below.**

The handheld's brightness and the glasses' brightness cannot be separated on this device.
Raising the handheld to maximum makes the glasses bright, but it also puts the internal
panel at maximum, which drains the battery.

**2 & 3. Charging, display and 3D together** — pre-load a valid **60 Hz** EDID into the
driver's DisplayPort override so the failing AUX read no longer matters, plus one
conditional retrain:

```sh
mount -t debugfs none /sys/kernel/debug
printf '<256 hex chars>' > /sys/kernel/debug/drm_dp/edid
echo 0 > /sys/kernel/debug/drm_dp/hpd ; sleep 1 ; echo 1 > /sys/kernel/debug/drm_dp/hpd
```

Root comes from AYANEO's built-in **Root Script** helper (System Settings → Device → Root
Script). The device is not rooted or modified.

The override is kernel-memory only, so two files keep it applied across reboots:

| File | Role |
|:--|:--|
| `/sdcard/xreal_fix.sh` | writes the 60 Hz EDID, retrains only when degraded |
| app `dev.dsh.xrealfix` | runs that script at boot and every 60 s |

Open the app once after installing — Android does not deliver boot broadcasts to an app that
has never been launched.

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

Confirmed across a full reboot with hub, charger and glasses all connected.

---

## Known limitation

**The glasses follow the handheld's brightness.** Android attenuates the DisplayPort signal
by the internal panel's brightness, and this device has no independent panel brightness
control: the backlight node is a stub (`actual_brightness` reads 0) and the DSI panel
exposes no dimming node. Setting the handheld to maximum makes the glasses bright but also
puts the panel at maximum. There is no exposed interface that separates the two.

**2D runs at 60 Hz rather than 90 Hz.** The glasses present a 60 Hz-only EDID in 3D, and one
EDID must serve both modes. Restoring 90 Hz in 2D would require a reliable 3D detector;
every accessible channel was tested and none works. See
[`docs/01-DETAILED-ISSUES.pdf`](docs/01-DETAILED-ISSUES.pdf) section 4.

---

## Related reports

Two upstream issues in the armada project describe closely related failures on other ARM
handhelds:

| Issue | Device | Symptom |
|:--|:--|:--|
| [#949](https://github.com/armada-os/armada/issues/949) | AYN Odin 3 | XREAL One DP/USB fails intermittently, `wcd939x-usbss` mode-switch race |
| [#943](https://github.com/armada-os/armada/issues/943) | AYN Thor | XREAL One Pro no signal, DPU mixer reservation loop |

#949 is the closest match. Applying its `ucsi_glink` workaround here improves the link from
1 lane to 4 lanes and stops the AUX errors, but does not restore the EDID read, so on this
firmware the AUX path degrades for a further reason that was not identified.

---

## Repository contents

| Path | What it is |
|:--|:--|
| `Short Version Readme.pdf` | Summary, 3 pages |
| `Full Detailed Readme.pdf` | All documents in one file |
| `docs/01-DETAILED-ISSUES.pdf` | Full technical detail, evidence, dead ends |
| `docs/02-HUMAN-INSTRUCTIONS.pdf` | Step-by-step procedure |
| `docs/03-AI-INSTRUCTIONS.md` | Procedure and constraints for an AI agent |
| `app/` | Android boot app: Java source, build script, APK |
| `scripts/` | Fix script, apply script, EDID capture |
| `assets/` | The 60 Hz EDID and the raw 2D/3D captures |
| `tools/` | Rebuilds the fix script and the PDFs |

The Markdown sources for the PDFs are in `tools/source/`; after editing one, run
`python tools/build_pdf.py`.

---

## Hardware

| Item | Detail |
|:--|:--|
| Handheld | AYANEO Pocket EVO |
| SoC | Snapdragon G3x Gen 2 (kalama / SM8550 family) |
| Android | 13 (API 33) |
| Kernel | 5.15.104-android13 |
| Glasses | XREAL 1 Pro+ |
| Glasses USB | `3318:0444` |
| Hub | XREAL hub (One series bundle) |
