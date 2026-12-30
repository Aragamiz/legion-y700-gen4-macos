// SPDX-License-Identifier: BSD-2-Clause-Patent
import Foundation

@MainActor final class FakeOutput: VoiceOutput {
    var events = [String]()
    var releaseCount = 0
    func modifiersDown() { events.append("ctrl-down") }
    func mainDown() { events.append("z-down") }
    func release() {
        releaseCount += 1
        if events.last == "z-down" { events.append("z-up") }
        events.append("ctrl-up")
    }
}

@MainActor final class FakeIO: VoiceIO, VoiceEditIO {
    let held = FakeOutput()
    var selected: [VoiceSource] = []
    var source = VoiceSource.doubao.rawValue
    var allowed = true
    var enabled = true
    var valid = true
    var edit = true
    var secure = false
    var busy = false
    var edits = [VoiceEditKey]()
    func tap(_ key: VoiceEditKey) throws {
        if busy { throw VoiceIssue.busy }
        edits.append(key)
    }
    func sourceID() -> String { source }
    func check(editor: Bool) throws {
        if !valid { throw VoiceIssue.lostFocus }
        if secure { throw VoiceIssue.secure }
        if editor && !allowed { throw VoiceIssue.permission }
        if editor && !edit { throw VoiceIssue.editor }
    }
    func select(_ value: VoiceSource) throws {
        if !enabled { throw VoiceIssue.missing }
        selected.append(value)
    }
    func output(_ chord: VoiceChord) throws -> VoiceOutput {
        if busy { throw VoiceIssue.busy }
        return held
    }
}

@main @MainActor struct HoldTests {
    static func edits() throws {
        let state = VoiceEdit(), io = FakeIO()
        try state.begin(.enter, io: io, now: 0)
        try state.tick(20)
        precondition(io.edits.isEmpty)
        try state.finish(inside: true)
        try state.finish(inside: true)
        precondition(io.edits == [.enter])
        try state.begin(.enter, io: io, now: 21)
        try state.finish(inside: false)
        try state.begin(.enter, io: io, now: 22)
        state.cancel()
        try state.finish(inside: true)
        precondition(io.edits == [.enter])
        try state.begin(.backspace, io: io, now: 23)
        try state.tick(23.43)
        try state.finish(inside: true)
        try state.tick(24)
        precondition(io.edits == [.enter, .backspace])

        let repeated = FakeIO()
        try state.begin(.backspace, io: repeated, now: 0)
        try state.tick(0.43)
        precondition(repeated.edits == [.backspace])
        for t in [0.44, 0.45, 0.5, 0.54, 0.56, 0.64] { try state.tick(t) }
        precondition(repeated.edits == Array(repeating: .backspace, count: 4))
        // A blocked run loop cannot generate a backlog of deletes.
        try state.tick(3)
        state.cancel()
        try state.tick(8)
        precondition(repeated.edits.count == 5)
        precondition(repeated.held.events.isEmpty && repeated.selected.isEmpty)

        for key: VoiceEditKey in [.enter, .backspace] {
            for issue: VoiceIssue in [.lostFocus, .secure, .permission, .editor, .busy] {
                let failed = FakeIO()
                try state.begin(key, io: failed, now: 0)
                failed.valid = issue != .lostFocus
                failed.edit = issue != .editor
                failed.allowed = issue != .permission
                failed.secure = issue == .secure
                failed.busy = issue == .busy
                do {
                    try state.tick(0.5)
                    try state.finish(inside: true)
                    preconditionFailure("an invalid target was accepted")
                } catch { precondition(error as? VoiceIssue == issue) }
                precondition(state.key == nil)
                try state.tick(1)
                try state.finish(inside: true)
                precondition(failed.edits == (key == .enter ? [] : [.backspace]))
            }
        }
        print("PASS single Return on release, delayed repeat, release, cancellation and focus guards")
    }

