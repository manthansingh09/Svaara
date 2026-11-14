import Accelerate
import AVFoundation
import Foundation

/// Captures 16 kHz mono Float32 audio from the built-in microphone with
/// AVAudioEngine and publishes a live level and elapsed time for the UI.
///
/// Why these settings:
/// * `.measurement` mode turns off iOS voice processing (automatic gain,
///   noise suppression, echo cancellation). Those would change jitter,
///   shimmer and HNR, which are the very things Svaara measures.
/// * The built-in mic is preferred: Bluetooth headset mics are narrow-band
///   (8 or 16 kHz codecs) and distort voice measures.
/// * The hardware format (usually 48 kHz) is converted to 16 kHz with
///   AVAudioConverter, which is what the server analyses.
@MainActor
public final class VoiceRecorder: ObservableObject {
    public enum State: Equatable { case idle, recording, finished }

    public enum RecorderError: LocalizedError {
        case permissionDenied, noMicrophone
        public var errorDescription: String? {
            switch self {
            case .permissionDenied: return "Microphone access is off. You can turn it on in Settings."
            case .noMicrophone: return "No microphone is available."
            }
        }
    }

    @Published public private(set) var state: State = .idle
    /// 0...1, for a level meter (roughly -60 dBFS ... 0 dBFS).
    @Published public private(set) var level: Float = 0
    @Published public private(set) var elapsed: TimeInterval = 0

    /// The finished recording at 16 kHz (valid once `state == .finished`).
    public private(set) var samples: [Float] = []

    nonisolated public static let sampleRate: Double = 16_000

