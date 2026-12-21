import SwiftUI

// MockGram — a stand-in photo/DM app for the Mindy demo. All accounts, messages and pictures are fictional.

extension Color {
    init(hex: UInt32, alpha: Double = 1) {
        self.init(.sRGB, red: Double((hex >> 16) & 0xFF) / 255, green: Double((hex >> 8) & 0xFF) / 255,
                  blue: Double(hex & 0xFF) / 255, opacity: alpha)
    }
}

enum Gram {
    static let bg = Color(hex: 0x0B0E13)
    static let field = Color(hex: 0x1E232B)
    static let bubble = Color(hex: 0x262B33)
    static let sub = Color(hex: 0x9AA0AA)
    static let ring = LinearGradient(colors: [Color(hex: 0xFDC04A), Color(hex: 0xFD5949), Color(hex: 0xD6249F)], startPoint: .bottomLeading, endPoint: .topTrailing)
    static let out = LinearGradient(colors: [Color(hex: 0x8A3CF0), Color(hex: 0x4B62F5)], startPoint: .top, endPoint: .bottom)
    static let spring = Animation.spring(response: 0.38, dampingFraction: 0.8)
}

struct DM: Identifiable, Hashable {
    enum Kind: Hashable { case time(String), incoming(String), outgoing(String) }
    var id = UUID().uuidString
    let kind: Kind
}

struct Thread: Identifiable, Hashable {
    let id: String
    let name: String
    let handle: String
    let colors: [UInt32]
    var preview: String
    var unread = false
    var story = false
    var storySeen = false       // 스토리를 전부 봤는가 (테두리가 회색이 된다)
    var stories: [String] = []  // 서버에서 온 스토리 문장
    var storyImages: [String] = []  // 같은 순서의 사진 주소 (없으면 빈 문자열)
    var messages: [DM] = []
}

@MainActor
final class GramStore: ObservableObject {
    static let builtin: [Thread] = [
        Thread(id: "hyunwoo", name: "현우", handle: "hyunwoo.run", colors: [0xF2A65A, 0x3A4A8C], preview: "러닝화부터 사야 하나 ㅋㅋ · 2시간", unread: true, story: true, messages: [
            DM(kind: .time("어제 오전 11:08")),
            DM(kind: .incoming("토요일 6시에 볼까?")),
            DM(kind: .incoming("7시면 너무 늦을까 봐")),
            DM(kind: .outgoing("6시 좋아")),
            DM(kind: .time("오늘 오후 7:26")),
            DM(kind: .incoming("요즘 러닝 시작했는데 장비가 하나도 없어")),
            DM(kind: .incoming("러닝화부터 사야 하나 ㅋㅋ")),
            DM(kind: .outgoing("오 스토리 봤어")),
            DM(kind: .outgoing("5km 대단한데?")),
        ]),
        Thread(id: "jieun", name: "지은", handle: "jieun.day", colors: [0xF7C6D0, 0xB8527A], preview: "스토리에 공감했습니다 · 어제", messages: [
            DM(kind: .time("11월 20일 오후 4:12")),
            DM(kind: .incoming("여기 딸기 케이크 또 먹고 싶다")),
            DM(kind: .outgoing("다음에 같이 가자")),
        ]),
        Thread(id: "taeyun", name: "태윤", handle: "taeyun.k", colors: [0x2B3A55, 0x0E1320], preview: "6시간 전에 보냄", messages: [
            DM(kind: .time("오늘 오후 3:02")),
            DM(kind: .outgoing("기말 끝나면 보자")),
        ]),
        Thread(id: "sua", name: "수아 선배", handle: "sua.s", colors: [0x9AD0C2, 0x2D6E7E], preview: "사진을 보냈습니다 · 12월 5일", messages: [
            DM(kind: .time("12월 5일 오후 1:20")),
            DM(kind: .incoming("졸업 전시 사진이야")),
        ]),
    ]
    @Published var threads: [Thread] = GramStore.builtin
    @Published var path: [String] = []
    @Published var story = false
    @Published var storyPerson = "hyunwoo"
    /// 가짜 메신저 서버에 연결됐는가. 연결되면 대화와 스토리는 전부 서버 것을 따른다.
    @Published var live = false
    private var started = false

