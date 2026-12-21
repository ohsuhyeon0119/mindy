import SwiftUI

/// 앱 상태. 기본은 목업 데이터로 돌고, -mindyServer 인자를 주면 백엔드의 상태를 따른다(StoreLive.swift).
@MainActor
final class Store: ObservableObject {
    @Published var onboarded: Bool { didSet { UserDefaults.standard.set(onboarded, forKey: "mindy.onboarded") } }
    @Published var userName: String {
        didSet {
            // Real-mode identity belongs to its backend, not the demo profile.
            if liveLast?.mode != "real" { UserDefaults.standard.set(userName, forKey: "mindy.userName") }
        }
    }

    @Published var proposals: [Proposal] = []
    @Published var openProposal: String?
    @Published var sessions: [String: SessionState] = [:]
    @Published var path: [Route] = []
    @Published var tab: MainTab = .home
    @Published var drawerOpen = false
    @Published var banner = false
    @Published var bannerGeneration = 0
    @Published var booked = false
    @Published var confetti = 0
    @Published var browserOpen = false
    @Published var notice: String?
    @Published var onboardingStep = 0
    @Published var landing = true

    // 백엔드 연결 (StoreLive.swift)
    @Published var bannerText: String?
    /// 밖에서 넣어 준 입력. 열린 세션이 입력창에 한 글자씩 적고 보낸다.
    @Published var injected: String?
    @Published var injectedName: String?
    var bannerProposal: String?
    var pendingNotificationProposal: String?
    var live: LiveClient?
    var liveAll: [String: Proposal] = [:]
    @Published var liveLast: LiveState?
    var liveCursor: [String: LiveCursor] = [:]
    var liveHidden: Set<String> = []
    var liveNotifs: Set<Int> = []
    var liveFirst = true
    var liveHandshakeDone = false
    var livePicked: [String: String] = [:]
    /// 앱 안에서 여는 웹 화면 (출처 링크, 에이전트가 조작 중인 예매 화면)
    @Published var webURL: WebTarget?

    /// 방금 미룬 제안. 잠깐 동안 되돌릴 수 있다.
    struct Snoozed: Equatable {
        let proposal: Proposal
        let index: Int
        let swiped: Bool
    }
    @Published var snoozed: Snoozed?
    @Published var snoozeCount = 0
    private var undoTask: Task<Void, Never>?

    /// 끄는 동안과 그 직후에는 손 밑의 버튼이 눌린 것으로 치지 않는다.
    private(set) var dragging = false
    private var dragEnd: Task<Void, Never>?

    func dragBegan() { dragEnd?.cancel(); dragging = true }
    func dragEnded() {
        dragEnd?.cancel()
        dragEnd = Task {
            try? await Task.sleep(for: .milliseconds(150))
            if !Task.isCancelled { dragging = false }
        }
    }

    private var runTask: Task<Void, Never>?
    private var scriptTasks: [String: Task<Void, Never>] = [:]

    init() {
        let d = UserDefaults.standard
        onboarded = d.bool(forKey: "mindy.onboarded")
        userName = d.string(forKey: "mindy.userName") ?? ""
        if let server = d.string(forKey: "mindyServer") { startLive(server); return }
        if onboarded { proposals = Mock.proposals; openProposal = "concert" }
        if let screen = d.string(forKey: "mindyScreen") { seed(screen) }
    }

    // MARK: Lookups

    var realMode: Bool { liveLast?.mode == "real" }

    func person(_ id: String) -> Person {
        guard realMode else { return Mock.person(id) }
        let person = liveLast?.people.first { $0.id == id }
        let name = person?.name ?? liveLast?.proposals.first { $0.person_app_id == id }?.person_name ?? "알 수 없음"
        return Person(id: id, name: name, initial: String(name.prefix(1)), color: 0xC1207F,
                      relation: person?.relation ?? "", rhythm: "", last: "")
    }

