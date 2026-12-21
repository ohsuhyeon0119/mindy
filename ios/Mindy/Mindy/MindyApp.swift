import SwiftUI

@main
struct MindyApp: App {
    @StateObject private var store = Store()
    @UIApplicationDelegateAdaptor(SystemNotifications.self) private var notifications

    var body: some Scene {
        WindowGroup {
            RootView()
                .environmentObject(store)
                .onOpenURL { store.remote($0) }
                .tint(Theme.tint)
                .task(id: store.live != nil) {
                    if store.live != nil { await notifications.requestPermission() }
                }
                .onReceive(notifications.$pendingProposalID) { id in
                    if let id { store.openFromNotification(id) }
                }
        }
    }
}

struct RootView: View {
    @EnvironmentObject private var store: Store
    @Environment(\.accessibilityReduceMotion) private var reduce

    var body: some View {
        ZStack {
            if store.live != nil && store.liveLast == nil {
                ZStack { Wash(); ProgressView("서버에 연결하고 있습니다") }
            } else if store.onboarded {
                MainView()
                    .transition(reduce ? .opacity : .opacity.combined(with: .scale(scale: 1.03)))
            } else if store.landing {
                LandingView()
                    .transition(reduce ? .opacity : .opacity.combined(with: .scale(scale: 1.04)))
            } else {
                OnboardingView()
                    .transition(reduce ? .opacity : .opacity.combined(with: .offset(y: 24)))
            }
        }
    }
}

struct MainView: View {
    @EnvironmentObject private var store: Store
    @Environment(\.accessibilityReduceMotion) private var reduce

    var body: some View {
        ZStack(alignment: .top) {
            DrawerHost {
                NavigationStack(path: $store.path) {
                    TabsView()
                        .toolbar(.hidden, for: .navigationBar)
                        .navigationDestination(for: Route.self) { route in
                            Group {
                                switch route {
                                case .session(let id): SessionView(sid: id)
                                case .plan(let id): PlanView(sid: id)
                                case .person(let id):
                                    if store.realMode { RealPersonView(personID: id) }
                                    else { PersonView(person: Mock.person(id)) }
                                }
                            }
                            .toolbar(.hidden, for: .navigationBar)
                        }
                }
            }

            if store.banner {
                BannerView()
                    .transition(reduce ? .opacity : .move(edge: .top).combined(with: .opacity))
                    .zIndex(3)
            }

            ConfettiView(trigger: store.confetti)
                .allowsHitTesting(false)
                .ignoresSafeArea()
                .zIndex(4)
        }
        .sensoryFeedback(.success, trigger: store.confetti)
        .alert("Mindy", isPresented: Binding(get: { store.notice != nil }, set: { if !$0 { store.notice = nil } })) {
            Button("확인", role: .cancel) {}
        } message: {
            Text(store.notice ?? "")
        }
    }
}

/// In-app stand-in for the system notification.
struct BannerView: View {
    @EnvironmentObject private var store: Store
    @Environment(\.accessibilityReduceMotion) private var reduce
    @State private var y: CGFloat = 0

