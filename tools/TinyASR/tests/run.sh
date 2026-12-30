#!/usr/bin/env bash
# SPDX-License-Identifier: BSD-2-Clause-Patent
set -euo pipefail
cd "$(dirname "$0")/.."
source native.sh
swiftc -parse-as-library "${tiny_flags[@]}" ../EldenKeyboard/{FocusPolicy,FocusProbe}.swift tests/Tests.swift -o build/SpeechTests
build/SpeechTests "$@"
