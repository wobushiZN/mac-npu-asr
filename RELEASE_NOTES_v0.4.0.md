# 听录 v0.4.0

A macOS app for local transcription with the 小耳 (Xiaoer) app. Designed for Apple Silicon Mac and requires macOS 27.2 or later.

## What's new

- Updated the app icon and menu bar icon.
- Bundled FFmpeg and FFprobe. Users no longer need to install Homebrew or the Xcode Command Line Tools for first-time setup.
- Includes the corresponding FFmpeg source archive, LGPL license, and build configuration in the app bundle.

## Install

Download `Listen-arm64-v0.4.0.dmg`, open it, and drag 听录 to Applications. On first launch, stay online while the runtime dependencies are installed. Then download the models you want in Settings. Allow at least 25 GiB of free disk space for initial setup and model conversion.

The app has an ad hoc signature. Apple notarization has not been completed.

## Verification

The package was checked for its bundled FFmpeg and FFprobe. Fresh-install setup was exercised with Git and developer-tool calls blocked. M4A, WAV, and MP3 decoding, Core ML model compilation, and ANE transcription were verified in isolated local environments. The transcription check reused an already available model.

SHA-256 for `Listen-arm64-v0.4.0.dmg`:

`9ffac4c876a2a0edb9972ca9e7f031f19d9141a4a0f418a1ba8f172bbd60fed3`
