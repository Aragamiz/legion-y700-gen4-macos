#!/usr/bin/env bash
# SPDX-License-Identifier: BSD-2-Clause-Patent
# Host unit tests for DisplayRefreshSync (WindowServer <-> DPU Hz sync) and
# ShaderWarmupLedger (iDroid-inspired narrow cache key + crash quarantine).
set -eu
cd "$(dirname "$0")"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

# 1. Test DisplayRefreshSync.targetWsHz directly from EldenStatus.swift
python3 - "$tmp/sync_core.swift" <<'PY'
import sys
from pathlib import Path

src = Path("EldenStatus.swift").read_text(encoding="utf-8")
start = src.index("enum DisplayRefreshSync {")
end = src.index("\n// MARK: - Panel components", start)
snippet = "import CoreGraphics\nimport Foundation\n\n" + src[start:end] + "\n"
Path(sys.argv[1]).write_text(snippet, encoding="utf-8")
PY

cat >> "$tmp/sync_core.swift" <<'TEST'
// Fixed mode: always sync when WindowServer Hz differs; no-op when matched.
assert(DisplayRefreshSync.targetWsHz(configMode: "120", dailyHz: 120, currentWsHz: 144) == 120)
assert(DisplayRefreshSync.targetWsHz(configMode: "120", dailyHz: 120, currentWsHz: 165) == 120)
assert(DisplayRefreshSync.targetWsHz(configMode: "120", dailyHz: 120, currentWsHz: 60) == 120)
assert(DisplayRefreshSync.targetWsHz(configMode: "120", dailyHz: 120, currentWsHz: 120) == nil)
assert(DisplayRefreshSync.targetWsHz(configMode: "165", dailyHz: 120, currentWsHz: 120) == 165)
assert(DisplayRefreshSync.targetWsHz(configMode: "90", dailyHz: 120, currentWsHz: 144) == 90)
assert(DisplayRefreshSync.targetWsHz(configMode: "60", dailyHz: 120, currentWsHz: 120) == 60)

// Auto mode: sync on non-integer beat-frequency mismatch (144/165 vs 120; 120/144/165 vs 90),
// but preserve matched ceiling (120==120) and exact integer divisors (60 divides 120).
assert(DisplayRefreshSync.targetWsHz(configMode: "auto", dailyHz: 120, currentWsHz: 144) == 120)
assert(DisplayRefreshSync.targetWsHz(configMode: "auto", dailyHz: 120, currentWsHz: 165) == 120)
assert(DisplayRefreshSync.targetWsHz(configMode: "auto", dailyHz: 120, currentWsHz: 90) == 120)
assert(DisplayRefreshSync.targetWsHz(configMode: "auto", dailyHz: 120, currentWsHz: 120) == nil)
assert(DisplayRefreshSync.targetWsHz(configMode: "auto", dailyHz: 120, currentWsHz: 60) == nil)
assert(DisplayRefreshSync.targetWsHz(configMode: "auto", dailyHz: 90, currentWsHz: 120) == 90)
assert(DisplayRefreshSync.targetWsHz(configMode: "auto", dailyHz: 90, currentWsHz: 144) == 90)
assert(DisplayRefreshSync.targetWsHz(configMode: "auto", dailyHz: 90, currentWsHz: 90) == nil)
assert(DisplayRefreshSync.targetWsHz(configMode: "auto", dailyHz: 120, currentWsHz: 0) == nil)
print("PASS DisplayRefreshSync.targetWsHz")
TEST
swiftc "$tmp/sync_core.swift" -framework CoreGraphics -framework Foundation -o "$tmp/test_sync"
"$tmp/test_sync"

# 2. Test ShaderWarmupLedger (narrow key, warm skip, crash quarantine, compiler-key reset, force)
grep -q '^// MARK: - Main Entrypoint$' EldenShaderWarmup.swift
sed '/^\/\/ MARK: - Main Entrypoint$/,$d' EldenShaderWarmup.swift > "$tmp/warmup_core.swift"
cat >> "$tmp/warmup_core.swift" <<'TEST'
let root = FileManager.default.temporaryDirectory.appendingPathComponent("elden-warmup-test-\(UUID().uuidString)", isDirectory: true)
defer { try? FileManager.default.removeItem(at: root) }
let ledger = ShaderWarmupLedger(dir: root)

let keyA = ShaderWarmupLedger.computeCacheKey(compilerIdentityData: Data([1, 2, 3, 4]), osBuild: "26C62")
let keyA2 = ShaderWarmupLedger.computeCacheKey(compilerIdentityData: Data([1, 2, 3, 4]), osBuild: "26C62")
let keyB = ShaderWarmupLedger.computeCacheKey(compilerIdentityData: Data([9, 9, 9, 9]), osBuild: "26C62")
assert(keyA == keyA2 && keyA != keyB && keyA.count == 64)

let stages = ["s1", "s2", "s3"]
var executed: [String] = []
let r1 = try! ledger.runAll(cacheKey: keyA, stages: stages, force: false) { st in
    executed.append(st)
    return st != "s2"
}
assert(r1.ran && r1.completed == ["s1", "s3"] && r1.skipped == ["s2"] && executed == stages)
assert((try! String(contentsOf: ledger.progressURL, encoding: .utf8)) == "done 2 3 1\n")

// Warm run with same narrow compiler key: must skip completely (0 executions).
executed.removeAll()
let r2 = try! ledger.runAll(cacheKey: keyA, stages: stages, force: false) { st in
    executed.append(st); return true
}
assert(!r2.ran && executed.isEmpty)
assert((try! String(contentsOf: ledger.progressURL, encoding: .utf8)) == "idle 3 3 0\n")

// Simulate crash inside s2 (`current` left behind) + force replay -> s2 must be quarantined & skipped.
try! ledger.beginStage("s2")
executed.removeAll()
let r3 = try! ledger.runAll(cacheKey: keyA, stages: stages, force: true) { st in
    executed.append(st); return true
}
assert(r3.ran && r3.quarantined == "s2" && r3.completed == ["s1", "s3"] && r3.skipped == ["s2"] && executed == ["s1", "s3"])
assert(ledger.loadQuarantine().contains("s2"))
assert(!FileManager.default.fileExists(atPath: ledger.currentURL.path))

// Compiler identity update (keyB): clears old quarantine and re-runs all stages cleanly.
executed.removeAll()
let r4 = try! ledger.runAll(cacheKey: keyB, stages: stages, force: false) { st in
    executed.append(st); return true
}
assert(r4.ran && r4.completed == stages && r4.skipped.isEmpty && executed == stages && ledger.loadQuarantine().isEmpty)
print("PASS ShaderWarmupLedger narrow-key, warm-skip, crash-quarantine, and compiler-bump recovery")
TEST
swiftc "$tmp/warmup_core.swift" -framework AppKit -framework CoreImage -framework Foundation -framework Metal -o "$tmp/test_warmup"
"$tmp/test_warmup"
