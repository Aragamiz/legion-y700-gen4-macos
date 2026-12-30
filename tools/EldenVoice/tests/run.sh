#!/usr/bin/env bash
# SPDX-License-Identifier: BSD-2-Clause-Patent
set -euo pipefail
cd "$(dirname "$0")/.."
bash tests/build_replacement.sh
mkdir -p build
out="$(mktemp -d "$PWD/build/voice-tests.XXXXXX")"
trap 'rm -rf "$out"' EXIT
swiftc -parse-as-library VoiceHold.swift VoiceControls.swift tests/HoldTests.swift -o "$out/holds"
"$out/holds"
if [[ "${1:-}" == --ui ]]; then
    source ../TinyASR/native.sh
    swiftc "${tiny_flags[@]}" ../EldenKeyboard/FocusPolicy.swift -parse-as-library VoiceHold.swift VoiceControls.swift VoiceSystem.swift VoicePanel.swift VoiceWindows.swift \
        ../EldenKeyboard/FocusProbe.swift tests/WindowTests.swift -o "$out/windows"
    "$out/windows"
fi
