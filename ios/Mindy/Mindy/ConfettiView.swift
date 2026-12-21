import SwiftUI

/// One burst of falling paper each time `trigger` changes. Skipped when Reduce Motion is on.
struct ConfettiView: View {
    let trigger: Int
    @State private var start: Date?
    @State private var pieces: [Piece] = []
    @Environment(\.accessibilityReduceMotion) private var reduce

    private let duration = 4.6

    struct Piece {
        let x: Double, delay: Double, speed: Double, drift: Double, sway: Double
        let size: Double, spin: Double, color: Color, round: Bool
    }

    var body: some View {
        TimelineView(.animation(paused: start == nil)) { timeline in
            Canvas { context, size in
                guard let start else { return }
                let t = timeline.date.timeIntervalSince(start)
                for p in pieces {
                    let life = t - p.delay
                    guard life > 0 else { continue }
                    let y = -20 + life * p.speed * size.height / 3 + life * life * 46
                    guard y < size.height + 30 else { continue }
                    let x = p.x * size.width + sin(life * p.sway) * 26 + life * p.drift
                    let fade = max(0, min(1, (duration - t) / 0.8))
                    var c = context
                    c.opacity = fade
                    c.translateBy(x: x, y: y)
                    c.rotate(by: .radians(life * p.spin))
                    c.scaleBy(x: 1, y: cos(life * p.spin * 1.7))
                    let rect = CGRect(x: -p.size / 2, y: -p.size * 0.3, width: p.size, height: p.size * (p.round ? 1 : 0.6))
                    c.fill(p.round ? Path(ellipseIn: rect) : Path(roundedRect: rect, cornerRadius: 1.5), with: .color(p.color))
                }
            }
        }
        .onChange(of: trigger) { fire() }
        .accessibilityHidden(true)
    }

    private func fire() {
        guard !reduce else { return }
        let colors: [Color] = [Color(hex: 0xF0508A), Color(hex: 0xC2219A), Color(hex: 0x7A1BB4), Color(hex: 0xFFC93C), Color(hex: 0xFF8A70), Color(hex: 0x4FC3F7)]
        pieces = (0..<90).map { _ in
            Piece(x: .random(in: 0...1), delay: .random(in: 0...0.7), speed: .random(in: 0.7...1.4),
                  drift: .random(in: -18...18), sway: .random(in: 2...5), size: .random(in: 7...12),
                  spin: .random(in: 2...7) * (Bool.random() ? 1 : -1), color: colors.randomElement()!, round: Int.random(in: 0..<5) == 0)
        }
        let now = Date()
        start = now
        Task {
            try? await Task.sleep(for: .seconds(duration + 0.2))
            if start == now { start = nil; pieces = [] }
        }
    }
}
