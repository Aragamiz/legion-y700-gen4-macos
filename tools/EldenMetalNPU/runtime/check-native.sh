#!/bin/bash
# SPDX-License-Identifier: BSD-2-Clause-Patent
# Run on a quiet device. The counts belong to the whole service.
set -euo pipefail
cd "${1:?path to built probes}"
app=/Applications/EldenStatus.app/Contents/MacOS/EldenStatus
unset DYLD_INSERT_LIBRARIES DYLD_LIBRARY_PATH
[[ "$("$app" --npu-status)" == "NPU=0 "* ]]
trap '"$app" --npu-off' EXIT
boot=$(sysctl -n kern.boottime)
check_steps() {
    local expected="$1" before after
    shift
    before=$("$app" --npu-status | awk -F'[= ]' '{print $4}')
    "$@"
    after=$("$app" --npu-status | awk -F'[= ]' '{print $4}')
    printf '%s requests before=%s after=%s\n' "$*" "$before" "$after"
    [[ "$before" =~ ^[0-9]+$ && "$after" =~ ^[0-9]+$ ]]
    if (( expected )); then (( after > before )); else (( after == before )); fi
}
for mode in off on off; do
    expected=0
    if [[ "$mode" == on ]]; then expected=1; fi
    [[ "$("$app" --npu-"$mode")" == "NPU=$expected "* ]]
    check_steps "$expected" ./simdprobe
    check_steps "$expected" ./simdprobe --scalar
    check_steps "$expected" ./planeprobe
    check_steps "$expected" ./gridprobe
    check_steps "$expected" ./convprobe
    check_steps 0 ./standardprobe mps 1024 3 --changing
    check_steps 0 ./ordinary metal
    check_steps 0 ./vectorprobe
done
[[ $(sysctl -n kern.boottime) == "$boot" ]]
echo "PASS native Metal, SIMD, reductions, batch, replay and GPU controls"