    var body: some View {
        Button {
            guard !store.dragging else { return }
            withAnimation(Theme.spring) {
                store.banner = false
                store.openProposal = store.bannerProposal ?? "concert"
            }
            store.goHome()
        } label: {
            HStack(alignment: .top, spacing: 12) {
                MindyMark(size: 40)
                VStack(alignment: .leading, spacing: 2) {
                    HStack {
                        Text("Mindy").font(.subheadline.weight(.semibold))
                        Spacer()
                        Text("지금").font(.caption).foregroundStyle(.secondary)
                    }
                    Text(store.bannerText ?? "지은이 지정석이 편하겠다고 했습니다. 지은과의 관계를 위한 다음 행동을 제안합니다.")
                        .font(.subheadline)
                        .multilineTextAlignment(.leading)
                        .fixedSize(horizontal: false, vertical: true)
                }
            }
            .foregroundStyle(.primary)
            .padding(14)
            .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 26, style: .continuous))
            .shadow(color: .black.opacity(0.16), radius: 18, y: 8)
        }
        .buttonStyle(PressStyle())
        .padding(.horizontal, 10)
        .padding(.top, 4)
        .offset(y: y)
        .simultaneousGesture(dismissDrag)
        .accessibilityAction(named: "닫기") { withAnimation(Theme.spring) { store.banner = false } }
        .task(id: store.bannerGeneration) {
            try? await Task.sleep(for: .seconds(6))
            guard !Task.isCancelled else { return }
            withAnimation(reduce ? .easeOut(duration: 0.2) : Theme.spring) { store.banner = false }
        }
    }

    /// 들어온 쪽인 위로 밀어 치운다. 아래로는 고무줄처럼 버틴다.
    private var dismissDrag: some Gesture {
        DragGesture(minimumDistance: 8)
            .onChanged { value in
                store.dragBegan()
                let t = value.translation.height
                y = t > 0 ? Theme.rubber(t, dimension: 120) : t
            }
            .onEnded { value in
                store.dragEnded()
                let velocity = value.velocity.height
                if y + Theme.project(velocity) < -50 {
                    withAnimation(reduce ? .easeOut(duration: 0.2) : Theme.flick(from: y, to: -220, velocity: velocity)) {
                        store.banner = false
                    }
                } else {
                    withAnimation(reduce ? .easeOut(duration: 0.2) : Theme.flick(from: y, to: 0, velocity: velocity)) { y = 0 }
                }
            }
    }
}

// MARK: - Tabs

struct TabsView: View {
    @EnvironmentObject private var store: Store
    @Environment(\.accessibilityReduceMotion) private var reduce

    var body: some View {
        ZStack(alignment: .bottom) {
            Wash()
            Group {
                if store.live != nil && store.liveLast == nil {
                    ProgressView("서버에 연결하고 있습니다")
                } else {
                    switch store.tab {
                    case .home: HomeView()
                    case .calendar:
                        if store.realMode { RealCalendarView() } else { CalendarView() }
                    case .people:
                        if store.realMode { RealPeopleView() } else { PeopleView() }
                    }
                }
            }
            .transition(reduce ? .opacity : .opacity.combined(with: .scale(scale: 0.985)))
            .id(store.tab)

            if store.snoozed != nil && store.tab == .home {
                UndoToast()
                    .padding(.bottom, 74)
                    .transition(reduce ? .opacity : .move(edge: .bottom).combined(with: .opacity))
                    .zIndex(1)
            }

            FloatingTabBar()
                .padding(.bottom, 2)
                .zIndex(2)
        }
    }
}

struct FloatingTabBar: View {
    @EnvironmentObject private var store: Store
    @Namespace private var ns

    private let tabs: [(MainTab, String, String)] = [
        (.home, "rectangle.stack", "홈"),
        (.calendar, "calendar", "캘린더"),
        (.people, "person", "사람"),
    ]

    var body: some View {
        HStack(spacing: 2) {
            ForEach(tabs, id: \.0) { tab, symbol, name in
                let on = store.tab == tab
                Button {
                    withAnimation(Theme.snappy) { store.tab = tab }
                } label: {
                    Image(systemName: symbol)
                        .symbolVariant(on ? .fill : .none)
                        .font(.system(size: 21, weight: .medium))
                        .foregroundStyle(on ? Theme.tint : Color.primary)
                        .frame(width: 84, height: 50)
                        .background {
                            if on {
                                Capsule().fill(Theme.fill2).matchedGeometryEffect(id: "tab", in: ns)
                            }
                        }
                        .contentShape(Capsule())
                }
                .buttonStyle(PressStyle())
                .accessibilityLabel(name)
                .accessibilityAddTraits(on ? .isSelected : [])
            }
        }
        .padding(5)
        .background(.ultraThinMaterial, in: Capsule())
        .overlay(Capsule().strokeBorder(Theme.sep.opacity(0.5), lineWidth: 0.5))
        .shadow(color: Color(hex: 0x3C1450, alpha: 0.14), radius: 16, y: 8)
        .sensoryFeedback(.selection, trigger: store.tab)
    }
}

