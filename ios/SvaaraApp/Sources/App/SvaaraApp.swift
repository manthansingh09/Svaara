import SvaaraKit
import SwiftUI

@main
struct SvaaraApp: App {
    @StateObject private var model = AppModel()

    var body: some Scene {
        WindowGroup {
            RootView()
                .environmentObject(model)
                .tint(Theme.Palette.brand)
        }
    }
}

struct RootView: View {
    @EnvironmentObject private var model: AppModel
    @Environment(\.accessibilityReduceMotion) private var reduceMotion
    @State private var showSettings = false

    var body: some View {
        NavigationStack {
            ScrollView {
                VStack(alignment: .leading, spacing: Theme.Space.l) {
                    if model.step != .welcome {
                        StepProgress(current: model.step.index, total: AppModel.stepCount)
                    }
                    content
                        .transition(reduceMotion ? .opacity : .asymmetric(
                            insertion: .move(edge: .trailing).combined(with: .opacity),
                            removal: .opacity))
                    Text(model.strings.emergency)
                        .font(.footnote)
                        .foregroundStyle(Theme.Palette.muted)
                        .frame(maxWidth: .infinity)
                        .multilineTextAlignment(.center)
                        .padding(.top, Theme.Space.s)
                }
                .padding(.horizontal, Theme.Space.m)
                .padding(.vertical, Theme.Space.m)
                .frame(maxWidth: 560)                    // comfortable line length on iPad
                .frame(maxWidth: .infinity)
                .animation(reduceMotion ? nil : .easeInOut(duration: 0.25), value: model.step)
            }
            .background(Theme.Palette.background.ignoresSafeArea())
            .scrollDismissesKeyboard(.interactively)
            .navigationTitle("Svaara")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Picker("Language", selection: $model.language) {
                        ForEach(Strings.Language.allCases) { Text($0.label).tag($0) }
                    }
                    .pickerStyle(.segmented)
                    .frame(width: 110)
                }
                ToolbarItem(placement: .topBarTrailing) {
                    Button { showSettings = true } label: {
                        Image(systemName: "gearshape").frame(minWidth: Theme.minTarget, minHeight: Theme.minTarget)
                    }
                    .accessibilityLabel("Settings")
                }
            }
            .sheet(isPresented: $showSettings) { SettingsView().environmentObject(model) }
            .alert("Something went wrong", isPresented: Binding(
                get: { model.errorMessage != nil }, set: { if !$0 { model.errorMessage = nil } })) {
                Button("OK", role: .cancel) {}
            } message: {
                Text(model.errorMessage ?? "")
            }
        }
    }

    @ViewBuilder private var content: some View {
        switch model.step {
        case .welcome: WelcomeView()
        case .consent: ConsentView()
        case .record(let task): RecordTaskView(task: task).id(task)
        case .questions: QuestionsView()
        case .uploading: UploadingView()
        case .result: ResultView()
        }
    }
}