    func index(_ id: String) -> Int? { threads.firstIndex { $0.id == id } }

    /// 이름과 사진만 있는 빈 대화. 서버에 아직 대화가 없는 사람을 열 때 쓴다.
    static func profile(_ id: String) -> Thread {
        var t = builtin.first { $0.id == id } ?? Thread(id: id, name: id, handle: id, colors: [0x3A3F48, 0x23272E], preview: "")
        t.messages = []
        t.preview = ""
        t.unread = false
        t.story = false
        return t
    }

    func thread(_ id: String) -> Thread { threads.first { $0.id == id } ?? Self.profile(id) }

    func knows(_ id: String) -> Bool { index(id) != nil || Self.builtin.contains { $0.id == id } }

    func open(_ id: String) {
        guard knows(id) else { return }
        if let i = index(id) { threads[i].unread = false }
        path = [id]
        if live { Task { await MockServer.post("read", ["person": id]); await sync() } }
    }

    func showStory(_ id: String) {
        storyPerson = id
        story = true
        if live { Task { await MockServer.post("see_stories", ["person": id]); await sync() } }
    }

    /// mockgram://story/<id> 스토리 열기 · mockgram://dm/<id> 대화 열기 · mockgram://close 닫기
    func handle(_ url: URL) {
        let id = url.pathComponents.last.flatMap { $0 == "/" ? nil : $0 }
        switch url.host {
        case "story": if let id { showStory(id) } else { story = true }
        case "close": story = false; path = []
        default: if let id { open(id) }
        }
    }

    func start() {
        guard !started else { return }
        started = true
        Task {
            while true {
                await sync()
                for url in await MockServer.remote() { handle(url) }
                try? await Task.sleep(for: .seconds(1))
            }
        }
    }

    func sync() async {
        guard let state = await MockServer.state() else { return }
        live = true
        let fresh = Self.threads(from: state)
        if fresh != threads { withAnimation(Gram.spring) { threads = fresh } }
        // 열어 둔 대화에 새 메시지가 오면 실제 메신저처럼 바로 읽은 것이 된다
        if let open = path.last, fresh.contains(where: { $0.id == open && $0.unread }) {
            await MockServer.post("read", ["person": open])
        }
    }

    static func threads(from state: MockState) -> [Thread] {
        let ids = Set(state.rooms.keys).union(state.stories.keys)
        let built: [(Date, Thread)] = ids.compactMap { id in
            let items = state.rooms[id] ?? [], stories = state.stories[id] ?? []
            guard let last = (items + stories).compactMap(\.date).max() else { return nil }
            var t = profile(id)
            var previous: Date?
            for m in items {
                // 한 시간 넘게 떨어진 메시지 사이에 시각을 넣는다
                if let d = m.date, previous.map({ d.timeIntervalSince($0) > 3600 }) ?? true {
                    t.messages.append(DM(id: "time-" + m.id, kind: .time(MockTime.short(d) + " " + MockTime.clock(d))))
                }
                previous = m.date ?? previous
                t.messages.append(DM(id: m.id, kind: m.mine ? .outgoing(m.text) : .incoming(m.text)))
            }
            if let m = items.last { t.preview = (m.mine ? "나: " : "") + m.text }
            else if !stories.isEmpty { t.preview = "스토리를 올렸습니다" }
            t.unread = items.contains { !$0.mine && !$0.seen }
            t.story = !stories.isEmpty
            t.storySeen = stories.allSatisfy(\.seen)
            t.stories = stories.map(\.text)
            t.storyImages = stories.map { $0.image ?? "" }
            return (last, t)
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
        withAnimation(Gram.spring) {
            threads[i].messages.append(DM(kind: .outgoing(t)))
            threads[i].preview = "나: \(t) · 방금"
        }
    }
}

@main
struct MockGramApp: App {
    @StateObject private var store = GramStore()