    func proposal(_ id: String) -> Proposal {
        if live != nil, let p = liveAll[id] { return p }
        return Mock.proposals.first { $0.id == id } ?? Mock.proposals[0]
    }

    func session(_ id: String) -> SessionState {
        sessions[id] ?? SessionState()
    }

    func mutate(_ id: String, _ change: (inout SessionState) -> Void) {
        var s = sessions[id] ?? SessionState()
        change(&s)
        sessions[id] = s
    }

    func ensureSession(_ id: String) {
        guard sessions[id] == nil else { return }
        if live != nil {
            var s = SessionState()
            s.sub = proposal(id).sub
            sessions[id] = s
            if let last = liveLast { applyLive(last) }
            return
        }
        var s = SessionState()
        s.items = [ChatItem(kind: Mock.opening(id), fresh: true)]
        s.sub = proposal(id).sub
        if id == "concert" { s.step = 1; s.sub = "지은 · 12월 26일 · 240,000원" }
        sessions[id] = s
    }

    // MARK: Onboarding

    func finishOnboarding(name: String) {
        userName = name.trimmingCharacters(in: .whitespaces)
        withAnimation(.easeInOut(duration: 0.45)) { onboarded = true }
        if let live {      // 백엔드와 연결돼 있으면 이름만 알리고 실제 제안을 기다린다
            Task { await live.act("name", userName) }
            return
        }
        Task {
            try? await Task.sleep(for: .seconds(3.2))
            withAnimation(Theme.spring) {
                proposals = Mock.proposals
                openProposal = "concert"
                banner = true
            }
            try? await Task.sleep(for: .seconds(6))
            withAnimation(Theme.spring) { banner = false }
        }
    }

    func resetOnboarding() {
        runTask?.cancel()
        scriptTasks.values.forEach { $0.cancel() }
        sessions = [:]
        proposals = []
        path = []
        tab = .home
        booked = false
        drawerOpen = false
        onboardingStep = 0
        landing = true
        withAnimation(.easeInOut(duration: 0.4)) { onboarded = false }
    }

    // MARK: Navigation

    func open(_ sid: String) {
        ensureSession(sid)
        withAnimation(Theme.spring) { drawerOpen = false }
        path = [.session(sid)]
    }

    /// 서버 상태가 아직 로드 중이면 첫 동기화 후 해당 제안을 연다.
    func openFromNotification(_ id: String) {
        pendingNotificationProposal = id
        if live == nil, let server = UserDefaults.standard.string(forKey: "mindy.lastLiveServer") {
            startLive(server)
        }
        if let state = liveLast { openPendingNotification(in: state) }
    }

    func openPendingNotification(in state: LiveState) {
        guard let id = pendingNotificationProposal,
              state.proposals.contains(where: { $0.id == id }) else { return }
        pendingNotificationProposal = nil
        liveHidden.remove(id)
        openProposal = id
        open(id)
    }

    func goHome() {
        path = []
        withAnimation(Theme.snappy) { tab = .home }
    }

    func snooze(_ id: String, undoable: Bool = false, swiped: Bool = false) {
        guard let index = proposals.firstIndex(where: { $0.id == id }) else { return }
        let removed = proposals[index]
        withAnimation(Theme.spring) {
            proposals.remove(at: index)
            if openProposal == id { openProposal = proposals.first?.id }
            snoozed = undoable ? Snoozed(proposal: removed, index: index, swiped: swiped) : nil
        }
        undoTask?.cancel()
        guard undoable else { return }
        snoozeCount += 1
        undoTask = Task {
            try? await Task.sleep(for: .seconds(5))
            if Task.isCancelled { return }
            withAnimation(Theme.spring) { snoozed = nil }
        }
    }

    func undoSnooze() {
        guard let s = snoozed else { return }
        undoTask?.cancel()
        withAnimation(Theme.spring) {
            proposals.insert(s.proposal, at: min(s.index, proposals.count))
            openProposal = s.proposal.id
        }
        // 카드가 돌아오는 방향을 정한 뒤에 지운다.
        Task {
            try? await Task.sleep(for: .milliseconds(500))
            if snoozed == s { snoozed = nil }
        }
    }

