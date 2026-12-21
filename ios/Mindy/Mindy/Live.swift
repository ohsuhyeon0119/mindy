import SwiftUI

// 백엔드(backend/mindy/harness/console.py)와의 연결.
// 실행 인자 -mindyServer http://127.0.0.1:8765 를 주면 목업 데이터 대신 백엔드의 상태를 따른다.

struct LiveState: Decodable {
    struct ConnectedPerson: Decodable, Hashable, Identifiable {
        let id: String
        let name: String
        let relation: String
        let memory: String
        let messenger: String?
    }
    var mode: String? = nil
    var people: [ConnectedPerson] = []
    var progress: [String: [ProgressStep]]? = nil
    /// 세션 → 지금 쓰이고 있는 답의 앞부분
    var stream: [String: String]? = nil
    var user_name: String? = nil
    struct Execution: Decodable, Hashable {
        let option: String
        let quantity: Int
        let total: Int?
        let title: String
        let date: String
    }
    struct Proposal: Decodable, Hashable {
        let id: String
        let person_app_id: String
        let person_name: String
        let relation: String
        let kind: String
        let title: String
        let status: String
        let version: Int
        let open: Bool
        let summary: String
        let plan: [String]
        let rationale: String
        let quote: String?
        let quote_source: String?
        let sources: [Source]?
        let cost: Int
        let execution: Execution?
        let change: String
        let choices: Choices?
        let ask_them: [String]?
    }
    struct Choices: Decodable, Hashable {
        let label: String
        let selected: String
        let options: [Option]
        struct Option: Decodable, Hashable {
            let ref: String
            let title: String
            let url: String
            let site: String
            let price: Int
            let near: String
            let snippet: String
            var model: ChoiceOption { ChoiceOption(ref: ref, title: title, price: price, near: near, snippet: snippet, url: url, site: site) }
        }
    }
    struct Browsing: Decodable, Hashable {
        let url: String
        let done: Bool
    }
    struct Source: Decodable, Hashable {
        let kind: String
        let label: String
        let title: String
        let url: String
        let site: String?
        let snippet: String?
        let image: String?
        var card: LinkCard { LinkCard(site: site ?? "", title: title, snippet: snippet ?? "", note: label, url: url) }
        var evidence: Evidence {
            Evidence(kind: kind, label: label, text: kind == "web" ? "" : title, image: image ?? "", card: kind == "web" ? card : nil)
        }
    }
    struct Approval: Decodable, Hashable {
        let id: String
        let session_id: String
        let title: String
        let date: String
        let option: String
        let quantity: Int
        let total: Int
    }
    struct Chat: Decodable, Hashable {
        let id: Int
        let session_id: String
        let role: String
        let text: String
        let links: [Source]?
        let sources: [Source]?
    }
    struct Notification: Decodable, Hashable {
        let id: Int
        let proposal_id: String
        let stage: String
        let title: String
        let body: String
    }
    struct Booking: Decodable, Hashable {
        let id: String
        let title: String
        let date: String
        let option: String
        let quantity: Int
        let total: Int
    }
    struct CalendarEntry: Decodable, Hashable {
        let title: String
        let start: String
        let end: String
    }
    let loaded: Bool
    let busy: Bool
    var proposals: [Proposal] = []
    var approvals: [Approval] = []
    var chat: [Chat] = []
    var notifications: [Notification] = []
    var bookings: [Booking] = []
    var calendar: [CalendarEntry] = []
    var browser: [String: Browsing] = [:]

    enum CodingKeys: String, CodingKey { case loaded, busy, proposals, approvals, chat, notifications, bookings, calendar, progress, user_name, browser, stream, mode, people }
    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        loaded = try c.decode(Bool.self, forKey: .loaded)
        busy = (try? c.decode(Bool.self, forKey: .busy)) ?? false
        proposals = (try? c.decode([Proposal].self, forKey: .proposals)) ?? []
        approvals = (try? c.decode([Approval].self, forKey: .approvals)) ?? []
        chat = (try? c.decode([Chat].self, forKey: .chat)) ?? []
        notifications = (try? c.decode([Notification].self, forKey: .notifications)) ?? []
        bookings = (try? c.decode([Booking].self, forKey: .bookings)) ?? []
        calendar = (try? c.decode([CalendarEntry].self, forKey: .calendar)) ?? []
        progress = try? c.decode([String: [ProgressStep]].self, forKey: .progress)
        stream = try? c.decode([String: String].self, forKey: .stream)
        user_name = try? c.decode(String.self, forKey: .user_name)
        mode = try? c.decode(String.self, forKey: .mode)
        people = (try? c.decode([ConnectedPerson].self, forKey: .people)) ?? []
        browser = (try? c.decode([String: Browsing].self, forKey: .browser)) ?? [:]
    }
}

struct LiveClient {
    let base: String

    private static let session: URLSession = {
        let c = URLSessionConfiguration.ephemeral
        c.timeoutIntervalForRequest = 3
        return URLSession(configuration: c)
    }()

    func state() async -> LiveState? {
        guard let url = URL(string: base + "/api/app"),
              let (data, _) = try? await Self.session.data(from: url) else { return nil }
        return try? JSONDecoder().decode(LiveState.self, from: data)
    }

    /// 밖에서 보낸 조작 명령. 시뮬레이터를 손대지 않고 움직일 때 쓴다.
    func remote() async -> [URL] {
        struct R: Decodable { let urls: [String] }
        guard let url = URL(string: base + "/api/remote/mindy"),
              let (data, _) = try? await Self.session.data(from: url),
              let r = try? JSONDecoder().decode(R.self, from: data) else { return [] }
        return r.urls.compactMap(URL.init(string:))
    }

