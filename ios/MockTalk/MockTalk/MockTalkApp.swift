import SwiftUI
import UIKit

// MockTalk — a stand-in messenger for the Mindy demo. All names and messages are fictional.

extension Color {
    init(hex: UInt32, alpha: Double = 1) {
        self.init(.sRGB, red: Double((hex >> 16) & 0xFF) / 255, green: Double((hex >> 8) & 0xFF) / 255,
                  blue: Double(hex & 0xFF) / 255, opacity: alpha)
    }
}

enum Talk {
    static let yellow = Color(hex: 0xFEE500)
    static let room = Color(hex: 0xB2C3D3)
    static let spring = Animation.spring(response: 0.38, dampingFraction: 0.8)
}

struct Message: Identifiable, Hashable {
    var id = UUID().uuidString
    let mine: Bool
    let text: String
    let time: String
    var unread = false
    var day: String? = nil  // 서버에서 온 메시지의 날짜. 날이 바뀌는 곳에 날짜 표시를 넣는다
}

struct Room: Identifiable, Hashable {
    let id: String
    let name: String
    let tint: UInt32
    var status: String? = nil
    var birthday: String? = nil
    var date: String
    var listTime: String
    var unread = 0
    var isFriend = true
    var messages: [Message]

    var preview: String { messages.last?.text ?? "" }
}

@MainActor
final class TalkStore: ObservableObject {
    static let builtin: [Room] = [
        Room(id: "jieun", name: "지은", tint: 0xF2B8C6, status: "시험 끝나면 놀자", date: "2026년 12월 11일 금요일", listTime: "오후 9:38", messages: [
            Message(mine: true, text: "그럼 스탠딩으로 하고 공연 전에 파스타 먹자!", time: "오후 9:31"),
            Message(mine: false, text: "응 좋아!!", time: ""),
            Message(mine: false, text: "아, 생각해 보니까 이번에는 오래 서 있는 것보다 지정석에서 편하게 보는 게 좋을 것 같아.", time: "오후 9:38"),
            Message(mine: true, text: "그래, 그럼 지정석으로 하자!", time: "오후 9:38", unread: true),
        ]),
        Room(id: "hyunwoo", name: "현우", tint: 0xA9C4EB, birthday: "12월 19일", date: "2026년 12월 11일 금요일", listTime: "오후 7:12", unread: 1, messages: [
            Message(mine: false, text: "요즘 러닝 시작했는데 장비가 하나도 없어.", time: "오후 7:10"),
            Message(mine: false, text: "토요일에 다들 모이는 거 맞지?", time: "오후 7:12"),
        ]),
        Room(id: "mom", name: "엄마", tint: 0xA8DCCB, status: "밥은 먹고 다니니", date: "2026년 12월 11일 금요일", listTime: "오후 3:40", unread: 1, messages: [
            Message(mine: false, text: "요즘 무릎이 좀 시큰거려.", time: "12월 2일"),
            Message(mine: false, text: "주말에 집에 오니?", time: "오후 3:40"),
        ]),
        Room(id: "team", name: "기말 프로젝트 3조", tint: 0xCFC7EE, date: "2026년 12월 10일 목요일", listTime: "어제", isFriend: false, messages: [
            Message(mine: true, text: "발표 자료 올렸어요", time: "오후 8:02"),
            Message(mine: false, text: "15일 10시 발표 리허설 한 번 더 해요", time: "오후 8:15"),
        ]),
        Room(id: "taeyun", name: "태윤", tint: 0xC9B8F0, date: "2026년 11월 18일 수요일", listTime: "11월 18일", messages: [
            Message(mine: false, text: "이직 준비하느라 요즘 정신이 없네.", time: "오후 10:02"),
            Message(mine: true, text: "끝나면 밥 한번 먹자", time: "오후 10:05"),
            Message(mine: false, text: "ㅋㅋㅋㅋ 알겠어", time: "오후 10:06"),
        ]),
        Room(id: "sua", name: "수아 선배", tint: 0xCFC7EE, status: "졸업 준비 중", date: "2026년 12월 5일 토요일", listTime: "12월 5일", messages: [
            Message(mine: false, text: "다음 주에 밥 한번 먹자", time: "오후 1:20"),
        ]),
    ]
    @Published var rooms: [Room] = TalkStore.builtin
    @Published var path: [String] = []
    @Published var tab = 1
    /// 가짜 메신저 서버에 연결됐는가. 연결되면 대화 내용은 전부 서버 것을 따른다.
    @Published var live = false
    /// 밖에서 넣어 준 입력. 열린 대화방이 입력창에 한 글자씩 적고 보낸다.
    @Published var injected: String?
    @Published var mindyNotice: MindyNotice?
    private var started = false
    private var noticeSnapshotSeen = false
    private var seenNoticeIDs: Set<Int> = []
    private var lastScenarioTime: String?
    private var noticeDismissTask: Task<Void, Never>?

