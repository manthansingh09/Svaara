import SvaaraKit
import SwiftUI

struct WelcomeView: View {
    @EnvironmentObject private var model: AppModel
    @FocusState private var codeFocused: Bool
    @State private var showCodeError = false

    var body: some View {
        let s = model.strings
        VStack(alignment: .leading, spacing: Theme.Space.l) {
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                Image(systemName: "waveform")
                    .font(.system(size: 30, weight: .semibold))
                    .foregroundStyle(Theme.Palette.onBrand)
                    .frame(width: 60, height: 60)
                    .background(Theme.Palette.brand, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
                    .accessibilityHidden(true)
                Text(s.welcomeTitle)
                    .font(.largeTitle.weight(.bold))
                    .foregroundStyle(Theme.Palette.ink)
                    .accessibilityAddTraits(.isHeader)
                Text(s.welcomeIntro)
                    .font(.body)
                    .foregroundStyle(Theme.Palette.inkSecondary)
            }

            VStack(alignment: .leading, spacing: Theme.Space.m) {
                IconRow(symbol: "mic.fill", title: Text(s.stepRecordTitle), detail: Text(s.stepRecordDetail))
                IconRow(symbol: "iphone.gen3", title: Text(s.stepCheckTitle), detail: Text(s.stepCheckDetail))
                IconRow(symbol: "stethoscope", title: Text(s.stepDoctorTitle), detail: Text(s.stepDoctorDetail))
            }
            .card()

            VStack(alignment: .leading, spacing: Theme.Space.s) {
                Text(s.codeLabel).font(.headline).foregroundStyle(Theme.Palette.ink)
                TextField("SV-XXXXXX", text: $model.patientCode)
                    .font(.title3.monospaced())
                    .textInputAutocapitalization(.characters)
                    .autocorrectionDisabled()
                    .textContentType(.oneTimeCode)
                    .submitLabel(.continue)
                    .focused($codeFocused)
                    .padding(.horizontal, Theme.Space.m)
                    .frame(minHeight: Theme.primaryHeight)
                    .background(Theme.Palette.card, in: RoundedRectangle(cornerRadius: Theme.Radius.control, style: .continuous))
                    .overlay(RoundedRectangle(cornerRadius: Theme.Radius.control, style: .continuous)
                        .strokeBorder(showCodeError ? Theme.Palette.high : (codeFocused ? Theme.Palette.brand : Theme.Palette.line),
                                      lineWidth: codeFocused || showCodeError ? 2 : 1))
                    .accessibilityLabel(s.codeLabel)
                    .onSubmit(proceed)
                    .onChange(of: model.patientCode) { _ in showCodeError = false }
                if showCodeError {
                    Label(s.codeError, systemImage: "exclamationmark.circle.fill")
                        .font(.subheadline)
                        .foregroundStyle(Theme.Palette.high)
                } else {
                    Text(s.codeHelp).font(.subheadline).foregroundStyle(Theme.Palette.muted)
                }
                Toggle(s.rememberCode, isOn: $model.rememberCode)
                    .font(.subheadline)
                    .frame(minHeight: Theme.minTarget)
            }

            Button(s.continueLabel, action: proceed)
                .buttonStyle(.primary)
                .disabled(model.patientCode.trimmingCharacters(in: .whitespaces).isEmpty)
        }
    }

    private func proceed() {
        if model.codeIsValid {
            codeFocused = false
            model.goToConsent()
        } else {
            showCodeError = true
            Haptics.warning()
        }
    }
}

struct ConsentView: View {
    @EnvironmentObject private var model: AppModel

    var body: some View {
        let s = model.strings
        VStack(alignment: .leading, spacing: Theme.Space.l) {
            Text(s.consentTitle).font(.title.weight(.bold)).foregroundStyle(Theme.Palette.ink)
                .accessibilityAddTraits(.isHeader)
            VStack(alignment: .leading, spacing: Theme.Space.m) {
                IconRow(symbol: "waveform.path.ecg", title: Text(s.consentVoice), detail: nil)
                IconRow(symbol: "lock.shield", title: Text(s.consentPrivacy), detail: nil)
                IconRow(symbol: "stethoscope", title: Text(s.consentNotDiagnosis), detail: nil)
                IconRow(symbol: "speaker.slash", title: Text(s.consentQuiet), detail: nil)
            }
            .card()
            Toggle(isOn: $model.consentGiven) {
                Text(s.consentAgree).font(.body.weight(.semibold)).foregroundStyle(Theme.Palette.ink)
            }
            .frame(minHeight: Theme.minTarget)
            Button(s.start) { model.startRecording() }
                .buttonStyle(.primary)
                .disabled(!model.consentGiven)
        }
    }
}
