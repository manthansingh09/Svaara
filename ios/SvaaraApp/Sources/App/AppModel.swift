import Foundation
import SvaaraKit
import SwiftUI

/// State for one voice check, from patient code to result.
@MainActor
final class AppModel: ObservableObject {
    enum Step: Equatable {
        case welcome, consent, record(ScreeningTask), questions, uploading, result

        var index: Int {
            switch self {
            case .welcome: return 0
            case .consent: return 1
            case .record(.vowel): return 2
            case .record(.speech): return 3
            case .questions, .uploading, .result: return 4
            }
        }
    }

    static let stepCount = 5

    @Published var step: Step = .welcome
    @Published var patientCode: String
    @Published var rememberCode: Bool
    @Published var language: Strings.Language {
        didSet { defaults.set(language.rawValue, forKey: Keys.language) }
    }
    @Published var serverURL: String {
        didSet { defaults.set(serverURL, forKey: Keys.server) }
    }
    @Published var consentGiven = false
    @Published private(set) var recordings: [ScreeningTask: Recording] = [:]
    @Published var answers: [String: Int] = [:]
    @Published var symptoms: Set<String> = []
    @Published private(set) var result: ScreeningResult?
    @Published var errorMessage: String?

    let predictor = QualityPredictor()
    private let defaults: UserDefaults

    private enum Keys {
        static let code = "svaara.patientCode"
        static let language = "svaara.language"
        static let server = "svaara.serverURL"
    }

    init(defaults: UserDefaults = .standard) {
        self.defaults = defaults
        let saved = defaults.string(forKey: Keys.code)
        patientCode = saved ?? ""
        rememberCode = saved != nil
        language = Strings.Language(rawValue: defaults.string(forKey: Keys.language) ?? "") ?? .en
        // Simulator default: the dev server from `docker compose up` or `uvicorn` on this Mac.
        serverURL = defaults.string(forKey: Keys.server) ?? "http://localhost:8000"
    }

    var strings: Strings { Strings(language: language) }
    var codeIsValid: Bool { SvaaraClient.isValidCode(patientCode) }

    // MARK: navigation

    func goToConsent() {
        guard codeIsValid else { return }
        patientCode = patientCode.trimmingCharacters(in: .whitespaces).uppercased()
        if rememberCode { defaults.set(patientCode, forKey: Keys.code) } else { defaults.removeObject(forKey: Keys.code) }
        step = .consent
    }

    func startRecording() { step = .record(.vowel) }

    func store(_ recording: Recording) { recordings[recording.task] = recording }

    func discard(_ task: ScreeningTask) {
        if let old = recordings.removeValue(forKey: task) { try? FileManager.default.removeItem(at: old.fileURL) }
    }

    func advance(from task: ScreeningTask) {
        step = task == .vowel ? .record(.speech) : .questions
    }

    func restart(keepingCode: Bool = true) {
        ScreeningTask.allCases.forEach(discard)
        answers = [:]
        symptoms = []
        result = nil
        errorMessage = nil
        consentGiven = false
        if !keepingCode { patientCode = "" }
        step = .welcome
    }

    func retryRecordings() {
        ScreeningTask.allCases.forEach(discard)
        result = nil
        step = .record(.vowel)
    }

    // MARK: upload

    func submit(includeQuestions: Bool) async {
        guard let url = URL(string: serverURL), url.scheme?.hasPrefix("http") == true else {
            errorMessage = "The server address in Settings is not valid."
            return
        }
        step = .uploading
        // The API wants both items of an instrument or neither.
        func pair(_ a: String, _ b: String) -> (Int?, Int?) {
            guard let x = answers[a], let y = answers[b] else { return (nil, nil) }
            return (x, y)
        }
        let (phq1, phq2) = pair("phq1", "phq2")
        let (gad1, gad2) = pair("gad1", "gad2")
        let questionnaire: Questionnaire? = includeQuestions
            ? Questionnaire(phq1: phq1, phq2: phq2, gad1: gad1, gad2: gad2, symptoms: Array(symptoms).sorted())
            : nil
        do {
            let client = SvaaraClient(baseURL: url, patientCode: patientCode)
            result = try await client.submit(recordings: recordings.mapValues(\.fileURL), questionnaire: questionnaire)
            ScreeningTask.allCases.forEach(discard)      // recordings are not kept on the phone
            step = .result
            if result?.overallLevel == .low { Haptics.success() } else { Haptics.warning() }
        } catch SvaaraError.unknownPatientCode {
            errorMessage = SvaaraError.unknownPatientCode.errorDescription
            step = .welcome
        } catch {
            errorMessage = (error as? LocalizedError)?.errorDescription ?? error.localizedDescription
            step = .questions
        }
    }
}