    private let replies: [String: [String]] = [
        "jieun": ["헐 벌써?? 기대된다!!", "고마워 ㅎㅎ", "응응!"],
        "hyunwoo": ["오 좋지", "ㅋㅋㅋ 알겠어"],
        "mom": ["그래 밥 잘 챙겨 먹고", "고맙다 아들"],
        "taeyun": ["오 오랜만이다", "요즘 좀 살 만해졌어 ㅋㅋ"],
    ]
    private var replyCount: [String: Int] = [:]
    @Published var typing: Set<String> = []

    var totalUnread: Int { rooms.reduce(0) { $0 + $1.unread } }

    func index(_ id: String) -> Int? { rooms.firstIndex { $0.id == id } }

    /// 이름과 색만 있는 빈 대화방. 서버에 아직 대화가 없는 사람을 열 때 쓴다.
    static func profile(_ id: String) -> Room {
        var r = builtin.first { $0.id == id } ?? Room(id: id, name: id, tint: 0xCFC7EE, date: "", listTime: "", messages: [])
        r.messages = []
        r.unread = 0
        r.date = ""
        r.listTime = ""
        return r
    }

    func room(_ id: String) -> Room { rooms.first { $0.id == id } ?? Self.profile(id) }

    func knows(_ id: String) -> Bool { index(id) != nil || Self.builtin.contains { $0.id == id } }

    func open(_ id: String) {
        guard knows(id) else { return }
        if let i = index(id) { rooms[i].unread = 0 }
        path = [id]
        tab = 1
        if live { Task { await MockServer.post("read", ["person": id]); await sync() } }
    }

    func handle(_ url: URL) {
        guard let id = url.pathComponents.last, id != "/" else { return }
        open(id)
        if url.host == "send",
           let text = URLComponents(url: url, resolvingAgainstBaseURL: false)?.queryItems?.first(where: { $0.name == "text" })?.value {
            Task {
                try? await Task.sleep(for: .milliseconds(700))
                injected = text
            }
        }
    }

    func start() {
        guard !started else { return }
        started = true
        Task {
            while true {
                await sync()
                await syncMindyNotices()
                for url in await MockServer.remote() { handle(url) }
                try? await Task.sleep(for: .seconds(1))
            }
        }
    }

    /// MockTalk이 앞에 있는 동안 실제로 발송된 검증 콘솔 알림을 시연한다.
    private func syncMindyNotices() async {
        guard let state = await MockServer.notices() else { return }
        guard state.loaded else {
            noticeSnapshotSeen = false
            seenNoticeIDs.removeAll()
            lastScenarioTime = nil
            dismissMindyNotice()
            return
        }
        if let now = state.now, let previous = lastScenarioTime, now < previous {
            noticeSnapshotSeen = false
            seenNoticeIDs.removeAll()
            dismissMindyNotice()
        }
        lastScenarioTime = state.now
        let notices = state.notifications ?? []
        if !noticeSnapshotSeen {
            seenNoticeIDs.formUnion(notices.map(\.id))
            noticeSnapshotSeen = true
            return
        }
        for notice in notices where !seenNoticeIDs.contains(notice.id) {
            seenNoticeIDs.insert(notice.id)
            showMindyNotice(notice)
        }
    }

