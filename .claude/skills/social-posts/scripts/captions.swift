// Renders each caption in a JSON file to a transparent PNG strip.
// Usage: captions.swift <captions.json> <out-dir> <width> <height>
import AppKit

struct Caption: Decodable { let text: String }

let args = CommandLine.arguments
let captions = try JSONDecoder().decode([Caption].self, from: Data(contentsOf: URL(fileURLWithPath: args[1])))
let width = Int(args[3])!, height = Int(args[4])!
let scale = CGFloat(width) / 1080

let style = NSMutableParagraphStyle()
style.alignment = .center
let attributes: [NSAttributedString.Key: Any] = [
    .font: NSFont.systemFont(ofSize: 54 * scale, weight: .bold),
    .foregroundColor: NSColor.white,
    .paragraphStyle: style,
]

for (index, caption) in captions.enumerated() {
    let image = NSBitmapImageRep(
        bitmapDataPlanes: nil, pixelsWide: width, pixelsHigh: height, bitsPerSample: 8,
        samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
        bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: image)

    let text = NSAttributedString(string: caption.text, attributes: attributes)
    let size = text.boundingRect(
        with: NSSize(width: 880 * scale, height: CGFloat(height)),
        options: [.usesLineFragmentOrigin]).size
    let box = NSRect(
        x: (CGFloat(width) - size.width) / 2 - 32 * scale,
        y: (CGFloat(height) - size.height) / 2 - 18 * scale,
        width: size.width + 64 * scale, height: size.height + 36 * scale)
    NSColor(white: 0, alpha: 0.78).setFill()
    NSBezierPath(roundedRect: box, xRadius: 22 * scale, yRadius: 22 * scale).fill()
    text.draw(with: box.insetBy(dx: 32 * scale, dy: 18 * scale), options: [.usesLineFragmentOrigin])
    NSGraphicsContext.current?.flushGraphics()

    let png = image.representation(using: .png, properties: [:])!
    try png.write(to: URL(fileURLWithPath: "\(args[2])/\(index).png"))
}
