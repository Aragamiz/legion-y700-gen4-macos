#!/usr/bin/env bash
# SPDX-License-Identifier: BSD-2-Clause-Patent
set -euo pipefail
cd "$(dirname "$0")"
if [[ -d /Applications/Xcode.app/Contents/Developer ]]; then
    export DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer
fi
unset SDKROOT
mkdir -p build
stage="$(mktemp -d "$PWD/build/stage.XXXXXX")"
trap 'rm -rf "$stage"' EXIT
app="$stage/EldenVoice.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources" "$stage/AppIcon.iconset"
cp Info.plist "$app/Contents/"
swiftc -O -parse-as-library -target arm64-apple-macos26.0 -sdk "$(xcrun --sdk macosx --show-sdk-path)" \
    VoiceHold.swift VoiceControls.swift VoiceSystem.swift VoicePanel.swift VoiceWindows.swift EldenVoice.swift \
    ../EldenKeyboard/FocusProbe.swift -o "$app/Contents/MacOS/EldenVoice"
swift AppIcon.swift "$stage/AppIcon.iconset"
iconutil -c icns "$stage/AppIcon.iconset" -o "$app/Contents/Resources/AppIcon.icns"
plutil -lint "$app/Contents/Info.plist"
codesign --force --sign - "$app"
codesign --verify --strict --deep "$app"
if [[ -e build/EldenVoice.app ]]; then mv build/EldenVoice.app "$stage/previous.app"; fi
mv "$app" build/
echo "Built $PWD/build/EldenVoice.app"