    var body: some Scene {
        WindowGroup {
            Inbox()
                .environmentObject(store)
                .preferredColorScheme(.dark)
                .tint(.white)
                .onOpenURL { url in
                    // mockgram://dm/<id> or mockgram://story
                    store.handle(url)
                }
                .onAppear {
                    store.start()
                    if let id = UserDefaults.standard.string(forKey: "room") { store.open(id) }
                    if UserDefaults.standard.bool(forKey: "story") { store.story = true }
                }
        }
    }
}

struct Photo: View {
    let colors: [UInt32]
    var size: CGFloat = 56
    var ring = false
    var seen = false

    var body: some View {
        Circle()
            .fill(LinearGradient(colors: colors.map { Color(hex: $0) }, startPoint: .topLeading, endPoint: .bottomTrailing))
            .frame(width: size, height: size)
            .padding(ring ? 3 : 0)
            .background { if ring { Circle().fill(Gram.bg) } }
            .padding(ring ? 2 : 0)
            .background { if ring { Circle().fill(seen ? AnyShapeStyle(Color(hex: 0x4A4F58)) : AnyShapeStyle(Gram.ring)) } }
            .accessibilityHidden(true)
    }
}

struct Inbox: View {
    @EnvironmentObject private var store: GramStore
    @Namespace private var ns

    var body: some View {
        NavigationStack(path: $store.path) {
            VStack(spacing: 0) {
                HStack {
                    Color.clear.frame(width: 26, height: 26)
                    Spacer()
                    HStack(spacing: 4) {
                        Text("minjun.oh").font(.system(size: 20, weight: .bold))
                        Image(systemName: "chevron.down").font(.system(size: 12, weight: .bold))
                    }
                    Spacer()
                    Image(systemName: "square.and.pencil").font(.system(size: 22))
                }
                .padding(.horizontal, 16)
                .frame(height: 48)

                ScrollView {
                    VStack(alignment: .leading, spacing: 0) {
                        HStack(spacing: 8) {
                            Image(systemName: "magnifyingglass")
                            Text("검색")
                            Spacer()
                        }
                        .foregroundStyle(Gram.sub)
                        .padding(.horizontal, 12)
                        .frame(height: 38)
                        .background(Gram.field, in: RoundedRectangle(cornerRadius: 11, style: .continuous))
                        .padding(.horizontal, 16)
                        .padding(.top, 4)

                        HStack(alignment: .top, spacing: 18) {
                            note(text: "생각을 여기에 공유해보세요…", name: "내 메모", colors: [0x3A3F48, 0x23272E], dim: true)
                            note(text: "기말 끝나면 다 같이 보자", name: "태윤", colors: [0x2B3A55, 0x0E1320], dim: false)
                        }
                        .padding(.horizontal, 18)
                        .padding(.top, 18)

                        HStack {
                            Text("메시지").font(.system(size: 17, weight: .bold))
                            Spacer()
                            Text("요청").font(.system(size: 15, weight: .semibold)).foregroundStyle(Color(hex: 0x6E8BFF))
                        }
                        .padding(.horizontal, 16)
                        .padding(.top, 22)
                        .padding(.bottom, 6)

                        ForEach(store.threads) { t in
                            HStack(spacing: 12) {
                                Button {
                                    if t.story { store.showStory(t.id) } else { store.open(t.id) }
                                } label: {
                                    Photo(colors: t.colors, size: 56, ring: t.story, seen: t.storySeen)
                                }
                                .accessibilityLabel(t.story ? "\(t.name) 스토리 보기" : t.name)
                                Button { store.open(t.id) } label: {
                                    HStack {
                                        VStack(alignment: .leading, spacing: 3) {
                                            Text(t.name).font(.system(size: 16, weight: t.unread ? .bold : .regular))
                                            Text(t.preview).font(.system(size: 14, weight: t.unread ? .semibold : .regular))
                                                .foregroundStyle(t.unread ? Color.white : Gram.sub).lineLimit(1)
                                        }
                                        Spacer()
                                        if t.unread { Circle().fill(Color(hex: 0x4B8BFF)).frame(width: 9, height: 9).transition(.scale) }
                                        Image(systemName: "camera").font(.system(size: 20)).foregroundStyle(Gram.sub)
                                    }
                                    .contentShape(Rectangle())
                                }
                            }
                            .foregroundStyle(.white)
                            .padding(.horizontal, 16)
                            .frame(height: 76)
                        }
                    }
                }

                HStack {
                    ForEach(["house", "play.rectangle", "paperplane.fill", "magnifyingglass", "person.crop.circle"], id: \.self) {
                        Image(systemName: $0).font(.system(size: 23)).frame(maxWidth: .infinity)
                    }
                }
                .frame(height: 50)
                .overlay(alignment: .top) { Rectangle().fill(.white.opacity(0.1)).frame(height: 0.5) }
            }
            .background(Gram.bg.ignoresSafeArea())
            .toolbar(.hidden, for: .navigationBar)
            .navigationDestination(for: String.self) { id in
                DMRoom(id: id).toolbar(.hidden, for: .navigationBar)
            }
            .fullScreenCover(isPresented: $store.story) {
                let t = store.thread(store.storyPerson)
                if store.live, !t.stories.isEmpty { LiveStoryView(thread: t) } else { StoryView().environmentObject(store) }
            }
        }
    }