/// Top row shared by the three root screens.
struct RootHeader<Trailing: View>: View {
    @EnvironmentObject private var store: Store
    var title: String? = nil
    var showMark = false
    @ViewBuilder var trailing: () -> Trailing

    var body: some View {
        HStack(spacing: 12) {
            CircleButton(symbol: "line.3.horizontal", label: "세션 목록") {
                withAnimation(Theme.spring) { store.drawerOpen = true }
            }
            if let title {
                Text(title)
                    .font(.title2.weight(.bold))
                    .lineLimit(1)
                    .minimumScaleFactor(0.75)
                    .accessibilityAddTraits(.isHeader)
            }
            Spacer(minLength: 0)
            trailing()
        }
        .overlay {
            if showMark {
                VStack(spacing: -6) {
                    MindyMark(size: 46, circle: true)
                        .shadow(color: .black.opacity(0.16), radius: 8, y: 5)
                    Text("Mindy")
                        .font(.footnote.weight(.bold))
                        .padding(.horizontal, 11)
                        .padding(.vertical, 3)
                        .background(.ultraThinMaterial, in: Capsule())
                        .overlay(Capsule().strokeBorder(Theme.sep.opacity(0.5), lineWidth: 0.5))
                }
                .offset(y: 6)
            }
        }
        .padding(.horizontal, 16)
        .padding(.top, 4)
        .padding(.bottom, 6)
    }
}

extension RootHeader where Trailing == EmptyView {
    init(title: String? = nil, showMark: Bool = false) {
        self.init(title: title, showMark: showMark) { EmptyView() }
    }
}

// MARK: - Drawer

/// 화면 전체를 감싸고 왼쪽에서 세션 목록을 꺼낸다.
/// 손가락을 1:1로 따라가고, 놓은 속도로 열지 닫을지 정하며, 움직이는 중에도 다시 잡을 수 있다.
struct DrawerHost<Content: View>: View {
    @EnvironmentObject private var store: Store
    @Environment(\.accessibilityReduceMotion) private var reduce
    @ViewBuilder var content: () -> Content

    @State private var x: CGFloat = -304
    @State private var live = LiveValue(-304)
    @State private var dragStart: CGFloat?
    @State private var horizontal: Bool?
    private let width: CGFloat = 304

    private var progress: CGFloat { max(0, min(1, (x + width) / width)) }

    var body: some View {
        ZStack(alignment: .leading) {
            Color.black.ignoresSafeArea()

            // 목록이 열리면 뒤 화면이 한 걸음 물러난다.
            content()
                .ignoresSafeArea()
                .clipShape(RoundedRectangle(cornerRadius: reduce ? 0 : 44 * progress, style: .continuous))
                .scaleEffect(reduce ? 1 : 1 - 0.06 * progress)
                .ignoresSafeArea()
                .accessibilityHidden(store.drawerOpen)

            Color.black.opacity(0.28 * progress)
                .ignoresSafeArea()
                .allowsHitTesting(store.drawerOpen)
                .onTapGesture { settle(false) }
                .accessibilityLabel("닫기")
                .accessibilityAddTraits(.isButton)
                .accessibilityHidden(!store.drawerOpen)

            DrawerView()
                .frame(width: width)
                .frame(maxHeight: .infinity)
                .background(
                    UnevenRoundedRectangle(bottomTrailingRadius: 32, topTrailingRadius: 32, style: .continuous)
                        .fill(.regularMaterial)
                        .padding(.leading, -80) // 살짝 넘칠 때 왼쪽이 비지 않게
                        .ignoresSafeArea()
                        .shadow(color: .black.opacity(0.22 * progress), radius: 30, x: 10)
                )
                .modifier(LiveOffset(x: x, liveX: live))
                .accessibilityHidden(!store.drawerOpen)

            // 첫 화면에서는 왼쪽 끝을 끌어 연다. 안쪽 화면에서는 같은 자리가 뒤로 가기다.
            if !store.drawerOpen && store.path.isEmpty {
                Color.clear
                    .frame(width: 18)
                    .frame(maxHeight: .infinity)
                    .contentShape(Rectangle())
                    .gesture(drag)
                    .accessibilityHidden(true)
            }
        }
        .simultaneousGesture(drag, including: store.drawerOpen ? .all : .subviews)
        .onAppear { if store.drawerOpen { place(0) } }
        .onChange(of: store.drawerOpen) { _, open in
            let target: CGFloat = open ? 0 : -width
            if x != target { withAnimation(reduce ? .easeOut(duration: 0.2) : Theme.spring) { x = target } }
        }
    }

