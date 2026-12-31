# Installation

## Build from source

1. Follow [setup guide](setup-guide.md) to configure the backend and Android API URL.
2. Open `android/` in Android Studio with JDK 17 and compile `app` → `assembleDebug`, or run `./gradlew assembleDebug` if a Gradle wrapper is installed.
3. Install `android/app/build/outputs/apk/debug/app-debug.apk` on a compatible Android device. The debug build is not a signed public release.

## Install a published APK

Download `slowt-bvf-release.apk` from the repository's [Releases page](https://github.com/Slowtee-dot/slowt-bvf/releases). Verify its published SHA-256 checksum before installing. Android may ask you to allow Chrome to install apps; enable that permission for Chrome, install the APK, then turn the permission off again if desired. Only install releases you trust.

The direct URL is `https://github.com/Slowtee-dot/slowt-bvf/releases/latest/download/slowt-bvf-release.apk` after the first successful signed tagged workflow. An APK is not published until signing secrets and the HTTPS `PRODUCTION_API_URL` repository variable are configured and GitHub Actions reports success.
