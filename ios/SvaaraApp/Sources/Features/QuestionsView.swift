import SvaaraKit
import SwiftUI

struct QuestionsView: View {
    @EnvironmentObject private var model: AppModel

    var body: some View {
        let s = model.strings
        VStack(alignment: .leading, spacing: Theme.Space.l) {
            VStack(alignment: .leading, spacing: Theme.Space.s) {
                Text(s.questionsTitle).font(.title2.weight(.bold)).foregroundStyle(Theme.Palette.ink)
                    .accessibilityAddTraits(.isHeader)
                Text(s.questionsHelp).font(.subheadline).foregroundStyle(Theme.Palette.inkSecondary)
            }

            ForEach(s.questions, id: \.id) { question in
                VStack(alignment: .leading, spacing: Theme.Space.s) {
                    Text(question.text).font(.headline).foregroundStyle(Theme.Palette.ink)
                    ForEach(Array(s.answers.enumerated()), id: \.offset) { value, label in
                        OptionRow(label: label, selected: model.answers[question.id] == value) {
                            model.answers[question.id] = model.answers[question.id] == value ? nil : value
                        }
                    }
                }
                .card()
                .accessibilityElement(children: .contain)
            }

            VStack(alignment: .leading, spacing: Theme.Space.s) {
                Text(s.symptomsTitle).font(.headline).foregroundStyle(Theme.Palette.ink)
                ForEach(s.symptoms, id: \.id) { symptom in
                    Toggle(symptom.text, isOn: Binding(
                        get: { model.symptoms.contains(symptom.id) },
                        set: { on in if on { model.symptoms.insert(symptom.id) } else { model.symptoms.remove(symptom.id) } }))
                        .font(.body)
                        .frame(minHeight: Theme.minTarget)
                }
            }
            .card()

            HStack(spacing: Theme.Space.s) {
                Button(s.skip) { Task { await model.submit(includeQuestions: false) } }.buttonStyle(.secondary)
                Button(s.submit) { Task { await model.submit(includeQuestions: true) } }.buttonStyle(.primary)
            }
        }
    }
}

/// A full-width, single-choice option with a clear selected state.
private struct OptionRow: View {
    let label: String
    let selected: Bool
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            HStack {
                Text(label).font(.body).foregroundStyle(Theme.Palette.ink)
                Spacer()
                Image(systemName: selected ? "checkmark.circle.fill" : "circle")
                    .foregroundStyle(selected ? Theme.Palette.brand : Theme.Palette.muted)
                    .font(.title3)
            }
            .padding(.horizontal, Theme.Space.m)
            .frame(minHeight: Theme.minTarget + 4)
            .background(selected ? Theme.Palette.brandSoft : Color.clear,
                        in: RoundedRectangle(cornerRadius: 12, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous)
                .strokeBorder(selected ? Theme.Palette.brand : Theme.Palette.line, lineWidth: selected ? 2 : 1))
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityAddTraits(selected ? [.isSelected] : [])
    }
}
