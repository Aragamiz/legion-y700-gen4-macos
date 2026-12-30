// SPDX-License-Identifier: BSD-2-Clause-Patent
import AppKit
import SwiftUI

struct VoicePreferences: View {
    let settings: VoiceSettings
    let enabled: Set<VoiceSource>
    let close: () -> Void
    let save: (VoiceSettings) -> Void
    @State private var source: VoiceSource
    @State private var language: String
    @ObservedObject private var downloads = SpeechDownloads.shared
    @State private var chord: VoiceChord

    init(settings: VoiceSettings, enabled: Set<VoiceSource>,
         close: @escaping () -> Void, save: @escaping (VoiceSettings) -> Void) {
        self.settings = settings
        self.enabled = enabled
        self.close = close
        self.save = save
        _source = State(initialValue: settings.source)
        _language = State(initialValue: settings.speechLanguage)
        _chord = State(initialValue: settings.chord ?? VoiceChord())
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 16) {
            Picker("语音引擎", selection: $source) {
                ForEach(VoiceSource.allCases, id: \.self) { s in
                    Text(s == .tiny ? "TinyASR" : s.name + (enabled.contains(s) ? "" : "（未启用）")).tag(s)
                }
            }.pickerStyle(.segmented)
                .onChange(of: source) { _, newValue in
                    chord = newValue == .doubao ? settings.doubao : settings.weixin ?? VoiceChord()
                }
            if source == .tiny {
                SpeechPackPicker(language: $language)
            } else {
                HStack {
                    Text("长按快捷键").font(.headline)
                    Spacer()
                    Text(chord.label).font(.system(.body, design: .rounded).weight(.semibold))
                        .foregroundStyle(.tint)
                }
                HStack(spacing: 12) {
                    Toggle("Ctrl", isOn: $chord.control)
                    Toggle("Option", isOn: $chord.option)
                    Toggle("Shift", isOn: $chord.shift)
                    Toggle("⌘", isOn: $chord.command)
                    Spacer()
                    Picker("主键", selection: $chord.key) {
                        ForEach(VoiceChord.choices.map(\.0), id: \.self) { value in
                            Text(value == "Space" ? "空格" : value).tag(value)
                        }
                    }.labelsHidden().frame(width: 74)
                }
                Group {
                    if !enabled.contains(source) {
                        Text("请先在系统设置的「键盘 → 输入法」中添加" + source.name + "输入法。")
                    } else if !chord.valid {
                        Text("请至少勾选 Ctrl、Option 或 ⌘ 中的一项。")
                    } else {
                        Text("请确认" + source.name + "输入法的语音快捷键也是长按 " + chord.label +
                             "。若设置不同，当前应用可能会执行自己的快捷键。")
                    }
                }.foregroundStyle(.secondary).fixedSize(horizontal: false, vertical: true)
            }
            Divider()
            HStack {
                Button("取消", action: close).keyboardShortcut(.cancelAction)
                Spacer()
                Button("保存并使用") {
                    var next = settings
                    next.source = source
                    if source == .tiny { next.language = language }
                    else if source == .doubao { next.doubao = chord }
                    else { next.weixin = chord }
                    save(next)
                }.keyboardShortcut(.defaultAction).disabled(source == .tiny ? !downloads.ready(language) : !chord.valid || !enabled.contains(source))
            }
        }.padding(22).frame(width: 480)
    }
}

// A scratch field gives the user a safe destination for the first real
// dictation. The trial text is never saved.
@MainActor final class VoiceTrial: NSObject, NSWindowDelegate {
    let window = NSWindow(contentRect: CGRect(x: 0, y: 0, width: 482, height: 280),
                          styleMask: [.titled, .closable], backing: .buffered, defer: false)
    private let editor = NSTextView()
    private let hint = NSTextField(wrappingLabelWithString: "")
    private let access = NSButton(title: "开启辅助功能…", target: nil, action: nil)
    var onAccess: (() -> Void)?
    var onClose: (() -> Void)?
    var focusedEditor: NSTextView? { focused ? editor : nil }
    var focused: Bool { window.isKeyWindow && window.firstResponder === editor }

    override init() {
        super.init()
        window.title = "语音试用"
        window.isReleasedWhenClosed = false
        window.isRestorable = false
        window.delegate = self
        window.center()
        let title = NSTextField(labelWithString: "按住麦克风说话，松开后试试退格和回车")
        title.font = .systemFont(ofSize: 18, weight: .semibold)
        title.frame = CGRect(x: 22, y: 231, width: 438, height: 26)
        hint.font = .systemFont(ofSize: 13)
        hint.textColor = .secondaryLabelColor
        hint.frame = CGRect(x: 22, y: 184, width: 438, height: 40)
        let scroll = NSScrollView(frame: CGRect(x: 22, y: 62, width: 438, height: 114))
        scroll.hasVerticalScroller = true
        scroll.autohidesScrollers = true
        scroll.borderType = .bezelBorder
        editor.frame = CGRect(origin: .zero, size: scroll.contentSize)
        editor.isRichText = false
        editor.isAutomaticTextReplacementEnabled = false
        editor.isVerticallyResizable = true
        editor.isHorizontallyResizable = false
        editor.autoresizingMask = .width
        editor.textContainer?.widthTracksTextView = true
        editor.textContainerInset = NSSize(width: 8, height: 10)
        editor.font = .systemFont(ofSize: 20)
        editor.setAccessibilityLabel("语音试用输入框")
        scroll.documentView = editor
        let clear = NSButton(title: "清空", target: self, action: #selector(clearText))
        clear.frame = CGRect(x: 385, y: 15, width: 80, height: 32)
        access.target = self
        access.action = #selector(openAccess)
        access.frame = CGRect(x: 17, y: 15, width: 144, height: 32)
        for view in [title, hint, scroll, clear, access] as [NSView] { window.contentView?.addSubview(view) }
        window.initialFirstResponder = editor
    }
    func refresh(settings: VoiceSettings, permission: VoiceAccess) {
        access.isHidden = permission == .ready
        switch permission {
        case .ready:
            hint.stringValue = settings.source == .tiny
                ? "TinyASR · " + SpeechPack.name(settings.speechLanguage) + "。首次授权麦克风后请重新按住，松开后在本机转写。"
                : "等" + settings.source.name + "输入法出现语音提示后再说话。长按退格连续删除，回车在这里换行。关闭窗口即清空。"
        case .relaunch:
            access.title = "重启悬浮语音"
            hint.stringValue = "辅助功能已开启。请重启 EldenVoice 使按键权限生效。重启会清空本窗口的试用文字。"
        case .authorize:
            access.title = "开启辅助功能…"
            hint.stringValue = "请先在「隐私与安全性 → 辅助功能」中开启 EldenVoice。返回后点下方输入框，再按住悬浮按钮。"
        }
    }
    @objc private func openAccess() { onAccess?() }
    @objc private func clearText() {
        editor.string = ""
        window.makeFirstResponder(editor)
    }
    func show() {
        NSApp.activate(ignoringOtherApps: true)
        window.makeKeyAndOrderFront(nil)
        window.makeFirstResponder(editor)
    }
    func windowWillClose(_ notification: Notification) {
        editor.string = ""
        onClose?()
    }
}
