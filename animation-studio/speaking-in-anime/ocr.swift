import CoreGraphics
import Foundation
import Vision

let width = 960, height = 73, count = width * height * 4
let input = FileHandle.standardInput
let colors = CGColorSpace(name: CGColorSpace.sRGB)!
let bitmap = CGBitmapInfo(rawValue: CGImageAlphaInfo.noneSkipLast.rawValue)
let request = VNRecognizeTextRequest()
request.recognitionLevel = .fast
request.usesLanguageCorrection = true
request.recognitionLanguages = ["en-US"]
request.minimumTextHeight = 0.08
var index = 0
while let start = try input.read(upToCount: count), !start.isEmpty {
    var data = start
    while data.count < count, let next = try input.read(upToCount: count - data.count), !next.isEmpty {
        data.append(next)
    }
    if data.count != count { break }
    autoreleasepool {
        let provider = CGDataProvider(data: data as CFData)!
        let image = CGImage(width: width, height: height, bitsPerComponent: 8, bitsPerPixel: 32,
                            bytesPerRow: width * 4, space: colors, bitmapInfo: bitmap, provider: provider,
                            decode: nil, shouldInterpolate: false, intent: .defaultIntent)!
        try? VNImageRequestHandler(cgImage: image).perform([request])
        for observation in request.results ?? [] {
            guard let text = observation.topCandidates(1).first?.string else { continue }
            let box = observation.boundingBox
            let x = Int(box.minX * 1280)
            let y = Int((1 - box.maxY) * 98 + 558)
            let w = Int(box.width * 1280)
            let h = Int(box.height * 98)
            if y >= 571 && y+h<=636 && (250...1010).contains(x+w/2) {
                print("\(index)\t\(x)\t\(y)\t\(w)\t\(h)\t\(text)")
            }
        }
    }
    index += 1
}
