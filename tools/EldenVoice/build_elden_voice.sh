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
previous="$stage/previous.app"
output=build/EldenVoice.app
published=0
cleanup() {
    if [[ "$published" == 0 && ( -e "$previous" || -L "$previous" ) ]]; then
        # Don't overwrite a concurrent build or delete the only working copy.
        if [[ -e "$output" || -L "$output" ]] || ! mv "$previous" "$output"; then
            printf 'Previous build preserved at %s\n' "$previous" >&2
            return
        fi
    fi
    rm -rf "$stage"
}
trap cleanup EXIT
app="$stage/EldenVoice.app"
mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources" "$stage/AppIcon.iconset"
cp Info.plist "$app/Contents/"
source ../TinyASR/native.sh
cp "$tiny_src/LICENSE" "$app/Contents/Resources/TinyASR-LICENSE.txt"
swiftc "${tiny_flags[@]}" -O -parse-as-library -target arm64-apple-macos26.0 -sdk "$(xcrun --sdk macosx --show-sdk-path)" \
    VoiceHold.swift VoiceControls.swift VoiceSystem.swift VoicePanel.swift VoiceWindows.swift EldenVoice.swift \
    ../EldenKeyboard/FocusProbe.swift ../EldenKeyboard/FocusPolicy.swift -o "$app/Contents/MacOS/EldenVoice"
swift AppIcon.swift "$stage/AppIcon.iconset"
iconutil -c icns "$stage/AppIcon.iconset" -o "$app/Contents/Resources/AppIcon.icns"
plutil -lint "$app/Contents/Info.plist"
codesign --force --sign - "$app"
codesign --verify --strict --deep "$app"
if [[ -e "$output" || -L "$output" ]]; then mv "$output" "$previous"; fi
mv "$app" build/
published=1
echo "Built $PWD/build/EldenVoice.app"
