// SPDX-License-Identifier: BSD-2-Clause-Patent
import Carbon
import Foundation

enum VoiceAccess {
    case authorize, relaunch, ready

    init(accessibility: Bool, canPost: Bool) {
        self = !accessibility ? .authorize : (canPost ? .ready : .relaunch)
    }
}

enum VoiceSource: String, CaseIterable, Codable {
    case tiny = "TinyASR"
    case doubao = "com.bytedance.inputmethod.doubaoime.pinyin"
    case weixin = "com.tencent.inputmethod.wetype.pinyin"

    var name: String { self == .tiny ? "TinyASR" : (self == .doubao ? "豆包" : "微信") }
}

struct VoiceChord: Codable, Equatable {
    var control = true
    var option = false
    var shift = false
    var command = false
    var key = "Z"

    static let choices: [(String, Int)] = [
        ("A", kVK_ANSI_A), ("B", kVK_ANSI_B), ("C", kVK_ANSI_C), ("D", kVK_ANSI_D),
        ("E", kVK_ANSI_E), ("F", kVK_ANSI_F), ("G", kVK_ANSI_G), ("H", kVK_ANSI_H),
        ("I", kVK_ANSI_I), ("J", kVK_ANSI_J), ("K", kVK_ANSI_K), ("L", kVK_ANSI_L),
        ("M", kVK_ANSI_M), ("N", kVK_ANSI_N), ("O", kVK_ANSI_O), ("P", kVK_ANSI_P),
        ("Q", kVK_ANSI_Q), ("R", kVK_ANSI_R), ("S", kVK_ANSI_S), ("T", kVK_ANSI_T),
        ("U", kVK_ANSI_U), ("V", kVK_ANSI_V), ("W", kVK_ANSI_W), ("X", kVK_ANSI_X),
        ("Y", kVK_ANSI_Y), ("Z", kVK_ANSI_Z),
        ("0", kVK_ANSI_0), ("1", kVK_ANSI_1), ("2", kVK_ANSI_2), ("3", kVK_ANSI_3),
        ("4", kVK_ANSI_4), ("5", kVK_ANSI_5), ("6", kVK_ANSI_6), ("7", kVK_ANSI_7),
        ("8", kVK_ANSI_8), ("9", kVK_ANSI_9), ("Space", kVK_Space)
    ]
    var code: CGKeyCode? { Self.choices.first(where: { $0.0 == key }).map { CGKeyCode($0.1) } }
    var valid: Bool { code != nil && (control || option || command) }
    var label: String {
        [control ? "Ctrl" : "", option ? "⌥" : "", shift ? "⇧" : "", command ? "⌘" : "",
         key == "Space" ? "空格" : key].filter { !$0.isEmpty }.joined(separator: "+")
    }
}

struct VoiceSettings: Codable, Equatable {
    var source = VoiceSource.doubao
    var doubao = VoiceChord()
    var weixin: VoiceChord?
    var language: String?
    var speechLanguage: String { language ?? "auto" }
    var chord: VoiceChord? { source == .tiny ? nil : (source == .doubao ? doubao : weixin) }

    private static let key = "VoiceSettings.v1"
    static func read(_ defaults: UserDefaults = .standard) -> Self {
        guard let data = defaults.data(forKey: key), let saved = try? JSONDecoder().decode(Self.self, from: data),
              saved.source == .tiny || saved.chord?.valid == true else { return Self() }
        return saved
    }
    func save(_ defaults: UserDefaults = .standard) {
        guard source == .tiny || chord?.valid == true else { return }
        defaults.set(try? JSONEncoder().encode(self), forKey: Self.key)
    }
}

enum VoiceIssue: Error, Equatable {
    case permission, editor, secure, busy, missing, sourceChanged, switching, lostFocus, timeout, shortcut, failed

    var title: String {
        switch self {
        case .permission: "开启辅助功能"
        case .editor: "先点输入框"
        case .secure: "安全输入"
        case .busy: "请松开按键"
        case .missing: "输入法未启用"
        case .sourceChanged: "输入法已切换"
        case .switching: "切换未完成"
        case .lostFocus: "焦点已切换"
        case .timeout: "已自动松开"
        case .shortcut: "先设置快捷键"
        case .failed: "未能按下"
        }
    }
}

// The output owns only its own modifier keys. Releasing twice must be harmless.
@MainActor protocol VoiceOutput: AnyObject {
    func modifiersDown()
    func mainDown()
    func release()
}

@MainActor protocol VoiceIO: AnyObject {
    func check(editor: Bool) throws
    func sourceID() -> String
    func select(_ source: VoiceSource) throws
    func output(_ chord: VoiceChord) throws -> VoiceOutput
}

// Driven by a common-mode timer. Mouse-up and touch cancellation release
// synchronously, including the short interval between Control and Z.
@MainActor final class VoiceHold {
    enum Phase: Equatable {
        case idle, waiting, switching, modifiers, holding
    }
    private(set) var phase = Phase.idle
    private(set) var issue: VoiceIssue?
    private var io: VoiceIO?
    private var output: VoiceOutput?
    private var settings = VoiceSettings()
    private var start: TimeInterval = 0
    private var previousID = ""
    private var readyAt: TimeInterval?
    private var nextCheck: TimeInterval = 0

    func begin(_ settings: VoiceSettings, io: VoiceIO, now: TimeInterval) {
        end()
        self.io = io
        self.settings = settings
        self.issue = nil
        start = now
        readyAt = nil
        nextCheck = now + 0.14
        phase = .waiting
    }

    func end() {
        let held = output
        output = nil
        io = nil
        phase = .idle
        held?.release()
    }

    func tick(_ now: TimeInterval) {
        guard let io, phase != .idle else { return }
        do {
            guard now - start < 120 else { throw VoiceIssue.timeout }
            try io.check(editor: false)
            guard now >= nextCheck else { return }
            let target = settings.source
            guard let chord = settings.chord, chord.valid else { throw VoiceIssue.shortcut }
            if phase == .waiting {
                try io.check(editor: true)
                previousID = io.sourceID()
                if previousID != target.rawValue {
                    try io.select(target)
                    phase = .switching
                    return
                }
            }
            if phase == .switching {
                guard now - start < 2 else { throw VoiceIssue.switching }
                let current = io.sourceID()
                if current.isEmpty || current == previousID {
                    readyAt = nil
                    return
                }
                guard current == target.rawValue else { throw VoiceIssue.sourceChanged }
                // TIS can report the new IME before its shortcut listener is ready.
                if readyAt == nil { readyAt = now + 0.20 }
                guard let readyAt, now >= readyAt else { return }
                try io.check(editor: true)
            }
            guard io.sourceID() == target.rawValue else { throw VoiceIssue.sourceChanged }
            switch phase {
            case .waiting, .switching:
                let held = try io.output(chord)
                output = held
                phase = .modifiers
                held.modifiersDown()
                nextCheck = now + 0.024
            case .modifiers:
                try io.check(editor: true)
                phase = .holding
                output?.mainDown()
                nextCheck = now + 0.10
            case .holding:
                try io.check(editor: true)
                nextCheck = now + 0.25
            case .idle: break
            }
        } catch {
            issue = error as? VoiceIssue ?? .failed
            end()
        }
    }
}
