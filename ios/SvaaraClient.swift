// SvaaraClient.swift — drop-in iOS client for the Svaara screening API.
//
// Requirements: iOS 15+, Swift 5.7+. No third-party dependencies.
// Info.plist: add NSMicrophoneUsageDescription, e.g.
//   "Svaara records a short voice sample to screen for early health changes."
//
// The whole integration is ONE network call: POST /api/v1/screenings.
// Voice is recorded on-device as 16 kHz mono 16-bit WAV (lossless, ~32 KB/s),
// which the server analyses identically on every device.
//
// NOTE: written against the API in this repository; compile and test it in
// Xcode before shipping (it was not compiled in the environment that produced it).

import AVFoundation
import Foundation

// MARK: - Recording

/// Records one screening task to a temporary 16 kHz mono WAV file.
@MainActor
public final class SvaaraRecorder: NSObject, AVAudioRecorderDelegate {
    public enum Task { case vowel, speech }   // vowel: say "aaa" ~5 s · speech: read passage 10–40 s

    private var recorder: AVAudioRecorder?
    public private(set) var fileURL: URL?

    /// Ask for microphone permission. Call before the first recording.
    public static func requestPermission() async -> Bool {
        if #available(iOS 17.0, *) {
            return await AVAudioApplication.requestRecordPermission()
        } else {
            return await withCheckedContinuation { cont in
                AVAudioSession.sharedInstance().requestRecordPermission { cont.resume(returning: $0) }
            }
        }
    }

    public func start(task: Task) throws {
        let session = AVAudioSession.sharedInstance()
        // .measurement disables iOS voice processing (AGC / noise suppression),
        // which would otherwise alter jitter, shimmer and HNR.
        // built-in microphone only: Bluetooth headset mics are narrow-band and distort voice measures
        try session.setCategory(.playAndRecord, mode: .measurement, options: [.defaultToSpeaker])
        try session.setActive(true)

        let url = FileManager.default.temporaryDirectory
            .appendingPathComponent("svaara-\(task == .vowel ? "vowel" : "speech")-\(UUID().uuidString).wav")
        let settings: [String: Any] = [
            AVFormatIDKey: Int(kAudioFormatLinearPCM),
            AVSampleRateKey: 16_000,
            AVNumberOfChannelsKey: 1,
            AVLinearPCMBitDepthKey: 16,
            AVLinearPCMIsFloatKey: false,
            AVLinearPCMIsBigEndianKey: false,
        ]
        let rec = try AVAudioRecorder(url: url, settings: settings)
        rec.delegate = self
        rec.isMeteringEnabled = true
        let maxSeconds: TimeInterval = task == .vowel ? 6 : 40
        guard rec.record(forDuration: maxSeconds) else { throw SvaaraError.recordingFailed }
        recorder = rec
        fileURL = url
    }

    /// Current input level 0…1 for a level meter (call ~10×/s).
    public func level() -> Float {
        guard let r = recorder, r.isRecording else { return 0 }
        r.updateMeters()
        return max(0, min(1, pow(10, r.averagePower(forChannel: 0) / 20) * 1.6))
    }

    public var elapsed: TimeInterval { recorder?.currentTime ?? 0 }

    @discardableResult
    public func stop() -> URL? {
        recorder?.stop()
        recorder = nil
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
        return fileURL
    }
}

// MARK: - API models

public struct SvaaraQuestionnaire: Encodable {
    // PHQ-2 / GAD-2 answers: 0 = not at all … 3 = nearly every day. Send both items of an instrument or neither.
    public var phq1: Int?, phq2: Int?, gad1: Int?, gad2: Int?
    // ids from /static/questionnaire.json: fatigue, dizziness, pallor, breathless, cough, wheeze, hoarse, sleep
    public var symptoms: [String]?
    public init(phq1: Int? = nil, phq2: Int? = nil, gad1: Int? = nil, gad2: Int? = nil, symptoms: [String]? = nil) {
        self.phq1 = phq1; self.phq2 = phq2; self.gad1 = gad1; self.gad2 = gad2; self.symptoms = symptoms
    }
}

public struct SvaaraLocalized: Decodable { public let en: String; public let hi: String }

public struct SvaaraTaskQuality: Decodable {
    public let status: String          // good | warn | reject
    public let issues: [String]
}

