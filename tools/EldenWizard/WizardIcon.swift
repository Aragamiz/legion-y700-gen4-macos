// SPDX-License-Identifier: BSD-2-Clause-Patent
// Standalone macOS squircle icon generator for EldenWizard.app.
import AppKit

let outDir = URL(fileURLWithPath: CommandLine.arguments[1])

func rgb(_ hex: Int, alpha: CGFloat = 1.0) -> NSColor {
    NSColor(
        srgbRed: CGFloat((hex >> 16) & 255) / 255.0,
        green: CGFloat((hex >> 8) & 255) / 255.0,
        blue: CGFloat(hex & 255) / 255.0,
        alpha: alpha
    )
}

func roundedRect(_ x: CGFloat, _ y: CGFloat, _ w: CGFloat, _ h: CGFloat, _ r: CGFloat) -> NSBezierPath {
    NSBezierPath(roundedRect: NSRect(x: x, y: y, width: w, height: h), xRadius: r, yRadius: r)
}

for pt in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let px = pt * scale
        let rep = NSBitmapImageRep(
            bitmapDataPlanes: nil,
            pixelsWide: px,
            pixelsHigh: px,
            bitsPerSample: 8,
            samplesPerPixel: 4,
            hasAlpha: true,
            isPlanar: false,
            colorSpaceName: .deviceRGB,
            bytesPerRow: 0,
            bitsPerPixel: 0
        )!
        NSGraphicsContext.saveGraphicsState()
        let gc = NSGraphicsContext(bitmapImageRep: rep)!
        NSGraphicsContext.current = gc
        gc.cgContext.scaleBy(x: CGFloat(px) / 100.0, y: CGFloat(px) / 100.0)

        // Outer macOS squircle with subtle drop shadow
        gc.cgContext.setShadow(offset: CGSize(width: 0, height: -1.5), blur: 2.8, color: NSColor.black.withAlphaComponent(0.26).cgColor)
        let base = roundedRect(9, 9, 82, 82, 19)
        NSGradient(starting: rgb(0x38B6FF), ending: rgb(0x0062E6))!.draw(in: base, angle: -68)
        NSColor.white.withAlphaComponent(0.42).setStroke()
        base.lineWidth = 0.7
        base.stroke()

        // Landscape tablet silhouette
        gc.cgContext.setShadow(offset: CGSize(width: 0, height: -1.2), blur: 2.2, color: NSColor.black.withAlphaComponent(0.24).cgColor)
        let tablet = roundedRect(20, 26, 60, 48, 8)
        NSColor.white.setFill()
        tablet.fill()

        // Inner dark bezel + multi-OS colored partition pill bar
        gc.cgContext.setShadow(offset: .zero, blur: 0, color: nil)
        let screen = roundedRect(24.5, 30.5, 51, 39, 5)
        rgb(0x161B26).setFill()
        screen.fill()

        // macOS window traffic lights inside mini tablet
        rgb(0xFF5F57).setFill(); roundedRect(28, 62.5, 3.2, 3.2, 1.6).fill()
        rgb(0xFEBC2E).setFill(); roundedRect(33, 62.5, 3.2, 3.2, 1.6).fill()
        rgb(0x28C840).setFill(); roundedRect(38, 62.5, 3.2, 3.2, 1.6).fill()

        // Vibrant Disk Utility multi-OS storage bar inside mini tablet
        rgb(0x34C759).setFill(); roundedRect(28, 47, 13, 8, 2.5).fill()
        rgb(0xAF52DE).setFill(); roundedRect(42.5, 47, 11, 8, 2.5).fill()
        rgb(0x0A84FF).setFill(); roundedRect(55, 47, 17, 8, 2.5).fill()

        // Progress indicator line
        rgb(0xFFFFFF, alpha: 0.22).setFill(); roundedRect(28, 36.5, 44, 4.2, 2.1).fill()
        rgb(0x32A8FF).setFill(); roundedRect(28, 36.5, 30, 4.2, 2.1).fill()

        NSGraphicsContext.restoreGraphicsState()
        let name = "icon_\(pt)x\(pt)" + (scale == 2 ? "@2x" : "") + ".png"
        try rep.representation(using: .png, properties: [:])!.write(to: outDir.appendingPathComponent(name))
    }
}
