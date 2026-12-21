import SwiftUI
import UIKit

extension UIColor {
    convenience init(hex: UInt32, alpha: CGFloat = 1) {
        self.init(red: CGFloat((hex >> 16) & 0xFF) / 255,
                  green: CGFloat((hex >> 8) & 0xFF) / 255,
                  blue: CGFloat(hex & 0xFF) / 255,
                  alpha: alpha)
    }
}

extension Color {
    init(hex: UInt32, alpha: Double = 1) {
        self.init(uiColor: UIColor(hex: hex, alpha: alpha))
    }

    /// A colour that follows light / dark appearance.
    static func dyn(_ light: UInt32, _ dark: UInt32) -> Color {
        Color(uiColor: UIColor { $0.userInterfaceStyle == .dark ? UIColor(hex: dark) : UIColor(hex: light) })
    }
}

enum Theme {
    static let tint = Color.dyn(0xB81F8C, 0xF26DBE)
    static let tintSoft = Color.dyn(0xB81F8C, 0xF26DBE).opacity(0.12)
    static let surf = Color.dyn(0xFFFFFF, 0x1D1B21)
    static let base = Color.dyn(0xFBF9FC, 0x09080B)
    static let fill = Color(uiColor: .tertiarySystemFill)
    static let fill2 = Color(uiColor: .secondarySystemFill)
    static let label3 = Color(uiColor: .tertiaryLabel)
    static let sep = Color(uiColor: .separator)
    static let orangeText = Color.dyn(0xA35A00, 0xFF9F0A)
    static let greenText = Color.dyn(0x1D7A36, 0x30D158)

    static let gradColors = [Color(hex: 0xF0508A), Color(hex: 0xC2219A), Color(hex: 0x7A1BB4)]
    static let grad = LinearGradient(colors: gradColors, startPoint: .topLeading, endPoint: .bottomTrailing)

    // 눌러서 생긴 움직임은 넘침 없이 멈춘다. 튐은 손이 던진 움직임(flick)에만 쓴다.
    static let spring = Animation.spring(response: 0.38, dampingFraction: 1)
    static let snappy = Animation.spring(response: 0.28, dampingFraction: 1)
    /// 누르는 순간의 반응. 손을 뗄 때는 snappy로 돌아온다.
    static let press = Animation.easeOut(duration: 0.1)

    /// 끌다 놓은 뒤의 움직임. 손가락 속도를 그대로 이어받는다.
    static func flick(from current: CGFloat, to target: CGFloat, velocity: CGFloat) -> Animation {
        let distance = target - current
        let relative = abs(distance) > 1 ? max(-30, min(30, velocity / distance)) : 0
        return .interpolatingSpring(duration: 0.34, bounce: 0.2, initialVelocity: relative)
    }

    /// 놓은 속도로 멈출 자리를 내다본다.
    static func project(_ velocity: CGFloat, rate: CGFloat = 0.998) -> CGFloat {
        velocity / 1000 * rate / (1 - rate)
    }

    /// 끝을 넘어 끌면 점점 덜 따라온다.
    static func rubber(_ over: CGFloat, dimension: CGFloat, constant: CGFloat = 0.55) -> CGFloat {
        over * dimension * constant / (dimension + constant * abs(over))
    }
}

/// 움직이는 중의 실제 화면 값을 담아 둔다. 움직이는 도중에 다시 잡을 때 그 자리에서 시작하려고 쓴다.
final class LiveValue {
    var value: CGFloat
    init(_ value: CGFloat) { self.value = value }
}

struct LiveOffset: ViewModifier, Animatable {
    var x: CGFloat
    var y: CGFloat = 0
    let liveX: LiveValue?
    var liveY: LiveValue? = nil

    var animatableData: AnimatablePair<CGFloat, CGFloat> {
        get { AnimatablePair(x, y) }
        set {
            x = newValue.first; y = newValue.second
            liveX?.value = x; liveY?.value = y
        }
    }

    func body(content: Content) -> some View { content.offset(x: x, y: y) }
}

/// Soft tinted page background shared by every screen.
struct Wash: View {
    @Environment(\.colorScheme) private var scheme

    var body: some View {
        ZStack {
            Theme.base
            RadialGradient(colors: [Color(hex: 0xFF8A70, alpha: scheme == .dark ? 0.14 : 0.15), .clear],
                           center: .topLeading, startRadius: 0, endRadius: 430)
            RadialGradient(colors: [Color(hex: scheme == .dark ? 0xA028C8 : 0xB81F8C, alpha: scheme == .dark ? 0.2 : 0.11), .clear],
                           center: UnitPoint(x: 1, y: 0.06), startRadius: 0, endRadius: 460)
        }
        .ignoresSafeArea()
    }
}

/// White surface floating above the page.
struct Lift: ViewModifier {
    var radius: CGFloat = 22
    var strong = false
    @Environment(\.colorScheme) private var scheme

    func body(content: Content) -> some View {
        let shape = RoundedRectangle(cornerRadius: radius, style: .continuous)
        content
            .background(
                shape.fill(Theme.surf)
                    .shadow(color: scheme == .dark ? .black.opacity(0.5) : Color(hex: 0x3C1450, alpha: strong ? 0.15 : 0.09),
                            radius: strong ? 20 : 13, y: strong ? 14 : 8)
                    .shadow(color: Color(hex: 0x3C1450, alpha: scheme == .dark ? 0 : 0.05), radius: 1, y: 1)
            )
            .overlay(shape.strokeBorder(scheme == .dark ? Color.white.opacity(0.09) : Color(hex: 0x3C1450, alpha: 0.06), lineWidth: 0.5))
    }
}

