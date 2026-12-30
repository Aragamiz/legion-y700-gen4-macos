// SPDX-License-Identifier: BSD-2-Clause-Patent
import AppKit
import QuartzCore

final class VoicePanel: NSPanel {
    override var canBecomeKey: Bool { false }
    override var canBecomeMain: Bool { false }
    private let pad: VoicePad
    private var fold = VoiceFold()
    private var frames: CADisplayLink?

    init(pad: VoicePad) {
        self.pad = pad
        super.init(contentRect: pad.bounds, styleMask: [.borderless, .nonactivatingPanel],
                   backing: .buffered, defer: false)
        isOpaque = false
        backgroundColor = .clear
        isFloatingPanel = true
        hasShadow = true
        hidesOnDeactivate = false
        canBecomeVisibleWithoutLogin = false
        level = .statusBar
        collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary, .ignoresCycle]
        // Share EldenKeyboard's native material. The controls stay opaque while
        // the system handles the backdrop and Reduce Transparency.
        let glass = NSGlassEffectView(frame: pad.bounds)
        glass.style = .regular
        glass.cornerRadius = pad.bounds.height / 2
        glass.autoresizingMask = [.width, .height]
        #if compiler(>=6.4)
        if #available(macOS 27.0, *) { glass.effectIsInteractive = false }
        #endif
        pad.autoresizingMask = [.width, .height]
        glass.contentView = pad
        contentView = glass
        pad.onExpansion = { [weak self] in self?.setExpanded($0) }
    }

    private func setExpanded(_ expanded: Bool, animated: Bool = true) {
        let animate = animated && isVisible && !NSWorkspace.shared.accessibilityDisplayShouldReduceMotion
        fold.setExpanded(expanded, now: CACurrentMediaTime(), animated: animate)
        applyWidth()
        if fold.running && frames == nil {
            let link = displayLink(target: self, selector: #selector(step))
            frames = link
            link.add(to: .main, forMode: .common)
        }
    }

    @objc private func step() {
        fold.advance(CACurrentMediaTime())
        applyWidth()
    }

    private func applyWidth() {
        // Resize the *window* too, so the covered area becomes clickable again.
        // Do not scale its content or move the microphone under the finger.
        let width = (fold.width * backingScaleFactor).rounded() / backingScaleFactor
        pad.editFraction = fold.fraction
        if frame.width != width {
            var next = frame
            next.size.width = width
            setFrame(next, display: true, animate: false)
        }
        if !fold.running {
            frames?.invalidate()
            frames = nil
            invalidateShadow()
            invalidateCursorRects(for: pad)
        }
    }

    override func orderOut(_ sender: Any?) {
        pad.finish()
        setExpanded(true, animated: false)
        super.orderOut(sender)
    }
}

@MainActor private final class VoiceTouch: NSGestureRecognizer {
    private var owner: NSObjectProtocol?
    override init(target: Any?, action: Selector?) {
        super.init(target: target, action: action)
        allowedTouchTypes = [.direct]
        delaysPrimaryMouseButtonEvents = false
    }
    required init?(coder: NSCoder) { fatalError() }
    override func touchesBegan(with event: NSEvent) {
        guard let pad = view as? VoicePad, owner == nil,
              let touch = event.touches(matching: .began, in: pad).first,
              pad.begin(touch.location(in: pad), direct: true) else { return }
        owner = touch.identity
        state = .began
    }
    override func touchesMoved(with event: NSEvent) {
        guard let pad = view as? VoicePad, let owner,
              let touch = event.touches(matching: .moved, in: pad).first(where: {
                  owner.isEqual($0.identity)
              }) else { return }
        pad.move(touch.location(in: pad))
        state = .changed
    }
    override func touchesEnded(with event: NSEvent) { finish(event, cancelled: false) }
    override func touchesCancelled(with event: NSEvent) { finish(event, cancelled: true) }
    private func finish(_ event: NSEvent, cancelled: Bool) {
        guard let pad = view as? VoicePad, let owner else { return }
        let ended = event.touches(matching: cancelled ? .cancelled : .ended, in: pad)
        let touch = ended.first { owner.isEqual($0.identity) }
        guard touch != nil
                || event.touches(matching: .touching, in: pad).isEmpty else { return }
        self.owner = nil
        pad.finish(at: cancelled ? nil : touch?.location(in: pad), endedTouch: true)
        state = cancelled ? .cancelled : .ended
    }
    override func reset() {
        if owner != nil { (view as? VoicePad)?.finish(endedTouch: true) }
        owner = nil
        super.reset()
    }
}

struct VoiceFace: Equatable {
    var title: String
    var hint: String
    var icon: String
    var state: State
    enum State { case ready, waiting, active, trouble }
}

