import Foundation

/// The two recordings in a Svaara voice check.
public enum ScreeningTask: String, CaseIterable, Codable, Sendable, Identifiable {
    /// Sustained "aaa" for a few seconds. Feeds jitter, shimmer, HNR and CPPS.
    case vowel
    /// Reading a short passage aloud. Feeds speech rate, pauses and intonation.
    case speech

    public var id: String { rawValue }

    /// Shortest recording the server accepts (svaara/analysis/quality.py).
    public var minimumSeconds: Double { self == .vowel ? 2.0 : 6.0 }

    /// The recorder stops by itself at this length.
    public var maximumSeconds: Double { self == .vowel ? 6.0 : 40.0 }

    /// Name of the multipart form field the API expects.
    var formField: String { rawValue }
}