    private func note(text: String, name: String, colors: [UInt32], dim: Bool) -> some View {
        VStack(spacing: 6) {
            Text(text)
                .font(.system(size: 12))
                .foregroundStyle(dim ? Gram.sub : .white)
                .multilineTextAlignment(.center)
                .lineLimit(2)
                .padding(.horizontal, 10)
                .padding(.vertical, 8)
                .frame(width: 96)
                .background(Gram.bubble, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
                .offset(y: 12)
                .zIndex(1)
            Photo(colors: colors, size: 78)
            Text(name).font(.system(size: 13)).foregroundStyle(Gram.sub)
        }
    }
}

struct DMRoom: View {
    @EnvironmentObject private var store: GramStore
    @Environment(\.dismiss) private var dismiss
    let id: String
    @State private var draft = ""

    private var thread: Thread { store.thread(id) }

    var body: some View {
        ScrollViewReader { proxy in
            ScrollView {
                VStack(spacing: 3) {
                    ForEach(Array(thread.messages.enumerated()), id: \.element.id) { i, m in
                        row(m, index: i)
                            .transition(.asymmetric(insertion: .scale(scale: 0.7, anchor: .bottomTrailing).combined(with: .opacity), removal: .opacity))
                    }
                    Color.clear.frame(height: 1).id("end")
                }
                .padding(.horizontal, 14)
                .padding(.top, 8)
            }
            .defaultScrollAnchor(.bottom)
            .scrollDismissesKeyboard(.interactively)
            .onChange(of: thread.messages.count) { withAnimation(Gram.spring) { proxy.scrollTo("end", anchor: .bottom) } }
        }
        .background(Gram.bg.ignoresSafeArea())
        .safeAreaInset(edge: .top, spacing: 0) { header }
        .safeAreaInset(edge: .bottom, spacing: 0) { composer }
    }

    private var header: some View {
        HStack(spacing: 10) {
            Button { dismiss() } label: {
                Image(systemName: "chevron.left").font(.system(size: 20, weight: .semibold)).frame(width: 36, height: 44, alignment: .leading)
            }
            .accessibilityLabel("메시지 목록")
            Button { if thread.story { store.showStory(thread.id) } } label: {
                Photo(colors: thread.colors, size: 34, ring: thread.story, seen: thread.storySeen)
            }
            VStack(alignment: .leading, spacing: 0) {
                Text(thread.name).font(.system(size: 16, weight: .bold))
                Text(thread.handle).font(.system(size: 12)).foregroundStyle(Gram.sub)
            }
            Spacer()
            Image(systemName: "phone").font(.system(size: 21))
            Image(systemName: "video").font(.system(size: 21)).padding(.leading, 12)
        }
        .padding(.horizontal, 12)
        .frame(height: 52)
        .background(Gram.bg.opacity(0.95))
    }