    private func showMindyNotice(_ notice: MindyNotice) {
        noticeDismissTask?.cancel()
        withAnimation(Talk.spring) { mindyNotice = notice }
        noticeDismissTask = Task {
            try? await Task.sleep(for: .seconds(6))
            guard !Task.isCancelled else { return }
            withAnimation(Talk.spring) { mindyNotice = nil }
        }
    }

    func dismissMindyNotice() {
        noticeDismissTask?.cancel()
        withAnimation(Talk.spring) { mindyNotice = nil }
    }

    func openMindyNotice(_ notice: MindyNotice) {
        dismissMindyNotice()
        guard let url = URL(string: "mindy://card/\(notice.proposal_id)") else { return }
        UIApplication.shared.open(url)
    }

    func sync() async {
        guard let state = await MockServer.state() else { return }
        live = true
        let fresh = Self.rooms(from: state)
        if fresh != rooms { withAnimation(Talk.spring) { rooms = fresh } }
        // 열어 둔 대화방에 새 메시지가 오면 실제 메신저처럼 바로 읽은 것이 된다
        if let open = path.last, fresh.contains(where: { $0.id == open && $0.unread > 0 }) {
            await MockServer.post("read", ["person": open])
        }
    }

    static func rooms(from state: MockState) -> [Room] {
        let newest = state.rooms.values.compactMap { $0.last?.date }.max()
        let built: [(Date, Room)] = state.rooms.compactMap { id, items in
            guard let last = items.last?.date else { return nil }
            var r = profile(id)
            r.messages = items.map { m in
                Message(id: m.id, mine: m.mine, text: m.text, time: m.date.map(MockTime.clock) ?? "",
                        day: m.date.map(MockTime.day))
            }
            r.unread = items.filter { !$0.mine && !$0.seen }.count
            let today = newest.map { MockTime.calendar.isDate(last, inSameDayAs: $0) } ?? false
            r.listTime = today ? MockTime.clock(last) : MockTime.short(last)
            return (last, r)
        }
        return built.sorted { $0.0 != $1.0 ? $0.0 > $1.0 : $0.1.id < $1.1.id }.map(\.1)
    }

    func send(_ id: String, _ text: String) {
        let t = text.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !t.isEmpty else { return }
        if live {
            Task { await MockServer.post("message", ["person": id, "from": "me", "text": t]); await sync() }
            return
        }
        guard let i = index(id) else { return }
        withAnimation(Talk.spring) {
            rooms[i].messages.append(Message(mine: true, text: t, time: "방금", unread: true))
            rooms[i].listTime = "방금"
        }
        guard let pool = replies[id] else { return }
        let n = replyCount[id, default: 0]
        replyCount[id] = n + 1
        Task {
            try? await Task.sleep(for: .seconds(1.1))
            guard let i = index(id) else { return }
            withAnimation(Talk.spring) {
                for m in rooms[i].messages.indices { rooms[i].messages[m].unread = false }
                _ = typing.insert(id)
            }
            try? await Task.sleep(for: .seconds(1.5))
            withAnimation(Talk.spring) {
                typing.remove(id)
                rooms[i].messages.append(Message(mine: false, text: pool[n % pool.count], time: "방금"))
            }
        }
    }
}

@main
struct MockTalkApp: App {
    @StateObject private var store = TalkStore()

    var body: some Scene {
        WindowGroup {
            TalkRoot()
                .environmentObject(store)
                .preferredColorScheme(.light)
                .tint(Color(hex: 0x191919))
                .overlay(alignment: .top) {
                    if let notice = store.mindyNotice {
                        MindyNoticeBanner(notice: notice) { store.openMindyNotice(notice) }
                            .transition(.move(edge: .top).combined(with: .opacity))
                            .zIndex(2)
                    }
                }
                .onOpenURL { url in
                    // mocktalk://chat/<id> 는 대화방을 열고, mocktalk://send/<id>?text=... 는 입력창에 받아 적은 뒤 보낸다
                    store.handle(url)
                }
                .onAppear {
                    store.start()
                    if let id = UserDefaults.standard.string(forKey: "room") { store.open(id) }
                    if UserDefaults.standard.string(forKey: "tab") == "friends" { store.tab = 0 }
                }
        }
    }
}

/// 실제 시스템 알림이 아닌, MockTalk에서 백엔드 알림을 보여 주는 시연 화면이다.
private struct MindyNoticeBanner: View {
    let notice: MindyNotice
    let open: () -> Void

