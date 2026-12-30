// SPDX-License-Identifier: BSD-2-Clause-Patent
import AppKit
import Carbon
import SwiftUI

// Exercise the same key pairs as the app, with a private text view as the
// only destination. These events never enter the system-wide event stream.
@MainActor private final class TestEditor: VoiceEditIO {
    let text = NSTextView(frame: CGRect(x: 0, y: 0, width: 300, height: 100))
    let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 300, height: 100),
        styleMask: [.titled], backing: .buffered, defer: false)
    var codes: [Int] = []
    var focused = true
    init() {
        window.contentView = text
        window.makeFirstResponder(text)
        text.string = "你好呀呀"
        text.setSelectedRange(NSRange(location: 4, length: 0))
    }
    func check(editor: Bool) throws {
        if !focused || window.firstResponder !== text { throw VoiceIssue.lostFocus }
    }
    func tap(_ key: VoiceEditKey) throws {
        var pair: [CGEvent] = []
        try MacVoiceIO.sendTap(key) { pair.append($0) }
        precondition(pair.map(\.type) == [.keyDown, .keyUp])
        precondition(pair.allSatisfy { $0.flags.isEmpty && $0.getIntegerValueField(.keyboardEventAutorepeat) == 0 &&
            $0.getIntegerValueField(.keyboardEventKeycode) == Int64(key.code) })
        let code = Int(pair[0].getIntegerValueField(.keyboardEventKeycode))
        codes.append(code)
        let ch = code == kVK_Delete ? "\u{7f}" : "\r"
        let e = NSEvent.keyEvent(with: .keyDown, location: .zero, modifierFlags: [], timestamp: 0,
                               windowNumber: window.windowNumber, context: nil, characters: ch,
                               charactersIgnoringModifiers: ch, isARepeat: false, keyCode: UInt16(code))!
        text.interpretKeyEvents([e])
    }
}

@main @MainActor struct WindowTests {
    static func testVisibleFold() {
        let pad = VoicePad()
        let panel = VoicePanel(pad: pad)
        panel.ignoresMouseEvents = true
        panel.center()
        panel.orderFrontRegardless()
        defer { panel.orderOut(nil) }
        func settle(_ seconds: TimeInterval) {
            RunLoop.main.run(until: Date().addingTimeInterval(seconds))
        }
        settle(0.08)
        let anchor = panel.frame.origin
        let mic = CGPoint(x: 54, y: 22)
        let glass = panel.contentView as! NSGlassEffectView
        func verify(_ size: CGSize) {
            precondition(panel.frame.origin == anchor && panel.frame.size == size)
            precondition(pad.bounds.size == size && glass.bounds.size == size)
            precondition(glass.cornerRadius == 22 && !panel.isKeyWindow)
        }
        verify(VoiceGeometry.size)
        pad.begin(mic, direct: true)
        settle(0.40)
        verify(VoiceGeometry.compact)
        pad.finish()
        settle(0.40)
        verify(VoiceGeometry.size)
        pad.begin(mic, direct: true)
        settle(0.10)
        let halfway = panel.frame.width
        precondition(halfway >= 76 && halfway <= 164)
        pad.finish()
        settle(0.36)
        verify(VoiceGeometry.size)
        pad.begin(mic, direct: true)
        panel.orderOut(nil)
        verify(VoiceGeometry.size)
        print("PASS live fixed anchor, 22pt glass radius, real window resize 164 -> 76 -> 164, interrupted width:", halfway)
    }

