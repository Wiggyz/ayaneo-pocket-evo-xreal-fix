# app/ — XREAL DP Fix (Android)

An Android app that re-applies the DisplayPort EDID override so the XREAL glasses stay at
1920x1080@60 while the XREAL hub is charging the handheld.

Plain Java, no Gradle, no dependencies. 98 lines across three files.

---

## Source

Three Java files, 98 lines total:

| File | Lines | Purpose |
|:--|:--|:--|
| `src/dev/dsh/xrealfix/BootReceiver.java` | 16 | Starts the service on boot |
| `src/dev/dsh/xrealfix/HealService.java` | 60 | Runs `xsu -c 'sh /sdcard/xreal_fix.sh'` at start and every 60 s |
| `src/dev/dsh/xrealfix/MainActivity.java` | 22 | One-time screen; starts the service and clears the `stopped` flag |

The app executes one path: `/sdcard/xreal_fix.sh` (see `../scripts/xreal_fix.sh`). That
script writes a 128-byte EDID to a kernel debugfs node and retrains the link if degraded.

### Permissions

| Permission | Why |
|:--|:--|
| `RECEIVE_BOOT_COMPLETED` | start at boot |
| `FOREGROUND_SERVICE` | keep the 60 s re-apply alive |

Nothing else is requested. `targetSdkVersion` is 33.

---

## How it works

```
BootReceiver   on BOOT_COMPLETED / LOCKED_BOOT_COMPLETED -> startForegroundService
HealService    runs `xsu -c 'sh /sdcard/xreal_fix.sh'` at start, then every 60 s
MainActivity   one-time launcher screen; clears the app's `stopped` flag
```

`/product/bin/xsu` is AYANEO's built-in root helper, the one behind
**AYANEO System Settings → Device → Root Script**. It is pre-installed and world-executable,
and its daemon socket `/dev/socket/xsud` is world-writable. The app uses it to apply the fix.

The service runs the script repeatedly rather than once because the write is cheap and
idempotent, and re-applying recovers from a re-probe that clears the override. The script
itself only forces a hotplug when the link is degraded, so it does not disturb 3D mode.

---

## Open the app once after installing

Android does not deliver `BOOT_COMPLETED` to an app that has never been launched
(`stopped=true`, `notLaunched=true`). Until you open it once, it will not start at boot.

```sh
adb shell am start -n dev.dsh.xrealfix/.MainActivity
```

Once only. After that it starts on every boot.

---

## Build

Requires JDK 17 and Android SDK build-tools. No Gradle, no network.

```sh
./build.sh
```

Override paths with environment variables if yours differ:

```sh
JAVA_HOME=/path/to/jdk17 ANDROID_SDK=/path/to/sdk ./build.sh
```

`build.sh` runs four steps:

1. `javac` against `android.jar`
2. `d8` to produce `classes.dex`
3. `aapt` to package + `zipalign`
4. `apksigner` with the committed `keystore.jks`

`keystore.jks` is a debug key (password `android`), committed so rebuilds keep the same
signing identity and install over each other.

Output: `build/xrealfix.apk`

---

## Install

```sh
adb install -r build/xrealfix.apk
adb shell am start -n dev.dsh.xrealfix/.MainActivity
```

---

## Verify it is running

```sh
# service alive?
dumpsys activity services dev.dsh.xrealfix | grep isForeground
ps -A | grep xrealfix

# is the fix applied? (with the glasses connected)
/product/bin/xsu -c 'cat /sys/kernel/debug/drm_dp/dp_debug | grep -E "resolution|bpp"'
# expect: resolution=1920x1080@60Hz   bpp=24
```

To log each run, invoke the script with `XREAL_FIX_LOG` set:

```sh
/product/bin/xsu -c 'XREAL_FIX_LOG=/sdcard/xreal_fix.log sh /sdcard/xreal_fix.sh'
```

---

## Uninstall

```sh
adb uninstall dev.dsh.xrealfix
```

The EDID override is runtime-only and clears on reboot. To also restore the original
brightness:

```sh
adb shell settings put system screen_brightness 60
```

---

## Scope

The app writes the EDID and retrains when degraded. It does not change the 2D refresh rate —
60 Hz is a constraint of the glasses' EDID, covered in `../docs/01-DETAILED-ISSUES.pdf`.
