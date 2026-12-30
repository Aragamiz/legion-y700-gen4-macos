// SPDX-License-Identifier: BSD-2-Clause-Patent
import AppKit
import SwiftUI

@main @MainActor final class EldenVoice: NSObject, NSApplicationDelegate {
    static func main() {
        let application = NSApplication.shared
        let delegate = EldenVoice()
        application.setActivationPolicy(.accessory)
        application.delegate = delegate
        withExtendedLifetime(delegate) { application.run() }
    }

    private let pad = VoicePad()
    private lazy var panel = VoicePanel(pad: pad)
    private var status: NSStatusItem!
    private var visibility: NSMenuItem!
    private var settings = VoiceSettings.read()
    private var prefsWindow: NSWindow?
    private var trial: VoiceTrial?
    private let speech = Dictation()
    private let hold = VoiceHold()
    private let edit = VoiceEdit()
    private var tickTimer: Timer?
    private var missingMouseUpSince: TimeInterval?
    private var permissionTimer: Timer?
    private var notice: Timer?
    private var visible = true
    private var suspended = false
    private var access = VoiceAccess.authorize
    private var restarting = false
    private var now: TimeInterval { ProcessInfo.processInfo.systemUptime }

    func applicationDidFinishLaunching(_ notification: Notification) {
        configureMenu()
        pad.onDown = { [weak self] in self?.begin() }
        pad.onUp = { [weak self] inside in self?.stop(inside: inside) }
        speech.changed = { [weak self] state in self?.speechChanged(state) }
        pad.onEditDown = { [weak self] key in self?.beginEdit(key) }
        pad.onEditUp = { [weak self] inside in self?.endEdit(inside: inside) }
        pad.onSettings = { [weak self] in self?.showSettings() }
        pad.onMove = { rect in UserDefaults.standard.set(NSStringFromPoint(rect.origin), forKey: "Position") }
        position()
        let workspace = NSWorkspace.shared.notificationCenter
        for name in [NSWorkspace.willSleepNotification, NSWorkspace.screensDidSleepNotification,
                     NSWorkspace.sessionDidResignActiveNotification] {
            workspace.addObserver(self, selector: #selector(suspend), name: name, object: nil)
        }
        for name in [NSWorkspace.didWakeNotification, NSWorkspace.screensDidWakeNotification,
                     NSWorkspace.sessionDidBecomeActiveNotification] {
            workspace.addObserver(self, selector: #selector(resume), name: name, object: nil)
        }
        workspace.addObserver(self, selector: #selector(appChanged), name: NSWorkspace.didActivateApplicationNotification, object: nil)
        let distributed = DistributedNotificationCenter.default()
        distributed.addObserver(self, selector: #selector(suspend), name: .init("com.apple.screenIsLocked"), object: nil)
        distributed.addObserver(self, selector: #selector(resume), name: .init("com.apple.screenIsUnlocked"), object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(screenChanged),
            name: NSApplication.didChangeScreenParametersNotification, object: nil)
        checkPermission()
        let timer = Timer(timeInterval: 1.2, target: self, selector: #selector(checkPermission), userInfo: nil, repeats: true)
        timer.tolerance = 0.2
        RunLoop.main.add(timer, forMode: .common)
        permissionTimer = timer
        suspended = !VoiceInput.unlocked
        refresh()
        if !suspended && CommandLine.arguments.contains("--trial") { showTrial() }
    }

    func applicationWillTerminate(_ notification: Notification) {
        cancel()
        permissionTimer?.invalidate()
        DistributedNotificationCenter.default().removeObserver(self)
        NSWorkspace.shared.notificationCenter.removeObserver(self)
    }

    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        visible = true
        refresh()
        return true
    }

    private func configureMenu() {
        status = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        status.button?.image = NSImage(systemSymbolName: "mic.circle", accessibilityDescription: "悬浮语音")
        status.button?.toolTip = "EldenVoice · 悬浮语音"
        let menu = NSMenu()
        func add(_ title: String, _ action: Selector) -> NSMenuItem {
            let item = menu.addItem(withTitle: title, action: action, keyEquivalent: "")
            item.target = self
            return item
        }
        visibility = add("隐藏悬浮按钮", #selector(toggle))
        _ = add("试用输入框…", #selector(showTrial))
        _ = add("语音设置…", #selector(showSettings))
        _ = add("恢复默认位置", #selector(resetPosition))
        _ = add("打开辅助功能设置…", #selector(openAccess))
        menu.addItem(.separator())
        _ = add("退出悬浮语音", #selector(quit))
        status.menu = menu
    }

    private func position() {
        guard let main = NSScreen.main ?? NSScreen.screens.first else { return }
        let saved = UserDefaults.standard.string(forKey: "Position").map(NSPointFromString)
        let screen = NSScreen.screens.first { saved.map($0.frame.contains) == true } ?? main
        let area = screen.visibleFrame
        let point = saved ?? CGPoint(x: area.maxX - VoiceGeometry.size.width - 22, y: area.midY + 56)
        panel.setFrameOrigin(VoiceGeometry.clamped(point, in: area))
    }
    @objc private func screenChanged() { cancel(); position() }
    @objc private func resetPosition() {
        cancel()
        UserDefaults.standard.removeObject(forKey: "Position")
        position()
        visible = true
        refresh()
    }
    @objc private func toggle() { cancel(); visible.toggle(); refresh() }
    @objc private func suspend() { suspended = true; cancel(); refresh() }
    @objc private func resume() {
        suspended = !VoiceInput.unlocked
        if !suspended { position(); refresh() }
    }
    @objc private func quit() { cancel(); NSApp.terminate(nil) }
    @objc private func appChanged() {
        if edit.key != nil || speech.active { cancel() }
        if hold.phase != .idle { tick() }
    }
    private func refresh() {
        visibility.title = visible ? "隐藏悬浮按钮" : "显示悬浮按钮"
        idleFace()
        if visible && !suspended { panel.orderFrontRegardless() }
        else { panel.orderOut(nil) }
    }

    @objc private func checkPermission() {
        let ax = AXIsProcessTrusted()
        let post = CGPreflightPostEventAccess()
        let allowed = VoiceAccess(accessibility: ax, canPost: post)
        let defaults = UserDefaults.standard
        if CommandLine.arguments.contains("--status") {
            let accessState = [ax, post]
            if defaults.array(forKey: "AccessState") as? [Bool] != accessState {
                defaults.set(accessState, forKey: "AccessState")
            }
        }
        if allowed != access {
            access = allowed
            cancel()
            trial?.refresh(settings: settings, permission: access)
        }
        if suspended && VoiceInput.unlocked { resume() }
    }

    // macOS may keep the old post-event decision for the life of this process.
    // Only relaunch on an explicit tap. Never discard a trial automatically.
    private func resolveAccess() {
        checkPermission()
        if access == .authorize { openAccess(); return }
        guard access == .relaunch, !restarting else { return }
        cancel()
        restarting = true
        let configuration = NSWorkspace.OpenConfiguration()
        configuration.createsNewApplicationInstance = true
        if trial?.window.isVisible == true { configuration.arguments = ["--trial"] }
        if CommandLine.arguments.contains("--status") { configuration.arguments.append("--status") }
        NSWorkspace.shared.openApplication(at: Bundle.main.bundleURL, configuration: configuration) { [weak self] app, _ in
            DispatchQueue.main.async {
                guard let self else { return }
                if let app, app.processIdentifier != getpid(), !app.isTerminated {
                    NSApp.terminate(nil)
                } else {
                    self.restarting = false
                    self.idleFace()
                }
            }
        }
    }
    @objc private func openAccess() {
        cancel()
        if !AXIsProcessTrusted() {
            let key = kAXTrustedCheckOptionPrompt.takeUnretainedValue() as String
            _ = AXIsProcessTrustedWithOptions([key: true] as CFDictionary)
        }
        if let url = URL(string: "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility") {
            NSWorkspace.shared.open(url)
        }
    }

    @objc private func showTrial() {
        cancel()
        if trial == nil {
            let t = VoiceTrial()
            t.onAccess = { [weak self] in self?.resolveAccess() }
            t.onClose = { [weak self] in self?.cancel() }
            trial = t
        }
        trial?.refresh(settings: settings, permission: access)
        trial?.show()
        visible = true
        refresh()
    }
    @objc private func showSettings() {
        cancel()
        let editor = VoicePreferences(settings: settings,
            enabled: Set(VoiceSource.allCases.filter { $0 != .tiny && VoiceInput.source($0) != nil }),
            close: { [weak self] in self?.prefsWindow?.close() },
            save: { [weak self] value in
                guard let self else { return }
                value.save()
                self.settings = value
                self.prefsWindow?.close()
                self.trial?.refresh(settings: value, permission: self.access)
                self.refresh()
                if self.trial?.window.isVisible == true { self.trial?.show() }
            })
        let controller = NSHostingController(rootView: editor)
        controller.sizingOptions = [.preferredContentSize, .minSize, .maxSize]
        if prefsWindow == nil {
            let window = NSWindow(contentViewController: controller)
            window.styleMask = [.titled, .closable]
            window.title = "语音设置"
            window.isReleasedWhenClosed = false
            window.center()
            prefsWindow = window
        } else {
            prefsWindow?.contentViewController = controller
        }
        NSApp.activate(ignoringOtherApps: true)
        prefsWindow?.makeKeyAndOrderFront(nil)
    }

    private func idleFace() {
        switch access {
        case .ready:
            pad.face = VoiceFace(title: "按住说", hint: settings.source.name + " · " + (settings.chord?.label ?? SpeechPack.name(settings.speechLanguage)),
                                 icon: "mic.fill", state: .ready)
        case .relaunch:
            pad.face = VoiceFace(title: "点此重启", hint: "授权已开启", icon: "arrow.clockwise", state: .waiting)
        case .authorize:
            pad.face = VoiceFace(title: "点此授权", hint: "辅助功能", icon: "lock.open.fill", state: .trouble)
        }
    }
    @objc private func clearNotice() { notice = nil; idleFace() }
    private func showIssue(_ issue: VoiceIssue) {
        pad.face = VoiceFace(title: issue.title, hint: settings.source.name + "输入法",
                             icon: "exclamationmark.circle", state: .trouble)
        notice?.invalidate()
        notice = Timer.scheduledTimer(timeInterval: 2, target: self, selector: #selector(clearNotice),
                                      userInfo: nil, repeats: false)
    }

    private func speechChanged(_ state: Dictation.State) {
        switch state {
        case .idle: idleFace()
        case .waiting: pad.face = VoiceFace(title: "请按住", hint: "TinyASR", icon: "mic.fill", state: .waiting)
        case .listening: pad.face = VoiceFace(title: "松开识别", hint: "本机录音", icon: "waveform", state: .active)
        case .recognizing: pad.face = VoiceFace(title: "正在识别", hint: "TinyASR", icon: "hourglass", state: .waiting)
        case .failed(let text):
            pad.face = VoiceFace(title: text, hint: "TinyASR", icon: "exclamationmark.circle", state: .trouble)
            notice?.invalidate()
            notice = Timer.scheduledTimer(timeInterval: 4, target: self, selector: #selector(clearNotice),
                                          userInfo: nil, repeats: false)
        }
    }

    private func begin() {
        guard visible, !suspended, edit.key == nil else { pad.finish(); return }
        notice?.invalidate()
        notice = nil
        guard access == .ready else { resolveAccess(); return }
        let io = MacVoiceIO { [weak self] in self?.trial?.focused == true }
        if settings.source == .tiny {
            let target = SpeechTarget { [weak self] in self?.trial?.focusedEditor }
            speech.begin(language: settings.speechLanguage, target: target) { [weak self] in
                guard let self else { return false }
                return visible && !suspended && access == .ready
            }
            startTicks()
            return
        }
        do { try io.check(editor: true) } catch { editFailed(error); return }
        hold.begin(settings, io: io, now: now)
        pad.face = VoiceFace(title: "请按住", hint: settings.source.name + "输入法", icon: "mic.fill", state: .waiting)
        startTicks()
    }

    private func beginEdit(_ key: VoiceEditKey) {
        guard visible, !suspended, !speech.active, hold.phase == .idle else { pad.finish(); return }
        guard access == .ready else { pad.finish(); resolveAccess(); return }
        notice?.invalidate()
        notice = nil
        idleFace()
        do {
            let io = MacVoiceIO { [weak self] in self?.trial?.focused == true }
            try edit.begin(key, io: io, now: now)
            startTicks()
        } catch { editFailed(error) }
    }

    private func endEdit(inside: Bool) {
        guard edit.key != nil else { return }
        tickTimer?.invalidate()
        tickTimer = nil
        do { try edit.finish(inside: inside && visible && !suspended && hold.phase == .idle) }
        catch { editFailed(error) }
    }

    private func editFailed(_ error: Error) {
        cancel()
        showIssue(error as? VoiceIssue ?? .failed)
    }

    private func startTicks() {
        tickTimer?.invalidate()
        missingMouseUpSince = nil
        let timer = Timer(timeInterval: 0.02, target: self, selector: #selector(tick), userInfo: nil, repeats: true)
        RunLoop.main.add(timer, forMode: .common)
        tickTimer = timer
    }
    @objc private func tick() {
        if pad.trackingMouse && NSEvent.pressedMouseButtons & 1 == 0 {
            // A slow AX focus read can leave a real mouseUp queued behind this
            // timer. Only that event has the location needed to confirm Return.
            if edit.key == .enter || speech.active {
                if missingMouseUpSince == nil { missingMouseUpSince = now }
                if let since = missingMouseUpSince, now - since < 0.15 { return }
            }
            pad.finish()
            return
        }
        missingMouseUpSince = nil
        if edit.key != nil {
            do { try edit.tick(now) }
            catch { editFailed(error) }
            return
        }
        if settings.source == .tiny { return }
        hold.tick(now)
        switch hold.phase {
        case .idle:
            pad.finish()
            stop()
            if let issue = hold.issue { showIssue(issue) }
        case .switching:
            pad.face = VoiceFace(title: "正在切换", hint: settings.source.name + "输入法", icon: "arrow.triangle.2.circlepath", state: .waiting)
        case .holding:
            pad.face = VoiceFace(title: "松开结束", hint: settings.source.name + " · 已按住", icon: "waveform", state: .active)
        default: break
        }
    }
    private func stop(inside: Bool = false) {
        tickTimer?.invalidate()
        tickTimer = nil
        hold.end()
        if settings.source == .tiny {
            if speech.active {
                if inside { speech.release() } else { speech.cancel() }
            }
            return
        }
        if notice == nil { idleFace() }
    }
    private func cancel() {
        edit.cancel()
        speech.cancel()
        pad.finish()
        notice?.invalidate()
        notice = nil
        stop()
    }
}