    private let engine = AVAudioEngine()
    private let sink = SampleSink()
    private var ticker: Timer?
    private var maxDuration: TimeInterval = 40
    private var interruptionObserver: ObserverToken?
    private let targetFormat = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: VoiceRecorder.sampleRate,
                                             channels: 1, interleaved: false)!

    public init() {
        #if os(iOS)
        interruptionObserver = ObserverToken(NotificationCenter.default.addObserver(
            forName: AVAudioSession.interruptionNotification, object: nil, queue: .main
        ) { [weak self] _ in
            Task { @MainActor in self?.stop() }   // a phone call ends the recording cleanly
        })
        #endif
    }

    /// Ask for microphone permission. Call before the first recording.
    public static func requestPermission() async -> Bool {
        #if os(iOS)
        if #available(iOS 17.0, *) {
            return await AVAudioApplication.requestRecordPermission()
        }
        return await withCheckedContinuation { continuation in
            AVAudioSession.sharedInstance().requestRecordPermission { continuation.resume(returning: $0) }
        }
        #else
        return await AVCaptureDevice.requestAccess(for: .audio)
        #endif
    }

    /// Start recording. Stops by itself after `maxDuration` seconds.
    public func start(maxDuration: TimeInterval) throws {
        guard state != .recording else { return }
        #if os(iOS)
        let session = AVAudioSession.sharedInstance()
        try session.setCategory(.record, mode: .measurement, options: [])
        if let builtIn = session.availableInputs?.first(where: { $0.portType == .builtInMic }) {
            try session.setPreferredInput(builtIn)
        }
        try session.setActive(true)
        #endif

        let input = engine.inputNode
        let hardwareFormat = input.outputFormat(forBus: 0)
        guard hardwareFormat.sampleRate > 0, hardwareFormat.channelCount > 0,
              let converter = AVAudioConverter(from: hardwareFormat, to: targetFormat) else {
            throw RecorderError.noMicrophone
        }

        sink.reset()
        samples = []
        elapsed = 0
        level = 0
        self.maxDuration = maxDuration
        input.installTap(onBus: 0, bufferSize: 2048, format: hardwareFormat,
                         block: Self.makeTap(converter: converter, target: targetFormat, sink: sink))
        engine.prepare()
        try engine.start()
        state = .recording

        ticker = Timer.scheduledTimer(withTimeInterval: 1.0 / 20, repeats: true) { [weak self] _ in
            Task { @MainActor in self?.tick() }
        }
    }

    /// Stop recording and keep the samples.
    public func stop() {
        guard state == .recording else { return }
        ticker?.invalidate()
        ticker = nil
        engine.inputNode.removeTap(onBus: 0)
        engine.stop()
        #if os(iOS)
        try? AVAudioSession.sharedInstance().setActive(false, options: .notifyOthersOnDeactivation)
        #endif
        samples = sink.snapshot()
        elapsed = Double(samples.count) / Self.sampleRate
        level = 0
        state = .finished
    }

    /// Discard the recording and return to idle.
    public func reset() {
        if state == .recording { stop() }
        samples = []
        elapsed = 0
        state = .idle
    }

    private func tick() {
        let (count, rms) = sink.status()
        elapsed = Double(count) / Self.sampleRate
        let db = 20 * log10(max(rms, 1e-6))
        level = max(0, min(1, (db + 60) / 60))
        if elapsed >= maxDuration { stop() }
    }

    /// Built outside the main actor: the tap runs on the real-time audio thread.
    nonisolated private static func makeTap(converter: AVAudioConverter, target: AVAudioFormat,
                                            sink: SampleSink) -> AVAudioNodeTapBlock {
        return { buffer, _ in
            let ratio = target.sampleRate / buffer.format.sampleRate
            let capacity = AVAudioFrameCount((Double(buffer.frameLength) * ratio).rounded(.up)) + 32
            guard let out = AVAudioPCMBuffer(pcmFormat: target, frameCapacity: capacity) else { return }
            var supplied = false
            var error: NSError?
            converter.convert(to: out, error: &error) { _, status in
                if supplied {
                    status.pointee = .noDataNow
                    return nil
                }
                supplied = true
                status.pointee = .haveData
                return buffer
            }
            guard error == nil, let channel = out.floatChannelData, out.frameLength > 0 else { return }
            sink.append(UnsafeBufferPointer(start: channel[0], count: Int(out.frameLength)))
        }
    }

    /// Write samples as a 16 kHz mono 16-bit PCM WAV (lossless, about 32 KB/s), the upload format.
    nonisolated public static func writeWAV(_ samples: [Float], to url: URL) throws {
        guard !samples.isEmpty else { throw RecorderError.noMicrophone }
        let settings: [String: Any] = [
            AVFormatIDKey: kAudioFormatLinearPCM,
            AVSampleRateKey: sampleRate,
            AVNumberOfChannelsKey: 1,
            AVLinearPCMBitDepthKey: 16,
            AVLinearPCMIsFloatKey: false,
            AVLinearPCMIsBigEndianKey: false,
        ]
        let file = try AVAudioFile(forWriting: url, settings: settings, commonFormat: .pcmFormatFloat32, interleaved: false)
        guard let format = AVAudioFormat(commonFormat: .pcmFormatFloat32, sampleRate: sampleRate, channels: 1, interleaved: false),
              let buffer = AVAudioPCMBuffer(pcmFormat: format, frameCapacity: AVAudioFrameCount(max(samples.count, 1))) else {
            throw RecorderError.noMicrophone
        }
        buffer.frameLength = AVAudioFrameCount(samples.count)
        var clipped = samples
        var lo: Float = -1, hi: Float = 1
        vDSP_vclip(samples, 1, &lo, &hi, &clipped, 1, vDSP_Length(samples.count))
        clipped.withUnsafeBufferPointer { src in
            buffer.floatChannelData![0].update(from: src.baseAddress!, count: samples.count)
        }
        try file.write(from: buffer)
    }
}

/// Removes a NotificationCenter observer when released.
final class ObserverToken {
    private let token: NSObjectProtocol
    init(_ token: NSObjectProtocol) { self.token = token }
    deinit { NotificationCenter.default.removeObserver(token) }
}

/// Thread-safe sample accumulator shared between the audio thread and the UI.
final class SampleSink: @unchecked Sendable {
    private let lock = NSLock()
    private var storage: [Float] = []
    private var lastRMS: Float = 0

    func reset() {
        lock.lock(); defer { lock.unlock() }
        storage.removeAll(keepingCapacity: true)
        storage.reserveCapacity(16_000 * 45)
        lastRMS = 0
    }

    func append(_ chunk: UnsafeBufferPointer<Float>) {
        var rms: Float = 0
        vDSP_rmsqv(chunk.baseAddress!, 1, &rms, vDSP_Length(chunk.count))
        lock.lock(); defer { lock.unlock() }
        storage.append(contentsOf: chunk)
        lastRMS = rms
    }

    func status() -> (count: Int, rms: Float) {
        lock.lock(); defer { lock.unlock() }
        return (storage.count, lastRMS)
    }

    func snapshot() -> [Float] {
        lock.lock(); defer { lock.unlock() }
        return storage
    }
}
