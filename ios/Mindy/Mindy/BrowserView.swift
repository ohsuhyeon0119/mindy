import SwiftUI

/// Mock booking site (LiveStage test page). Always rendered in light appearance like a web page.
struct SiteView: View {
    var live = false
    @State private var picked = 0
    @State private var cursor = CGPoint(x: 250, y: 200)
    @Environment(\.accessibilityReduceMotion) private var reduce

    private let rows = 7
    private let cols = 13
    private let target = [(4, 7), (4, 8)]

    private func taken(_ r: Int, _ c: Int) -> Bool { (r * 7 + c * 3 + r * c) % 4 == 0 }

    var body: some View {
        VStack(spacing: 0) {
            HStack(spacing: 5) {
                Image(systemName: "lock.fill").font(.system(size: 9))
                Text("livestage.test/booking").font(.system(size: 12))
            }
            .foregroundStyle(Color(hex: 0x55555C))
            .frame(maxWidth: .infinity)
            .frame(height: 30)
            .background(Color(hex: 0xECECF0))

            HStack {
                Text("LiveStage").font(.system(size: 15, weight: .heavy))
                Spacer()
                Text("테스트 계정").font(.system(size: 11))
            }
            .foregroundStyle(.white)
            .padding(.horizontal, 14)
            .frame(height: 38)
            .background(Color(hex: 0x1E1638))

            VStack(alignment: .leading, spacing: 0) {
                Text("Post Malone Live in Seoul").font(.system(size: 15, weight: .bold))
                Text("2026.12.26 (토) 18:00 · LiveStage 홀 · 테스트 공연")
                    .font(.system(size: 10.5)).foregroundStyle(Color(hex: 0x6A6A72)).padding(.top, 3)
                HStack(spacing: 6) {
                    zone("스탠딩 100,000", on: false)
                    zone("지정석 95,000", on: true)
                }
                .padding(.top, 10)

                Text("STAGE")
                    .font(.system(size: 9, weight: .bold)).kerning(2)
                    .foregroundStyle(Color(hex: 0x8A8A94))
                    .frame(width: 200, height: 18)
                    .background(Color(hex: 0xE9E9EE), in: UnevenRoundedRectangle(bottomLeadingRadius: 14, bottomTrailingRadius: 14))
                    .frame(maxWidth: .infinity)
                    .padding(.top, 14)

                seats.padding(.top, 12)

                Divider().padding(.top, 16)
                HStack {
                    VStack(alignment: .leading, spacing: 2) {
                        Text(picked == 2 ? "B구역 5열 8, 9" : "좌석을 선택하세요").font(.system(size: 13, weight: .bold))
                        Text(picked == 2 ? "지정석 2매 · 190,000원" : "지정석 2매").font(.system(size: 11)).foregroundStyle(Color(hex: 0x6A6A72))
                    }
                    Spacer()
                    Text("예매하기")
                        .font(.system(size: 12, weight: .bold))
                        .foregroundStyle(.white)
                        .padding(.horizontal, 14)
                        .frame(height: 32)
                        .background(Color(hex: 0x5B2ED6).opacity(picked == 2 ? 1 : 0.35), in: RoundedRectangle(cornerRadius: 6))
                }
                .padding(.top, 12)
            }
            .padding(14)
            .foregroundStyle(Color(hex: 0x16161A))
            Spacer(minLength: 0)
        }
        .background(Color.white)
        .environment(\.colorScheme, .light)
        .task { await play() }
        .accessibilityElement()
        .accessibilityLabel("예매 사이트. \(picked == 2 ? "B구역 5열 8, 9 선택됨" : "좌석 선택 중")")
    }

    private func zone(_ text: String, on: Bool) -> some View {
        Text(text)
            .font(.system(size: 11, weight: on ? .bold : .regular))
            .foregroundStyle(on ? Color(hex: 0x5B2ED6) : Color(hex: 0x33333A))
            .padding(.horizontal, 9)
            .frame(height: 26)
            .background(RoundedRectangle(cornerRadius: 5).strokeBorder(on ? Color(hex: 0x5B2ED6) : Color(hex: 0xC9C9D0), lineWidth: on ? 1.5 : 1))
    }