    @ViewBuilder private func row(_ m: DM, index: Int) -> some View {
        switch m.kind {
        case .time(let text):
            Text(text).font(.system(size: 12)).foregroundStyle(Gram.sub).padding(.vertical, 12)
        case .incoming(let text):
            let last: Bool = {
                guard index + 1 < thread.messages.count else { return true }
                if case .incoming = thread.messages[index + 1].kind { return false }
                return true
            }()
            HStack(alignment: .bottom, spacing: 8) {
                Photo(colors: thread.colors, size: 30).opacity(last ? 1 : 0)
                Text(text)
                    .font(.system(size: 16))
                    .padding(.horizontal, 14)
                    .padding(.vertical, 9)
                    .background(Gram.bubble, in: RoundedRectangle(cornerRadius: 20, style: .continuous))
                Spacer(minLength: 50)
            }
        case .outgoing(let text):
            HStack {
                Spacer(minLength: 70)
                Text(text)
                    .font(.system(size: 16))
                    .padding(.horizontal, 14)
                    .padding(.vertical, 9)
                    .background(Gram.out, in: RoundedRectangle(cornerRadius: 20, style: .continuous))
            }
        }
    }

    private var composer: some View {
        HStack(spacing: 10) {
            Image(systemName: "camera.fill")
                .font(.system(size: 16))
                .frame(width: 36, height: 36)
                .background(Color(hex: 0x4B62F5), in: Circle())
            TextField("메시지 보내기...", text: $draft)
                .font(.system(size: 16))
                .submitLabel(.send)
                .onSubmit { store.send(id, draft); draft = "" }
            if draft.isEmpty {
                HStack(spacing: 14) {
                    Image(systemName: "mic")
                    Image(systemName: "photo")
                    Image(systemName: "plus.circle")
                }
                .font(.system(size: 20))
                .transition(.opacity)
            } else {
                Button("보내기") { store.send(id, draft); draft = "" }
                    .font(.system(size: 16, weight: .bold))
                    .foregroundStyle(Color(hex: 0x6E8BFF))
                    .transition(.move(edge: .trailing).combined(with: .opacity))
            }
        }
        .animation(Gram.spring, value: draft.isEmpty)
        .padding(.leading, 5)
        .padding(.trailing, 14)
        .frame(height: 46)
        .background(Gram.field, in: Capsule())
        .padding(.horizontal, 12)
        .padding(.bottom, 6)
        .sensoryFeedback(.impact(weight: .light), trigger: thread.messages.count)
    }
}

/// 서버에서 온 스토리를 보여 준다. 사진 대신 그 사람의 색 위에 문장을 올린다.
struct LiveStoryView: View {
    @Environment(\.dismiss) private var dismiss
    let thread: Thread
    @State private var page = 0

    var body: some View {
        let index = min(page, thread.stories.count - 1)
        let image = index < thread.storyImages.count ? thread.storyImages[index] : ""
        LinearGradient(colors: thread.colors.map { Color(hex: $0) }, startPoint: .topLeading, endPoint: .bottomTrailing)
            .overlay {
                if let url = URL(string: image), !image.isEmpty {
                    AsyncImage(url: url) { $0.resizable().scaledToFill() } placeholder: { Color.clear }
                }
            }
            .overlay(alignment: image.isEmpty ? .center : .bottom) {
                Text(thread.stories[index])
                    .font(.system(size: image.isEmpty ? 28 : 22, weight: .heavy))
                    .multilineTextAlignment(.center)
                    .shadow(color: .black.opacity(0.55), radius: 8, y: 2)
                    .padding(32)
                    .padding(.bottom, image.isEmpty ? 0 : 40)
            }
            .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
            .overlay(alignment: .top) {
                VStack(spacing: 10) {
                    HStack(spacing: 4) {
                        ForEach(thread.stories.indices, id: \.self) { i in
                            Capsule().fill(.white.opacity(i <= page ? 1 : 0.35)).frame(height: 2.5)
                        }
                    }
                    HStack(spacing: 8) {
                        Photo(colors: thread.colors, size: 32)
                        Text(thread.handle).font(.system(size: 14, weight: .bold))
                        Spacer()
                        Button { dismiss() } label: {
                            Image(systemName: "xmark").font(.system(size: 20, weight: .medium)).frame(width: 44, height: 44)
                        }
                        .accessibilityLabel("닫기")
                    }
                }
                .padding(.horizontal, 10)
                .padding(.top, 10)
            }
            .foregroundStyle(.white)
            .contentShape(Rectangle())
            .onTapGesture { location in
                if location.x < 130 { page = max(0, page - 1) }
                else if page + 1 < thread.stories.count { page += 1 }
                else { dismiss() }
            }
            .padding(.bottom, 64)
            .background(Color.black.ignoresSafeArea())
    }
}

/// Story viewer with a drawn (fictional) picture: a riverside run at sunset.
struct StoryView: View {
    @Environment(\.dismiss) private var dismiss
    @State private var progress: CGFloat = 0
    @State private var page = 1
    @State private var liked = false
    @State private var drag: CGFloat = 0
    @State private var shown = false

