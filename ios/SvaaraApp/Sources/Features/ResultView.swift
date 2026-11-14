import SvaaraKit
import SwiftUI

struct UploadingView: View {
    @EnvironmentObject private var model: AppModel

    var body: some View {
        VStack(spacing: Theme.Space.m) {
            ProgressView().controlSize(.large)
            Text(model.strings.analysing).font(.title3.weight(.semibold)).foregroundStyle(Theme.Palette.ink)
            Text(model.strings.analysingHelp).font(.subheadline).foregroundStyle(Theme.Palette.muted)
        }
        .frame(maxWidth: .infinity, minHeight: 280)
        .card()
        .accessibilityElement(children: .combine)
    }
}

struct ResultView: View {
    @EnvironmentObject private var model: AppModel

    var body: some View {
        let s = model.strings
        if let result = model.result {
            let style = LevelStyle(result.overallLevel)
            VStack(alignment: .leading, spacing: Theme.Space.l) {
                VStack(spacing: Theme.Space.m) {
                    Image(systemName: style.symbol)
                        .font(.system(size: 36, weight: .semibold))
                        .foregroundStyle(style.color)
                        .frame(width: 84, height: 84)
                        .background(style.soft, in: Circle())
                        .accessibilityHidden(true)
                    Text(s.resultTitle(result.overallLevel))
                        .font(.title2.weight(.bold))
                        .foregroundStyle(Theme.Palette.ink)
                        .multilineTextAlignment(.center)
                        .accessibilityAddTraits(.isHeader)
                    Text(result.message.text(for: model.language.rawValue))
                        .font(.body)
                        .foregroundStyle(Theme.Palette.inkSecondary)
                        .multilineTextAlignment(.center)
                }
                .frame(maxWidth: .infinity)
                .card()

                if let support = result.supportLine {
                    Label(support.text(for: model.language.rawValue), systemImage: "phone.fill")
                        .font(.body.weight(.semibold))
                        .foregroundStyle(Theme.Palette.high)
                        .padding(Theme.Space.m)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .background(Theme.Palette.highSoft, in: RoundedRectangle(cornerRadius: Theme.Radius.control, style: .continuous))
                }

                let issues = result.recordingQuality.values.flatMap(\.issues)
                if !issues.isEmpty {
                    VStack(alignment: .leading, spacing: Theme.Space.s) {
                        Text(s.qualityTitle).font(.headline)
                        ForEach(issues, id: \.self) { Label($0, systemImage: "info.circle").font(.subheadline) }
                    }
                    .foregroundStyle(Theme.Palette.ink)
                    .padding(Theme.Space.m)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(Theme.Palette.moderateSoft, in: RoundedRectangle(cornerRadius: Theme.Radius.control, style: .continuous))
                }

                Text(result.disclaimer).font(.footnote).foregroundStyle(Theme.Palette.muted)

                if result.retryNeeded {
                    Button(s.tryAgain) { model.retryRecordings() }.buttonStyle(.primary)
                    Button(s.done) { model.restart() }.buttonStyle(.secondary)
                } else {
                    Button(s.done) { model.restart() }.buttonStyle(.primary)
                }
            }
        }
    }
}

private struct LevelStyle {
    let symbol: String
    let color: Color
    let soft: Color

    init(_ level: ScreeningResult.Level) {
        switch level {
        case .low: (symbol, color, soft) = ("checkmark", Theme.Palette.low, Theme.Palette.lowSoft)
        case .moderate: (symbol, color, soft) = ("exclamationmark", Theme.Palette.moderate, Theme.Palette.moderateSoft)
        case .high: (symbol, color, soft) = ("exclamationmark.2", Theme.Palette.high, Theme.Palette.highSoft)
        case .insufficientData: (symbol, color, soft) = ("arrow.clockwise", Theme.Palette.inkSecondary, Theme.Palette.brandSoft)
        }
    }
}

struct SettingsView: View {
    @EnvironmentObject private var model: AppModel
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            Form {
                Section {
                    TextField("https://svaara.yourclinic.in", text: $model.serverURL)
                        .keyboardType(.URL)
                        .textInputAutocapitalization(.never)
                        .autocorrectionDisabled()
                } header: {
                    Text("Server")
                } footer: {
                    Text("Your clinic's Svaara address. In the simulator, http://localhost:8000 reaches a server running on this Mac.")
                }
                Section("On-device checks") {
                    LabeledContent("Signal processing", value: "Accelerate / vDSP")
                    LabeledContent("Quality model", value: model.predictor.usesCoreML ? "Core ML (bundled)" : "Rules (model not bundled)")
                    LabeledContent("Audio capture", value: "AVFoundation, 16 kHz mono")
                }
                Section {
                    Button("Forget my patient code", role: .destructive) {
                        model.rememberCode = false
                        model.restart(keepingCode: false)
                        UserDefaults.standard.removeObject(forKey: "svaara.patientCode")
                        dismiss()
                    }
                } footer: {
                    Text("Recordings are deleted from this phone after upload. Svaara is a screening aid, not a diagnostic device.")
                }
            }
            .navigationTitle("Settings")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .confirmationAction) { Button("Done") { dismiss() } } }
        }
    }
}
