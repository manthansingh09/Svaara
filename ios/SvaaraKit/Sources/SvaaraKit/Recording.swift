import Foundation

/// One finished recording: the WAV to upload plus the on-device quality check.
public struct Recording: Equatable, Sendable {
    public let task: ScreeningTask
    public let fileURL: URL
    public let features: VoiceQualityFeatures
    public let verdict: QualityVerdict

    /// Analyse samples on device (vDSP + Core ML) and write the upload WAV.
    public static func make(task: ScreeningTask, samples: [Float], predictor: QualityPredictor) throws -> Recording {
        let features = VoiceQualityFeatures(samples: samples, task: task)
        let verdict = predictor.evaluate(features)
        let url = FileManager.default.temporaryDirectory
            .appendingPathComponent("svaara-\(task.rawValue)-\(UUID().uuidString).wav")
        try VoiceRecorder.writeWAV(samples, to: url)
        return Recording(task: task, fileURL: url, features: features, verdict: verdict)
    }
}