    var body: some View {
        Button(action: open) {
            HStack(alignment: .top, spacing: 11) {
                Image("MindyIcon")
                    .resizable()
                    .scaledToFill()
                    .frame(width: 38, height: 38)
                    .clipShape(RoundedRectangle(cornerRadius: 10, style: .continuous))
                VStack(alignment: .leading, spacing: 2) {
                    HStack {
                        Text("Mindy").font(.subheadline.weight(.semibold))
                        Spacer()
                        Text("지금").font(.caption).foregroundStyle(.secondary)
                    }
                    Text(notice.title)
                        .font(.subheadline.weight(.medium))
                        .lineLimit(2)
                    if !notice.body.isEmpty, notice.body != notice.title {
                        Text(notice.body)
                            .font(.subheadline)
                            .foregroundStyle(.secondary)
                            .lineLimit(2)
                    }
                }
                .multilineTextAlignment(.leading)
            }
            .foregroundStyle(.primary)
            .padding(14)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(.regularMaterial, in: RoundedRectangle(cornerRadius: 24, style: .continuous))
            .shadow(color: .black.opacity(0.17), radius: 14, y: 6)
            .contentShape(RoundedRectangle(cornerRadius: 24, style: .continuous))
        }
        .buttonStyle(.plain)
        .padding(.horizontal, 10)
        .padding(.top, 4)
        .accessibilityLabel("Mindy 알림. \(notice.title). \(notice.body)")
        .accessibilityHint("Mindy에서 제안을 확인합니다")
    }
}

struct TalkRoot: View {
    @EnvironmentObject private var store: TalkStore

    var body: some View {
        NavigationStack(path: $store.path) {
            VStack(spacing: 0) {
                ZStack {
                    if store.tab == 0 { FriendsView().transition(.opacity) } else { ChatsView().transition(.opacity) }
                }
                .frame(maxWidth: .infinity, maxHeight: .infinity)
                tabBar
            }
            .background(Color.white)
            .toolbar(.hidden, for: .navigationBar)
            .navigationDestination(for: String.self) { id in
                RoomView(id: id).toolbar(.hidden, for: .navigationBar)
            }
        }
    }

    private var tabBar: some View {
        HStack {
            ForEach(Array(["person.fill", "bubble.fill", "ellipsis"].enumerated()), id: \.offset) { i, symbol in
                Button {
                    if i < 2 { withAnimation(.easeOut(duration: 0.18)) { store.tab = i } }
                } label: {
                    Image(systemName: symbol)
                        .font(.system(size: 23))
                        .foregroundStyle(store.tab == i ? Color(hex: 0x191919) : Color(hex: 0xB5B5B5))
                        .frame(maxWidth: .infinity)
                        .frame(height: 50)
                        .overlay(alignment: .top) {
                            if i == 1, store.totalUnread > 0 {
                                Badge(count: store.totalUnread).offset(x: 18, y: 4).transition(.scale)
                            }
                        }
                        .scaleEffect(store.tab == i ? 1.06 : 1)
                }
                .accessibilityLabel(["친구", "채팅", "더보기"][i])
            }
        }
        .padding(.top, 2)
        .background(Color.white)
        .overlay(alignment: .top) { Rectangle().fill(Color.black.opacity(0.06)).frame(height: 0.5) }
    }
}

struct Badge: View {
    let count: Int

    var body: some View {
        Text("\(count)")
            .font(.system(size: 11, weight: .bold))
            .foregroundStyle(.white)
            .padding(.horizontal, 5)
            .frame(minWidth: 18, minHeight: 18)
            .background(Color(hex: 0xF4551E), in: Capsule())
    }
}

struct TalkAvatar: View {
    let tint: UInt32
    var size: CGFloat = 46

    var body: some View {
        Image(systemName: "person.fill")
            .font(.system(size: size * 0.5))
            .foregroundStyle(.white.opacity(0.92))
            .frame(width: size, height: size)
            .background(Color(hex: tint), in: RoundedRectangle(cornerRadius: size * 0.38, style: .continuous))
            .accessibilityHidden(true)
    }
}

