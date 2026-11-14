// swift-tools-version:5.9
// SvaaraKit: everything an iOS app needs to run a Svaara voice check.
//
//   VoiceRecorder          AVFoundation   16 kHz mono capture from the built-in mic (.measurement mode)
//   VoiceQualityFeatures   Accelerate     on-device level, noise, clipping and voicing (vDSP)
//   QualityPredictor       Core ML        "will the server accept this recording?" before upload
//   SvaaraClient           Foundation     the single API call: POST /api/v1/screenings
//
// The demo app in ../SvaaraApp builds its SwiftUI interface on top of this package.
import PackageDescription

let package = Package(
    name: "SvaaraKit",
    platforms: [.iOS(.v16), .macOS(.v13)],
    products: [
        .library(name: "SvaaraKit", targets: ["SvaaraKit"]),
    ],
    targets: [
        .target(name: "SvaaraKit"),
        .testTarget(
            name: "SvaaraKitTests",
            dependencies: ["SvaaraKit"],
            resources: [.copy("Fixtures")]
        ),
    ]
)