    private func place(_ value: CGFloat) {
        var t = Transaction()
        t.disablesAnimations = true
        withTransaction(t) { x = value }
        live.value = value
    }

    private func settle(_ open: Bool, velocity: CGFloat? = nil) {
        let target: CGFloat = open ? 0 : -width
        let animation: Animation
        if reduce {
            animation = .easeOut(duration: 0.2)
        } else if let velocity {
            animation = Theme.flick(from: x, to: target, velocity: velocity)
        } else {
            animation = Theme.spring
        }
        withAnimation(animation) {
            x = target
            store.drawerOpen = open
        }
    }

    private var drag: some Gesture {
        DragGesture(minimumDistance: 10)
            .onChanged { value in
                if horizontal == nil { horizontal = abs(value.translation.width) > abs(value.translation.height) }
                guard horizontal == true else { return }
                store.dragBegan()
                // 움직이는 중이었다면 지금 보이는 자리에서 이어 잡는다.
                if dragStart == nil { dragStart = live.value - value.translation.width }
                let raw = (dragStart ?? 0) + value.translation.width
                place(raw > 0 ? Theme.rubber(raw, dimension: width) : max(raw, -width))
            }
            .onEnded { value in
                defer { dragStart = nil; horizontal = nil }
                guard horizontal == true, dragStart != nil else { return }
                store.dragEnded()
                let velocity = value.velocity.width
                settle(x + Theme.project(velocity) > -width / 2, velocity: velocity)
            }
    }
}

struct DrawerView: View {
    @EnvironmentObject private var store: Store
    @State private var confirmReset = false

