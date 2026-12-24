#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
root="$PWD"
out="$root/dist"
stage="$(mktemp -d)"
trap 'rmdir "$stage" 2>/dev/null || true' EXIT
app="$stage/听录.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources/runtime" "$out"
bash packaging/build-dependencies.sh "$app/Contents/Resources"
cp -p run env.sh control.py launch.py server.py engine.py preferences.py prepare.py requirements.txt Menu.swift status-icon.png "$app/Contents/Resources/runtime/"
cp packaging/launcher "$app/Contents/Resources/Launcher"
cp 'packaging/首次安装.command' "$app/Contents/Resources/"
chmod +x "$app/Contents/Resources/Launcher" "$app/Contents/Resources/首次安装.command"
swiftc -swift-version 5 Menu.swift -o "$app/Contents/MacOS/ListenMenu"
cp app-icon.icns "$app/Contents/Resources/Listen.icns"
cat > "$app/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>CFBundleExecutable</key><string>ListenMenu</string>
<key>CFBundleIdentifier</key><string>local.fanear.listen</string>
<key>CFBundleName</key><string>听录</string>
<key>CFBundleIconFile</key><string>Listen</string>
<key>CFBundlePackageType</key><string>APPL</string>
<key>CFBundleShortVersionString</key><string>0.4</string>
<key>CFBundleVersion</key><string>20261224.2</string>
<key>LSUIElement</key><true/>
</dict></plist>
PLIST
plutil -lint "$app/Contents/Info.plist"
codesign --force --sign - "$app/Contents/MacOS/ListenMenu"
codesign --force --sign - "$app/Contents/Resources/bin/ffmpeg"
codesign --force --sign - "$app/Contents/Resources/bin/ffprobe"
codesign --force --sign - "$app"
codesign --verify --deep --strict "$app"
ln -s /Applications "$stage/Applications"
hdiutil create -ov -volname '听录' -srcfolder "$stage" -format UDZO "$out/听录-arm64v0.4.dmg"
python3 - "$stage" <<'PY'
import shutil, sys
shutil.rmtree(sys.argv[1])
PY
