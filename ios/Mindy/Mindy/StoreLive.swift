import SwiftUI

/// 백엔드와 연결된 동안의 동작. 화면은 그대로 두고, 목업 대본 대신 서버 상태를 옮겨 그린다.
extension Store {
    func startLive(_ server: String) {
        // 알림을 눌러 앱이 새로 시작돼도 마지막 서버에서 제안을 찾는다.
        UserDefaults.standard.set(server, forKey: "mindy.lastLiveServer")
        live = LiveClient(base: server)
        liveLast = nil
        liveHandshakeDone = false
        landing = false
        onboarded = false                 // 서버 종류와 이름을 확인한 뒤 시작한다
        onboardingStep = 0
        proposals = []
        Task {
            while true {
                if let state = await live?.state(), state.loaded { applyLive(state) }
                for url in await live?.remote() ?? [] { remote(url) }
                try? await Task.sleep(for: .milliseconds(sessions.values.contains { $0.typing } ? 220 : 700))
            }
        }
    }

    func applyLive(_ s: LiveState) {
        liveLast = s
        if !liveHandshakeDone {
            liveHandshakeDone = true
            if s.mode == "real" {
                userName = s.user_name ?? ""
            } else if userName.isEmpty {
                userName = s.user_name ?? ""
            }
            onboarded = !userName.isEmpty
            if s.mode != "real", onboarded, s.user_name != userName {
                Task { await live?.act("name", userName) }
            }
        }
        liveAll = Dictionary(uniqueKeysWithValues: s.proposals.map { ($0.id, LiveText.proposal($0)) })
        let shown = s.proposals.filter { $0.open && !liveHidden.contains($0.id) }.reversed().compactMap { liveAll[$0.id] }
        if shown != proposals {
            withAnimation(Theme.spring) {
                proposals = Array(shown)
                if openProposal == nil || !shown.contains(where: { $0.id == openProposal }) { openProposal = shown.first?.id }
            }
        }
        for n in s.notifications where !liveNotifs.contains(n.id) {
            liveNotifs.insert(n.id)
            if !liveFirst { showBanner(n) }
        }
        liveFirst = false
        openPendingNotification(in: s)
        for p in s.proposals where sessions[p.id] != nil { syncSession(p, s) }
        syncGeneral(s)
    }

    private func showBanner(_ n: LiveState.Notification) {
        bannerText = n.body.isEmpty ? n.title : "\(n.title)\n\(n.body)"
        bannerProposal = n.proposal_id
        liveHidden.remove(n.proposal_id)
        bannerGeneration += 1
        withAnimation(Theme.spring) { banner = true }
    }

    private func append(_ sid: String, _ kind: ChatItem.Kind, typed: Bool = false, fresh: Bool = true) {
        withAnimation(Theme.spring) { mutate(sid) { $0.items.append(ChatItem(kind: kind, fresh: fresh, typed: typed)) } }
    }

    private func syncChat(_ sid: String, _ s: LiveState, _ c: inout LiveCursor) {
        for m in s.chat where m.session_id == sid && !c.chat.contains(m.id) {
            c.chat.insert(m.id)
            if m.role == "user" {
                if let i = c.echoes.firstIndex(of: m.text) { c.echoes.remove(at: i) } else { append(sid, .me(m.text)) }
            } else {
                let steps = session(sid).progress.map(\.label)
                // 써 보이는 것은 사용자가 지금 기다리던 답뿐이다. 세션을 다시 열 때 불러오는 지난 답은 그대로 놓는다.
                // 이미 써지는 모습을 보인 답도 다시 써 보이지 않는다
                let streamed = !session(sid).typing || !session(sid).stream.isEmpty
                mutate(sid) { $0.typing = false; $0.progress = []; $0.stream = "" }
                let evidence = (m.sources ?? []).map(\.evidence)
                let shown = Set(evidence.compactMap { $0.card?.url })
                append(sid, .ai(AIMessage(text: m.text, links: (m.links ?? []).map(\.card).filter { !shown.contains($0.url) },
                                          steps: steps, evidence: evidence)), fresh: !streamed)
            }
        }
    }

