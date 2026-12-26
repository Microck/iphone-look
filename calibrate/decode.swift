// Turn ProRAW files into the pairs that fit.py reads. Needs macOS.
//
//   swiftc -O calibrate/decode.swift -o decode
//   ./decode pairs/train photo1.dng photo2.dng ...
//
// A ProRAW file holds linear light and, as its preview, the phone's own
// finished version of the same shot. That is what makes the fit possible.
import CoreImage
import Foundation

let linearSpace = CGColorSpace(name: CGColorSpace.extendedLinearSRGB)!
let displaySpace = CGColorSpace(name: CGColorSpace.sRGB)!
let context = CIContext(options: [
    .workingColorSpace: linearSpace, .workingFormat: CIFormat.RGBAh, .cacheIntermediates: false,
])

func resized(_ image: CIImage, longEdge: CGFloat) -> CIImage {
    let scale = longEdge / max(image.extent.width, image.extent.height)
    guard scale < 1 else { return image }
    let size = CGSize(
        width: (image.extent.width * scale).rounded(),
        height: (image.extent.height * scale).rounded())
    return image
        .applyingFilter("CILanczosScaleTransform", parameters: ["inputScale": scale, "inputAspectRatio": 1])
        .cropped(to: CGRect(origin: .zero, size: size))
}

guard CommandLine.arguments.count > 2 else {
    fatalError("Usage: decode <output folder> <photo.dng> ...")
}
let output = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)

for path in CommandLine.arguments.dropFirst(2) {
    let file = URL(fileURLWithPath: path)
    guard let raw = CIRAWFilter(imageURL: file), let preview = raw.previewImage else {
        fatalError("\(path) is not a RAW photo with a preview")
    }
    // Switch off everything that shapes the picture and keep the sensor's light.
    raw.boostAmount = 0
    raw.boostShadowAmount = 0
    raw.contrastAmount = 0
    raw.shadowBias = 0
    raw.extendedDynamicRangeAmount = 0
    raw.isGamutMappingEnabled = false
    raw.localToneMapAmount = 0
    raw.sharpnessAmount = 0
    raw.detailAmount = 0
    raw.luminanceNoiseReductionAmount = 0
    raw.colorNoiseReductionAmount = 0.15
    guard var light = raw.outputImage else { fatalError("Could not decode \(path)") }
    // 48 MP files decode two stops darker than 12 MP ones from the same phone.
    if max(raw.nativeSize.width, raw.nativeSize.height) > 8000 {
        light = light.applyingFilter("CIExposureAdjust", parameters: ["inputEV": 2])
    }
    let folder = output.appendingPathComponent(file.deletingPathExtension().lastPathComponent)
    try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    let photo = preview.oriented(raw.orientation)
    for (prefix, edge) in [("", 4032.0), ("small-", 1008.0)] {
        try context.writeOpenEXRRepresentation(
            of: resized(light, longEdge: edge).settingAlphaOne(in: resized(light, longEdge: edge).extent),
            to: folder.appendingPathComponent(prefix + "linear.exr"))
        try context.writePNGRepresentation(
            of: resized(photo, longEdge: edge),
            to: folder.appendingPathComponent(prefix + "preview.png"),
            format: .RGBA8, colorSpace: displaySpace)
    }
    print(folder.lastPathComponent)
}
