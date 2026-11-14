import SvaaraKit
import SwiftUI

/// Thin segmented progress bar for the five steps of a voice check.
struct StepProgress: View {
    let current: Int      // 0-based
    let total: Int

    var body: some View {
        HStack(spacing: 6) {
            ForEach(0..<total, id: \.self) { i in
                Capsule()
                    .fill(i <= current ? Theme.Palette.brand : Theme.Palette.line)
                    .frame(height: 5)
            }
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(Text("Step \(current + 1) of \(total)"))
    }
}

/// Live input level as a row of rounded bars (newest on the right).
struct LevelMeter: View {
    let history: [Float]          // 0...1
    var tint: Color = Theme.Palette.brand

    var body: some View {
        HStack(alignment: .center, spacing: 3) {
            ForEach(Array(history.enumerated()), id: \.offset) { _, value in
                Capsule()
                    .fill(tint.opacity(0.35 + 0.65 * Double(value)))
                    .frame(width: 4, height: max(4, CGFloat(value) * 44))
            }
        }
        .frame(height: 48)
        .accessibilityHidden(true)
    }
}

/// The big record / stop button with a progress ring for elapsed time.
struct RecordButton: View {
    let isRecording: Bool
    let progress: Double          // 0...1 of the maximum duration
    let action: () -> Void
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var pulse = false

    var body: some View {
        Button(action: action) {
            ZStack {
                Circle()
                    .stroke(Theme.Palette.line, lineWidth: 6)
                Circle()
                    .trim(from: 0, to: progress)
                    .stroke(isRecording ? Theme.Palette.high : Theme.Palette.brand,
                            style: StrokeStyle(lineWidth: 6, lineCap: .round))
                    .rotationEffect(.degrees(-90))
                Circle()
                    .fill(isRecording ? Theme.Palette.high : Theme.Palette.brand)
                    .padding(12)
                    .scaleEffect(isRecording && pulse && !reduceMotion ? 0.94 : 1)
                Image(systemName: isRecording ? "stop.fill" : "mic.fill")
                    .font(.system(size: 34, weight: .semibold))
                    .foregroundStyle(Theme.Palette.onBrand)
            }
            .frame(width: 120, height: 120)
            .contentShape(Circle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel(isRecording ? Text("Stop recording") : Text("Start recording"))
        .accessibilityHint(isRecording ? Text("Ends the recording now") : Text("Starts recording from the microphone"))
        .onChange(of: isRecording) { recording in
            guard recording, !reduceMotion else { pulse = false; return }
            withAnimation(.easeInOut(duration: 0.8).repeatForever(autoreverses: true)) { pulse = true }
        }
    }
}

/// A row with an SF Symbol in a tinted tile, title and detail text.
struct IconRow: View {
    let symbol: String
    let title: Text
    let detail: Text?
    var tint: Color = Theme.Palette.brand

    var body: some View {
        HStack(alignment: .top, spacing: Theme.Space.m) {
            Image(systemName: symbol)
                .font(.body.weight(.semibold))
                .foregroundStyle(tint)
                .frame(width: 40, height: 40)
                .background(tint.opacity(0.12), in: RoundedRectangle(cornerRadius: 10, style: .continuous))
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 2) {
                title.font(.headline).foregroundStyle(Theme.Palette.ink)
                if let detail {
                    detail.font(.subheadline).foregroundStyle(Theme.Palette.inkSecondary)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
        }
        .accessibilityElement(children: .combine)
    }
}

/// The on-device quality check shown after each recording.
struct QualityCheckCard: View {
    let verdict: QualityVerdict
    let strings: Strings

    var body: some View {
        let good = verdict.looksGood
        VStack(alignment: .leading, spacing: Theme.Space.s) {
            Label {
                Text(good ? strings.qualityGood : strings.qualityRetake).font(.headline)
            } icon: {
                Image(systemName: good ? "checkmark.seal.fill" : "exclamationmark.triangle.fill")
            }
            .foregroundStyle(good ? Theme.Palette.low : Theme.Palette.moderate)

            if !good {
                let advice = verdict.issues.isEmpty ? [strings.adviceGeneric] : verdict.issues.map(strings.advice)
                ForEach(advice, id: \.self) { line in
                    Label(line, systemImage: "arrow.turn.down.right")
                        .font(.subheadline)
                        .foregroundStyle(Theme.Palette.ink)
                }
            }
            Text(verdict.source == .coreML
                 ? strings.checkedWithCoreML(Int((verdict.acceptProbability * 100).rounded()))
                 : strings.checkedWithRules)
                .font(.caption)
                .foregroundStyle(Theme.Palette.muted)
        }
        .padding(Theme.Space.m)
        .frame(maxWidth: .infinity, alignment: .leading)
        .background(good ? Theme.Palette.lowSoft : Theme.Palette.moderateSoft,
                    in: RoundedRectangle(cornerRadius: Theme.Radius.control, style: .continuous))
        .accessibilityElement(children: .combine)
    }
}