    private var active: [Proposal] { store.proposals }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 8) {
                Image(systemName: "magnifyingglass")
                Text("검색")
                Spacer()
            }
            .font(.body)
            .foregroundStyle(.secondary)
            .padding(.horizontal, 12)
            .frame(height: 40)
            .background(Theme.fill, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
            .padding(.horizontal, 16)
            .padding(.top, 10)

            ScrollView {
                VStack(alignment: .leading, spacing: 2) {
                    if !active.isEmpty {
                        header("진행 중")
                        ForEach(Array(active.enumerated()), id: \.element.id) { index, p in
                            row(initial: store.person(p.personID).initial, color: store.person(p.personID).color,
                                title: p.action, sub: store.sessions[p.id]?.status.map { "\(store.person(p.personID).name) · \($0)" } ?? p.sub) {
                                store.open(p.id)
                            }
                            .reveal(0.04 * Double(index))
                        }
                    }
                    if store.realMode {
                        let archived = (store.liveLast?.proposals ?? []).filter { !$0.open }
                        if !archived.isEmpty {
                            header("지난 세션")
                            ForEach(archived, id: \.id) { p in
                                let person = store.person(p.person_app_id)
                                row(initial: person.initial, color: person.color, title: p.title,
                                    sub: person.name) { store.open(p.id) }
                            }
                        }
                    } else {
                        header("지난 세션")
                        if store.booked {
                            row(initial: "지", color: 0xC4365A, title: "콘서트 데이트 예약", sub: "지은 · 예약 완료") { store.open("concert") }
                        }
                        row(initial: "엄", color: 0x2E9C7A, title: "엄마 생신 저녁", sub: "11월 · 예약 완료") {}
                            .reveal(0.16)
                    }
                }
                .padding(.top, 8)
            }

            HStack(spacing: 10) {
                Avatar(initial: String(store.userName.prefix(1)), color: 0x6B6F7B, size: 34)
                Text(store.userName.isEmpty ? "나" : store.userName).font(.body.weight(.semibold))
                Spacer()
                Button { confirmReset = true } label: {
                    Image(systemName: "gearshape")
                        .font(.system(size: 19))
                        .foregroundStyle(.secondary)
                        .frame(width: 44, height: 44)
                }
                .buttonStyle(PressStyle(scale: 0.9, dim: 0.6))
                .accessibilityLabel("설정")
            }
            .padding(.leading, 16)
            .padding(.trailing, 6)
            .padding(.bottom, 4)
        }
        .confirmationDialog("설정", isPresented: $confirmReset) {
            Button("온보딩 다시 보기") { store.resetOnboarding() }
            Button("취소", role: .cancel) {}
        }
    }

    private func header(_ text: String) -> some View {
        Text(text)
            .font(.footnote.weight(.semibold))
            .foregroundStyle(.secondary)
            .padding(.horizontal, 20)
            .padding(.top, 16)
            .padding(.bottom, 4)
    }

    private func row(initial: String, color: UInt32, title: String, sub: String, action: @escaping () -> Void) -> some View {
        Button { if !store.dragging { action() } } label: {
            HStack(spacing: 12) {
                Avatar(initial: initial, color: color, size: 30)
                VStack(alignment: .leading, spacing: 1) {
                    Text(title).font(.body.weight(.medium)).foregroundStyle(.primary)
                    Text(sub).font(.footnote).foregroundStyle(.secondary)
                }
                Spacer()
            }
            .padding(.horizontal, 20)
            .frame(minHeight: 54)
            .contentShape(Rectangle())
        }
        .buttonStyle(PressStyle())
    }
}

// MARK: - Landing

/// First screen on first launch: the mark in the centre and one line saying what Mindy is.
struct LandingView: View {
    @EnvironmentObject private var store: Store
    @Environment(\.accessibilityReduceMotion) private var reduce
    @State private var shown = false
    @State private var float = false

    var body: some View {
        ZStack {
            Wash()
            Circle()
                .fill(RadialGradient(colors: [Color(hex: 0xC2219A, alpha: 0.28), .clear], center: .center, startRadius: 0, endRadius: 190))
                .frame(width: 380, height: 380)
                .scaleEffect(float ? 1.08 : 0.94)
                .opacity(shown ? 1 : 0)
                .offset(y: -60)

            VStack(spacing: 0) {
                MindyMark(size: 116)
                    .shadow(color: Color(hex: 0x961E96, alpha: 0.34), radius: 26, y: 18)
                    .scaleEffect(shown ? 1 : 0.6)
                    .opacity(shown ? 1 : 0)
                    .offset(y: float ? -5 : 5)
                    .animation(.spring(response: 0.55, dampingFraction: 1), value: shown)
                Text("인간관계를 관리하는 에이전트, Mindy")
                    .font(.title3.weight(.semibold))
                    .multilineTextAlignment(.center)
                    .padding(.top, 30)
                    .padding(.horizontal, 30)
                    .opacity(shown ? 1 : 0)
                    .offset(y: shown ? 0 : 12)
                    .animation(Theme.spring.delay(0.4), value: shown)
            }
            .offset(y: -60)
            .accessibilityElement(children: .combine)
        }
        .safeAreaInset(edge: .bottom) {
            Button("시작하기") {
                withAnimation(Theme.spring) { store.landing = false }
            }
            .buttonStyle(GradButtonStyle())
            .padding(.horizontal, 20)
            .padding(.bottom, 10)
            .opacity(shown ? 1 : 0)
            .offset(y: shown ? 0 : 20)
            .animation(Theme.spring.delay(0.6), value: shown)
        }
        .onAppear {
            shown = true
            guard !reduce else { return }
            withAnimation(.easeInOut(duration: 2.6).repeatForever(autoreverses: true)) { float = true }
        }
    }
}