/// What the patient sees. Clinical scores are only visible in the doctor portal.
public struct SvaaraResult: Decodable {
    public let screeningId: String
    public let overallLevel: String    // low | moderate | high | insufficient_data
    public let message: SvaaraLocalized
    public let supportLine: SvaaraLocalized?
    public let recordingQuality: [String: SvaaraTaskQuality]
    public let retryNeeded: Bool
    public let disclaimer: String
}

public enum SvaaraError: LocalizedError {
    case recordingFailed, unknownPatientCode, rateLimited
    case server(Int, String)

    public var errorDescription: String? {
        switch self {
        case .recordingFailed: return "Could not start recording."
        case .unknownPatientCode: return "That patient code was not recognised."
        case .rateLimited: return "Too many checks in a short time. Please try again later."
        case let .server(code, msg): return "Server error \(code): \(msg)"
        }
    }
}

// MARK: - API client

public struct SvaaraClient {
    public let baseURL: URL            // e.g. https://svaara.yourclinic.in
    public let patientCode: String     // e.g. SV-7K3P9Q (given by the clinic)
    public var session: URLSession = .shared

    public init(baseURL: URL, patientCode: String) {
        self.baseURL = baseURL
        self.patientCode = patientCode.uppercased()
    }

    /// Upload a screening session. Either recording may be nil, but not both.
    public func submit(vowel: URL?, speech: URL?, questionnaire: SvaaraQuestionnaire? = nil) async throws -> SvaaraResult {
        let boundary = "svaara-\(UUID().uuidString)"
        var body = Data()
        func field(_ name: String, _ value: String) {
            body.append("--\(boundary)\r\nContent-Disposition: form-data; name=\"\(name)\"\r\n\r\n\(value)\r\n".data(using: .utf8)!)
        }
        func file(_ name: String, _ url: URL) throws {
            body.append(("--\(boundary)\r\nContent-Disposition: form-data; name=\"\(name)\"; filename=\"\(name).wav\"\r\n"
                         + "Content-Type: audio/wav\r\n\r\n").data(using: .utf8)!)
            body.append(try Data(contentsOf: url))
            body.append("\r\n".data(using: .utf8)!)
        }
        field("consent", "true")       // collect explicit consent in your UI before calling
        field("source", "ios")
        if let q = questionnaire, let json = try? String(data: JSONEncoder().encode(q), encoding: .utf8) {
            field("questionnaire", json)
        }
        if let v = vowel { try file("vowel", v) }
        if let s = speech { try file("speech", s) }
        body.append("--\(boundary)--\r\n".data(using: .utf8)!)

        var req = URLRequest(url: baseURL.appendingPathComponent("api/v1/screenings"))
        req.httpMethod = "POST"
        req.timeoutInterval = 90
        req.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        req.setValue(patientCode, forHTTPHeaderField: "X-Patient-Code")

        let (data, response) = try await session.upload(for: req, from: body)
        let status = (response as? HTTPURLResponse)?.statusCode ?? 0
        switch status {
        case 201:
            let dec = JSONDecoder()
            dec.keyDecodingStrategy = .convertFromSnakeCase
            return try dec.decode(SvaaraResult.self, from: data)
        case 401: throw SvaaraError.unknownPatientCode
        case 429: throw SvaaraError.rateLimited
        default:
            let detail = (try? JSONSerialization.jsonObject(with: data) as? [String: Any])?["detail"] as? String
            throw SvaaraError.server(status, detail ?? "Unexpected response")
        }
    }
}

// MARK: - Example (SwiftUI-agnostic)
//
// let rec = SvaaraRecorder()
// guard await SvaaraRecorder.requestPermission() else { return }
// try rec.start(task: .vowel)        // stops itself after 6 s; or call rec.stop()
// ... wait ...
// let vowelURL = rec.stop()
// try rec.start(task: .speech)       // show the reading passage on screen
// ... user taps stop ...
// let speechURL = rec.stop()
// let client = SvaaraClient(baseURL: URL(string: "https://svaara.yourclinic.in")!, patientCode: "SV-7K3P9Q")
// let result = try await client.submit(vowel: vowelURL, speech: speechURL,
//                                      questionnaire: .init(phq1: 0, phq2: 1, gad1: 0, gad2: 0, symptoms: ["fatigue"]))
// if result.retryNeeded { /* show result.recordingQuality issues and record again */ }
// else { show(result.message.en) ; if let s = result.supportLine { show(s.en) } }