    // MARK: Scripted conversation

    /// Appends items one by one with a typing pause before each reply.
    private func run(_ sid: String, _ kinds: [ChatItem.Kind], typed: Bool = false, then: (() -> Void)? = nil) {
        scriptTasks[sid]?.cancel()
        scriptTasks[sid] = Task {
            for kind in kinds {
                if Task.isCancelled { return }
                if case .me = kind {
                    withAnimation(Theme.spring) { mutate(sid) { $0.items.append(ChatItem(kind: kind, fresh: true, typed: typed)) } }
                    try? await Task.sleep(for: .milliseconds(200))
                    continue
                }
                if case .stamp = kind {
                    withAnimation(Theme.spring) { mutate(sid) { $0.items.append(ChatItem(kind: kind, fresh: true)) } }
                    continue
                }
                withAnimation(Theme.snappy) { mutate(sid) { $0.typing = true } }
                try? await Task.sleep(for: .milliseconds(360))
                if Task.isCancelled { mutate(sid) { $0.typing = false }; return }
                withAnimation(Theme.spring) {
                    mutate(sid) { $0.typing = false; $0.items.append(ChatItem(kind: kind, fresh: true)) }
                }
                try? await Task.sleep(for: .milliseconds(240))
            }
            then?()
        }
    }

    func startUpdate() {
        guard !session("concert").updated else { return }
        mutate("concert") { $0.updated = true }
        run("concert", Mock.updateItems)
    }

    func userSaid(_ sid: String, _ text: String) {
        let t = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !t.isEmpty else { return }
        if live != nil { liveSay(sid, t, typed: true); return }
        run(sid, [.me(t), .ai(AIMessage(text: "지금은 준비된 선택지로만 진행할 수 있습니다."))], typed: true)
    }

    func act(_ act: Act, sid: String, item: UUID) {
        if act != .openPlan && act != .openCalendar && act != .openMessenger {
            mutate(sid) { $0.answered.insert(item); $0.chosen[item] = act }
        }
        if live != nil, liveAct(act, sid: sid) { return }
        switch act {
        case .openPlan:
            path.append(.plan(sid))
        case .later:
            path = []
            snooze(sid)
        case .bookNow:
            mutate(sid) { $0.step = 2 }
            run(sid, [.me("이대로 예약해줘"), Mock.approvalItem(restaurant: session(sid).restaurant)])
        case .findRestaurant:
            run(sid, Mock.restaurantItems)
        case .pick(let name):
            let over = name == "파스타 룸 테스트"
            let total = over ? 252_000 : 244_000
            mutate(sid) { $0.restaurant = name; $0.total = total }
            withAnimation(Theme.spring) { mutate(sid) { $0.sub = "지은 · 12월 26일 · \(Mock.won(total))" } }
            let line = over ? "식당을 변경했습니다. 합계 252,000원으로 예산을 2,000원 넘습니다." : "식당을 변경했습니다. 합계 244,000원, 예산 이내입니다."
            run(sid, [.me(name), .ai(AIMessage(text: line)), Mock.askBooking(text: "이대로 예약할까요?", full: false)])
        case .keepRestaurant:
            run(sid, [.me("지금 식당 그대로"), Mock.askBooking(text: "테스트 트라토리아로 유지합니다. 이대로 예약할까요?", full: false)])
        case .approve:
            startBooking(sid)
        case .notYet:
            mutate(sid) { $0.step = 1 }
            run(sid, [.me("아직"), .ai(AIMessage(text: "알겠습니다. 준비되면 말씀해 주세요.", options: [Option(title: "이대로 예약해줘", act: .bookNow)]))])
        case .drop:
            mutate(sid) { $0.status = "접음"; $0.step = 0 }
            run(sid, [.me("이 계획은 접을게"), .ai(AIMessage(text: "계획을 접었습니다. 지은이 한 말은 계속 기억해 둡니다."))]) { [weak self] in
                self?.snooze(sid)
            }
        case .openMessenger:
            let person = proposal(sid).personID
            let destination: String
            if realMode {
                switch liveLast?.people.first(where: { $0.id == person })?.messenger {
                case "kakao": destination = "kakaotalk://"
                case "instagram": destination = "instagram://"
                default:
                    notice = "연결된 메신저가 없습니다. 직접 대화 앱을 열어 주세요."
                    return
                }
            } else {
                destination = "mocktalk://chat/\(person)"
            }
            if let url = URL(string: destination) {
                UIApplication.shared.open(url) { [weak self] ok in
                    if !ok {
                        Task { @MainActor in
                            self?.notice = self?.realMode == true
                                ? "메신저 앱을 열 수 없습니다. 직접 앱을 열어 주세요."
                                : "MockTalk 앱이 설치되어 있지 않습니다."
                        }
                    }
                }
            }
        case .openCalendar:
            path = []
            withAnimation(Theme.snappy) { tab = .calendar }
        case .contacted:
            mutate(sid) { $0.status = "완료" }
            run(sid, [.me("이미 연락했어"), .ai(AIMessage(text: "잘하셨습니다. 기억해 두겠습니다."))]) { [weak self] in
                self?.snooze(sid)
            }
        case .evening:
            mutate(sid) { $0.status = "오후 7시에 다시" }
            run(sid, [.me("저녁에 다시"), .ai(AIMessage(text: "오후 7시에 다시 알려 드립니다."))]) { [weak self] in
                self?.snooze(sid)
            }
        case .showGifts:
            run(sid, [.me("후보 보기")] + Mock.giftItems)
        case .pickGift(let name):
            mutate(sid) { $0.status = "정함" }
            run(sid, [.me(name), .ai(AIMessage(text: "\(name)로 정했습니다. 주문은 직접 해 주세요. 12월 16일에 다시 알려 드립니다."))]) { [weak self] in
                self?.snooze(sid)
            }
        }
    }

