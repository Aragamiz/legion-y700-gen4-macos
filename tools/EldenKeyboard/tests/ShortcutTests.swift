// SPDX-License-Identifier: BSD-2-Clause-Patent
import Foundation

@MainActor
func checkShortcuts() async throws {
    var old = Preferences()
    let existing = Shortcut(name: "保留", key: "C")
    old.saveShortcut(existing)
    var prefs = try JSONDecoder().decode(Preferences.self, from: JSONEncoder().encode(old))
    precondition(!prefs.shortcuts[0].isHold && prefs.voiceShortcut.description == "⌃Z" && prefs.voiceShortcut.isHold)
    prefs.addStarterKeys()
    precondition(prefs.shortcuts.count == 12 && prefs.shortcuts.first == existing)
    precondition(prefs.order == old.order)
    prefs.removeShortcut(existing.id)
    prefs.addStarterKeys()
    precondition(prefs.shortcuts.count == 11 && !prefs.order.contains(existing.id))
    var voice = prefs.voiceShortcut
    voice.key = "Space"
    voice.hold = false
    prefs.saveShortcut(voice)
    let custom = Shortcut(name: "自定义", key: "F4", command: false, shift: true, option: true, hold: true)
    prefs.saveShortcut(custom)
    let restored = try JSONDecoder().decode(Preferences.self, from: JSONEncoder().encode(prefs))
    precondition(restored.voiceShortcut == voice && restored.shortcuts.first == custom && restored.order.first == custom.id)
    precondition(!restored.order.contains(voice.id) && custom.description == "⌥⇧F4")

    // In-memory events only. Never select a real IME or post to the desktop.
    let runner = ShortcutPress()
    var source = "ABC", valid = true, events: [String] = []
    func start(_ key: Shortcut) {
        runner.begin(key, valid: { valid }, current: { source }, select: {
            events.append("select")
            source = DoubaoVoice.sourceID
        }, press: {
            events.append("down")
            return .init(refresh: { events.append("refresh"); return true }, release: { events.append("up") })
        }, message: { events.append($0) })
    }
    start(existing)
    try await Task.sleep(for: .milliseconds(100))
    precondition(events == ["down", "up"] && runner.id == nil && source == "ABC")
    events = []
    start(.voice)
    runner.stop()
    try await Task.sleep(for: .milliseconds(200))
    precondition(events.isEmpty)
    start(voice)
    try await Task.sleep(for: .milliseconds(350))
    precondition(events == ["select", "down", "up"])
    events = []
    start(.voice)
    try await Task.sleep(for: .milliseconds(1300))
    runner.stop()
    runner.stop()
    precondition(events == ["down", "refresh", "up"])
    events = []
    start(custom)
    try await Task.sleep(for: .milliseconds(240))
    valid = false
    try await Task.sleep(for: .milliseconds(180))
    precondition(events == ["down", "up"] && runner.id == nil)
    valid = true
    events = []
    source = "ABC"
    start(voice)
    try await Task.sleep(for: .milliseconds(100))
    source = "other"
    try await Task.sleep(for: .milliseconds(200))
    precondition(events == ["select", DoubaoVoice.Failure.cancelled.rawValue])
    do {
        try await DoubaoVoice.prepare(current: { "ABC" }, select: { throw DoubaoVoice.Failure.missing }, valid: { true })
        preconditionFailure("missing input source")
    } catch DoubaoVoice.Failure.missing {}
    print("PASS shortcut migration, configuration, tap, hold, release, focus loss and simulated Doubao switching")
}