    private let pages = 3
    private let seconds = 5.0

    var body: some View {
        ZStack(alignment: .top) {
            scene
                .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
                .overlay(alignment: .top) { chrome }
                .contentShape(Rectangle())
                .onTapGesture { location in
                    if location.x < 130 { page = max(0, page - 1) } else { advance() }
                }
                .padding(.bottom, 64)

            VStack {
                Spacer()
                HStack(spacing: 14) {
                    Text("메시지 보내기...")
                        .font(.system(size: 15))
                        .foregroundStyle(.white)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .padding(.horizontal, 18)
                        .frame(height: 46)
                        .overlay(Capsule().strokeBorder(.white.opacity(0.5), lineWidth: 1))
                    Button {
                        withAnimation(.spring(response: 0.3, dampingFraction: 0.45)) { liked.toggle() }
                    } label: {
                        Image(systemName: liked ? "heart.fill" : "heart")
                            .font(.system(size: 25))
                            .foregroundStyle(liked ? Color(hex: 0xFF3B5C) : .white)
                            .scaleEffect(liked ? 1.18 : 1)
                            .frame(width: 44, height: 44)
                    }
                    .accessibilityLabel("공감")
                    Image(systemName: "paperplane").font(.system(size: 23)).foregroundStyle(.white)
                }
                .padding(.horizontal, 12)
                .padding(.bottom, 6)
            }
        }
        .background(Color.black.ignoresSafeArea())
        .offset(y: max(0, drag))
        .scaleEffect(1 - min(0.12, max(0, drag) / 2000))
        .gesture(
            DragGesture()
                .onChanged { drag = $0.translation.height }
                .onEnded { value in
                    if value.translation.height > 120 { dismiss() } else { withAnimation(Gram.spring) { drag = 0 } }
                }
        )
        .sensoryFeedback(.impact, trigger: liked)
        .task(id: page) {
            progress = 0
            withAnimation(.linear(duration: seconds)) { progress = 1 }
            try? await Task.sleep(for: .seconds(seconds))
            if !Task.isCancelled { advance() }
        }
        .onAppear { withAnimation(.easeOut(duration: 0.8)) { shown = true } }
    }

    private func advance() {
        if page + 1 < pages { page += 1 } else { dismiss() }
    }

    private var chrome: some View {
        VStack(spacing: 10) {
            HStack(spacing: 4) {
                ForEach(0..<pages, id: \.self) { i in
                    GeometryReader { geo in
                        ZStack(alignment: .leading) {
                            Capsule().fill(.white.opacity(0.35))
                            Capsule().fill(.white).frame(width: geo.size.width * (i < page ? 1 : (i == page ? progress : 0)))
                        }
                    }
                    .frame(height: 2.5)
                }
            }
            HStack(spacing: 8) {
                Photo(colors: [0xF2A65A, 0x3A4A8C], size: 32)
                Text("hyunwoo.run").font(.system(size: 14, weight: .bold))
                Text("16시간").font(.system(size: 14)).opacity(0.75)
                Spacer()
                Button { dismiss() } label: {
                    Image(systemName: "xmark").font(.system(size: 20, weight: .medium)).frame(width: 44, height: 44)
                }
                .accessibilityLabel("닫기")
            }
        }
        .foregroundStyle(.white)
        .padding(.horizontal, 10)
        .padding(.top, 10)
    }