    /// 특정 제안에 묶이지 않은 대화.
    private func syncGeneral(_ s: LiveState) {
        guard sessions["general"] != nil else { return }
        var c = liveCursor["general"] ?? LiveCursor()
        syncChat("general", s, &c)
        liveCursor["general"] = c
    }

    private func syncSession(_ p: LiveState.Proposal, _ s: LiveState) {
        let sid = p.id
        var c = liveCursor[sid] ?? LiveCursor()
        defer { liveCursor[sid] = c }

        if c.version == 0 {
            append(sid, LiveText.opening(p))
            c.version = p.version
        } else if p.version > c.version {
            c.version = p.version
            if p.change.hasSuffix("고르셨습니다.") {      // 사용자가 직접 고른 것은 한 줄로만 남긴다
                append(sid, .stamp(p.change))
            } else {
                append(sid, .stamp("제안이 바뀌었습니다 · v\(p.version)"))
                append(sid, .ai(AIMessage(text: p.change.isEmpty ? "대화에 맞춰 제안을 고쳤습니다." : p.change,
                                          table: LiveText.planTable(p), options: LiveText.options(p))))
            }
        }
        // 고를 후보가 생기거나 바뀌면 고르는 카드를 붙인다
        let refs = p.choices?.options.map(\.ref) ?? []
        if p.open, refs != c.choiceRefs, let ch = p.choices {
            c.choiceRefs = refs
            livePicked[sid] = nil
            append(sid, .choices(label: ch.label, options: ch.options.map(\.model)))
        }
        // 에이전트가 예매 화면을 열면 같은 화면을 보여 준다
        if let b = s.browser[sid], !c.browsing {
            c.browsing = true
            append(sid, .web(b.url))
        }
        if session(sid).typing {
            mutate(sid) { $0.progress = s.progress?[sid] ?? []; $0.stream = s.stream?[sid] ?? "" }
        }
        syncChat(sid, s, &c)

        let pending = s.approvals.filter { $0.session_id == sid }
        for a in pending where !c.approvals.contains(a.id) {
            c.approvals.insert(a.id)
            mutate(sid) { $0.typing = false }
            append(sid, LiveText.approval(a))
        }

        if !p.open, c.closedAs != p.status {
            c.closedAs = p.status
            mutate(sid) { $0.typing = false }
            if p.status == "COMPLETED" {
                for b in s.bookings {
                    append(sid, .tool(ToolCard(icon: "ticket", title: "\(b.option) \(b.quantity) 예약 완료",
                                               sub: "예약번호 \(b.id) · \(LiveText.won(b.total))", done: true)))
                }
                for e in s.calendar {
                    append(sid, .tool(ToolCard(icon: "calendar", title: "캘린더에 등록", sub: "\(e.title) · \(LiveText.date(e.start))", done: true)))
                }
                booked = true
                Task {
                    try? await Task.sleep(for: .milliseconds(450))
                    confetti += 1
                }
            }
        }
        let step = p.status == "COMPLETED" ? 4 : !pending.isEmpty ? 2 : 1
        let status = LiveText.statusLabel(p.status)
        let sub = liveAll[sid]?.sub ?? ""
        if session(sid).step != step || session(sid).status != status || session(sid).sub != sub {
            withAnimation(Theme.spring) { mutate(sid) { $0.step = step; $0.status = status; $0.sub = sub } }
        }
    }

    /// 지금 서버가 알고 있는, 이 제안에서 고른 후보.
    func liveSelected(_ sid: String) -> String {
        livePicked[sid] ?? liveLast?.proposals.first { $0.id == sid }?.choices?.selected ?? ""
    }

