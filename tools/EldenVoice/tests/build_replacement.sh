#!/usr/bin/env bash
# SPDX-License-Identifier: BSD-2-Clause-Patent
# Run the real staging script with disposable bundles and simulated tool failures.
set -euo pipefail
cd "$(dirname "$0")/.."
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
cat > "$work/build_elden_voice.sh" <<'STUBS'
source() { tiny_src="$PWD"; tiny_flags=(mock); touch "$PWD/LICENSE"; }
xcrun() { echo mock-sdk; }
swiftc() {
    if [[ "$scenario" == compile-fail ]]; then return 31; fi
    echo new > "$app/version"
}
swift() { :; }
iconutil() { :; }
plutil() { :; }
codesign() { :; }
mv() {
    if [[ "$scenario" == collision-fail && "$1" == "$app" ]]; then
        mkdir build/EldenVoice.app
        echo concurrent > build/EldenVoice.app/version
    fi
    if [[ "$scenario" == *-fail && "$1" == "$app" ]]; then return 32; fi
    if [[ "$scenario" == restore-fail && "$1" == */previous.app ]]; then return 33; fi
    command mv "$@"
}
STUBS
cat build_elden_voice.sh >> "$work/build_elden_voice.sh"
touch "$work/Info.plist"
fail() { echo "FAIL build replacement: $scenario (exit $status)" >&2; cat "$work/log" >&2; exit 1; }
for scenario in fresh replace compile-fail publish-fail restore-fail collision-fail; do
    if [[ "$scenario" != fresh ]]; then mv "$work/build" "$work/before-$scenario"; fi
    output="$work/build/EldenVoice.app"
    if [[ "$scenario" != fresh ]]; then
        mkdir -p "$output"
        echo old > "$output/version"
    fi
    status=0
    scenario="$scenario" bash "$work/build_elden_voice.sh" > "$work/log" 2>&1 || status=$?
    case "$scenario" in
        fresh|replace)  [[ "$status" == 0 && "$(cat "$output/version")" == new ]] || fail ;;
        compile-fail)   [[ "$status" == 31 && "$(cat "$output/version")" == old ]] || fail ;;
        publish-fail)   [[ "$status" == 32 && "$(cat "$output/version")" == old ]] || fail ;;
        restore-fail|collision-fail)
            [[ "$status" == 32 ]] || fail
            if [[ "$scenario" == restore-fail ]]; then
                [[ ! -e "$output" ]] || fail
            else
                [[ "$(cat "$output/version")" == concurrent ]] || fail
            fi
            backup=("$work"/build/stage.*/previous.app)
            [[ "$(cat "${backup[0]}/version")" == old ]] || fail
            grep -Fq "${backup[0]}" "$work/log" || fail
            continue ;;
    esac
    [[ -z "$(find "$work/build" -name 'stage.*' -print)" ]] || fail
done
echo "PASS voice build: fresh, replacement, compile failure, rollback, backup and collision"