    func act(_ kind: String, _ arg: Any) async {
        guard let url = URL(string: base + "/api/act") else { return }
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "content-type")
        req.httpBody = try? JSONSerialization.data(withJSONObject: ["kind": kind, "arg": arg])
        _ = try? await Self.session.data(for: req)
    }
}

/// 세션마다 서버 상태를 어디까지 화면에 옮겼는지.
struct LiveCursor {
    var choiceRefs: [String] = []
    var browsing = false
    var version = 0
    var chat: Set<Int> = []
    var approvals: Set<String> = []
    var echoes: [String] = []
    var closedAs: String?
}

enum LiveText {
    static func won(_ n: Int) -> String { Mock.won(n) }

    /// "2026-12-26T19:00" → "12월 26일 19:00"
    static func date(_ iso: String) -> String {
        guard iso.count >= 16 else { return iso }
        let m = Int(iso.dropFirst(5).prefix(2)) ?? 0, d = Int(iso.dropFirst(8).prefix(2)) ?? 0
        return "\(m)월 \(d)일 \(iso.dropFirst(11).prefix(5))"
    }

    static func statusLabel(_ status: String) -> String? {
        switch status {
        case "READY": return "승인 가능"
        case "RESOLVED": return "직접 챙김"
        case "CANCELLED": return "정리됨"
        case "REJECTED": return "접음"
        case "COMPLETED": return "완료"
        default: return nil
        }
    }

    static func proposal(_ p: LiveState.Proposal) -> Proposal {
        var meta = [p.person_name]
        if !p.relation.isEmpty { meta.append(p.relation) }
        if let e = p.execution, !e.date.isEmpty { meta.append(date(e.date).split(separator: " ").prefix(2).joined(separator: " ")) }
        var sub = p.person_name
        if let e = p.execution, let total = e.total { sub += " · \(e.option) \(e.quantity) · \(won(total))" }
        return Proposal(id: p.id, personID: p.person_app_id, title: p.title, action: p.title,
                        topic: p.kind == "contact" ? "연락" : p.kind == "gift" ? "선물" : "계획",
                        meta: meta.joined(separator: " · "),
                        purpose: p.summary, quote: p.quote, quoteSource: p.quote_source,
                        what: p.plan.first ?? p.summary, why: p.rationale, sub: sub,
                        steps: p.execution == nil ? 0 : 4, hasPlan: true)
    }

    static func planTable(_ p: LiveState.Proposal) -> TableData? {
        var rows: [[Cell]] = p.plan.enumerated().map { [.plain("\($0.offset + 1)"), .plain($0.element)] }
        if let e = p.execution, let total = e.total {
            rows.append([.bold("예약"), .plain("\(e.option) \(e.quantity) · \(won(total))")])
        }
        if p.cost > 0 { rows.append([.bold("예상"), .plain(won(p.cost))]) }
        for q in p.ask_them ?? [] { rows.append([.bold("물어볼 것"), .plain(q)]) }
        return rows.isEmpty ? nil : TableData(rows: rows)
    }

    static func options(_ p: LiveState.Proposal) -> [Option] {
        guard p.open else { return [] }
        if p.kind == "contact" {
            return [Option(title: "메신저 열기", act: .openMessenger, primary: true),
                    Option(title: "이미 연락했어", act: .contacted), Option(title: "나중에", act: .later)]
        }
        if p.execution != nil, p.status == "READY" {
            return [Option(title: "이대로 예약해줘", act: .bookNow, primary: true),
                    Option(title: "메신저 열기", act: .openMessenger), Option(title: "이 계획은 접을게", act: .drop)]
        }
        return [Option(title: "메신저 열기", act: .openMessenger, primary: true), Option(title: "나중에", act: .later)]
    }

    static func opening(_ p: LiveState.Proposal) -> ChatItem.Kind {
        var nodes = [ChainNode(icon: p.kind == "contact" ? "clock" : p.kind == "gift" ? "gift" : "ticket", label: "계기", text: p.summary)]
        nodes.append(ChainNode(icon: "person", label: "판단 근거", text: p.rationale))
        // 출처는 한 묶음으로 접어 두고, 필요할 때 원문과 링크를 확인할 수 있다.
        let evidence = (p.sources ?? []).map(\.evidence)
        if !evidence.isEmpty {
            nodes.append(ChainNode(icon: "link", label: "참고한 근거", text: "", evidenceItems: evidence))
        }
        if let asks = p.ask_them, !asks.isEmpty {
            nodes.append(ChainNode(icon: "bubble.left.and.bubble.right", label: "\(p.person_name)\(p.person_name.hasSuffix("엄마") || p.person_name.hasSuffix("아빠") || p.person_name.hasSuffix("님") ? "" : " 님")에게 물어볼 것", text: "", bullets: asks))
        }
        let plan = p.plan.enumerated().map { "\($0.offset + 1). \($0.element)" }.joined(separator: "\n")
        return .chain(nodes, endLabel: "그래서 제안", endText: plan.isEmpty ? p.title : plan, options: options(p))
    }

    static func approval(_ a: LiveState.Approval) -> ChatItem.Kind {
        .ai(AIMessage(text: "승인하면 아래 내용으로 예약합니다.",
                      table: TableData(rows: [
                        [.plain("대상"), .plain(a.title)],
                        [.plain("일시"), .plain(date(a.date))],
                        [.plain("내용"), .plain("\(a.option) \(a.quantity)")],
                        [.bold("금액"), .plain(won(a.total))],
                      ]),
                      options: [Option(title: "승인하고 예약", act: .approve, primary: true),
                                Option(title: "아직", act: .notYet)]))
    }
}