    static func folding() {
        precondition(VoiceGeometry.size == CGSize(width: 164, height: 44))
        precondition(VoiceGeometry.compact == CGSize(width: 76, height: 44))
        precondition(VoiceGeometry.mic == CGRect(x: 32, y: 0, width: 44, height: 44))
        precondition(VoiceEditKey.backspace.rect == CGRect(x: 76, y: 0, width: 44, height: 44))
        precondition(VoiceEditKey.enter.rect == CGRect(x: 120, y: 0, width: 44, height: 44))
        var fold = VoiceFold()
        precondition(fold.width == 164 && VoiceFold.duration == 0.28)
        fold.setExpanded(false, now: 0, animated: true)
        for i in 1...280 {
            let width = fold.width
            fold.advance(Double(i) / 1000)
            precondition(fold.width <= width && fold.width >= 76)
            if i == 70 { precondition((137...144).contains(fold.width)) }
            if i < 280 { precondition(fold.running) }
        }
        precondition(fold.width == 76 && !fold.running)
        fold.setExpanded(true, now: 1, animated: true)
        fold.advance(1.10)
        let partial = fold.width
        precondition(partial > 76 && partial < 164)
        fold.setExpanded(false, now: 1.10, animated: true)
        precondition(partial == fold.width)
        fold.advance(1.14)
        precondition(fold.width < partial && fold.width > 76)
        fold.setExpanded(true, now: 1.14, animated: true)
        fold.advance(1.43)
        precondition(fold.width == 164 && !fold.running)
        fold.setExpanded(false, now: 2, animated: false)
        precondition(fold.width == 76 && !fold.running)
        print("PASS 280ms fold, mid-flight reversal, reduced motion and fixed targets")
    }

