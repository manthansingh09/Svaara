import Foundation

// MARK: - Request

/// PHQ-2 / GAD-2 answers (0 = not at all ... 3 = nearly every day) and symptom ids.
/// Send both items of an instrument or neither.
public struct Questionnaire: Codable, Equatable, Sendable {
    public var phq1: Int?
    public var phq2: Int?
    public var gad1: Int?
    public var gad2: Int?
    /// ids from /static/questionnaire.json: fatigue, dizziness, pallor, breathless, cough, wheeze, hoarse, sleep
    public var symptoms: [String]?

    public init(phq1: Int? = nil, phq2: Int? = nil, gad1: Int? = nil, gad2: Int? = nil, symptoms: [String]? = nil) {
        self.phq1 = phq1; self.phq2 = phq2; self.gad1 = gad1; self.gad2 = gad2; self.symptoms = symptoms
    }
}

// MARK: - Response

public struct LocalizedText: Codable, Equatable, Sendable {
    public let en: String
    public let hi: String

    public func text(for language: String) -> String { language == "hi" ? hi : en }
}

public struct TaskQuality: Codable, Equatable, Sendable {
    public let status: String          // good | warn | reject
    public let issues: [String]
}

/// What the patient sees. Clinical scores are only shown in the doctor portal.
public struct ScreeningResult: Codable, Equatable, Sendable {
    public enum Level: String, Codable, Sendable {
        case low, moderate, high
        case insufficientData = "insufficient_data"
    }

    public let screeningId: String
    public let overallLevel: Level
    public let message: LocalizedText
    public let supportLine: LocalizedText?
    public let recordingQuality: [String: TaskQuality]
    public let retryNeeded: Bool
    public let disclaimer: String
}

public enum SvaaraError: LocalizedError, Equatable {
    case unknownPatientCode, rateLimited, offline
    case server(Int, String)

    public var errorDescription: String? {
        switch self {
        case .unknownPatientCode: return "That patient code was not recognised. Please check it with your clinic."
        case .rateLimited: return "Too many checks in a short time. Please try again later."
        case .offline: return "Could not reach the Svaara server. Check your internet connection."
        case let .server(code, message): return "Server error \(code): \(message)"
        }
    }
}

// MARK: - Client

/// The whole integration is one call: `POST /api/v1/screenings`.
public struct SvaaraClient: Sendable {
    public let baseURL: URL            // e.g. https://svaara.yourclinic.in
    public let patientCode: String     // e.g. SV-7K3P9Q, given by the clinic
    public var session: URLSession = .shared

    public init(baseURL: URL, patientCode: String) {
        self.baseURL = baseURL
        self.patientCode = patientCode.trimmingCharacters(in: .whitespaces).uppercased()
    }

    /// Patient codes look like SV-7K3P9Q.
    public static func isValidCode(_ code: String) -> Bool {
        code.trimmingCharacters(in: .whitespaces).uppercased()
            .range(of: #"^SV-[A-Z0-9]{6}$"#, options: .regularExpression) != nil
    }

    /// Upload a voice check. Either recording may be nil, but not both.
    /// Collect explicit consent in your UI before calling: this sends `consent=true`.
    public func submit(recordings: [ScreeningTask: URL], questionnaire: Questionnaire? = nil) async throws -> ScreeningResult {
        let boundary = "svaara-\(UUID().uuidString)"
        var body = Data()
        func field(_ name: String, _ value: String) {
            body.append(Data("--\(boundary)\r\nContent-Disposition: form-data; name=\"\(name)\"\r\n\r\n\(value)\r\n".utf8))
        }
        field("consent", "true")
        field("source", "ios")
        if let questionnaire, let json = try? JSONEncoder().encode(questionnaire) {
            field("questionnaire", String(decoding: json, as: UTF8.self))
        }
        for task in ScreeningTask.allCases {
            guard let url = recordings[task] else { continue }
            body.append(Data(("--\(boundary)\r\nContent-Disposition: form-data; name=\"\(task.formField)\"; "
                              + "filename=\"\(task.formField).wav\"\r\nContent-Type: audio/wav\r\n\r\n").utf8))
            body.append(try Data(contentsOf: url))
            body.append(Data("\r\n".utf8))
        }
        body.append(Data("--\(boundary)--\r\n".utf8))

        var request = URLRequest(url: baseURL.appendingPathComponent("api/v1/screenings"))
        request.httpMethod = "POST"
        request.timeoutInterval = 90
        request.setValue("multipart/form-data; boundary=\(boundary)", forHTTPHeaderField: "Content-Type")
        request.setValue(patientCode, forHTTPHeaderField: "X-Patient-Code")

        let data: Data
        let response: URLResponse
        do {
            (data, response) = try await session.upload(for: request, from: body)
        } catch let error as URLError where [.notConnectedToInternet, .cannotConnectToHost, .timedOut,
                                              .networkConnectionLost, .cannotFindHost].contains(error.code) {
            throw SvaaraError.offline
        }
        let status = (response as? HTTPURLResponse)?.statusCode ?? 0
        switch status {
        case 201:
            let decoder = JSONDecoder()
            decoder.keyDecodingStrategy = .convertFromSnakeCase
            return try decoder.decode(ScreeningResult.self, from: data)
        case 401: throw SvaaraError.unknownPatientCode
        case 429: throw SvaaraError.rateLimited
        default:
            let detail = (try? JSONSerialization.jsonObject(with: data) as? [String: Any])?["detail"] as? String
            throw SvaaraError.server(status, detail ?? "Unexpected response")
        }
    }
}
