import Foundation

struct DatedItem: Identifiable, Hashable {
    let id = UUID()
    let date: String
    let title: String
    let sub: String
    var opensConcert = false
}

struct Memo: Identifiable, Hashable {
    let id = UUID()
    let quote: String
    let icon: String
    let note: String
}

struct Person: Identifiable, Hashable {
    let id: String
    let name: String
    let initial: String
    let color: UInt32
    let relation: String
    /// e.g. "매일 대화"
    let rhythm: String
    /// e.g. "오늘", "9일째 조용"
    let last: String
    var quiet = false
    var badge: String? = nil
    var badgeMuted = false
    var since = ""
    var lastTalk = ""
    var channels: [String] = []
    var days: [Bool] = []
    var rhythmNote = ""
    var upcoming: [DatedItem] = []
    var memos: [Memo] = []
    var history: [DatedItem] = []
}

struct ChainNode: Identifiable, Hashable {
    let id = UUID()
    let icon: String
    let label: String
    var quote: String? = nil
    let text: String
    var card: LinkCard? = nil
    var evidence: Evidence? = nil
    var bullets: [String] = []
    var evidenceItems: [Evidence] = []
}

/// 근거 하나. 글과 따로 카드로 보인다. 대화의 원문, 통화 기록, 스토리 사진, 바깥 글, 사용자가 알려 준 것.
struct Evidence: Hashable {
    let kind: String
    let label: String
    let text: String
    var image = ""
    var card: LinkCard? = nil
}

/// 사용자가 고를 후보 하나 (식당, 선물 등).
struct ChoiceOption: Hashable, Identifiable {
    let ref: String
    let title: String
    let price: Int
    let near: String
    let snippet: String
    let url: String
    let site: String
    var id: String { ref }
}

/// 출처 링크의 미리보기. 사이트 이름, 글 제목, 요약을 카드로 보인다.
struct LinkCard: Hashable {
    let site: String
    let title: String
    let snippet: String
    let note: String
    let url: String
}

/// 답을 만드는 동안 거친 단계 하나.
struct ProgressStep: Hashable, Decodable {
    let label: String
    let done: Bool
}

enum Act: Hashable {
    case openPlan, later
    case bookNow, findRestaurant, pick(String), keepRestaurant
    case approve, notYet, drop
    case openMessenger, openCalendar, contacted, evening
    case showGifts, pickGift(String)
}

struct Option: Identifiable, Hashable {
    let id = UUID()
    let title: String
    let act: Act
    var primary = false
}

enum Cell: Hashable {
    case plain(String)
    case bold(String)
    case change(old: String, new: String)
    case note(String, warn: String)
}

struct TableData: Hashable {
    var header: [String]? = nil
    var rows: [[Cell]]
}

struct ToolCard: Hashable {
    let icon: String
    let title: String
    var sub: String? = nil
    var done = false
    var act: Act? = nil
}

struct AIMessage: Hashable {
    var text: String
    var table: TableData? = nil
    var planLink = false
    var options: [Option] = []
    var links: [LinkCard] = []
    /// 이 답을 만들며 거친 단계. 접어 두었다가 누르면 펼친다
    var steps: [String] = []
    /// 이 답의 근거. 글 아래에 카드로 붙는다
    var evidence: [Evidence] = []
}

struct ChatItem: Identifiable, Hashable {
    enum Kind: Hashable {
        case stamp(String)
        case chain([ChainNode], endLabel: String, endText: String, options: [Option])
        case cite(personID: String, quote: String, source: String)
        case me(String)
        case ai(AIMessage)
        case tool(ToolCard)
        case browser
        case pending
        /// 고를 후보들. 지금 무엇을 골랐는지는 서버 상태에서 읽는다
        case choices(label: String, options: [ChoiceOption])
        /// 에이전트가 열어 둔 실제 웹 화면
        case web(String)
    }

    let id = UUID()
    let kind: Kind
    /// Fresh items animate in (streaming text); seeded ones do not.
    var fresh = false
    /// 입력창에서 보낸 말. 선택지를 눌러 생긴 말과 나타나는 방향이 다르다.
    var typed = false
}

struct Proposal: Identifiable, Hashable {
    let id: String
    let personID: String
    /// Card title on home
    let title: String
    /// Action name in the session header
    let action: String
    /// Used in the composer placeholder
    let topic: String
    let meta: String
    let purpose: String
    var quote: String? = nil
    var quoteSource: String? = nil
    let what: String
    let why: String
    var sub: String
    var steps = 0
    var hasPlan = false
}

struct SessionState {
    var items: [ChatItem] = []
    var answered: Set<UUID> = []
    /// 답한 카드에서 무엇을 골랐는지
    var chosen: [UUID: Act] = [:]
    var typing = false
    var progress: [ProgressStep] = []
    /// 서버에서 흘러오는, 아직 다 쓰이지 않은 답
    var stream = ""
    var step = 0
    var status: String? = nil
    var sub = ""
    var restaurant = "테스트 트라토리아"
    var total = 240_000
    var running = false
    /// 0 ticket, 1 restaurant, 2 calendar
    var phase = 0
    var updated = false
}

enum Route: Hashable {
    case session(String)
    case plan(String)
    case person(String)
}

enum MainTab: Hashable {
    case home, calendar, people
}

struct Contact: Identifiable, Hashable {
    let id: String
    let name: String
    let initial: String
    let color: UInt32
    let source: String
}

struct Service: Identifiable, Hashable {
    let id: String
    let name: String
    let sub: String
}