private struct TopBar: View {
    let title: String
    let icons: [String]
    var avatar = false

    var body: some View {
        HStack(spacing: 18) {
            if avatar { TalkAvatar(tint: 0xA8DCCB, size: 34) }
            Text(title).font(.system(size: 22, weight: .bold))
            Spacer()
            ForEach(icons, id: \.self) { Image(systemName: $0).font(.system(size: 20)) }
        }
        .padding(.horizontal, 18)
        .frame(height: 52)
    }
}

private struct Chips: View {
    let items: [String]
    @State private var selected = 0

    var body: some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 7) {
                ForEach(Array(items.enumerated()), id: \.offset) { i, item in
                    Button {
                        withAnimation(Talk.spring) { selected = i }
                    } label: {
                        Text(item)
                            .font(.system(size: 14, weight: .semibold))
                            .foregroundStyle(selected == i ? .white : Color(hex: 0x4A4A4A))
                            .padding(.horizontal, 14)
                            .frame(height: 34)
                            .background(selected == i ? Color(hex: 0x191919) : Color(hex: 0xF2F2F2), in: Capsule())
                    }
                }
            }
            .padding(.horizontal, 18)
        }
        .padding(.bottom, 6)
    }
}

struct FriendsView: View {
    @EnvironmentObject private var store: TalkStore

    private var friends: [Room] { TalkStore.builtin.filter(\.isFriend) }

    var body: some View {
        VStack(spacing: 0) {
            TopBar(title: "민준", icons: ["magnifyingglass", "person.badge.plus", "gearshape"], avatar: true)
            Chips(items: ["친구", "소식"])
            ScrollView {
                LazyVStack(alignment: .leading, spacing: 0) {
                    section("생일인 친구 1")
                    ForEach(friends.filter { $0.birthday != nil }, id: \.name) { r in row(r, sub: r.birthday).id("birthday-" + r.id) }
                    section("친구 \(friends.count)")
                    ForEach(friends) { r in row(r, sub: r.status) }
                }
            }
        }
    }

    private func section(_ text: String) -> some View {
        Text(text).font(.system(size: 13)).foregroundStyle(Color(hex: 0x8A8A8A)).padding(.horizontal, 18).padding(.top, 14).padding(.bottom, 4)
    }

    private func row(_ r: Room, sub: String?) -> some View {
        Button { store.open(r.id) } label: {
            HStack(spacing: 12) {
                TalkAvatar(tint: r.tint)
                VStack(alignment: .leading, spacing: 2) {
                    Text(r.name).font(.system(size: 16, weight: .medium)).foregroundStyle(Color(hex: 0x191919))
                    if let sub { Text(sub).font(.system(size: 13)).foregroundStyle(Color(hex: 0x8A8A8A)) }
                }
                Spacer()
            }
            .padding(.horizontal, 18)
            .frame(height: 64)
            .contentShape(Rectangle())
        }
        .buttonStyle(RowStyle())
    }
}

struct RowStyle: ButtonStyle {
    func makeBody(configuration: Configuration) -> some View {
        configuration.label.background(configuration.isPressed ? Color.black.opacity(0.05) : .clear)
    }
}

struct ChatsView: View {
    @EnvironmentObject private var store: TalkStore

    var body: some View {
        VStack(spacing: 0) {
            TopBar(title: "채팅", icons: ["magnifyingglass", "plus.bubble", "gearshape"])
            Chips(items: ["전체", "안읽음", "통화"])
            ScrollView {
                LazyVStack(spacing: 0) {
                    if store.rooms.isEmpty {
                        Text("채팅이 없습니다").font(.system(size: 15)).foregroundStyle(Color(hex: 0x8A8A8A)).padding(.top, 80)
                    }
                    ForEach(store.rooms) { r in
                        Button { store.open(r.id) } label: {
                            HStack(spacing: 12) {
                                TalkAvatar(tint: r.tint, size: 50)
                                VStack(alignment: .leading, spacing: 3) {
                                    Text(r.name).font(.system(size: 16, weight: .semibold)).foregroundStyle(Color(hex: 0x191919))
                                    Text(r.preview).font(.system(size: 14)).foregroundStyle(Color(hex: 0x8A8A8A)).lineLimit(1)
                                }
                                .frame(maxWidth: .infinity, alignment: .leading)
                                Spacer(minLength: 8)
                                VStack(alignment: .trailing, spacing: 5) {
                                    Text(r.listTime).font(.system(size: 12)).foregroundStyle(Color(hex: 0xA5A5A5))
                                    if r.unread > 0 { Badge(count: r.unread).transition(.scale) } else { Color.clear.frame(width: 18, height: 18) }
                                }
                            }
                            .padding(.horizontal, 18)
                            .frame(height: 74)
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(RowStyle())
                    }
                }
            }
        }
    }
}

struct RoomView: View {
    @EnvironmentObject private var store: TalkStore
    @Environment(\.dismiss) private var dismiss
    let id: String
    @State private var draft = ""
    @FocusState private var focused: Bool

