// Encode and verify the intro video with the system H.264 encoder (AVFoundation / VideoToolbox).
//
//   swiftc -O encode.swift -o encode        (or: swift encode.swift <args>)
//   encode encode  <frames dir> <out.mp4> [--bitrate 28000000 | --quality-pct 85] [--fps 60]
//   encode compare <frames dir> <video.mp4>            per-frame PSNR of the decoded video against the rendered PNG frames
//   encode extract <video.mp4> <out dir> <t1,t2,...>   decoded frames (PNG) at the given times in seconds
//   encode info    <video.mp4>                         dimensions, frame rate, bit rate and the colour tags
//
// Why AVFoundation and not x264: no extra tool has to be installed, the encoder is the same hardware block that
// decodes the result, and the output is a plain H.264 High-profile MP4 (yuv420p, BT.709 matrix, sRGB transfer tag,
// no B-frames, faststart) that WKWebView decodes in hardware. The encoder is not bit-reproducible across macOS
// versions; the frames (render_frames.mjs) are the reproducible source, and the manifest records the result.
import AVFoundation
import CoreGraphics
import CoreVideo
import Foundation
import ImageIO
import UniformTypeIdentifiers

func fail(_ message: String) -> Never {
    FileHandle.standardError.write((message + "\n").data(using: .utf8)!)
    exit(1)
}

func frameFiles(_ dir: String) -> [String] {
    let names = (try? FileManager.default.contentsOfDirectory(atPath: dir)) ?? []
    return names.filter { $0.hasPrefix("frame_") && $0.hasSuffix(".png") }.sorted().map { dir + "/" + $0 }
}

func loadImage(_ path: String) -> CGImage {
    guard let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil),
          let img = CGImageSourceCreateImageAtIndex(src, 0, nil) else { fail("cannot read \(path)") }
    return img
}

let srgb = CGColorSpace(name: CGColorSpace.sRGB)!