    private var seats: some View {
        GeometryReader { geo in
            let gap: CGFloat = 4
            let size = (geo.size.width - gap * CGFloat(cols - 1)) / CGFloat(cols)
            ZStack(alignment: .topLeading) {
                VStack(spacing: gap) {
                    ForEach(0..<rows, id: \.self) { r in
                        HStack(spacing: gap) {
                            ForEach(0..<cols, id: \.self) { c in
                                let index = target.firstIndex { $0 == (r, c) }
                                let on = index.map { $0 < picked } ?? false
                                RoundedRectangle(cornerRadius: 4)
                                    .fill(on ? Color(hex: 0x5B2ED6) : (taken(r, c) ? Color(hex: 0xE6E6EA) : Color(hex: 0xDCD3FB)))
                                    .frame(width: size, height: size)
                                    .scaleEffect(on ? 1.12 : 1)
                                    .overlay {
                                        if on { RoundedRectangle(cornerRadius: 5).strokeBorder(.white, lineWidth: 1.5).scaleEffect(1.12) }
                                    }
                            }
                        }
                    }
                }
                HStack(alignment: .top, spacing: 1) {
                    Image(systemName: "cursorarrow")
                        .font(.system(size: 16, weight: .bold))
                        .foregroundStyle(Color(hex: 0xB81F8C))
                        .shadow(color: .white, radius: 0.5)
                    Text("Mindy")
                        .font(.system(size: 10, weight: .bold))
                        .foregroundStyle(.white)
                        .padding(.horizontal, 7)
                        .padding(.vertical, 2)
                        .background(Theme.grad, in: Capsule())
                        .offset(y: 12)
                }
                .offset(x: cursor.x, y: cursor.y)
                .onChange(of: picked) {
                    // keep the pointer on the last picked seat
                }
                .task(id: geo.size.width) {
                    seatSize = size + gap
                }
            }
        }
        .frame(height: 7 * 26)
    }

    @State private var seatSize: CGFloat = 26

    private func point(_ seat: (Int, Int)) -> CGPoint {
        CGPoint(x: CGFloat(seat.1) * seatSize + seatSize * 0.35, y: CGFloat(seat.0) * seatSize + seatSize * 0.35)
    }

    private func play() async {
        guard live, !reduce else {
            picked = 2
            cursor = point(target[1])
            return
        }
        try? await Task.sleep(for: .milliseconds(700))
        while !Task.isCancelled {
            withAnimation(.easeInOut(duration: 0.9)) { cursor = point(target[0]) }
            try? await Task.sleep(for: .milliseconds(1000))
            withAnimation(Theme.snappy) { picked = 1 }
            try? await Task.sleep(for: .milliseconds(450))
            withAnimation(.easeInOut(duration: 0.45)) { cursor = point(target[1]) }
            try? await Task.sleep(for: .milliseconds(550))
            withAnimation(Theme.snappy) { picked = 2 }
            try? await Task.sleep(for: .seconds(60))
        }
    }
}

struct BrowserView: View {
    @EnvironmentObject private var store: Store
    @Environment(\.dismiss) private var dismiss
    let sid: String
    @State private var manual = false

    private var phase: Int { store.session(sid).phase }
    private var status: String {
        ["좌석 2매 선택 중 · 1 / 3", "식당 예약 중 · 2 / 3", "캘린더 등록 중 · 3 / 3"][min(phase, 2)]
    }

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                CircleButton(symbol: "xmark", label: "닫기") { dismiss() }
                Spacer()
                VStack(spacing: 1) {
                    Text("앱 내 브라우저").font(.callout.weight(.bold))
                    Text(status).font(.caption).foregroundStyle(.secondary).contentTransition(.opacity)
                }
                .animation(Theme.snappy, value: phase)
                Spacer()
                CircleButton(symbol: "ellipsis", label: "더 보기") {}
            }
            .padding(.horizontal, 16)
            .padding(.top, 4)
            .padding(.bottom, 10)

            SiteView(live: true)
                .overlay(alignment: .bottom) {
                    LinearGradient(colors: [.clear, .white], startPoint: .top, endPoint: .bottom).frame(height: 90)
                }
        }
        .background(Theme.base.ignoresSafeArea())
        .safeAreaInset(edge: .bottom) { pill }
    }

    private var pill: some View {
        HStack(spacing: 10) {
            MindyMark(size: 38, circle: true)
            Text(manual ? "직접 조작 중" : "Mindy가 조작 중")
                .font(.subheadline.weight(.medium))
                .foregroundStyle(.white)
                .contentTransition(.opacity)
            Spacer(minLength: 0)
            Button {
                store.stopBooking(sid)
            } label: {
                RoundedRectangle(cornerRadius: 3).fill(.white).frame(width: 12, height: 12)
                    .frame(width: 44, height: 44)
                    .background(Color.white.opacity(0.16), in: Circle())
            }
            .buttonStyle(PressStyle(scale: 0.9, dim: 0.7))
            .accessibilityLabel("중지")
            Button(manual ? "맡기기" : "직접 조작") {
                withAnimation(Theme.snappy) { manual.toggle() }
            }
            .font(.subheadline.weight(.bold))
            .foregroundStyle(.white)
            .padding(.horizontal, 16)
            .frame(height: 44)
            .background(Color.blue, in: Capsule())
            .buttonStyle(PressStyle(scale: 0.96, dim: 0.75))
        }
        .padding(.leading, 8)
        .padding(.trailing, 8)
        .frame(height: 60)
        .background(Color(hex: 0x1C1C1E), in: Capsule())
        .shadow(color: .black.opacity(0.3), radius: 16, y: 8)
        .padding(.horizontal, 14)
        .padding(.bottom, 4)
    }
}
