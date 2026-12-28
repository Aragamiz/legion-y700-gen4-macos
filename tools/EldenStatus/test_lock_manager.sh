#!/usr/bin/env bash
# SPDX-License-Identifier: BSD-2-Clause-Patent
# Host unit tests for EldenLockWakeState in EldenStatus.swift (no GUI/WindowServer needed).
set -euo pipefail
cd "$(dirname "$0")"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT

grep -q '^// MARK: - EldenLockWakeState$' EldenStatus.swift
grep -q '^// MARK: - EldenLockManager$' EldenStatus.swift
sed -n '/^\/\/ MARK: - EldenLockWakeState$/,/^\/\/ MARK: - EldenLockManager$/p' EldenStatus.swift \
  | sed '$d' > "$tmp/main.swift"

cat >> "$tmp/main.swift" <<'TESTS'

// 1. Idle display sleep -> normal wake triggers lockscreen takeover.
do {
    var st = EldenLockWakeState()
    st.onDisplaySleepBegan(onConsole: true)
    assert(st.isDisplaySleeping && st.isSleeping && st.pendingLockAfterSleep)
    assert(!st.shouldRescueAwakeNativeLock(onConsole: true, screenLocked: true))
    assert(st.onDisplayWakeCompleted(onConsole: true, screenLocked: false))
    // A second wake notification and preheated shield teardown must not lose the sleep request.
    assert(st.onSystemWakeCompleted(displayAsleep: false, onConsole: true, screenLocked: true))
    assert(st.consumeWakeLockRequest(screenLocked: false))
    assert(!st.consumeWakeLockRequest(screenLocked: false))
    assert(!st.isSleeping && !st.pendingLockAfterSleep)
    assert(st.beginSwitchAttempt(onConsole: true))
    assert(st.switchedForCurrentLock)
    // Duplicate attempt while already switching is suppressed.
    assert(!st.beginSwitchAttempt(onConsole: true))
    st.onSessionResignedConsole()
    assert(st.switchedForCurrentLock && !st.prelockInFlight && !st.pendingLockAfterSleep)
    st.onSessionReturnedToConsole()
    assert(!st.switchedForCurrentLock && !st.isSleeping && !st.pendingLockAfterSleep)
}

// 2. Dark wake (didWake while display is still asleep) MUST NOT consume pendingLockAfterSleep.
do {
    var st = EldenLockWakeState()
    st.onDisplaySleepBegan(onConsole: true)
    st.onSystemSleepBegan(onConsole: true)
    assert(st.pendingLockAfterSleep)
    assert(!st.onSystemWakeCompleted(displayAsleep: true, onConsole: true, screenLocked: true))
    assert(!st.consumeWakeLockRequest(screenLocked: true))
    assert(st.isDisplaySleeping && !st.isSystemSleeping && st.pendingLockAfterSleep)
    // Subsequent real display wake still triggers takeover.
    assert(st.onDisplayWakeCompleted(onConsole: true, screenLocked: true))
    assert(st.consumeWakeLockRequest(screenLocked: true))
    assert(!st.isSleeping && !st.pendingLockAfterSleep)
}

// 3. System wake with display already awake (s2idle didWake-only path) triggers takeover.
do {
    var st = EldenLockWakeState()
    st.onSystemSleepBegan(onConsole: true)
    assert(st.onSystemWakeCompleted(displayAsleep: false, onConsole: true, screenLocked: false))
    assert(st.consumeWakeLockRequest(screenLocked: false))
    assert(!st.isSleeping && !st.pendingLockAfterSleep)
}

// 4. Awake native LWDefaultScreenLockUI rescue works even if pendingLockAfterSleep was never set.
do {
    var st = EldenLockWakeState()
    assert(st.onDisplayWakeCompleted(onConsole: true, screenLocked: true))
    assert(st.consumeWakeLockRequest(screenLocked: true))
    // Native unlock completed during the primary wake delay.
    assert(st.onDisplayWakeCompleted(onConsole: true, screenLocked: true))
    assert(!st.consumeWakeLockRequest(screenLocked: false))
    assert(!st.onDisplayWakeCompleted(onConsole: false, screenLocked: true))
    assert(!st.onDisplayWakeCompleted(onConsole: true, screenLocked: false))
    assert(st.shouldRescueAwakeNativeLock(onConsole: true, screenLocked: true))
    assert(!st.shouldRescueAwakeNativeLock(onConsole: true, screenLocked: false))
    assert(!st.shouldRescueAwakeNativeLock(onConsole: false, screenLocked: true))
}

// 5. Power-key cancel / HUD timeout resets stuck switchedForCurrentLock only when still on console.
do {
    var st = EldenLockWakeState()
    st.onPowerKeyPrelockStarted()
    assert(st.prelockInFlight)
    assert(!st.consumeWakeLockRequest(screenLocked: true))
    assert(st.beginSwitchAttempt(onConsole: true))
    assert(st.switchedForCurrentLock)
    // Double-press cancel while still on desktop must unlock future lock attempts.
    st.onPowerKeyCancelOrTimeout(onConsole: true)
    assert(!st.prelockInFlight && !st.switchedForCurrentLock)
    assert(st.beginSwitchAttempt(onConsole: true))
    // If already off-console, preserve switchedForCurrentLock for return cover.
    st.onPowerKeyCancelOrTimeout(onConsole: false)
    assert(!st.prelockInFlight && st.switchedForCurrentLock)
}

// 6. Switch verify timeout recovers stuck switchedForCurrentLock and bounds retries on native lock.
do {
    var st = EldenLockWakeState()
    assert(st.beginSwitchAttempt(onConsole: true))
    // Unlocked desktop: resets flag without spurious retry.
    assert(!st.onSwitchVerifyTimeout(onConsole: true, screenLocked: false))
    assert(!st.switchedForCurrentLock)

    // Trapped on awake native lockscreen: retries up to maxNativeRescueRetries, then stops.
    for _ in 0..<EldenLockWakeState.maxNativeRescueRetries {
        assert(st.beginSwitchAttempt(onConsole: true))
        assert(st.onSwitchVerifyTimeout(onConsole: true, screenLocked: true))
        assert(!st.switchedForCurrentLock)
    }
    assert(st.beginSwitchAttempt(onConsole: true))
    assert(!st.onSwitchVerifyTimeout(onConsole: true, screenLocked: true))
    assert(!st.switchedForCurrentLock)
    // Next real wake resets retry budget.
    assert(st.onDisplayWakeCompleted(onConsole: true, screenLocked: true))
    assert(st.nativeRescueRetries == 0)
}

print("PASS: EldenLockWakeState tests (idle sleep, dark wake, native-lock rescue, cancel/timeout recovery)")
TESTS

swiftc "$tmp/main.swift" -o "$tmp/test_lock_manager"
"$tmp/test_lock_manager"