func fill(_ buffer: CVPixelBuffer, with image: CGImage) {
    CVPixelBufferLockBaseAddress(buffer, [])
    defer { CVPixelBufferUnlockBaseAddress(buffer, []) }
    guard let ctx = CGContext(
        data: CVPixelBufferGetBaseAddress(buffer), width: CVPixelBufferGetWidth(buffer),
        height: CVPixelBufferGetHeight(buffer), bitsPerComponent: 8,
        bytesPerRow: CVPixelBufferGetBytesPerRow(buffer), space: srgb,
        bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue
    ) else { fail("cannot create a context") }
    ctx.draw(image, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
}

func encode(_ dir: String, _ out: String, bitrate: Int, fps: Int, quality: Double) {
    let files = frameFiles(dir)
    if files.isEmpty { fail("no frames") }
    let first = loadImage(files[0])
    let (w, h) = (first.width, first.height)
    try? FileManager.default.removeItem(atPath: out)
    guard let writer = try? AVAssetWriter(outputURL: URL(fileURLWithPath: out), fileType: .mp4) else { fail("writer") }
    writer.shouldOptimizeForNetworkUse = true  // moov atom first (faststart)
    var settings: [String: Any] = [
        AVVideoCodecKey: AVVideoCodecType.h264,
        AVVideoWidthKey: w, AVVideoHeightKey: h,
        AVVideoColorPropertiesKey: [
            AVVideoColorPrimariesKey: AVVideoColorPrimaries_ITU_R_709_2,
            AVVideoTransferFunctionKey: kCVImageBufferTransferFunction_sRGB as String,  // IEC 61966-2-1: the page's CSS colours are sRGB
            AVVideoYCbCrMatrixKey: AVVideoYCbCrMatrix_ITU_R_709_2,
        ],
        AVVideoCompressionPropertiesKey: [
            AVVideoAverageBitRateKey: bitrate,
            AVVideoProfileLevelKey: AVVideoProfileLevelH264HighAutoLevel,
            AVVideoMaxKeyFrameIntervalKey: 30,
            AVVideoAllowFrameReorderingKey: false,
            AVVideoExpectedSourceFrameRateKey: fps,
            AVVideoH264EntropyModeKey: AVVideoH264EntropyModeCABAC,
        ],
    ]
    if quality >= 0 {  // constant-quality mode (no bit-rate target) when asked for
        var props = settings[AVVideoCompressionPropertiesKey] as! [String: Any]
        props.removeValue(forKey: AVVideoAverageBitRateKey)
        props[AVVideoQualityKey] = quality
        settings[AVVideoCompressionPropertiesKey] = props
    }
    let input = AVAssetWriterInput(mediaType: .video, outputSettings: settings)
    input.expectsMediaDataInRealTime = false
    let adaptor = AVAssetWriterInputPixelBufferAdaptor(
        assetWriterInput: input,
        sourcePixelBufferAttributes: [
            kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA,
            kCVPixelBufferWidthKey as String: w, kCVPixelBufferHeightKey as String: h,
        ])
    writer.add(input)
    guard writer.startWriting() else { fail("startWriting: \(String(describing: writer.error))") }
    writer.startSession(atSourceTime: .zero)
    let timescale: Int32 = Int32(fps) * 10
    for (i, path) in files.enumerated() {
        while !input.isReadyForMoreMediaData { Thread.sleep(forTimeInterval: 0.002) }
        var buffer: CVPixelBuffer?
        CVPixelBufferPoolCreatePixelBuffer(nil, adaptor.pixelBufferPool!, &buffer)
        guard let buf = buffer else { fail("pixel buffer") }
        fill(buf, with: loadImage(path))
        // tag the pixels as sRGB-transfer BT.709-primaries so players colour-manage them like the page's CSS colours
        CVBufferSetAttachment(buf, kCVImageBufferColorPrimariesKey, kCVImageBufferColorPrimaries_ITU_R_709_2, .shouldPropagate)
        CVBufferSetAttachment(buf, kCVImageBufferTransferFunctionKey, kCVImageBufferTransferFunction_sRGB, .shouldPropagate)
        CVBufferSetAttachment(buf, kCVImageBufferYCbCrMatrixKey, kCVImageBufferYCbCrMatrix_ITU_R_709_2, .shouldPropagate)
        let t = CMTime(value: CMTimeValue(i * 10), timescale: timescale)
        if !adaptor.append(buf, withPresentationTime: t) { fail("append \(i): \(String(describing: writer.error))") }
    }
    input.markAsFinished()
    let done = DispatchSemaphore(value: 0)
    writer.finishWriting { done.signal() }
    done.wait()
    if writer.status != .completed { fail("finish: \(String(describing: writer.error))") }
    print("encoded \(files.count) frames \(w)x\(h) at \(fps) fps, target bitrate \(bitrate)")
}

func reader(_ video: String) -> (AVAssetReader, AVAssetReaderTrackOutput) {
    let asset = AVURLAsset(url: URL(fileURLWithPath: video))
    guard let track = asset.tracks(withMediaType: .video).first,
          let r = try? AVAssetReader(asset: asset) else { fail("cannot open \(video)") }
    let out = AVAssetReaderTrackOutput(
        track: track, outputSettings: [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA])
    r.add(out)
    guard r.startReading() else { fail("startReading") }
    return (r, out)
}

func pixels(_ buffer: CVPixelBuffer) -> [UInt8] {
    CVPixelBufferLockBaseAddress(buffer, .readOnly)
    defer { CVPixelBufferUnlockBaseAddress(buffer, .readOnly) }
    let w = CVPixelBufferGetWidth(buffer), h = CVPixelBufferGetHeight(buffer)
    let bpr = CVPixelBufferGetBytesPerRow(buffer)
    let base = CVPixelBufferGetBaseAddress(buffer)!.assumingMemoryBound(to: UInt8.self)
    var out = [UInt8](repeating: 0, count: w * h * 4)
    for y in 0..<h { memcpy(&out[y * w * 4], base + y * bpr, w * 4) }
    return out
}

func refPixels(_ path: String, _ w: Int, _ h: Int) -> [UInt8] {
    var data = [UInt8](repeating: 0, count: w * h * 4)
    let ctx = CGContext(
        data: &data, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4, space: srgb,
        bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue)!
    let img = loadImage(path)
    ctx.draw(img, in: CGRect(x: 0, y: 0, width: w, height: h))
    return data
}

func compare(_ dir: String, _ video: String) {
    let files = frameFiles(dir)
    let (_, out) = reader(video)
    var i = 0
    var worst = 1e9, sum = 0.0, maxdiff = 0
    var lumaShift = 0.0
    while let sample = out.copyNextSampleBuffer(), let buf = CMSampleBufferGetImageBuffer(sample) {
        if i >= files.count { break }
        let a = pixels(buf)
        let b = refPixels(files[i], CVPixelBufferGetWidth(buf), CVPixelBufferGetHeight(buf))
        var se = 0.0, md = 0, ma = 0.0, mb = 0.0
        var k = 0
        while k < a.count {
            for c in 0..<3 {
                let d = Int(a[k + c]) - Int(b[k + c])
                se += Double(d * d)
                md = max(md, abs(d))
                ma += Double(a[k + c]); mb += Double(b[k + c])
            }
            k += 4
        }
        let n = Double(a.count / 4 * 3)
        let psnr = se == 0 ? 99.0 : 10 * log10(255 * 255 / (se / n))
        worst = min(worst, psnr); sum += psnr; maxdiff = max(maxdiff, md); lumaShift += (ma - mb) / n
        i += 1
    }
    print("{\"frames_decoded\": \(i), \"frames_reference\": \(files.count), \"psnr_mean_db\": \(String(format: "%.2f", sum / Double(max(i, 1)))), \"psnr_min_db\": \(String(format: "%.2f", worst)), \"max_channel_diff\": \(maxdiff), \"mean_signed_diff\": \(String(format: "%.3f", lumaShift / Double(max(i, 1))))}")
}

func extract(_ video: String, _ outDir: String, _ times: [Double]) {
    try? FileManager.default.createDirectory(atPath: outDir, withIntermediateDirectories: true)
    let (_, out) = reader(video)
    var i = 0
    let wanted = times.map { Int(($0 * 60).rounded()) }
    while let sample = out.copyNextSampleBuffer(), let buf = CMSampleBufferGetImageBuffer(sample) {
        if let idx = wanted.firstIndex(of: i) {
            var p = pixels(buf)
            let w = CVPixelBufferGetWidth(buf), h = CVPixelBufferGetHeight(buf)
            let ctx = CGContext(data: &p, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4, space: srgb,
                                bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue)!
            let image = ctx.makeImage()!
            let url = URL(fileURLWithPath: outDir + String(format: "/v_%.3f.png", times[idx]))
            let dest = CGImageDestinationCreateWithURL(url as CFURL, UTType.png.identifier as CFString, 1, nil)!
            CGImageDestinationAddImage(dest, image, nil)
            CGImageDestinationFinalize(dest)
        }
        i += 1
    }
    print("decoded \(i) frames")
}

func info(_ video: String) {
    let asset = AVURLAsset(url: URL(fileURLWithPath: video))
    guard let track = asset.tracks(withMediaType: .video).first else { fail("no video track") }
    for d in track.formatDescriptions {
        let fd = d as! CMFormatDescription
        let ext = CMFormatDescriptionGetExtensions(fd) as? [String: Any] ?? [:]
        let keys = ["FullRangeVideo", "CVImageBufferColorPrimaries", "CVImageBufferTransferFunction", "CVImageBufferYCbCrMatrix", "BitsPerComponent", "ChromaLocationTopField"]
        var parts: [String] = ["codec=\(CMFormatDescriptionGetMediaSubType(fd))"]
        for k in keys { if let v = ext[k] { parts.append("\(k)=\(v)") } }
        let dim = CMVideoFormatDescriptionGetDimensions(fd)
        print("dimensions=\(dim.width)x\(dim.height) fps=\(track.nominalFrameRate) duration=\(asset.duration.seconds)s dataRate=\(Int(track.estimatedDataRate)) " + parts.joined(separator: " "))
    }
}

let a = CommandLine.arguments
if a.count < 3 { fail("usage: encode (encode|compare|extract|info) ...") }
func opt(_ name: String, _ def: Int) -> Int {
    if let i = a.firstIndex(of: name), i + 1 < a.count, let v = Int(a[i + 1]) { return v }
    return def
}
switch a[1] {
case "encode": encode(a[2], a[3], bitrate: opt("--bitrate", 28_000_000), fps: opt("--fps", 60), quality: Double(opt("--quality-pct", -1)) / 100.0)
case "compare": compare(a[2], a[3])
case "info": info(a[2])
case "extract": extract(a[2], a[3], (a.count > 4 ? a[4] : "").split(separator: ",").compactMap { Double($0) })
default: fail("unknown command")
}