    private var scene: some View {
        GeometryReader { geo in
            let w = geo.size.width, h = geo.size.height
            ZStack {
                LinearGradient(colors: [Color(hex: 0x24305E), Color(hex: 0x8A4B7C), Color(hex: 0xF08A5D), Color(hex: 0xF9C97A)],
                               startPoint: .top, endPoint: UnitPoint(x: 0.5, y: 0.6))
                Circle()
                    .fill(RadialGradient(colors: [Color(hex: 0xFFF1C1), Color(hex: 0xFFC46B, alpha: 0.6), .clear], center: .center, startRadius: 0, endRadius: 120))
                    .frame(width: 240, height: 240)
                    .position(x: w * 0.68, y: h * (shown ? 0.47 : 0.52))
                // river
                Rectangle()
                    .fill(LinearGradient(colors: [Color(hex: 0xE89A6A), Color(hex: 0x3B3F73), Color(hex: 0x141A33)], startPoint: .top, endPoint: .bottom))
                    .frame(height: h * 0.45)
                    .position(x: w / 2, y: h * 0.775)
                Ellipse()
                    .fill(Color(hex: 0xFFE2A8, alpha: 0.5))
                    .frame(width: 70, height: h * 0.3)
                    .blur(radius: 18)
                    .position(x: w * 0.68, y: h * 0.72)
                // bridge
                Path { p in
                    p.move(to: CGPoint(x: 0, y: h * 0.555))
                    p.addLine(to: CGPoint(x: w, y: h * 0.535))
                    p.addLine(to: CGPoint(x: w, y: h * 0.548))
                    p.addLine(to: CGPoint(x: 0, y: h * 0.568))
                    p.closeSubpath()
                    for i in 0..<6 {
                        let x = w * (0.08 + 0.17 * CGFloat(i))
                        p.addRect(CGRect(x: x, y: h * 0.55, width: 5, height: h * 0.04))
                    }
                }
                .fill(Color(hex: 0x1B1F3A, alpha: 0.85))
                // running path
                Path { p in
                    p.move(to: CGPoint(x: w * 0.1, y: h))
                    p.addQuadCurve(to: CGPoint(x: w * 0.52, y: h * 0.62), control: CGPoint(x: w * 0.2, y: h * 0.72))
                    p.addQuadCurve(to: CGPoint(x: w * 0.95, y: h), control: CGPoint(x: w * 0.62, y: h * 0.74))
                    p.closeSubpath()
                }
                .fill(LinearGradient(colors: [Color(hex: 0x5A5F88), Color(hex: 0x1A1D33)], startPoint: .top, endPoint: .bottom))

                VStack(spacing: 8) {
                    Text("첫 5km 완주")
                        .font(.system(size: 26, weight: .heavy))
                        .foregroundStyle(Color(hex: 0x1B1F3A))
                        .padding(.horizontal, 16)
                        .padding(.vertical, 8)
                        .background(.white, in: RoundedRectangle(cornerRadius: 10, style: .continuous))
                        .rotationEffect(.degrees(-4))
                        .scaleEffect(shown ? 1 : 0.5)
                        .animation(.spring(response: 0.5, dampingFraction: 0.55).delay(0.25), value: shown)
                    Text("5.02 km · 31:40")
                        .font(.system(size: 15, weight: .semibold, design: .monospaced))
                        .foregroundStyle(.white)
                        .padding(.horizontal, 10)
                        .padding(.vertical, 5)
                        .background(.black.opacity(0.35), in: Capsule())
                        .opacity(shown ? 1 : 0)
                        .animation(.easeOut.delay(0.5), value: shown)
                }
                .position(x: w / 2, y: h * 0.3)
            }
        }
        .accessibilityElement()
        .accessibilityLabel("현우의 스토리. 첫 5km 완주, 5.02 km, 31분 40초")
    }
}
