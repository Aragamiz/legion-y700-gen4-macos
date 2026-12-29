// SPDX-License-Identifier: BSD-2-Clause-Patent
import Carbon
import Foundation

enum VoiceEditKey {
    case backspace, enter

    var code: CGKeyCode { CGKeyCode(self == .backspace ? kVK_Delete : kVK_Return) }
    var symbol: String { self == .backspace ? "delete.left" : "return" }
    var rect: CGRect {
        let side = VoiceGeometry.button
        return CGRect(x: VoiceGeometry.compact.width + (self == .backspace ? 0 : side),
                      y: 0, width: side, height: side)
    }
}

enum VoiceGeometry {
    static let grip: CGFloat = 32
    static let button: CGFloat = 44
    static let mic = CGRect(x: grip, y: 0, width: button, height: button)
    static let compact = CGSize(width: grip + button, height: button)
    static let size = CGSize(width: grip + 3 * button, height: button)

    // Always reserve space for the fully expanded window, even during a drag.
    static func clamped(_ origin: CGPoint, in visible: CGRect) -> CGPoint {
        let frame = visible.insetBy(dx: 8, dy: 8)
        return CGPoint(x: max(frame.minX, min(origin.x, frame.maxX - size.width)),
                       y: max(frame.minY, min(origin.y, frame.maxY - size.height)))
    }
}

// Only the trailing edge moves. A reversal starts at the current width and
// takes a proportionate part of the full 280 ms, with no overshoot.
struct VoiceFold {
    static let duration: TimeInterval = 0.280
    private(set) var fraction: CGFloat = 1
    private var from: CGFloat = 1
    private var to: CGFloat = 1
    private var start: TimeInterval = 0
    private var span: TimeInterval = 0
    var running: Bool { fraction != to }
    var width: CGFloat { VoiceGeometry.compact.width + 2 * VoiceGeometry.button * fraction }

    mutating func setExpanded(_ expanded: Bool, now: TimeInterval, animated: Bool) {
        advance(now)
        from = fraction
        to = expanded ? 1 : 0
        start = now
        span = Self.duration * abs(to - from)
        if !animated { fraction = to }
    }

    mutating func advance(_ now: TimeInterval) {
        guard running, now > start else { return }
        guard now < start + span else { fraction = to; return }
        // Solve x(t) for the approved cubic-bezier(.33, 0, .27, 1).
        let x = (now - start) / span
        var low = 0.0, high = 1.0
        for _ in 0..<16 {
            let t = (low + high) / 2
            let u = 1 - t
            if 0.99 * u * u * t + 0.81 * u * t * t + t * t * t < x { low = t }
            else { high = t }
        }
        let t = (low + high) / 2
        fraction = from + (to - from) * t * t * (3 - 2 * t)
    }
}

@MainActor protocol VoiceEditIO: AnyObject {
    func check(editor: Bool) throws
    func tap(_ key: VoiceEditKey) throws
}

// Keep one target from down to up. Each delete is a complete down/up pair,
// so losing a touch or the focused app cannot leave a system key repeating.
@MainActor final class VoiceEdit {
    static let delay: TimeInterval = 0.440
    static let interval: TimeInterval = 0.095
    private(set) var key: VoiceEditKey?
    private var target: VoiceEditIO?
    private var nextDelete: TimeInterval = 0

    func begin(_ key: VoiceEditKey, io: VoiceEditIO, now: TimeInterval) throws {
        guard self.key == nil else { return }
        try io.check(editor: true)
        if key == .backspace { try io.tap(key) }
        self.key = key
        target = io
        nextDelete = now + Self.delay
    }

    func tick(_ now: TimeInterval) throws {
        guard let target, key == .backspace, now >= nextDelete else { return }
        do {
            try target.check(editor: true)
            try target.tap(.backspace)
            nextDelete = now + Self.interval
        } catch {
            cancel()
            throw error
        }
    }

    func finish(inside: Bool) throws {
        let sendReturn = key == .enter && inside
        let io = target
        cancel()
        guard sendReturn, let io else { return }
        try io.check(editor: true)
        try io.tap(.enter)
    }

    func cancel() {
        key = nil
        target = nil
    }
}
