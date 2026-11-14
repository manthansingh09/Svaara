import SvaaraKit
import SwiftUI

/// One recording task: big record button, live level meter, then the
/// on-device (vDSP + Core ML) quality check before moving on.
struct RecordTaskView: View {
    let task: ScreeningTask
    @EnvironmentObject private var model: AppModel
    @StateObject private var recorder = VoiceRecorder()
    @State private var levels = [Float](repeating: 0, count: 28)
    @State private var micDenied = false
    @State private var analysing = false

    private var recording: Recording? { model.recordings[task] }

    var body: some View {
        let s = model.strings
        VStack(alignment: .leading, spacing: Theme.Space.l) {
            VStack(alignment: .leading, spacing: Theme.Space.s) {
                Text(s.taskTitle(task)).font(.title2.weight(.bold)).foregroundStyle(Theme.Palette.ink)
                    .accessibilityAddTraits(.isHeader)
                Text(s.taskHelp(task)).font(.body).foregroundStyle(Theme.Palette.inkSecondary)
            }

            if task == .speech {
                Text(s.passage)
                    .font(.title3)
                    .lineSpacing(6)
                    .foregroundStyle(Theme.Palette.ink)
                    .padding(Theme.Space.m + 2)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .background(Theme.Palette.brandSoft, in: RoundedRectangle(cornerRadius: Theme.Radius.control, style: .continuous))
            }

            VStack(spacing: Theme.Space.m) {
                RecordButton(isRecording: recorder.state == .recording,
                             progress: min(1, recorder.elapsed / task.maximumSeconds),
                             action: toggle)
                    .disabled(analysing)
                Text(String(format: "%.1f s", recorder.state == .idle ? (recording?.features.durationS ?? 0) : recorder.elapsed))
                    .font(.system(.largeTitle, design: .rounded).weight(.bold).monospacedDigit())
                    .foregroundStyle(Theme.Palette.ink)
                    .accessibilityLabel(Text("\(Int(recorder.elapsed)) seconds recorded"))
                LevelMeter(history: levels, tint: recorder.state == .recording ? Theme.Palette.high : Theme.Palette.brand)
                Text(recorder.state == .recording ? s.recording : s.tapToStart)
                    .font(.subheadline)
                    .foregroundStyle(Theme.Palette.muted)
            }
            .frame(maxWidth: .infinity)
            .card()

            if analysing {
                ProgressView().frame(maxWidth: .infinity)
            } else if let recording, recorder.state != .recording {
                QualityCheckCard(verdict: recording.verdict, strings: s)
                actions(for: recording, strings: s)
            }

            if micDenied {
                VStack(alignment: .leading, spacing: Theme.Space.s) {
                    Label(s.micDenied, systemImage: "mic.slash.fill").foregroundStyle(Theme.Palette.high)
                    Button(s.openSettings) {
                        if let url = URL(string: UIApplication.openSettingsURLString) { UIApplication.shared.open(url) }
                    }
                    .buttonStyle(.secondary)
                }
            }
        }
        .onReceive(recorder.$level) { value in
            guard recorder.state == .recording else { return }
            levels.removeFirst()
            levels.append(value)
        }
        .onReceive(recorder.$state) { state in
            if state == .finished { finish() }
        }
        .onDisappear { recorder.reset() }
    }

    @ViewBuilder
    private func actions(for recording: Recording, strings s: Strings) -> some View {
        if recording.verdict.looksGood {
            HStack(spacing: Theme.Space.s) {
                Button(s.recordAgain, action: redo).buttonStyle(.secondary)
                Button(s.next) { model.advance(from: task) }.buttonStyle(.primary)
            }
        } else {
            VStack(spacing: Theme.Space.s) {
                Button(s.recordAgain, action: redo).buttonStyle(.primary)
                Button(s.useAnyway) { model.advance(from: task) }
                    .font(.subheadline.weight(.semibold))
                    .frame(minHeight: Theme.minTarget)
            }
        }
    }

    private func toggle() {
        if recorder.state == .recording {
            Haptics.tap()
            recorder.stop()
            return
        }
        Task {
            guard await VoiceRecorder.requestPermission() else { micDenied = true; return }
            micDenied = false
            model.discard(task)
            levels = levels.map { _ in 0 }
            do {
                try recorder.start(maxDuration: task.maximumSeconds)
                Haptics.tap()
            } catch {
                model.errorMessage = error.localizedDescription
            }
        }
    }

    /// Runs vDSP features + Core ML off the main thread, then writes the upload WAV.
    private func finish() {
        let samples = recorder.samples
        let predictor = model.predictor
        analysing = true
        Task {
            let result = await Task.detached(priority: .userInitiated) {
                try? Recording.make(task: task, samples: samples, predictor: predictor)
            }.value
            analysing = false
            guard let result else { model.errorMessage = "Could not save the recording."; return }
            model.store(result)
            if result.verdict.looksGood { Haptics.success() } else { Haptics.warning() }
            UIAccessibility.post(notification: .announcement,
                                 argument: result.verdict.looksGood ? model.strings.qualityGood : model.strings.qualityRetake)
        }
    }

    private func redo() {
        model.discard(task)
        recorder.reset()
        levels = levels.map { _ in 0 }
    }
}