    static func testMixedContacts() throws {
        let pad = VoicePad()
        let panel = VoicePanel(pad: pad)
        let editor = TestEditor()
        let edit = VoiceEdit()
        var down = 0, up = 0
        pad.onDown = { down += 1 }
        var confirmed = [Bool]()
        pad.onUp = { inside in confirmed.append(inside); up += 1 }
        pad.onEditDown = { try! edit.begin($0, io: editor, now: 0) }
        pad.onEditUp = { try! edit.finish(inside: $0) }
        let mic = CGPoint(x: 54, y: 22), del = CGPoint(x: 98, y: 22), enter = CGPoint(x: 142, y: 22)
        func mouse(_ type: NSEvent.EventType, _ point: CGPoint) {
            let event = NSEvent.mouseEvent(with: type, location: point, modifierFlags: [], timestamp: 0,
                    windowNumber: panel.windowNumber, context: nil, eventNumber: 1, clickCount: 1, pressure: 1)!
            if type == .leftMouseDown { pad.mouseDown(with: event) } else { pad.mouseUp(with: event) }
        }
        // A rejected touch must not steal the mouse release or its watchdog.
        precondition(!pad.begin(.init(x: -1, y: 0), direct: true))
        pad.editFraction = 0.5
        precondition(!pad.begin(enter, direct: true))
        pad.editFraction = 1
        mouse(.leftMouseDown, mic)
        precondition(!pad.begin(mic, direct: true))
        precondition(pad.trackingMouse)
        pad.move(.init(x: 0, y: 180))
        pad.finish(endedTouch: true)
        precondition(down == 1 && up == 0 && pad.trackingMouse)
        mouse(.leftMouseUp, mic)
        precondition(up == 1 && !pad.trackingMouse)

        mouse(.leftMouseDown, del)
        precondition(!pad.begin(mic, direct: true))
        mouse(.leftMouseUp, del)
        try edit.tick(0.48)
        try edit.tick(0.61)
        precondition(edit.key == nil && editor.codes == [kVK_Delete])

        mouse(.leftMouseDown, enter)
        precondition(!pad.begin(mic, direct: true))
        pad.finish(at: enter, endedTouch: true)
        precondition(pad.trackingMouse && edit.key == .enter)
        mouse(.leftMouseUp, del)
        precondition(edit.key == nil && editor.codes == [kVK_Delete])

        // The opposite order must also ignore synthetic mouse events.
        precondition(pad.begin(enter, direct: true))
        mouse(.leftMouseDown, mic)
        mouse(.leftMouseUp, enter)
        precondition(edit.key == .enter && down == 1)
        pad.finish(at: enter, endedTouch: true)
        precondition(editor.codes == [kVK_Delete, kVK_Return])
        precondition(pad.begin(mic, direct: true))
        pad.finish(endedTouch: true)
        precondition(pad.begin(mic, direct: true))
        pad.finish(at: mic, endedTouch: true)
        precondition(confirmed == [true, false, true])
        print("PASS mixed contacts: only the original pointer can move, cancel or release a press")
    }

