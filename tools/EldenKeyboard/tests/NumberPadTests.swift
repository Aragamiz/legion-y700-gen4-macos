// SPDX-License-Identifier: BSD-2-Clause-Patent
import Foundation

extension TypingTests {
    @MainActor static func checkNumberPad() {
        let state = KeyboardState()
        state.previewText = ""
        state.prefs = Preferences()
        for origin in [Board.full, .touch, .nine] {
            state.prefs.board = origin
            state.prefs.board = .digits
            precondition(state.showsNumberPad == (origin == .nine))
            state.prefs.board = .symbols
            precondition(!state.showsNumberPad && state.prefs.letters == origin)
            state.prefs.board = .digits
            precondition(state.showsNumberPad == (origin == .nine))
        }
        for panel in ["选择", "表情", "快捷键"] {
            state.panel = panel
            precondition(!state.showsNumberPad)
        }
        state.panel = ""
        state.secure = true
        precondition(!state.showsNumberPad && state.board == .full)
        state.secure = false
        precondition(state.showsNumberPad)

        typealias Key = NumberPadLayout.Key
        let rows: [[Key]] = [
            [.digit(1), .digit(2), .digit(3)],
            [.digit(4), .digit(5), .digit(6)],
            [.digit(7), .digit(8), .digit(9)],
            [.back, .digit(0), .decimal],
        ]
        // Panel sizes include the toolbar. Cover the minimum, presets and a custom frame.
        for (width, height) in [(384, 300), (392, 350), (448, 400), (504, 450), (541, 357), (720, 360)] {
            let bounds = CGRect(x: 0, y: 0, width: width, height: height - 44)
            let pad = NumberPadLayout(in: bounds)
            let frames = Dictionary(uniqueKeysWithValues: pad.cells.map { ($0.key, $0.rect) })
            precondition(frames.count == 20)
            func rect(_ key: Key) -> CGRect { frames[key]! }
            for (key, r) in frames {
                precondition(bounds.contains(r) && r.width >= 44 && r.height >= 44)
                for (other, s) in frames where key != other {
                    precondition(!r.intersects(s))
                }
            }
            for (i, row) in rows.enumerated() {
                for (j, key) in row.enumerated() {
                    let r = rect(key)
                    precondition(r.minX == rect(rows[0][j]).minX && r.minY == rect(row[0]).minY)
                    precondition(abs(r.width - rect(.digit(1)).width) <= 1)
                    if j > 0 { precondition(rect(row[j - 1]).maxX < r.minX) }
                    if i > 0 { precondition(rect(rows[i - 1][j]).maxY < r.minY) }
                }
            }
            let rail = rect(.operation("%")).union(rect(.operation("*")))
            precondition(rail.minY == rect(.digit(1)).minY && rail.maxY == rect(.digit(7)).maxY)
            precondition(rail.maxX < rect(.digit(1)).minX && rail.minX == rect(.symbols).minX)
            var bottom: CGFloat?
            for op in ["%", "+", "-", "*"] {
                let r = rect(.operation(op))
                precondition(r.width == rail.width && rail.contains(r))
                if let bottom { precondition((1...5).contains(r.minY - bottom)) }
                bottom = r.maxY
            }
            precondition(bottom == rail.maxY && rect(.symbols).minY == rect(.back).minY)
            for (key, neighbor) in [(Key.erase, Key.digit(3)), (.space, .digit(6)), (.enter, .digit(9))] {
                precondition(rect(key).minY == rect(neighbor).minY && rect(key).minX > rect(neighbor).maxX)
                precondition(rect(key).width == rail.width)
            }
            precondition(rect(.enter).maxY == rect(.decimal).maxY)
        }
        print("PASS phone number pad, operator segments, tall Return, layout switching and secure fields")
    }
}