@MainActor final class VoicePad: NSView {
    var onDown: (() -> Void)?
    var onUp: ((Bool) -> Void)?
    var onEditDown: ((VoiceEditKey) -> Void)?
    var onEditUp: ((Bool) -> Void)?
    var onExpansion: ((Bool) -> Void)?
    var onMove: ((CGRect) -> Void)?
    var onSettings: (() -> Void)?
    var editFraction: CGFloat = 1 {
        didSet { needsDisplay = true }
    }
    var face = VoiceFace(title: "按住说", hint: "豆包 · Ctrl+Z", icon: "mic.fill", state: .ready) {
        didSet {
            guard face != oldValue else { return }
            needsDisplay = true
            setAccessibilityLabel(face.title + " " + face.hint)
            // Only explain exceptional states on hover. Never cover the held button.
            toolTip = face.state == .trouble || face.icon == "arrow.clockwise" ? face.title + " · " + face.hint : nil
        }
    }

    private enum Contact {
        case drag(CGPoint, CGRect)
        case mic
        case edit(VoiceEditKey)
    }
    // The source and action are claimed together, after hit testing succeeds.
    private var contact: (action: Contact, direct: Bool)? { didSet { needsDisplay = true } }
    private var dragging: Bool {
        if case .drag = contact?.action { return true }
        return false
    }
    private var lastTouch: TimeInterval = -.infinity
    var trackingMouse: Bool { contact?.direct == false }
    private let mic = VoiceGeometry.mic

