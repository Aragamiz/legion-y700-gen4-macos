#!/usr/bin/env bash
# SPDX-License-Identifier: BSD-2-Clause-Patent
set -euo pipefail
cd "$(dirname "$0")"
app="$PWD/build/EldenKeyboard.app"
binary="$app/Contents/MacOS/EldenKeyboard"
for source in *.swift ../TinyASR/*.{swift,h,sh} Pinyin.txt Lexicon-LICENSE.txt ../EldenIcon.swift build_elden_keyboard.sh; do
    if [[ ! -x "$binary" || "$source" -nt "$binary" ]]; then
        bash build_elden_keyboard.sh
        break
    fi
done
exec /usr/bin/open -n "$app" --args --preview-t9
