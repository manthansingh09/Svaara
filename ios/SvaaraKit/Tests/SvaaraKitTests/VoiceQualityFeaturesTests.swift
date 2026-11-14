import CoreML
import Foundation
import XCTest
@testable import SvaaraKit

/// Checks the Accelerate/vDSP port against the Python reference
/// (svaara/analysis/ondevice.py), using fixtures written by
/// `PYTHONPATH=. python tests/test_ondevice.py`. Run with `swift test` on a Mac.
final class VoiceQualityFeaturesTests: XCTestCase {
    struct Fixtures: Decodable {
        struct Recipe: Decodable {
            let name: String
            let task: String
            let seconds: Double
            let f0: Double
            let amp: Double
            let noise: Double?
            let gate_on: Double?
            let gate_off: Double?
        }
        struct Case: Decodable {
            let recipe: Recipe
            let expected: [String: Double]
            let rule_issues: [String]
        }
        let tolerance: [String: Double]
        let cases: [Case]
    }

    /// Same 31-bit LCG as `lcg_noise` in tests/test_ondevice.py.
    static func lcgNoise(_ n: Int, seed: Int64 = 12345) -> [Double] {
        var state = seed
        return (0..<n).map { _ in
            state = (1_103_515_245 * state + 12345) % 2_147_483_648
            return Double(state) / 1_073_741_824.0 - 1.0
        }
    }

    /// Same formula as `recipe_signal` in tests/test_ondevice.py.
    static func signal(_ r: Fixtures.Recipe) -> [Float] {
        let n = Int((r.seconds * 16_000).rounded())
        let w = 2 * Double.pi * r.f0 / 16_000
        let noise = r.noise.map { amount in lcgNoise(n).map { $0 * amount } }
        return (0..<n).map { i in
            let t = Double(i)
            var x = r.amp * (sin(w * t) + 0.5 * sin(2 * w * t) + 0.25 * sin(3 * w * t)) / 1.75
            if let on = r.gate_on, let off = r.gate_off,
               (t / 16_000).truncatingRemainder(dividingBy: on + off) >= on {
                x = 0
            }
            if let noise { x += noise[i] }
            return Float(min(1, max(-1, x)))
        }
    }

    func loadFixtures() throws -> Fixtures {
        let url = try XCTUnwrap(Bundle.module.url(forResource: "ondevice_fixtures", withExtension: "json",
                                                  subdirectory: "Fixtures"))
        return try JSONDecoder().decode(Fixtures.self, from: Data(contentsOf: url))
    }

    func testMatchesPythonReference() throws {
        let fixtures = try loadFixtures()
        XCTAssertFalse(fixtures.cases.isEmpty)
        for c in fixtures.cases {
            let task = ScreeningTask(rawValue: c.recipe.task)!
            let f = VoiceQualityFeatures(samples: Self.signal(c.recipe), task: task)
            for (key, value) in f.modelInputs {
                let expected = try XCTUnwrap(c.expected[key], "\(c.recipe.name).\(key) missing")
                let tolerance = fixtures.tolerance[key] ?? 1e-6
                XCTAssertEqual(value, expected, accuracy: max(tolerance, 1e-9), "\(c.recipe.name).\(key)")
            }
        }
    }

    func testRuleIssuesMatchPython() throws {
        let names: [QualityIssue: String] = [.tooShort: "too_short", .tooQuiet: "too_quiet", .tooLoud: "too_loud",
                                             .noisy: "noisy", .noVoice: "no_voice"]
        for c in try loadFixtures().cases {
            let f = VoiceQualityFeatures(samples: Self.signal(c.recipe), task: ScreeningTask(rawValue: c.recipe.task)!)
            XCTAssertEqual(f.ruleIssues.map { names[$0]! }, c.rule_issues, c.recipe.name)
        }
    }

    func testPercentileMatchesNumpyDefinition() {
        XCTAssertEqual(VoiceQualityFeatures.percentile([1, 2, 3, 4], 50), 2.5, accuracy: 1e-12)
        XCTAssertEqual(VoiceQualityFeatures.percentile([1, 2, 3, 4], 95), 3.85, accuracy: 1e-12)
        XCTAssertEqual(VoiceQualityFeatures.percentile([5], 10), 5, accuracy: 1e-12)
    }

    func testWAVRoundTrip() throws {
        let samples = Self.signal(.init(name: "wav", task: "vowel", seconds: 0.5, f0: 200, amp: 0.4,
                                        noise: nil, gate_on: nil, gate_off: nil))
        let url = FileManager.default.temporaryDirectory.appendingPathComponent("svaara-test.wav")
        try VoiceRecorder.writeWAV(samples, to: url)
        let size = try XCTUnwrap(FileManager.default.attributesOfItem(atPath: url.path)[.size] as? Int)
        XCTAssertEqual(Double(size), Double(44 + samples.count * 2), accuracy: 4096)   // 16-bit mono PCM plus header
    }

    /// Loads the real model from the app's Resources folder, compiles it with
    /// Core ML and checks its probabilities against scikit-learn's.
    func testCoreMLModelMatchesTrainingPipeline() throws {
        let resources = URL(fileURLWithPath: #filePath)
            .deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
            .deletingLastPathComponent().appendingPathComponent("SvaaraApp/Resources")
        let compiled = try MLModel.compileModel(at: resources.appendingPathComponent("SvaaraVoiceQuality.mlmodel"))
        let predictor = QualityPredictor(model: try MLModel(contentsOf: compiled))
        XCTAssertTrue(predictor.usesCoreML)

        struct Metrics: Decodable {
            struct Example: Decodable { let features: [String: Double]; let sklearn_p_accept: Double }
            let examples: [Example]
        }
        let metrics = try JSONDecoder().decode(Metrics.self, from: Data(contentsOf:
            resources.appendingPathComponent("SvaaraVoiceQuality.metrics.json")))
        for example in metrics.examples {
            let e = example.features
            let features = VoiceQualityFeatures(durationS: e["duration_s"]!, levelDB: e["level_db"]!,
                                                dynamicRangeDB: e["dynamic_range_db"]!, clipRatio: e["clip_ratio"]!,
                                                voicedFraction: e["voiced_fraction"]!, isVowel: e["is_vowel"]!)
            let verdict = predictor.evaluate(features)
            XCTAssertEqual(verdict.source, .coreML)
            XCTAssertEqual(verdict.acceptProbability, example.sklearn_p_accept, accuracy: 1e-4)
        }
    }
}