    static func testEdits(_ pad: VoicePad, _ panel: VoicePanel) throws {
        let editor = TestEditor()
        let edit = VoiceEdit()
        var failures = 0, voiceDown = 0, voiceUp = 0
        pad.onEditDown = { key in
            do { try edit.begin(key, io: editor, now: 0) } catch { failures += 1 }
        }
        pad.onEditUp = { inside in
            do { try edit.finish(inside: inside) } catch { failures += 1 }
        }
        pad.onDown = { voiceDown += 1 }
        pad.onUp = { _ in voiceUp += 1 }
        let mic = CGPoint(x: 54, y: 22), del = CGPoint(x: 98, y: 22), enter = CGPoint(x: 142, y: 22)
        func mouse(_ type: NSEvent.EventType, _ p: CGPoint) {
            let e = NSEvent.mouseEvent(with: type, location: p, modifierFlags: [], timestamp: 0,
                    windowNumber: panel.windowNumber, context: nil, eventNumber: 1, clickCount: 1, pressure: 1)!
            if type == .leftMouseDown { pad.mouseDown(with: e) } else { pad.mouseUp(with: e) }
        }
        mouse(.leftMouseDown, del)
        mouse(.leftMouseUp, del)
        precondition(editor.text.string == "你好呀")
        mouse(.leftMouseDown, enter)
        try edit.tick(10)
        precondition(editor.codes == [kVK_Delete])
        mouse(.leftMouseUp, enter)
        mouse(.leftMouseUp, enter)
        precondition(editor.text.string == "你好呀\n")
        precondition(editor.codes == [kVK_Delete, kVK_Return])
        mouse(.leftMouseDown, enter)
        mouse(.leftMouseUp, del)
        pad.begin(enter, direct: true)
        pad.finish()
        pad.begin(enter, direct: true)
        pad.move(del)
        pad.move(enter)
        pad.finish(at: enter)
        pad.begin(mic, direct: true)
        pad.move(enter)
        pad.finish(at: enter)
        precondition(voiceDown == 1 && voiceUp == 1 && editor.codes.count == 2)
        pad.begin(del, direct: true)
        try edit.tick(0.45)
        pad.move(enter)
        try edit.tick(1.0)
        pad.finish(at: enter)
        precondition(editor.text.string == "你好")
        pad.begin(enter, direct: true)
        mouse(.leftMouseDown, enter)
        mouse(.leftMouseUp, enter)
        pad.finish(at: enter)
        mouse(.leftMouseDown, enter)
        mouse(.leftMouseUp, enter)
        precondition(editor.codes == [kVK_Delete, kVK_Return, kVK_Delete, kVK_Delete, kVK_Return])
        precondition(editor.text.string == "你好\n" && failures == 0)
        pad.begin(enter, direct: true)
        editor.focused = false
        pad.finish(at: enter)
        precondition(editor.codes.count == 5 && failures == 1)
        print("PASS private NSTextView: click, delete, repeat, newline, drift, cancel, lost focus and touch deduplication")
    }

