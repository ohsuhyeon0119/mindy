import Foundation

// 가짜 메신저 서버(mockapps)와의 연결. 서버가 꺼져 있으면 앱은 내장 데이터를 그대로 보여 준다.
// 주소를 바꾸려면 실행 인자 -mockServer http://127.0.0.1:PORT 를 준다.

struct MockState: Decodable {
    struct Item: Decodable, Hashable {
        let id: String
        let author: String
        let text: String
        let sent_at: String
        let seen: Bool

        var mine: Bool { author == "me" }
        var date: Date? { ISO8601DateFormatter().date(from: sent_at) }
    }
    let rooms: [String: [Item]]
    let stories: [String: [Item]]
}

/// 검증 콘솔이 실제로 발송한 알림. MockTalk의 시연용 배너에만 쓴다.
struct MindyNotice: Decodable, Identifiable, Equatable {
    let id: Int
    let proposal_id: String
    let title: String
    let body: String
}

struct MindyNoticeState: Decodable {
    let loaded: Bool
    let now: String?
    let notifications: [MindyNotice]?
}

enum MockServer {
    static let base = UserDefaults.standard.string(forKey: "mockServer") ?? "http://127.0.0.1:8801"

    private static let session: URLSession = {
        let c = URLSessionConfiguration.ephemeral
        c.timeoutIntervalForRequest = 1.5
        return URLSession(configuration: c)
    }()

    static func state() async -> MockState? {
        guard let url = URL(string: base + "/control/state"),
              let (data, _) = try? await session.data(from: url) else { return nil }
        return try? JSONDecoder().decode(MockState.self, from: data)
    }

    static func notices() async -> MindyNoticeState? {
        guard let url = URL(string: base + "/api/app"),
              let (data, _) = try? await session.data(from: url) else { return nil }
        return try? JSONDecoder().decode(MindyNoticeState.self, from: data)
    }

    /// 밖에서 보낸 조작 명령 (mocktalk://send/<id>?text=…).
    static func remote() async -> [URL] {
        struct R: Decodable { let urls: [String] }
        guard let url = URL(string: base + "/api/remote/mocktalk"),
              let (data, _) = try? await session.data(from: url),
              let r = try? JSONDecoder().decode(R.self, from: data) else { return [] }
        return r.urls.compactMap(URL.init(string:))
    }

    static func post(_ action: String, _ body: [String: String]) async {
        guard let url = URL(string: base + "/control/" + action) else { return }
        var req = URLRequest(url: url)
        req.httpMethod = "POST"
        req.setValue("application/json", forHTTPHeaderField: "content-type")
        req.httpBody = try? JSONSerialization.data(withJSONObject: body)
        _ = try? await session.data(for: req)
    }
}

enum MockTime {
    static let calendar: Calendar = {
        var c = Calendar(identifier: .gregorian)
        c.timeZone = TimeZone(identifier: "Asia/Seoul")!
        return c
    }()

    private static func format(_ date: Date, _ pattern: String) -> String {
        let f = DateFormatter()
        f.locale = Locale(identifier: "ko_KR")
        f.calendar = calendar
        f.timeZone = calendar.timeZone
        f.dateFormat = pattern
        return f.string(from: date)
    }

    static func clock(_ d: Date) -> String { format(d, "a h:mm") }             // 오후 9:38
    static func day(_ d: Date) -> String { format(d, "yyyy년 M월 d일 EEEE") }   // 2026년 12월 11일 금요일
    static func short(_ d: Date) -> String { format(d, "M월 d일") }             // 12월 2일
}
