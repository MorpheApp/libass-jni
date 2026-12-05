# libass-jni

[![Build and verify](https://github.com/MorpheApp/libass-jni/actions/workflows/build.yml/badge.svg)](https://github.com/MorpheApp/libass-jni/actions/workflows/build.yml)

Android JNI bindings for libass 0.17.5. Renders ASS/SSA subtitles into Android bitmaps; the application supplies media timestamps and presents the frames. No Kotlin, Media3 or GPU dependency is required.

Supports Android API 26+ on arm64-v8a, armeabi-v7a, x86 and x86_64. Native dependencies are built from checksum-verified sources pinned in `sources.lock.json`.

Basic rendering was tested on a physical Android device without observed issues. Broader device, font and long-running performance coverage remains limited.

## Build and test

On Linux, install Python 3.12+, Ninja, Clang, JDK 21, autoconf, automake, libtool, gettext/autopoint, pkg-config, gperf and NASM. Install Android SDK 36, SDK CMake 3.22.1 and NDK r28c (28.2.13676358).

```sh
export ANDROID_HOME=/path/to/Android/Sdk
export ANDROID_NDK_HOME=/path/to/android-ndk-r28c
python tools/native.py --ndk "$ANDROID_NDK_HOME" --cmake "$ANDROID_HOME/cmake/3.22.1/bin/cmake" --out build/source-first
python tools/native.py --ndk "$ANDROID_NDK_HOME" --cmake "$ANDROID_HOME/cmake/3.22.1/bin/cmake" --out build/source-second
python tools/build.py --ndk "$ANDROID_NDK_HOME" --native build/source-first --out build/first
python tools/build.py --ndk "$ANDROID_NDK_HOME" --native build/source-second --out build/second
bash tools/check.sh
python tools/relink-test.py --ndk "$ANDROID_NDK_HOME" --cmake "$ANDROID_HOME/cmake/3.22.1/bin/cmake"
python tools/package.py --out build/packages
python tests/check_package.py build/packages
```

Checks cover all four ABIs, native linkage, JNI symbols, `libass.so` exporting only the libass API, 16 KB alignment and byte-for-byte agreement between two builds. Host tests cover input validation, missing-library handling, compositing, clipping and integer limits. Portable C tests run under ASan/UBSan. LeakSanitizer is disabled on hosts with ptrace restrictions; these tests do not establish native leak safety.

Packaging creates versioned binary and source archives with `SHA256SUMS`. See [distribution](DISTRIBUTION.md) for release contents, relinking and reproducibility limits.

## Java usage

Package both native libraries for the application's ABI, add the Java classes and preserve `consumer-rules.pro` when shrinking.

```java
private AssSession session;

// Open once when the subtitle track is selected.
void onTrackSelected(byte[] scriptUtf8) throws java.io.IOException {
    onPlaybackEnded();
    if (AssSession.isAvailable()) {
        session = AssSession.open(scriptUtf8, new String[0], new byte[0][]);
    }
}

// Reuse the session and bitmap for each frame.
void onFrame(long mediaTimeMs, android.graphics.Bitmap bitmap,
             int videoWidth, int videoHeight) {
    if (session == null) return;
    int result = session.render(mediaTimeMs, bitmap, videoWidth, videoHeight);
    if (result == AssSession.CHANGED || result == AssSession.EMPTY) {
        // Present the updated bitmap on the UI thread.
    } else if (result == AssSession.ERROR) {
        // Hide the subtitle frame.
    }
}

// Also call when the track is deselected or the player is destroyed.
void onPlaybackEnded() {
    if (session != null) {
        session.close();
        session = null;
    }
}
```

Use a mutable, premultiplied ARGB_8888 bitmap. Rendering and close are synchronized, but the caller must prevent concurrent drawing, recycling or mutation of the bitmap.

Call `invalidateFrame()` after replacing or clearing the target bitmap. `UNCHANGED` leaves it untouched; hide the frame on `ERROR`.

## Limitations

Frames are limited to 8192 pixels per dimension and 8 Mi pixels total, including 4K UHD. Script, font, event and composition limits reduce resource use but do not sandbox libass or impose an execution-time limit. A native crash cannot be recovered through Java error handling.

System, embedded and supplied fonts are supported in TrueType and OpenType (including CFF) formats; Type 1, CID, PFR, Windows FNT, PCF and BDF fonts are not. Missing fonts can change layout. Video color-matrix compensation and HDR matching are not implemented.

The original bridge and project code are copyright © 2026 itolkien and licensed under [GPLv3](LICENSE). Native dependencies retain their own licenses; see [licenses](LICENSES_THIRD_PARTY.md) and [distribution requirements](DISTRIBUTION.md).