    private var room: Room { store.room(id) }

    var body: some View {
        ScrollViewReader { proxy in
            ScrollView {
                VStack(spacing: 8) {
                    if room.messages.first?.day == nil, !room.date.isEmpty { dateChip(room.date) }
                    ForEach(Array(room.messages.enumerated()), id: \.element.id) { i, m in
                        let newDay = m.day != nil && (i == 0 || room.messages[i - 1].day != m.day)
                        if newDay, let day = m.day { dateChip(day) }
                        let first = newDay || i == 0 || room.messages[i - 1].mine != m.mine
                        bubble(m, first: first)
                            .transition(.asymmetric(insertion: .scale(scale: 0.6, anchor: m.mine ? .bottomTrailing : .bottomLeading).combined(with: .opacity), removal: .opacity))
                    }
                    if store.typing.contains(id) {
                        HStack(alignment: .top, spacing: 8) {
                            TalkAvatar(tint: room.tint, size: 38)
                            TypingBubble()
                            Spacer()
                        }
                        .transition(.scale(scale: 0.6, anchor: .bottomLeading).combined(with: .opacity))
                    }
                    Color.clear.frame(height: 1).id("end")
                }
                .padding(.horizontal, 12)
                .padding(.bottom, 6)
            }
            .defaultScrollAnchor(.bottom)
            .scrollDismissesKeyboard(.interactively)
            .onChange(of: room.messages.count) { withAnimation(Talk.spring) { proxy.scrollTo("end", anchor: .bottom) } }
            .onChange(of: store.typing) { withAnimation(Talk.spring) { proxy.scrollTo("end", anchor: .bottom) } }
            .onChange(of: focused) {
                Task { try? await Task.sleep(for: .milliseconds(250)); withAnimation { proxy.scrollTo("end", anchor: .bottom) } }
            }
        }
        .background(Talk.room.ignoresSafeArea())
        .safeAreaInset(edge: .top, spacing: 0) { header }
        .safeAreaInset(edge: .bottom, spacing: 0) { composer }
    }

    private func dateChip(_ text: String) -> some View {
        Text(text)
            .font(.system(size: 12))
            .foregroundStyle(Color(hex: 0x4E5A66))
            .padding(.horizontal, 12)
            .frame(height: 26)
            .background(Color.black.opacity(0.07), in: Capsule())
            .padding(.vertical, 6)
    }

    private var header: some View {
        HStack {
            Button { dismiss() } label: {
                HStack(spacing: 3) {
                    Image(systemName: "chevron.left").font(.system(size: 18, weight: .semibold))
                    if store.totalUnread > 0 { Text("\(store.totalUnread)").font(.system(size: 16)) }
                }
                .frame(minWidth: 44, minHeight: 44, alignment: .leading)
            }
            .accessibilityLabel("채팅 목록")
            Spacer()
            HStack(spacing: 18) {
                Image(systemName: "magnifyingglass")
                Image(systemName: "line.3.horizontal")
            }
            .font(.system(size: 19))
        }
        .overlay { Text(room.name).font(.system(size: 17, weight: .semibold)) }
        .foregroundStyle(Color(hex: 0x191919))
        .padding(.horizontal, 14)
        .frame(height: 48)
        .background(Talk.room.opacity(0.94))
    }

