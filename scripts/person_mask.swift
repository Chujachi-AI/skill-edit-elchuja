// Máscara de persona con Apple Vision (macOS 12+). Blanco = persona.
// Compilar una vez:  swiftc -O person_mask.swift -o person_mask
// Uso:               ./person_mask in1.png out1.png [in2.png out2.png ...]
import Foundation
import Vision
import CoreImage
import ImageIO

let args = Array(CommandLine.arguments.dropFirst())
if args.count < 2 || args.count % 2 != 0 {
    fputs("uso: person_mask in.png out.png [in2.png out2.png ...]\n", stderr)
    exit(2)
}
let ctx = CIContext()
let gray = CGColorSpaceCreateDeviceGray()
let req = VNGeneratePersonSegmentationRequest()
req.qualityLevel = .accurate
req.outputPixelFormat = kCVPixelFormatType_OneComponent8

var i = 0
while i < args.count {
    let inURL = URL(fileURLWithPath: args[i])
    let outURL = URL(fileURLWithPath: args[i + 1])
    i += 2
    guard let src = CGImageSourceCreateWithURL(inURL as CFURL, nil),
          let cg = CGImageSourceCreateImageAtIndex(src, 0, nil) else {
        fputs("no pude leer \(inURL.path)\n", stderr); exit(1)
    }
    let handler = VNImageRequestHandler(cgImage: cg, options: [:])
    do { try handler.perform([req]) } catch { fputs("vision: \(error)\n", stderr); exit(1) }
    guard let pb = req.results?.first?.pixelBuffer else { fputs("vision: sin resultado\n", stderr); exit(1) }
    do {
        try ctx.writePNGRepresentation(of: CIImage(cvPixelBuffer: pb), to: outURL, format: .L8, colorSpace: gray)
    } catch { fputs("no pude escribir \(outURL.path): \(error)\n", stderr); exit(1) }
}