    static func main() throws {
        precondition(VoiceAccess(accessibility: false, canPost: false) == .authorize)
        precondition(VoiceAccess(accessibility: false, canPost: true) == .authorize)
        precondition(VoiceAccess(accessibility: true, canPost: false) == .relaunch)
        precondition(VoiceAccess(accessibility: true, canPost: true) == .ready)
        let settings = VoiceSettings()
        folding()
        try edits()
        precondition(settings.chord?.label == "Ctrl+Z" && settings.source == .doubao && settings.weixin == nil)
        var cfg = settings
        cfg.source = .weixin
        cfg.weixin = VoiceChord(control: false, option: true, shift: true, key: "Space")
        let decoded = try JSONDecoder().decode(VoiceSettings.self, from: JSONEncoder().encode(cfg))
        precondition(decoded == cfg && decoded.chord?.label == "⌥+⇧+空格")
        precondition(!VoiceChord(control: false).valid && !VoiceChord(key: "abc").valid)
        let suite = UUID().uuidString
        let defaults = UserDefaults(suiteName: suite)!
        defer { defaults.removePersistentDomain(forName: suite) }
        cfg.save(defaults)
        precondition(VoiceSettings.read(defaults) == cfg)
        var local = cfg
        local.source = .tiny
        precondition(local.chord == nil && local.speechLanguage == "auto")
        local.language = "ja"
        local.save(defaults)
        precondition(VoiceSettings.read(defaults) == local)
        let h = VoiceHold()
        for when in [0.19, 0.55] {
            let field = FakeIO()
            h.begin(settings, io: field, now: 0)
            h.tick(0.15)
            if when > 0.2 { h.tick(0.20) }
            field.edit = false
            h.tick(when)
            precondition(h.phase == .idle && h.issue == .editor && field.held.releaseCount == 1)
        }
        let full = ["ctrl-down", "z-down", "z-up", "ctrl-up"]

        let fast = FakeIO()
        fast.source = "abc"
        h.begin(settings, io: fast, now: 0)
        h.tick(0.10)
        h.end()
        h.tick(0.9)
        precondition(fast.held.events.isEmpty && fast.selected.isEmpty)
        let early = FakeIO()
        h.begin(settings, io: early, now: 0)
        h.tick(0.15)
        h.end()
        h.end()
        h.tick(0.20)
        precondition(early.held.events == ["ctrl-down","ctrl-up"] && early.held.releaseCount == 1)

        let steady = FakeIO()
        h.begin(settings, io: steady, now: 0)
        for n in 1...650 { h.tick(Double(n) / 50.0) }
        precondition(h.phase == .holding && steady.held.events == ["ctrl-down","z-down"])
        h.end()
        h.end()
        precondition(steady.held.events == full && steady.held.releaseCount == 1 && steady.selected.isEmpty)
        print("PASS tap, early lift, 13-second hold without repeats, exactly one release")

        let switching = FakeIO()
        switching.source = "abc"
        h.begin(settings, io: switching, now: 0)
        h.tick(0.16)
        precondition(switching.selected == [.doubao] && h.phase == .switching)
        switching.source = VoiceSource.doubao.rawValue
        h.tick(0.21)
        h.tick(0.37)
        h.end()
        h.tick(0.70)
        precondition(switching.held.events.isEmpty)
        let other = FakeIO()
        h.begin(cfg, io: other, now: 0)
        h.tick(0.16)
        precondition(other.selected == [.weixin])
        other.source = VoiceSource.weixin.rawValue
        h.tick(0.25)
        h.tick(0.46)
        h.tick(0.52)
        precondition(h.phase == .holding)
        other.source = "abc"
        h.tick(0.70)
        precondition(h.phase == .idle && h.issue == .sourceChanged && other.held.events == full)
        let late = FakeIO()
        late.source = "abc"
        h.begin(settings, io: late, now: 0)
        h.tick(0.15)
        h.tick(2.3)
        precondition(h.issue == .switching && late.held.events.isEmpty)
        print("PASS Doubao, WeChat, release while switching, IME change and timeout")

        for issue: VoiceIssue in [.permission, .secure, .lostFocus, .editor, .missing, .shortcut, .busy] {
            let io = FakeIO()
            io.allowed = issue != .permission
            io.secure = issue == .secure
            io.valid = issue != .lostFocus
            io.edit = issue != .editor
            io.busy = issue == .busy
            if issue == .missing { io.source = "abc"; io.enabled = false }
            var request = settings
            if issue == .shortcut { request.source = .weixin }
            h.begin(request, io: io, now: 0)
            h.tick(0.15)
            h.tick(0.19)
            precondition(h.issue == issue && h.phase == .idle && io.held.events.isEmpty && io.selected.isEmpty)
        }
        for issue: VoiceIssue in [.secure, .lostFocus, .timeout] {
            let io = FakeIO()
            h.begin(settings, io: io, now: 0)
            h.tick(0.15)
            h.tick(0.20)
            if issue == .secure { io.secure = true }
            if issue == .lostFocus { io.valid = false }
            h.tick(issue == .timeout ? 121 : 0.25)
            h.end()
            precondition(h.issue == issue && io.held.events == full && io.held.releaseCount == 1)
        }
        let first = FakeIO(), second = FakeIO()
        h.begin(settings, io: first, now: 0)
        h.tick(0.15)
        h.tick(0.20)
        h.begin(settings, io: second, now: 1.0)
        h.end()
        precondition(first.held.events == full && second.held.events.isEmpty)
        print("PASS missing permissions, busy keys, secure input, focus loss and safety release")

        for frame in [CGRect(x: 0,y: 50,width: 1200,height: 760),
                      CGRect(x: -900,y: -300,width: 900,height: 1330)] {
            for point in [CGPoint(x: -2000,y: 1200), .zero, CGPoint(x: 2200,y: -2000)] {
                let origin = VoiceGeometry.clamped(point, in: frame)
                precondition(frame.insetBy(dx: 8, dy: 8).contains(CGRect(origin: origin, size: VoiceGeometry.size)))
            }
        }
        print("PASS portrait, landscape and external display limits")
    }
}
