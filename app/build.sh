#!/bin/bash
# Build the XREAL DP Fix APK without Gradle or Android Studio.
#
# Requires:
#   - JDK 17 (javac, keytool)
#   - Android SDK build-tools (d8, aapt, zipalign, apksigner)
#   - Android SDK platform android-35 (android.jar)
#
# Override the paths below with environment variables if yours differ:
#   JAVA_HOME, ANDROID_SDK, ANDROID_PLATFORM, BUILD_TOOLS

set -e

HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE"

: "${JAVA_HOME:?set JAVA_HOME to a JDK 17 install directory}"
: "${ANDROID_SDK:?set ANDROID_SDK to your Android SDK path}"
ANDROID_PLATFORM="${ANDROID_PLATFORM:-android-35}"
BUILD_TOOLS="${BUILD_TOOLS:-35.0.0}"

AJ="$ANDROID_SDK\\platforms\\$ANDROID_PLATFORM\\android.jar"
BT="$ANDROID_SDK\\build-tools\\$BUILD_TOOLS"

JAVAC="$JAVA_HOME\\bin\\javac.exe"
KEYTOOL="$JAVA_HOME\\bin\\keytool.exe"
D8="$BT\\d8.bat"
AAPT="$BT\\aapt.exe"
ZIPALIGN="$BT\\zipalign.exe"
APKSIGNER="$BT\\apksigner.bat"

echo "== clean =="
rm -rf obj dex build
mkdir -p obj dex build

echo "== compile =="
"$JAVAC" -source 8 -target 8 -bootclasspath "$AJ" -classpath "$AJ" \
    -d obj src/dev/dsh/xrealfix/*.java

echo "== dex =="
"$D8" --lib "$AJ" --min-api 26 --output dex obj/dev/dsh/xrealfix/*.class

echo "== package =="
"$AAPT" package -f -M AndroidManifest.xml -I "$AJ" -F build/unsigned.apk

echo "== add classes.dex =="
python - <<'PY'
import zipfile, shutil
shutil.copy('build/unsigned.apk', 'build/withdex.apk')
with zipfile.ZipFile('build/withdex.apk', 'a', zipfile.ZIP_DEFLATED) as z:
    z.write('dex/classes.dex', 'classes.dex')
PY

echo "== keystore =="
# Kept in the repo so rebuilds keep the same signing identity and can be
# installed over each other. Debug key with a well-known password; not a secret.
if [ ! -f keystore.jks ]; then
    "$KEYTOOL" -genkeypair -keystore keystore.jks \
        -storepass android -keypass android -alias dsh \
        -keyalg RSA -keysize 2048 -validity 10000 -dname "CN=DSH"
fi

echo "== align + sign =="
"$ZIPALIGN" -f 4 build/withdex.apk build/aligned.apk
"$APKSIGNER" sign --ks keystore.jks \
    --ks-pass pass:android --key-pass pass:android \
    --out build/xrealfix.apk build/aligned.apk

echo
echo "Built: $HERE/build/xrealfix.apk"
"$AAPT" dump badging build/xrealfix.apk | grep -E "package:|targetSdk|launchable"