    init() {
        super.init(frame: CGRect(origin: .zero, size: VoiceGeometry.size))
        allowedTouchTypes = [.direct]
        addGestureRecognizer(VoiceTouch())
        setAccessibilityElement(true)
        setAccessibilityRole(.button)
        setAccessibilityLabel(face.title + " " + face.hint)
        setAccessibilityHelp("按住麦克风说话，松开结束。右侧为退格和回车，长按退格连续删除。拖动左侧圆点可移动，右键打开设置。")
    }
    required init?(coder: NSCoder) { fatalError() }
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }

    private func screen(_ point: CGPoint) -> CGPoint {
        window?.convertPoint(toScreen: convert(point, to: nil)) ?? point
    }

    // The grip is deliberately separate. A held finger can drift without
    // dragging the window. Leaving the guard band ends the hold only once.
    @discardableResult
    func begin(_ point: CGPoint, direct: Bool) -> Bool {
        guard contact == nil, let window, bounds.contains(point) else { return false }
        if !direct && ProcessInfo.processInfo.systemUptime - lastTouch < 0.35 { return false }
        let action: Contact
        if point.x < VoiceGeometry.grip {
            action = .drag(screen(point), window.frame)
        } else if mic.contains(point) {
            action = .mic
        } else {
            let key: VoiceEditKey = VoiceEditKey.backspace.rect.contains(point) ? .backspace : .enter
            guard editFraction == 1, key.rect.contains(point) else { return false }
            action = .edit(key)
        }
        contact = (action, direct)
        switch action {
        case .drag: break
        case .mic:
            onExpansion?(false)
            onDown?()
        case .edit(let key): onEditDown?(key)
        }
        return true
    }
    func move(_ point: CGPoint, direct: Bool = true) {
        guard let contact, contact.direct == direct else { return }
        switch contact.action {
        case .drag(let initial, let frame):
            guard let window else { return }
            let position = screen(point)
            let area = (NSScreen.screens.first(where: { $0.frame.contains(position) }) ?? window.screen)?.visibleFrame
            guard let area else { return }
            let proposed = CGPoint(x: frame.minX + position.x - initial.x,
                                   y: frame.minY + position.y - initial.y)
            window.setFrameOrigin(VoiceGeometry.clamped(proposed, in: area))
        case .mic:
            if !mic.insetBy(dx: -36, dy: -42).contains(point) { finish() }
        case .edit(let key):
            if !key.rect.contains(point) { finish() }
        }
    }
    // A missing location is cancellation. It must never commit a Return.
    func finish(at point: CGPoint? = nil, endedTouch: Bool = false) {
        // A late touch end after cancellation cannot release a newer mouse press.
        guard !endedTouch || !trackingMouse else { return }
        // A long slide can outlast the de-duplication window. Also timestamp
        // the actual touch end after the original action was cancelled.
        if contact?.direct == true || endedTouch { lastTouch = ProcessInfo.processInfo.systemUptime }
        let finished = contact?.action
        contact = nil
        switch finished {
        case .mic:
            onUp?(point.map(mic.insetBy(dx: -36, dy: -42).contains) == true)
            onExpansion?(true)
        case .edit(let key):
            onEditUp?(point.map(key.rect.contains) == true)
        case .drag:
            if let window { onMove?(window.frame) }
        case nil: break
        }
    }

    override func mouseDown(with event: NSEvent) {
        begin(convert(event.locationInWindow, from: nil), direct: false)
    }
    override func mouseDragged(with event: NSEvent) {
        move(convert(event.locationInWindow, from: nil), direct: false)
    }
    override func mouseUp(with event: NSEvent) {
        if trackingMouse { finish(at: convert(event.locationInWindow, from: nil)) }
    }
    override func rightMouseDown(with event: NSEvent) { finish(); onSettings?() }
    override func resetCursorRects() {
        addCursorRect(CGRect(x: 0, y: 0, width: VoiceGeometry.grip, height: bounds.height), cursor: .openHand)
        addCursorRect(mic, cursor: .pointingHand)
        if editFraction == 1 {
            addCursorRect(VoiceEditKey.backspace.rect, cursor: .pointingHand)
            addCursorRect(VoiceEditKey.enter.rect, cursor: .pointingHand)
        }
    }
    override func viewDidChangeEffectiveAppearance() {
        super.viewDidChangeEffectiveAppearance()
        needsDisplay = true
    }

    override func draw(_ dirtyRect: NSRect) {
        let dark = effectiveAppearance.bestMatch(from: [.darkAqua, .aqua]) == .darkAqua
        // A fine inner reflection keeps the capsule legible over a similar colour.
        // The centre remains clear so the system material can sample the backdrop.
        let rim = NSBezierPath(roundedRect: bounds, xRadius: bounds.height / 2, yRadius: bounds.height / 2)
        let inset: CGFloat = 0.85
        let inner = bounds.insetBy(dx: inset, dy: inset)
        rim.append(NSBezierPath(roundedRect: inner, xRadius: inner.height / 2, yRadius: inner.height / 2))
        rim.windingRule = .evenOdd
        let edge = NSGradient(colors: [
            NSColor.white.withAlphaComponent(dark ? 0.26 : 0.70),
            NSColor.white.withAlphaComponent(dark ? 0.10 : 0.28),
            NSColor.white.withAlphaComponent(0.035),
            (dark ? NSColor.white : .black).withAlphaComponent(dark ? 0.10 : 0.055)
        ])
        edge?.draw(in: rim, angle: -90)

        (dragging ? NSColor.controlAccentColor : NSColor.labelColor.withAlphaComponent(0.42)).setFill()
        for x in [VoiceGeometry.grip / 2 - 2, VoiceGeometry.grip / 2 + 4] {
            for y in [bounds.midY - 6, bounds.midY, bounds.midY + 6] {
                NSBezierPath(ovalIn: CGRect(x: x - 1.3, y: y - 1.3, width: 2.6, height: 2.6)).fill()
            }
        }
        // Keep the panel neutral. Only the small microphone badge carries colour.
        let tint: NSColor
        switch face.state {
        case .ready, .waiting: tint = NSColor(srgbRed: 0.24, green: 0.47, blue: 0.76, alpha: 1)
        case .active: tint = NSColor(srgbRed: 0.10, green: 0.56, blue: 0.42, alpha: 1)
        case .trouble: tint = NSColor(srgbRed: 0.70, green: 0.45, blue: 0.18, alpha: 1)
        }
        let iconColor = dark ? tint.blended(withFraction: 0.42, of: .white) ?? tint : tint
        let badge = mic.insetBy(dx: 5, dy: 5)
        iconColor.withAlphaComponent(face.state == .ready ? 0.09 : 0.14).setFill()
        NSBezierPath(ovalIn: badge).fill()
        let icon = NSImage(systemSymbolName: face.icon, accessibilityDescription: nil)?
            .withSymbolConfiguration(NSImage.SymbolConfiguration(pointSize: 16, weight: .medium)
                .applying(.init(paletteColors: [iconColor])))
        if let icon {
            let size = icon.size
            icon.draw(at: CGPoint(x: badge.midX - size.width/2, y: badge.midY - size.height/2),
                      from: .zero, operation: .sourceOver, fraction: 1)
        }
        guard editFraction > 0 else { return }
        let divider = min(1, max(0, (editFraction - 0.2) * 2))
        NSColor.labelColor.withAlphaComponent(0.14 * divider).setFill()
        NSBezierPath(roundedRect: CGRect(x: mic.maxX, y: bounds.midY - 9, width: 1, height: 18),
                     xRadius: 0.5, yRadius: 0.5).fill()
        drawEdit(.backspace, fade: (editFraction - 0.31) * 2, offset: (editFraction - 1) * 18)
        drawEdit(.enter, fade: (editFraction - 0.62) * 2.7, offset: (editFraction - 1) * 64)
    }

    private func drawEdit(_ key: VoiceEditKey, fade: CGFloat, offset: CGFloat) {
        guard fade > 0 else { return }
        var color = NSColor.labelColor.withAlphaComponent(0.8)
        if case .edit(let pressed) = contact?.action, pressed == key {
            color = .controlAccentColor
            color.withAlphaComponent(0.12).setFill()
            NSBezierPath(ovalIn: key.rect.insetBy(dx: 5, dy: 5)).fill()
        }
        guard let icon = NSImage(systemSymbolName: key.symbol, accessibilityDescription: nil)?
            .withSymbolConfiguration(NSImage.SymbolConfiguration(pointSize: 16, weight: .medium)
                .applying(.init(paletteColors: [color]))) else { return }
        let centre = key.rect.midX + offset - (key == .enter ? 1.5 : 0)
        icon.draw(at: CGPoint(x: centre - icon.size.width / 2, y: key.rect.midY - icon.size.height / 2),
                  from: .zero, operation: .sourceOver, fraction: min(1, fade))
    }
}
