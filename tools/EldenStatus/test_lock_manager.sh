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
import Foundation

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

// 5. Cancelling power-key sleep cannot retract an already issued login request.
do {
    var st = EldenLockWakeState()
    st.onPowerKeyPrelockStarted()
    assert(st.prelockInFlight)
    assert(!st.consumeWakeLockRequest(screenLocked: true))
    assert(st.beginSwitchAttempt(onConsole: true))
    st.onPowerKeyCancelOrTimeout()
    assert(!st.prelockInFlight && st.switchInFlight)
    assert(!st.beginSwitchAttempt(onConsole: true))
    assert(!st.onSwitchVerifyTimeout(onConsole: true, screenLocked: false, soleDesktop: true))
    assert(st.beginSwitchAttempt(onConsole: true))
    st.onSessionResignedConsole()
    st.onPowerKeyCancelOrTimeout()
    assert(!st.switchInFlight && st.switchedForCurrentLock)
}

// 6. Once started, only a verified timeout on the original, sole, locked desktop may retry.
do {
    var st = EldenLockWakeState()
    assert(!st.onSwitchVerifyTimeout(onConsole: true, screenLocked: true, soleDesktop: true))
    for _ in 0..<EldenLockWakeState.maxNativeRescueRetries {
        assert(st.beginSwitchAttempt(onConsole: true))
        assert(st.onSwitchVerifyTimeout(onConsole: true, screenLocked: true, soleDesktop: true))
        assert(!st.switchedForCurrentLock)
    }
    assert(st.beginSwitchAttempt(onConsole: true))
    assert(!st.onSystemWakeCompleted(displayAsleep: false, onConsole: true, screenLocked: true))
    assert(!st.onSwitchVerifyTimeout(onConsole: true, screenLocked: true, soleDesktop: true))
    assert(st.nativeRescueRetries == EldenLockWakeState.maxNativeRescueRetries)
    assert(!st.onDisplayWakeCompleted(onConsole: true, screenLocked: true))
    assert(!st.shouldRescueAwakeNativeLock(onConsole: true, screenLocked: true))
    st.onDisplaySleepBegan(onConsole: true)
    assert(st.onDisplayWakeCompleted(onConsole: true, screenLocked: true))
    assert(st.nativeRescueRetries == 0)
}

// 7. A second wake or queued rescue while the first loginwindow is starting used to
// issue a second SAC request just before the first session signalled readiness.
func testSlowLoginHandoff() {
    for lateSystemWake in [false, true] {
        var st = EldenLockWakeState()
        st.onDisplaySleepBegan(onConsole: true)
        st.onSystemSleepBegan(onConsole: true)
        assert(st.onDisplayWakeCompleted(onConsole: true, screenLocked: true))
        assert(st.consumeWakeLockRequest(screenLocked: true))
        assert(st.beginSwitchAttempt(onConsole: true))
        if lateSystemWake {
            assert(!st.onSystemWakeCompleted(displayAsleep: false, onConsole: true, screenLocked: true))
        }
        st.onNativeUnlock() // old lock shield teardown cannot retract the switch
        assert(!st.consumeWakeLockRequest(screenLocked: true))
        assert(!st.shouldRescueAwakeNativeLock(onConsole: true, screenLocked: true))
        assert(st.switchInFlight && st.nativeRescueRetries == 0)
        assert(!st.beginSwitchAttempt(onConsole: true))
        st.onSessionResignedConsole()
        assert(!st.onSwitchVerifyTimeout(onConsole: true, screenLocked: true, soleDesktop: true))
        assert(!st.switchInFlight && st.switchedForCurrentLock)
        st.onSessionReturnedToConsole()
        assert(st.beginSwitchAttempt(onConsole: true))
    }
}
testSlowLoginHandoff()