    // MARK: Booking run

    private func startBooking(_ sid: String) {
        mutate(sid) { $0.step = 3; $0.status = "예약 중"; $0.running = true; $0.phase = 0 }
        run(sid, [.me("승인하고 예약"), .browser,
                  .ai(AIMessage(text: "티켓 예매를 시작했습니다. 앱을 나가도 계속 진행하고, 끝나면 알림을 보냅니다.")),
                  .pending])
        runTask?.cancel()
        runTask = Task {
            try? await Task.sleep(for: .seconds(5.5))
            if Task.isCancelled { return }
            withAnimation(Theme.spring) { mutate(sid) { $0.phase = 1 } }
            try? await Task.sleep(for: .seconds(3))
            if Task.isCancelled { return }
            withAnimation(Theme.spring) { mutate(sid) { $0.phase = 2 } }
            try? await Task.sleep(for: .seconds(2.2))
            if Task.isCancelled { return }
            finishBooking(sid)
        }
    }

    private func finishBooking(_ sid: String) {
        browserOpen = false
        let restaurant = session(sid).restaurant
        withAnimation(Theme.spring) {
            mutate(sid) {
                $0.items.removeAll { $0.kind == .browser || $0.kind == .pending }
                $0.running = false
                $0.step = 4
                $0.status = "완료"
            }
            booked = true
        }
        run(sid, Mock.resultItems(restaurant: restaurant)) { [weak self] in
            self?.snooze(sid)
        }
        Task {
            try? await Task.sleep(for: .milliseconds(450))
            confetti += 1
        }
    }

    func stopBooking(_ sid: String) {
        runTask?.cancel()
        scriptTasks[sid]?.cancel()
        browserOpen = false
        withAnimation(Theme.spring) {
            mutate(sid) {
                $0.items.removeAll { $0.kind == .browser || $0.kind == .pending }
                $0.running = false
                $0.typing = false
                $0.step = 2
                $0.status = nil
            }
        }
        run(sid, [.ai(AIMessage(text: "중지했습니다. 결제 전이라 예약된 것은 없습니다.",
                                options: [Option(title: "승인하고 예약", act: .approve, primary: true),
                                          Option(title: "이 계획은 접을게", act: .drop)]))])
    }