    func liveChoose(_ sid: String, _ ref: String) {
        livePicked[sid] = ref
        objectWillChange.send()
        Task { await live?.act("choose", ["proposal": sid, "ref": ref]) }
    }

    func liveSay(_ sid: String, _ text: String, typed: Bool = false) {
        var c = liveCursor[sid] ?? LiveCursor()
        c.echoes.append(text)
        liveCursor[sid] = c
        append(sid, .me(text), typed: typed)
        withAnimation(Theme.snappy) { mutate(sid) { $0.typing = true } }
        Task { await live?.act("chat", ["session": sid, "text": text]) }
    }

    /// 서버로 보낼 동작이면 처리하고 true. 화면 이동처럼 앱 안에서 끝나는 동작은 false 로 돌려 기존 처리에 맡긴다.
    func liveAct(_ act: Act, sid: String) -> Bool {
        switch act {
        case .openMessenger, .openCalendar, .openPlan:
            return false
        case .bookNow:
            liveSay(sid, "이대로 예약해 줘")
        case .contacted:
            liveSay(sid, "이미 연락했어")
        case .approve, .notYet:
            let yes = act == .approve
            append(sid, .me(yes ? "승인하고 예약" : "아직"))
            if yes { withAnimation(Theme.snappy) { mutate(sid) { $0.typing = true } } }
            Task { await live?.act("approval", ["session": sid, "answer": yes ? "approve" : "deny"]) }
        case .drop:
            append(sid, .me("이 계획은 접을게"))
            Task { await live?.act("reject", ["proposal": sid, "reason": ""]) }
            path = []
        case .later, .evening:
            liveHidden.insert(sid)
            path = []
            if let last = liveLast { applyLive(last) }
        default:
            break
        }
        return true
    }

    // MARK: 밖에서 조작 (xcrun simctl openurl booted "mindy://...")

    /// mindy://home · mindy://card/<제안|first> · mindy://open/<제안|first> · mindy://say?text=… · mindy://tap?title=…
    func remote(_ url: URL) {
        let arg = url.pathComponents.last.flatMap { $0 == "/" ? nil : $0 }
        let query = URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems ?? []
        func value(_ name: String) -> String? { query.first { $0.name == name }?.value }
        func target() -> String? { arg == nil || arg == "first" ? proposals.first?.id : arg }
        withAnimation(Theme.spring) { banner = false }
        switch url.host {
        case "home":
            goHome()
        case "card":
            goHome()
            withAnimation(Theme.spring) { openProposal = target() }
        case "open":
            if let id = target() { open(id) }
        case "say":
            injected = value("text")
        case "name":      // 첫 화면의 이름 칸에 적는다
            injectedName = value("text")
        case "reset":     // 이름을 잊고 첫 화면으로
            path = []
            userName = ""
            onboardingStep = 0
            withAnimation(.easeInOut(duration: 0.4)) { onboarded = false }
        case "choose":    // mindy://choose?match=이름의 일부
            guard case .session(let sid)? = path.last, let match = value("match") else { return }
            if let o = liveLast?.proposals.first(where: { $0.id == sid })?.choices?.options.first(where: { $0.title.contains(match) }) {
                liveChoose(sid, o.ref)
            }
        case "browser":   // mindy://browser — 열려 있는 예매 화면을 크게
            if case .session(let sid)? = path.last, let b = liveLast?.browser[sid] { webURL = WebTarget(url: b.url, agent: !b.done) }
        case "close":
            webURL = nil
        case "tap":
            guard case .session(let sid)? = path.last, let title = value("title") else { return }
            for item in session(sid).items.reversed() where !session(sid).answered.contains(item.id) {
                let options: [Option]
                switch item.kind {
                case .chain(_, _, _, let o): options = o
                case .ai(let m): options = m.options
                default: options = []
                }
                if let o = options.first(where: { $0.title == title }) {
                    act(o.act, sid: sid, item: item.id)
                    return
                }
            }
        default:
            break
        }
    }
}