do {
    var st = EldenLockWakeState()
    assert(st.beginSwitchAttempt(onConsole: true))
    assert(!st.onSwitchVerifyTimeout(onConsole: true, screenLocked: true, soleDesktop: false))
    assert(st.nativeRescueRetries == 0)
    assert(!st.onDisplayWakeCompleted(onConsole: true, screenLocked: true))
    assert(!st.beginSwitchAttempt(onConsole: true))
    st.onNativeUnlock()
    assert(st.beginSwitchAttempt(onConsole: true))
    // Verification expiring during sleep must keep phase == .switching (and switchGate held)
    // and defer soleDesktop validation until wake.
    st.onDisplaySleepBegan(onConsole: true)
    assert(!st.onSwitchVerifyTimeout(onConsole: true, screenLocked: true, soleDesktop: false))
    assert(st.switchInFlight && st.switchVerifyDeferred)
    assert(!st.onDisplayWakeCompleted(onConsole: true, screenLocked: true))
    assert(st.consumeDeferredSwitchVerify())
    assert(!st.consumeDeferredSwitchVerify())
    // Wake with another session already starting must NOT retry or release switchGate.
    assert(!st.onSwitchVerifyTimeout(onConsole: true, screenLocked: true, soleDesktop: false))
    assert(st.waitingForUnlock && st.nativeRescueRetries == 0)
    // Next sleep -> sole desktop timeout -> wake resumes deferred verify and allows bounded retry.
    st.onDisplaySleepBegan(onConsole: true)
    assert(st.onDisplayWakeCompleted(onConsole: true, screenLocked: true))
    assert(st.consumeWakeLockRequest(screenLocked: true))
    assert(st.beginSwitchAttempt(onConsole: true))
    st.onDisplaySleepBegan(onConsole: true)
    assert(!st.onSwitchVerifyTimeout(onConsole: true, screenLocked: true, soleDesktop: true))
    assert(st.switchInFlight && st.switchVerifyDeferred)
    assert(!st.onDisplayWakeCompleted(onConsole: true, screenLocked: true))
    assert(st.consumeDeferredSwitchVerify())
    assert(st.onSwitchVerifyTimeout(onConsole: true, screenLocked: true, soleDesktop: true))
    assert(!st.switchedForCurrentLock && st.nativeRescueRetries == 1)
    // Timeout during prelock also defers verification until prelock ends.
    st.onPowerKeyPrelockStarted()
    assert(st.beginSwitchAttempt(onConsole: true))
    assert(!st.onSwitchVerifyTimeout(onConsole: true, screenLocked: true, soleDesktop: false))
    assert(st.switchInFlight && st.switchVerifyDeferred)
    st.onPowerKeyCancelOrTimeout()
    assert(st.consumeDeferredSwitchVerify())
    assert(!st.onSwitchVerifyTimeout(onConsole: true, screenLocked: false, soleDesktop: true))
    assert(!st.switchedForCurrentLock)
}

do {
    var st = EldenLockWakeState()
    st.onPowerKeyPrelockStarted()
    assert(!st.onDisplayWakeCompleted(onConsole: true, screenLocked: true))
    assert(st.prelockInFlight)
    st.onSystemSleepBegan(onConsole: true)
    assert(st.onSystemWakeCompleted(displayAsleep: false, onConsole: true, screenLocked: true))
    assert(!st.prelockInFlight)
}

// 8. A different TMPDIR must not let the CLI overtake the Aqua process.
func testCrossProcessSwitchGate() throws {
    func probe() throws -> Int32 {
        let child = Process()
        child.executableURL = URL(fileURLWithPath: CommandLine.arguments[1])
        child.environment = ["TMPDIR": "/tmp"]
        try child.run()
        child.waitUntilExit()
        return child.terminationStatus
    }
    let fd = eldenTryLockSwitch()
    precondition(fd >= 0)
    let handle = FileHandle(fileDescriptor: fd, closeOnDealloc: true)
    let busy = try probe()
    assert(busy == 1)
    try handle.close()
    let free = try probe()
    assert(free == 0)
    let reopened = eldenTryLockSwitch()
    assert(reopened >= 0)
    close(reopened)
}
try testCrossProcessSwitchGate()

print("PASS: lock wake, slow handoff, bounded recovery and cross-process exclusion")
TESTS

clang++ -std=c++17 -Wall -Wextra -Werror -I.. -x c++ - -o "$tmp/probe" <<'CPP'
#include "EldenLockSwitch.h"
int main() {
    int fd = eldenTryLockSwitch();
    if (fd < 0) return errno == EWOULDBLOCK ? 1 : 2;
    return 0; // Process exit must release the lock.
}
CPP
swiftc -import-objc-header ../EldenLockSwitch.h "$tmp/main.swift" -o "$tmp/test_lock_manager"
"$tmp/test_lock_manager" "$tmp/probe"