    /// Plays the concert flow by itself. Used to check the scripted path without tapping.
    private func autoDemo() {
        func tap(_ act: Act) {
            guard let item = session("concert").items.last(where: {
                if case .ai(let m) = $0.kind { return m.options.contains { $0.act == act } }
                return false
            }) else { return }
            self.act(act, sid: "concert", item: item.id)
        }
        Task {
            try? await Task.sleep(for: .seconds(1)); path = [.session("concert")]
            try? await Task.sleep(for: .seconds(2)); startUpdate()
            try? await Task.sleep(for: .seconds(9)); tap(.findRestaurant)
            try? await Task.sleep(for: .seconds(7)); tap(.pick("테스트 오스테리아"))
            try? await Task.sleep(for: .seconds(5)); tap(.bookNow)
            try? await Task.sleep(for: .seconds(4)); tap(.approve)
        }
    }

    // MARK: Debug seeding (launch with `-mindyScreen <name>`)

    private func seed(_ screen: String) {
        func items(_ kinds: [ChatItem.Kind]) -> [ChatItem] { kinds.map { ChatItem(kind: $0) } }
        if screen == "landing" { onboarded = false; landing = true; return }
                if screen.hasPrefix("onboarding") {
            onboarded = false
            landing = false
            onboardingStep = Int(screen.dropFirst("onboarding".count)) ?? 0
            return
        }
        onboarded = true
        if userName.isEmpty { userName = "민준" }
        proposals = Mock.proposals
        openProposal = "concert"
        ensureSession("concert")
        var s = sessions["concert"]!
        s.items = items([Mock.opening("concert")])
        if screen == "auto" { autoDemo() }
        switch screen {
        case "quiet": proposals = []
        case "undo": snoozed = Snoozed(proposal: proposals.removeFirst(), index: 0, swiped: true); openProposal = proposals.first?.id
        case "drawer": drawerOpen = true
        case "banner": banner = true
        case "calendar": tab = .calendar
        case "people": tab = .people
        case "person": tab = .people; path = [.person("jieun")]
        case "session": path = [.session("concert")]
        case "nudge": ensureSession("nudge"); sessions["nudge"]!.items = items([Mock.opening("nudge")]); path = [.session("nudge")]
        case "plan": path = [.session("concert"), .plan("concert")]
        case "update":
            s.items = items(Mock.updateItems); s.updated = true; path = [.session("concert")]
        case "options":
            s.items = items(Mock.restaurantItems); s.updated = true; path = [.session("concert")]
        case "approve":
            s.items = items([.me("좋아, 이대로 예약해줘"), Mock.approvalItem(restaurant: "테스트 오스테리아")])
            s.step = 2; s.updated = true; s.sub = "지은 · 12월 26일 · 244,000원"; path = [.session("concert")]
        case "run", "browser":
            s.items = items([.me("승인하고 예약"), .browser, .ai(AIMessage(text: "티켓 예매를 시작했습니다. 앱을 나가도 계속 진행하고, 끝나면 알림을 보냅니다.")), .pending])
            s.step = 3; s.status = "예약 중"; s.running = true; s.updated = true; s.sub = "지은 · 12월 26일 · 244,000원"
            path = [.session("concert")]
            browserOpen = screen == "browser"
        case "result":
            s.items = items(Mock.resultItems(restaurant: "테스트 오스테리아"))
            s.step = 4; s.status = "완료"; s.updated = true; s.sub = "지은 · 12월 26일 · 244,000원"
            booked = true; path = [.session("concert")]
            Task { try? await Task.sleep(for: .seconds(1)); confetti += 1 }
        default: break
        }
        sessions["concert"] = s
    }
}
