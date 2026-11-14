import SwiftUI
import UIKit

/// Design tokens shared with the web app (svaara/static/css/app.css).
///
/// * Brand is a deep blue, deliberately far from the green/amber/red used for
///   risk levels, so "brand" is never mistaken for "low risk".
/// * Every text/background pair meets WCAG AA (4.5:1) in light and dark mode.
/// * Type uses Dynamic Type text styles only, so it scales with the user's setting.
enum Theme {
    enum Palette {
        static let brand = Color(light: 0x185079, dark: 0x8CC4EC)
        static let brandStrong = Color(light: 0x123D5C, dark: 0xB5DAF5)
        static let brandSoft = Color(light: 0xE7F0F7, dark: 0x162B3D)
        static let onBrand = Color(light: 0xFFFFFF, dark: 0x0B1A26)
        static let background = Color(light: 0xF5F7FA, dark: 0x0E161F)
        static let card = Color(light: 0xFFFFFF, dark: 0x17222E)
        static let ink = Color(light: 0x0F2233, dark: 0xE6EEF5)
        static let inkSecondary = Color(light: 0x3D5163, dark: 0xB8C7D4)
        static let muted = Color(light: 0x5A6D7F, dark: 0x93A6B7)
        static let line = Color(light: 0xDCE4EC, dark: 0x2A3A4A)

        static let low = Color(light: 0x1E7A46, dark: 0x6CC492)
        static let lowSoft = Color(light: 0xE4F3EA, dark: 0x15301F)
        static let moderate = Color(light: 0x9A5B00, dark: 0xE8B060)
        static let moderateSoft = Color(light: 0xFBF0DC, dark: 0x34270F)
        static let high = Color(light: 0xB3261E, dark: 0xF28B82)
        static let highSoft = Color(light: 0xFBE7E5, dark: 0x3A1A17)
    }

    enum Space {
        static let xs: CGFloat = 4
        static let s: CGFloat = 8
        static let m: CGFloat = 16
        static let l: CGFloat = 24
        static let xl: CGFloat = 32
    }

    enum Radius {
        static let control: CGFloat = 14
        static let card: CGFloat = 20
    }

    /// Minimum hit target (Apple HIG: 44 pt). Primary actions use 52 pt.
    static let minTarget: CGFloat = 44
    static let primaryHeight: CGFloat = 52
}

extension Color {
    /// A color that follows light/dark mode.
    init(light: UInt32, dark: UInt32) {
        self.init(UIColor { traits in
            let hex = traits.userInterfaceStyle == .dark ? dark : light
            return UIColor(red: CGFloat((hex >> 16) & 0xFF) / 255, green: CGFloat((hex >> 8) & 0xFF) / 255,
                           blue: CGFloat(hex & 0xFF) / 255, alpha: 1)
        })
    }
}

// MARK: - Buttons

struct PrimaryButtonStyle: ButtonStyle {
    @Environment(\.isEnabled) private var isEnabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.headline)
            .frame(maxWidth: .infinity, minHeight: Theme.primaryHeight)
            .padding(.horizontal, Theme.Space.m)
            .foregroundStyle(Theme.Palette.onBrand)
            .background(Theme.Palette.brand.opacity(isEnabled ? 1 : 0.4),
                        in: RoundedRectangle(cornerRadius: Theme.Radius.control, style: .continuous))
            .opacity(configuration.isPressed ? 0.85 : 1)
            .scaleEffect(configuration.isPressed ? 0.98 : 1)
            .animation(.easeOut(duration: 0.12), value: configuration.isPressed)
            .contentShape(Rectangle())
    }
}

struct SecondaryButtonStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.headline)
            .frame(maxWidth: .infinity, minHeight: Theme.primaryHeight)
            .padding(.horizontal, Theme.Space.m)
            .foregroundStyle(Theme.Palette.brand)
            .background(configuration.isPressed ? Theme.Palette.brandSoft : Theme.Palette.card,
                        in: RoundedRectangle(cornerRadius: Theme.Radius.control, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: Theme.Radius.control, style: .continuous)
                .strokeBorder(Theme.Palette.line, lineWidth: 1))
            .contentShape(Rectangle())
    }
}

extension ButtonStyle where Self == PrimaryButtonStyle {
    static var primary: PrimaryButtonStyle { PrimaryButtonStyle() }
}

extension ButtonStyle where Self == SecondaryButtonStyle {
    static var secondary: SecondaryButtonStyle { SecondaryButtonStyle() }
}

// MARK: - Surfaces

struct CardModifier: ViewModifier {
    func body(content: Content) -> some View {
        content
            .padding(Theme.Space.m + 4)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(Theme.Palette.card, in: RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: Theme.Radius.card, style: .continuous)
                .strokeBorder(Theme.Palette.line, lineWidth: 1))
    }
}

extension View {
    func card() -> some View { modifier(CardModifier()) }
}

/// Light haptic feedback for record start/stop and results.
enum Haptics {
    static func tap() { UIImpactFeedbackGenerator(style: .medium).impactOccurred() }
    static func success() { UINotificationFeedbackGenerator().notificationOccurred(.success) }
    static func warning() { UINotificationFeedbackGenerator().notificationOccurred(.warning) }
}