    @ViewBuilder private func bubble(_ m: Message, first: Bool) -> some View {
        if m.mine {
            HStack(alignment: .bottom, spacing: 5) {
                Spacer(minLength: 50)
                VStack(alignment: .trailing, spacing: 1) {
                    if m.unread { Text("1").font(.system(size: 11, weight: .bold)).foregroundStyle(Color(hex: 0xF7E600)).transition(.opacity) }
                    if !m.time.isEmpty { Text(m.time).font(.system(size: 11)).foregroundStyle(Color(hex: 0x556270)) }
                }
                Text(m.text)
                    .font(.system(size: 16))
                    .foregroundStyle(Color(hex: 0x191600))
                    .padding(.horizontal, 12)
                    .padding(.vertical, 9)
                    .background(Talk.yellow, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
            }
        } else {
            HStack(alignment: .top, spacing: 8) {
                TalkAvatar(tint: room.tint, size: 38).opacity(first ? 1 : 0)
                VStack(alignment: .leading, spacing: 4) {
                    if first { Text(room.name).font(.system(size: 13)).foregroundStyle(Color(hex: 0x3F4A55)) }
                    HStack(alignment: .bottom, spacing: 5) {
                        Text(m.text)
                            .font(.system(size: 16))
                            .foregroundStyle(Color(hex: 0x191919))
                            .padding(.horizontal, 12)
                            .padding(.vertical, 9)
                            .background(.white, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
                        if !m.time.isEmpty { Text(m.time).font(.system(size: 11)).foregroundStyle(Color(hex: 0x556270)) }
                    }
                }
                Spacer(minLength: 30)
            }
        }
    }

    private var composer: some View {
        HStack(spacing: 8) {
            Image(systemName: "plus")
                .font(.system(size: 18, weight: .semibold))
                .frame(width: 38, height: 38)
                .background(.white, in: Circle())
            TextField("메시지 입력", text: $draft, axis: .vertical)
                .task(id: store.injected) {
                    guard let text = store.injected else { return }
                    draft = ""
                    for ch in text {
                        draft.append(ch)
                        try? await Task.sleep(for: .milliseconds(45))
                    }
                    try? await Task.sleep(for: .milliseconds(500))
                    store.send(id, draft)
                    draft = ""
                    store.injected = nil
                }
                .lineLimit(1...4)
                .focused($focused)
                .font(.system(size: 16))
            Button {
                store.send(id, draft)
                draft = ""
            } label: {
                Image(systemName: "arrow.up")
                    .font(.system(size: 16, weight: .bold))
                    .foregroundStyle(Color(hex: 0x191600))
                    .frame(width: 38, height: 38)
                    .background(draft.isEmpty ? Color.white : Talk.yellow, in: Circle())
                    .scaleEffect(draft.isEmpty ? 0.92 : 1)
                    .animation(Talk.spring, value: draft.isEmpty)
            }
            .disabled(draft.isEmpty)
            .accessibilityLabel("보내기")
        }
        .padding(6)
        .background(Color(hex: 0xE2EDF8).opacity(0.92), in: RoundedRectangle(cornerRadius: 25, style: .continuous))
        .overlay(RoundedRectangle(cornerRadius: 25, style: .continuous).strokeBorder(.white.opacity(0.7), lineWidth: 1))
        .shadow(color: Color(hex: 0x283C5A, alpha: 0.12), radius: 6, y: 2)
        .padding(.horizontal, 10)
        .padding(.bottom, 6)
        .sensoryFeedback(.impact(weight: .light), trigger: room.messages.count)
    }
}

private struct TypingBubble: View {
    @State private var on = false

    var body: some View {
        HStack(spacing: 4) {
            ForEach(0..<3, id: \.self) { i in
                Circle().fill(Color(hex: 0x9AA4AE)).frame(width: 6, height: 6)
                    .offset(y: on ? -3 : 1)
                    .animation(.easeInOut(duration: 0.45).repeatForever(autoreverses: true).delay(0.15 * Double(i)), value: on)
            }
        }
        .padding(.horizontal, 13)
        .padding(.vertical, 14)
        .background(.white, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
        .onAppear { on = true }
        .accessibilityLabel("입력 중")
    }
}