    static func main() throws {
        let app = NSApplication.shared
        app.setActivationPolicy(.accessory)
        app.finishLaunching()
        let signedIn = ["kCGSSessionOnConsoleKey": true, "kCGSessionLoginDoneKey": true]
        precondition(VoiceInput.acceptsSession(signedIn))
        precondition(!VoiceInput.acceptsSession([:]))
        precondition(!VoiceInput.acceptsSession(signedIn.merging(["CGSSessionScreenIsLocked": true]) { _, b in b }))
        precondition(!VoiceInput.acceptsSession(signedIn.merging(["kCGSSessionOnConsoleKey": false]) { _, b in b }))
        print("PASS active, hidden, locked and missing session checks. Live session ready:", VoiceInput.unlocked)
        var events: [CGEvent] = []
        let key = try MacVoiceOutput(VoiceChord()) { events.append($0) }
        key.modifiersDown()
        key.mainDown()
        key.mainDown()
        RunLoop.current.run(until: Date().addingTimeInterval(0.12))
        key.release()
        key.release()
        precondition(events.map(\.type) == [.flagsChanged, .keyDown, .keyUp, .flagsChanged])
        precondition(events.map { Int($0.getIntegerValueField(.keyboardEventKeycode)) }
                     == [kVK_Control, kVK_ANSI_Z, kVK_ANSI_Z, kVK_Control])
        precondition(events[0...2].allSatisfy { $0.flags.contains(.maskControl) })
        precondition(events[3].flags.isEmpty && events[2].timestamp - events[1].timestamp > 90_000_000)
        events = []
        let multi = try MacVoiceOutput(VoiceChord(option: true, shift: true, key: "Space")) { events.append($0) }
        multi.modifiersDown()
        multi.mainDown()
        multi.release()
        precondition(events.map { Int($0.getIntegerValueField(.keyboardEventKeycode)) } ==
            [kVK_Control, kVK_Option, kVK_Shift, kVK_Space, kVK_Space, kVK_Shift, kVK_Option, kVK_Control])
        precondition(events.last!.flags.isEmpty)
        print("PASS in-memory modifier order, event type, hold duration and final flags")

        let pad = VoicePad()
        let panel = VoicePanel(pad: pad)
        precondition(!panel.canBecomeKey && !panel.canBecomeMain && panel.styleMask.contains(.nonactivatingPanel))
        panel.center()
        let original = panel.frame
        guard let glass = panel.contentView as? NSGlassEffectView else { preconditionFailure("missing glass material") }
        glass.layoutSubtreeIfNeeded()
        precondition(glass.style == .regular && glass.cornerRadius == 22 && glass.contentView === pad)
        precondition(!panel.isOpaque && panel.backgroundColor == .clear && panel.alphaValue == 1)
        precondition(pad.frame == glass.bounds && !pad.isOpaque)
        #if compiler(>=6.4)
        if #available(macOS 27.0, *) { precondition(!glass.effectIsInteractive) }
        #endif
        for point in [CGPoint(x: 16, y: 22), CGPoint(x: 54, y: 22), CGPoint(x: 33, y: 22),
                      CGPoint(x: 98, y: 22), CGPoint(x: 142, y: 22)] {
            precondition(glass.hitTest(point) === pad)
        }
        print("PASS regular glass, transparent window, opaque controls and hit testing")
        var down = 0, up = 0, moved = 0
        pad.onDown = { down += 1 }
        pad.onUp = { _ in up += 1 }
        pad.onMove = { _ in moved += 1 }
        precondition(panel.frame.size == CGSize(width: 164, height: 44))
        let origin = CGPoint(x: VoiceGeometry.grip + VoiceGeometry.button / 2, y: pad.bounds.midY)
        func mouse(_ type: NSEvent.EventType) -> NSEvent {
            NSEvent.mouseEvent(with: type, location: origin, modifierFlags: [],
                               timestamp: ProcessInfo.processInfo.systemUptime, windowNumber: panel.windowNumber,
                               context: nil, eventNumber: 0, clickCount: 1, pressure: 1)!
        }
        pad.mouseDown(with: mouse(.leftMouseDown))
        precondition(pad.trackingMouse)
        pad.mouseUp(with: mouse(.leftMouseUp))
        precondition(down == 1 && up == 1)
        pad.begin(origin, direct: true)
        pad.mouseDown(with: mouse(.leftMouseDown))
        pad.mouseUp(with: mouse(.leftMouseUp))
        pad.move(CGPoint(x: 72, y: 61))
        precondition(down == 2 && up == 1 && panel.frame.origin == original.origin)
        precondition(panel.frame.size == VoiceGeometry.compact && pad.frame == glass.bounds)
        pad.move(CGPoint(x: 0, y: 160))
        pad.move(origin)
        pad.finish()
        pad.mouseDown(with: mouse(.leftMouseDown))
        pad.mouseUp(with: mouse(.leftMouseUp))
        precondition(down == 2 && up == 2)
        pad.begin(CGPoint(x: 16, y: 30), direct: true)
        pad.move(CGPoint(x: 58, y: 44))
        pad.finish()
        precondition(down == 2 && moved == 1 && panel.frame != original)
        pad.begin(origin, direct: true)
        pad.finish()
        pad.finish()
        precondition(down == 3 && up == 3)
        // A contact keeps its original role even if it crosses the split.
        pad.begin(CGPoint(x: VoiceGeometry.grip - 0.5, y: 22), direct: true)
        pad.move(origin)
        pad.finish()
        precondition(down == 3 && up == 3 && moved == 2)
        for point in [CGPoint(x: VoiceGeometry.grip, y: 22), CGPoint(x: 75, y: 22),
                      CGPoint(x: 54, y: 1), CGPoint(x: 54, y: 43)] {
            pad.begin(point, direct: true)
            pad.move(CGPoint(x: 18, y: 22))
            pad.finish()
        }
        precondition(down == 7 && up == 7 && moved == 2)
        print("PASS non-activating panel, click, touch drift, duplicate pointer suppression, slide-off and grip")
        let editPad = VoicePad()
        let editPanel = VoicePanel(pad: editPad)
        try testEdits(editPad, editPanel)
        try testMixedContacts()
        testVisibleFold()

        @discardableResult func render(_ view: NSView, name: String? = nil) throws -> Data {
            if !(view is VoicePad) {
                view.wantsLayer = true
                view.layer?.backgroundColor = NSColor(white: 0.96, alpha: 1.0).cgColor
            }
            view.layoutSubtreeIfNeeded()
            RunLoop.current.run(until: Date().addingTimeInterval(0.16))
            let data = view.bitmapImageRepForCachingDisplay(in: view.bounds)!
            view.effectiveAppearance.performAsCurrentDrawingAppearance {
                view.cacheDisplay(in: view.bounds, to: data)
            }
            let pixels = data.representation(using: .png, properties: [:])!
            if let name { try pixels.write(to: URL(fileURLWithPath: "build/" + name + ".png")) }
            return pixels
        }
        panel.appearance = NSAppearance(named: .aqua)
        let ready = try render(pad, name: "ready")
        // The control layer must leave the glass visible behind the grip.
        // Look between dots, away from the highlight and the microphone.
        guard let ink = NSBitmapImageRep(data: ready) else { preconditionFailure("missing controls") }
        let centre = ink.colorAt(x: ink.pixelsWide / 10, y: ink.pixelsHigh / 2)
        precondition((centre?.alphaComponent ?? 1) < 0.1)
        let idle = pad.face
        pad.face = VoiceFace(title: "语音输入", hint: "微信 · Ctrl+Shift+Space", icon: "mic.fill", state: .ready)
        let renamed = try render(pad)
        precondition(renamed == ready && pad.toolTip == nil)
        precondition(pad.accessibilityLabel()?.contains("微信") == true)
        pad.face = VoiceFace(title: "松开结束", hint: "豆包 · 已按住", icon: "waveform", state: .active)
        pad.begin(origin, direct: true)
        let pressed = try render(pad, name: "pressed")
        pad.finish()
        precondition(pressed != ready && pad.toolTip == nil)
        precondition(pad.bounds.size == VoiceGeometry.size && panel.frame.size == VoiceGeometry.size)
        print("PASS icon-only rendering, assistive label and 44-point microphone target")
        pad.face = VoiceFace(title: "点此授权", hint: "辅助功能", icon: "lock.open.fill", state: .trouble)
        try render(pad, name: "access")
        pad.face = VoiceFace(title: "点此重启", hint: "授权已开启", icon: "arrow.clockwise", state: .waiting)
        try render(pad, name: "restart")
        pad.face = VoiceFace(title: "输入法未启用", hint: "微信输入法", icon: "exclamationmark.circle", state: .trouble)
        try render(pad, name: "missing")
        panel.appearance = NSAppearance(named: .darkAqua)
        pad.face = idle
        try render(pad, name: "dark")
        let trial = VoiceTrial()
        trial.window.appearance = NSAppearance(named: .aqua)
        trial.refresh(settings: VoiceSettings(), permission: .ready)
        try render(trial.window.contentView!, name: "trial")
        trial.refresh(settings: VoiceSettings(), permission: .relaunch)
        try render(trial.window.contentView!, name: "trial-restart")
        trial.refresh(settings: VoiceSettings(), permission: .authorize)
        try render(trial.window.contentView!, name: "trial-access")
        let prefs = VoicePreferences(settings: VoiceSettings(), enabled: Set(VoiceSource.allCases),
                                     close: {}, save: { _ in })
        let window = NSWindow(contentViewController: NSHostingController(rootView: prefs))
        window.appearance = NSAppearance(named: .aqua)
        try render(window.contentView!, name: "preferences")
        var local = VoiceSettings()
        local.source = .tiny
        let tiny = VoicePreferences(settings: local, enabled: [], close: {}, save: { _ in })
        let host = NSHostingController(rootView: tiny)
        host.sizingOptions = [.preferredContentSize, .minSize, .maxSize]
        let localWindow = NSWindow(contentViewController: host)
        localWindow.appearance = NSAppearance(named: .aqua)
        try render(localWindow.contentView!, name: "tinyasr")
        print("PASS AppKit renders. No events posted and no microphone requested.")
    }
}