extension View {
    func lift(_ radius: CGFloat = 22, strong: Bool = false) -> some View {
        modifier(Lift(radius: radius, strong: strong))
    }
}

// MARK: - Buttons

struct GradButtonStyle: ButtonStyle {
    var height: CGFloat = 54
    var fill = true
    @Environment(\.isEnabled) private var enabled

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.headline)
            .foregroundStyle(.white)
            .padding(.horizontal, 20)
            .frame(maxWidth: fill ? .infinity : nil)
            .frame(height: height)
            .background(Theme.grad, in: Capsule())
            .shadow(color: Color(hex: 0xB81F8C, alpha: enabled ? 0.28 : 0), radius: 9, y: 6)
            .saturation(enabled ? 1 : 0.2)
            .opacity(enabled ? 1 : 0.45)
            .scaleEffect(configuration.isPressed ? 0.96 : 1)
            .animation(configuration.isPressed ? Theme.press : Theme.snappy, value: configuration.isPressed)
            .contentShape(Capsule())
    }
}

struct SoftButtonStyle: ButtonStyle {
    var height: CGFloat = 46
    var fill = true
    var radius: CGFloat = 14

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .font(.body)
            .foregroundStyle(.primary)
            .padding(.horizontal, 16)
            .frame(maxWidth: fill ? .infinity : nil, alignment: fill ? .leading : .center)
            .frame(minHeight: height)
            .background(Theme.fill, in: RoundedRectangle(cornerRadius: radius, style: .continuous))
            .scaleEffect(configuration.isPressed ? 0.97 : 1)
            .opacity(configuration.isPressed ? 0.75 : 1)
            .animation(configuration.isPressed ? Theme.press : Theme.snappy, value: configuration.isPressed)
    }
}

struct PressStyle: ButtonStyle {
    var scale: CGFloat = 0.975
    var dim: Double = 0.85

    func makeBody(configuration: Configuration) -> some View {
        configuration.label
            .scaleEffect(configuration.isPressed ? scale : 1)
            .opacity(configuration.isPressed ? dim : 1)
            .animation(configuration.isPressed ? Theme.press : Theme.snappy, value: configuration.isPressed)
    }
}

/// 44pt round floating button used in headers.
struct CircleButton: View {
    let symbol: String
    let label: String
    let action: () -> Void

    var body: some View {
        Button(action: action) {
            Image(systemName: symbol)
                .font(.system(size: 17, weight: .semibold))
                .foregroundStyle(.primary)
                .frame(width: 44, height: 44)
                .lift(22)
        }
        .buttonStyle(PressStyle())
        .accessibilityLabel(label)
    }
}

// MARK: - Small pieces

struct Avatar: View {
    let initial: String
    let color: UInt32
    var size: CGFloat = 40

    init(_ person: Person, size: CGFloat = 40) {
        initial = person.initial
        color = person.color
        self.size = size
    }

    init(initial: String, color: UInt32, size: CGFloat = 40) {
        self.initial = initial
        self.color = color
        self.size = size
    }

    var body: some View {
        Text(initial)
            .font(.system(size: size * 0.43, weight: .semibold))
            .foregroundStyle(.white)
            .frame(width: size, height: size)
            .background(Color(hex: color), in: Circle())
            .accessibilityHidden(true)
    }
}

struct RelChip: View {
    let text: String

    var body: some View {
        Text(text)
            .font(.caption.weight(.semibold))
            .foregroundStyle(Theme.tint)
            .padding(.horizontal, 9)
            .padding(.vertical, 2.5)
            .background(Theme.tintSoft, in: Capsule())
    }
}

struct MindyMark: View {
    var size: CGFloat = 44
    var circle = false

    var body: some View {
        Image("MindyIcon")
            .resizable()
            .scaledToFill()
            .scaleEffect(circle ? 1.1 : 1.04)
            .frame(width: size, height: size)
            .clipShape(RoundedRectangle(cornerRadius: circle ? size / 2 : size * 0.26, style: .continuous))
            .accessibilityLabel("Mindy")
    }
}

struct SectionTitle: View {
    let text: String

    var body: some View {
        Text(text)
            .font(.headline)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.horizontal, 20)
            .padding(.top, 26)
            .padding(.bottom, 8)
            .accessibilityAddTraits(.isHeader)
    }
}

/// Fades and lifts a view in once, after a delay. Used for staggered reveals.
struct Reveal: ViewModifier {
    let delay: Double
    @State private var shown = false
    @Environment(\.accessibilityReduceMotion) private var reduce

    func body(content: Content) -> some View {
        content
            .opacity(shown ? 1 : 0)
            .offset(y: shown || reduce ? 0 : 14)
            .onAppear {
                withAnimation(reduce ? .easeOut(duration: 0.2).delay(delay) : Theme.spring.delay(delay)) { shown = true }
            }
    }
}

extension View {
    /// Lets scrolled content dissolve under the floating header instead of colliding with the status bar.
    func topFade() -> some View {
        mask {
            VStack(spacing: 0) {
                LinearGradient(stops: [.init(color: .clear, location: 0.3), .init(color: .black, location: 1)],
                               startPoint: .top, endPoint: .bottom)
                    .frame(height: 124)
                Color.black
            }
            .ignoresSafeArea()
        }
    }

    func reveal(_ delay: Double = 0) -> some View { modifier(Reveal(delay: delay)) }
}

// Keeps the edge-swipe back gesture although the navigation bar is hidden.
extension UINavigationController: @retroactive UIGestureRecognizerDelegate {
    override open func viewDidLoad() {
        super.viewDidLoad()
        interactivePopGestureRecognizer?.delegate = self
    }

    public func gestureRecognizerShouldBegin(_ gestureRecognizer: UIGestureRecognizer) -> Bool {
        viewControllers.count > 1
    }
}
