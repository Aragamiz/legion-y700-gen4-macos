// SPDX-License-Identifier: BSD-2-Clause-Patent
import Foundation

/// The phone-style numeric page uses independent rows on the two sides.
/// All coordinates are in the flipped canvas below the keyboard toolbar.
struct NumberPadLayout {
    enum Key: Hashable {
        case digit(Int), decimal, operation(String)
        case symbols, back, erase, space, enter
    }

    let cells: [(key: Key, rect: CGRect)]

    init(in bounds: CGRect) {
        let area = bounds.insetBy(dx: 10, dy: 8)
        let gap: CGFloat = 5
        let width = (area.width - 4 * gap) / (3 + 2 * 0.87)
        let side = width * 0.87
        let height = (area.height - 3 * gap) / 4

        func cell(_ column: Int, _ row: Int, span: Int = 1) -> CGRect {
            let x: CGFloat
            switch column {
            case 0: x = area.minX
            case 4: x = area.maxX - side
            default: x = area.minX + side + gap + CGFloat(column - 1) * (width + gap)
            }
            let y = area.minY + CGFloat(row) * (height + gap)
            let w = column == 0 || column == 4 ? side : width
            let h = CGFloat(span) * (height + gap) - gap
            return CGRect(x: x.rounded(), y: y.rounded(),
                          width: (x + w).rounded() - x.rounded(), height: (y + h).rounded() - y.rounded())
        }

        let rail = cell(0, 0, span: 3)
        var items = [(Key, CGRect)]()
        let operations = ["%", "+", "-", "*"]
        // Match the Pinyin key spacing unless that would shrink a key below 44 pt.
        let count = CGFloat(operations.count)
        let operatorGap = min(gap, max(1, floor((rail.height - 44 * count) / (count - 1))))
        let step = (rail.height + operatorGap) / count
        for (index, symbol) in operations.enumerated() {
            let top = (CGFloat(index) * step).rounded()
            let bottom = (CGFloat(index + 1) * step).rounded() - operatorGap
            items.append((.operation(symbol), CGRect(x: rail.minX, y: rail.minY + top,
                                                     width: rail.width, height: bottom - top)))
        }
        for i in 0..<9 {
            items.append((.digit(i + 1), cell(1 + i % 3, i / 3)))
        }
        items += [
            (.symbols, cell(0, 3)), (.back, cell(1, 3)), (.digit(0), cell(2, 3)), (.decimal, cell(3, 3)),
            (.erase, cell(4, 0)), (.space, cell(4, 1)), (.enter, cell(4, 2, span: 2)),
        ]
        cells = items
    }
}
