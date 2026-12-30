// SPDX-License-Identifier: BSD-2-Clause-Patent
import AppKit

let dir = URL(fileURLWithPath: CommandLine.arguments[1])
for size in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let n = size * scale
        let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: n, pixelsHigh: n,
            bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
            colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: bitmap)!
        let c = NSGraphicsContext.current!.cgContext
        c.scaleBy(x: CGFloat(n) / 1024, y: CGFloat(n) / 1024)
        let tile = NSBezierPath(roundedRect: CGRect(x: 92, y: 92, width: 840, height: 840),
                                xRadius: 190, yRadius: 190)
        NSGradient(starting: NSColor(srgbRed: 0.12, green: 0.61, blue: 1, alpha: 1),
                   ending: NSColor(srgbRed: 0.02, green: 0.26, blue: 0.86, alpha: 1))!.draw(in: tile, angle: -72)
        NSColor.white.setFill()
        NSColor.white.setStroke()
        NSBezierPath(roundedRect: CGRect(x: 400, y: 409, width: 224, height: 391),
                     xRadius: 112, yRadius: 112).fill()
        let line = NSBezierPath()
        line.lineWidth = 58
        line.lineCapStyle = .round
        line.move(to: CGPoint(x: 302, y: 549))
        line.line(to: CGPoint(x: 302, y: 520))
        line.appendArc(withCenter: CGPoint(x: 512, y: 520), radius: 210, startAngle: 180, endAngle: 360)
        line.line(to: CGPoint(x: 722, y: 549))
        line.move(to: CGPoint(x: 512, y: 309))
        line.line(to: CGPoint(x: 512, y: 219))
        line.stroke()
        NSGraphicsContext.restoreGraphicsState()
        let name = "icon_\(size)x\(size)" + (scale == 2 ? "@2x" : "") + ".png"
        try bitmap.representation(using: .png, properties: [:])!.write(to: dir.appendingPathComponent(name))
    }
}
