// SPDX-License-Identifier: BSD-2-Clause-Patent
import AppKit
import Carbon
import IOKit.hidsystem

@MainActor enum VoiceInput {
    static func source(_ type: VoiceSource) -> TISInputSource? {
        let filter = [kTISPropertyInputSourceID as String: type.rawValue as Any,
                      kTISPropertyInputSourceIsSelectCapable as String: true] as CFDictionary
        return (TISCreateInputSourceList(filter, false)?.takeRetainedValue() as? [TISInputSource])?.first
    }

    static var current: String {
        guard let source = TISCopyCurrentKeyboardInputSource()?.takeRetainedValue(),
              let value = TISGetInputSourceProperty(source, kTISPropertyInputSourceID) else { return "" }
        return Unmanaged<CFString>.fromOpaque(value).takeUnretainedValue() as String
    }

    static var authorized: Bool { AXIsProcessTrusted() && CGPreflightPostEventAccess() }
    static var unlocked: Bool {
        guard let state = CGSessionCopyCurrentDictionary() as? [String: Any] else { return false }
        return acceptsSession(state)
    }
    static func acceptsSession(_ state: [String: Any]) -> Bool {
        // The SDK spelling of the on-console dictionary key contains two S's.
        return state[kCGSessionOnConsoleKey as String] as? Bool == true
            && state[kCGSessionLoginDoneKey as String] as? Bool == true
            && state["CGSSessionScreenIsLocked"] as? Bool != true
    }
}

// Capture the original application at finger-down. The floating panel never
// becomes the editor. Check focus on demand instead of trusting an old sample.
@MainActor final class MacVoiceIO: VoiceIO, VoiceEditIO {
    private let app = NSWorkspace.shared.frontmostApplication
    private let trialFocused: () -> Bool
    private var probe = FocusProbe()
    private var originalField: AXUIElement?

    init(trialFocused: @escaping () -> Bool) { self.trialFocused = trialFocused }

    func check(editor: Bool) throws {
        guard let app, !app.isTerminated, NSWorkspace.shared.frontmostApplication == app else {
            throw VoiceIssue.lostFocus
        }
        guard !IsSecureEventInputEnabled() else { throw VoiceIssue.secure }
        guard editor else { return }
        guard VoiceInput.authorized else { throw VoiceIssue.permission }
        guard VoiceInput.unlocked else { throw VoiceIssue.secure }
        if app.processIdentifier == getpid() {
            guard trialFocused() else { throw VoiceIssue.editor }
            return
        }
        switch probe.sample(app.processIdentifier, bundle: app.bundleURL, auto: true) {
        case .editor(let field, let secure):
            guard !secure else { throw VoiceIssue.secure }
            guard originalField == nil || originalField == field else { throw VoiceIssue.lostFocus }
            originalField = field
        default:
            throw VoiceIssue.editor
        }
    }

    func sourceID() -> String { VoiceInput.current }

    func select(_ type: VoiceSource) throws {
        guard let src = VoiceInput.source(type) else { throw VoiceIssue.missing }
        guard TISSelectInputSource(src) == noErr else { throw VoiceIssue.switching }
    }

    func tap(_ key: VoiceEditKey) throws {
        // Recheck the front process after the potentially slow AX lookup.
        // Never turn a plain tap into e.g. Command-Delete or Control-Return.
        try check(editor: false)
        guard VoiceInput.authorized else { throw VoiceIssue.permission }
        let active = CGEventSource.flagsState(.combinedSessionState)
        guard active.intersection([.maskCommand, .maskShift, .maskAlternate, .maskControl, .maskSecondaryFn]).isEmpty,
              !CGEventSource.keyState(.combinedSessionState, key: key.code) else { throw VoiceIssue.busy }
        try Self.sendTap(key) { $0.post(tap: .cghidEventTap) }
    }

    static func sendTap(_ key: VoiceEditKey, post: (CGEvent) -> Void) throws {
        guard let source = CGEventSource(stateID: .privateState),
              let down = CGEvent(keyboardEventSource: source, virtualKey: key.code, keyDown: true),
              let up = CGEvent(keyboardEventSource: source, virtualKey: key.code, keyDown: false) else {
            throw VoiceIssue.failed
        }
        for event in [down, up] {
            event.flags = []
            event.setIntegerValueField(.keyboardEventAutorepeat, value: 0)
            event.timestamp = DispatchTime.now().uptimeNanoseconds
            post(event)
        }
    }

    func output(_ chord: VoiceChord) throws -> VoiceOutput {
        try check(editor: false)
        let active = CGEventSource.flagsState(.combinedSessionState)
        guard active.intersection([.maskCommand, .maskShift, .maskAlternate, .maskControl]).isEmpty,
              let key = chord.code, !CGEventSource.keyState(.combinedSessionState, key: key) else {
            throw VoiceIssue.busy
        }
        guard VoiceInput.authorized else { throw VoiceIssue.permission }
        return try MacVoiceOutput(chord) { $0.post(tap: .cghidEventTap) }
    }
}

// Build every event before posting anything. A real hold includes modifier
// transitions and a single non-repeating main key with a later key-up.
@MainActor final class MacVoiceOutput: VoiceOutput {
    private let post: (CGEvent) -> Void
    private var modifiers: [CGEvent] = []
    private var ups: [CGEvent] = []
    private var down: CGEvent?
    private var up: CGEvent?
    private var started = false

    init(_ chord: VoiceChord, post: @escaping (CGEvent) -> Void) throws {
        self.post = post
        guard chord.valid, let code = chord.code, let source = CGEventSource(stateID: .privateState) else {
            throw VoiceIssue.failed
        }
        func event(_ key: CGKeyCode, _ pressed: Bool, _ flags: CGEventFlags) throws -> CGEvent {
            guard let e = CGEvent(keyboardEventSource: source, virtualKey: key, keyDown: pressed) else {
                throw VoiceIssue.failed
            }
            e.flags = flags
            e.setIntegerValueField(.keyboardEventAutorepeat, value: 0)
            return e
        }
        let keys: [(Bool, Int, CGEventFlags, Int)] = [
            (chord.control, kVK_Control, .maskControl, Int(NX_DEVICELCTLKEYMASK)),
            (chord.option, kVK_Option, .maskAlternate, Int(NX_DEVICELALTKEYMASK)),
            (chord.shift, kVK_Shift, .maskShift, Int(NX_DEVICELSHIFTKEYMASK)),
            (chord.command, kVK_Command, .maskCommand, Int(NX_DEVICELCMDKEYMASK))
        ]
        var flags: CGEventFlags = []
        for (enabled, vk, mask, left) in keys where enabled {
            let previous = flags
            flags.formUnion(mask)
            flags.formUnion(CGEventFlags(rawValue: UInt64(left)))
            modifiers.append(try event(CGKeyCode(vk), true, flags))
            ups.insert(try event(CGKeyCode(vk), false, previous), at: 0)
        }
        down = try event(code, true, flags)
        up = try event(code, false, flags)
    }
    private func emit(_ e: CGEvent) {
        e.timestamp = DispatchTime.now().uptimeNanoseconds
        post(e)
    }
    func modifiersDown() {
        guard !started, !modifiers.isEmpty else { return }
        started = true
        modifiers.forEach { emit($0) }
        modifiers.removeAll()
    }
    func mainDown() {
        guard started, let down else { return }
        self.down = nil
        emit(down)
    }
    func release() {
        guard started else { return }
        started = false
        if down == nil, let up { emit(up) }
        ups.forEach { emit($0) }
        ups.removeAll()
        up = nil
        down = nil
    }
}
