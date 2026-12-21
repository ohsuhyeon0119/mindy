import SwiftUI

struct SessionView: View {
    @EnvironmentObject private var store: Store
    @Environment(\.dismiss) private var dismiss
    let sid: String

    @State private var draft = ""
    @State private var followConversation = false
    @FocusState private var focused: Bool
    @Environment(\.accessibilityReduceMotion) private var reduce

    private var proposal: Proposal { store.proposal(sid) }
    private var state: SessionState { store.session(sid) }
    private var unavailableLiveProposal: Bool {
        store.live != nil && sid != "general" && store.liveLast?.proposals.contains { $0.id == sid } != true
    }
    private var hasDetail: Bool {
        if store.live != nil { return sid != "general" && !unavailableLiveProposal }
        return proposal.hasPlan
    }

    var body: some View {
        ZStack {
            Wash()
            ScrollViewReader { proxy in
                ScrollView {
                    VStack(alignment: .leading, spacing: 10) {
                        ForEach(Array(state.items.enumerated()), id: \.element.id) { index, item in
                            if !choiceIsAttached(at: index) {
                                ItemView(item: item, sid: sid, state: state, choices: choicesAfter(index))
                                    .transition(.asymmetric(insertion: insertion(item), removal: .opacity))
                            }
                        }
                        if state.typing {
                            if !state.progress.isEmpty {
                                ProgressSteps(steps: state.progress).transition(.opacity)
                            }
                            if state.stream.isEmpty {
                                // 답의 첫 글자가 오기 전까지 점 세 개로 쓰는 중임을 알린다
                                TypingDots().transition(reduce ? .opacity : .opacity.combined(with: .scale(scale: 0.8, anchor: .leading)))
                            } else {
                                Text(state.stream)
                                    .font(.body)
                                    .lineSpacing(5)
                                    .fixedSize(horizontal: false, vertical: true)
                                    .frame(maxWidth: .infinity, alignment: .leading)
                                    .padding(.horizontal, 8)
                                    .padding(.trailing, 40)
                                    .transition(.opacity)
                                    .accessibilityLabel("Mindy가 쓰는 중. \(state.stream)")
                            }
                        }
                        Color.clear.frame(height: 1).id("end")
                    }
                    .padding(.horizontal, 16)
                    .padding(.top, 12)
                    .padding(.bottom, 8)
                    .frame(maxWidth: .infinity, alignment: .leading)
                }
                .scrollIndicators(.hidden)
                .topFade()
                .defaultScrollAnchor(.top)
                .scrollDismissesKeyboard(.interactively)
                .simultaneousGesture(DragGesture(minimumDistance: 8).onChanged { _ in followConversation = false })
                .onChange(of: state.items.count) { if followConversation { scroll(proxy) } }
                .onChange(of: state.typing) { if followConversation { scroll(proxy) } }
                .onChange(of: state.progress) { if followConversation { scroll(proxy) } }
                .onChange(of: state.stream) { if followConversation { scroll(proxy) } }
                .onChange(of: focused) {
                    if focused { followConversation = true; scroll(proxy) }
                }
            }
        }
        .safeAreaInset(edge: .top, spacing: 0) { header }
        .safeAreaInset(edge: .bottom, spacing: 0) { composer }
        .onAppear { store.ensureSession(sid) }
        // 한 번 본 것은 다시 들어와도 다시 써 보이지 않는다
        .onDisappear { store.mutate(sid) { state in for i in state.items.indices { state.items[i].fresh = false } } }
        .fullScreenCover(isPresented: $store.browserOpen) {
            BrowserView(sid: sid).environmentObject(store)
        }
        .sheet(item: $store.webURL) { WebSheet(target: $0) }
    }

    /// 내 말은 그것이 나온 곳에서 온다. 선택지를 눌렀으면 위에서, 입력창에서 보냈으면 아래에서.
    private func insertion(_ item: ChatItem) -> AnyTransition {
        if reduce { return .opacity }
        if case .me = item.kind {
            return item.typed
                ? .opacity.combined(with: .scale(scale: 0.85, anchor: .bottomTrailing)).combined(with: .offset(y: 20))
                : .opacity.combined(with: .scale(scale: 0.85, anchor: .topTrailing)).combined(with: .offset(y: -20))
        }
        return .opacity.combined(with: .offset(y: 16))
    }

    private func scroll(_ proxy: ScrollViewProxy) {
        Task {
            try? await Task.sleep(for: .milliseconds(30))
            withAnimation(Theme.spring) { proxy.scrollTo("end", anchor: .bottom) }
        }
    }

    private func choicesAfter(_ index: Int) -> InlineChoices? {
        guard state.items.indices.contains(index + 1),
              case .choices(let label, let options) = state.items[index + 1].kind else { return nil }
        switch state.items[index].kind {
        case .chain, .ai:
            return InlineChoices(label: label, options: options, animate: state.items[index + 1].fresh)
        default:
            return nil
        }
    }

    private func choiceIsAttached(at index: Int) -> Bool {
        guard index > 0, case .choices = state.items[index].kind else { return false }
        return choicesAfter(index - 1) != nil
    }

    // MARK: Header — the action is the subject of the session

    private var header: some View {
        HStack(spacing: 10) {
            CircleButton(symbol: "chevron.left", label: "뒤로") { dismiss() }
            Button {
                if hasDetail { store.path.append(.plan(sid)) }
            } label: {
                HStack(spacing: 10) {
                    if unavailableLiveProposal {
                        Image(systemName: "questionmark")
                            .font(.subheadline.weight(.semibold))
                            .foregroundStyle(.secondary)
                            .frame(width: 38, height: 38)
                            .background(Theme.fill, in: Circle())
                    } else {
                        Avatar(store.person(proposal.personID), size: 38)
                    }
                    VStack(alignment: .leading, spacing: 1) {
                        Text(unavailableLiveProposal ? "제안을 불러올 수 없습니다" : proposal.action)
                            .font(.callout.weight(.bold)).lineLimit(1)
                        Text(unavailableLiveProposal ? "목록에서 다시 확인해 주세요" : subtitle)
                            .font(.caption)
                            .foregroundStyle(.secondary)
                            .lineLimit(1)
                            .contentTransition(.numericText())
                    }
                    Spacer(minLength: 0)
                    if hasDetail {
                        Image(systemName: "chevron.right")
                            .font(.system(size: 12, weight: .bold))
                            .foregroundStyle(Theme.label3)
                    }
                }
                .padding(.leading, 8)
                .padding(.trailing, 16)
                .frame(minHeight: 54)
                .overlay(alignment: .bottom) {
                    if hasDetail, proposal.steps > 0 { segments.padding(.leading, 56).padding(.trailing, 20).padding(.bottom, 5) }
                }
                .background(.ultraThinMaterial, in: Capsule())
                .overlay(Capsule().strokeBorder(Theme.sep.opacity(0.5), lineWidth: 0.5))
                .shadow(color: .black.opacity(0.1), radius: 10, y: 4)
            }
            .buttonStyle(PressStyle())
            .disabled(!hasDetail)
            .accessibilityHint(hasDetail ? "계획 전체 보기" : "")
        }
        .padding(.horizontal, 16)
        .padding(.top, 4)
        .padding(.bottom, 6)
    }

    /// 진행 막대가 무엇을 뜻하는지 글로도 알려 준다.
    private var subtitle: String {
        if let status = state.status { return "\(state.sub) · \(status)" }
        if proposal.steps > 0, state.step > 0, state.step <= 2 { return "\(state.sub) · \(["제안", "승인 대기"][state.step - 1])" }
        return state.sub
    }

    private var segments: some View {
        HStack(spacing: 3) {
            ForEach(0..<proposal.steps, id: \.self) { i in
                Capsule()
                    .fill(i < state.step ? AnyShapeStyle(Theme.grad) : AnyShapeStyle(Theme.fill2))
                    .frame(height: 2.5)
            }
        }
        .animation(Theme.spring, value: state.step)
        .accessibilityLabel("\(proposal.steps)단계 중 \(state.step)단계")
    }

    // MARK: Composer

    private var composer: some View {
        HStack(spacing: 10) {
            Image(systemName: "plus").font(.system(size: 19, weight: .medium))
            TextField(unavailableLiveProposal ? "제안을 불러올 수 없습니다" : (state.running ? "진행 중에도 요청 가능" : "\(proposal.topic) 제안에 대해 대화하기"), text: $draft)
                .task(id: store.injected) { await typeInjected() }
                .focused($focused)
                .submitLabel(.send)
                .onSubmit(send)
            if state.running {
                Button { store.stopBooking(sid) } label: {
                    RoundedRectangle(cornerRadius: 3).fill(.white).frame(width: 11, height: 11)
                        .frame(width: 34, height: 34)
                        .background(Theme.tint, in: Circle())
                        .frame(width: 44, height: 44)
                }
                .buttonStyle(PressStyle(scale: 0.9, dim: 0.7))
                .accessibilityLabel("중지")
                .transition(.scale.combined(with: .opacity))
            } else if !draft.isEmpty {
                Button(action: send) {
                    Image(systemName: "arrow.up")
                        .font(.system(size: 15, weight: .bold))
                        .foregroundStyle(.white)
                        .frame(width: 34, height: 34)
                        .background(Theme.grad, in: Circle())
                        .frame(width: 44, height: 44)
                }
                .buttonStyle(PressStyle(scale: 0.9, dim: 0.7))
                .accessibilityLabel("보내기")
                .transition(.scale.combined(with: .opacity))
            } else {
                Image(systemName: "mic").font(.system(size: 18)).frame(width: 44, height: 44)
                    .transition(.opacity)
            }
        }
        .foregroundStyle(.primary)
        .padding(.leading, 16)
        .padding(.trailing, 3)
        .frame(height: 50)
        .lift(25)
        .disabled(unavailableLiveProposal)
        .animation(Theme.snappy, value: draft.isEmpty)
        .animation(Theme.snappy, value: state.running)
        .padding(.horizontal, 14)
        .padding(.top, 6)
        .padding(.bottom, 6)
    }

    private func send() {
        guard !unavailableLiveProposal else { return }
        followConversation = true
        store.userSaid(sid, draft)
        draft = ""
    }

    /// 밖에서 넣어 준 입력을 입력창에 적고 보낸다.
    private func typeInjected() async {
        guard let text = store.injected else { return }
        draft = ""
        for ch in text {
            draft.append(ch)
            try? await Task.sleep(for: .milliseconds(45))
        }
        try? await Task.sleep(for: .milliseconds(500))
        send()
        store.injected = nil
    }
}

// MARK: - Items

private struct InlineChoices {
    let label: String
    let options: [ChoiceOption]
    let animate: Bool
}

private struct ItemView: View {
    @EnvironmentObject private var store: Store
    let item: ChatItem
    let sid: String
    let state: SessionState
    let choices: InlineChoices?

    private var answered: Bool { state.answered.contains(item.id) }

    var body: some View {
        switch item.kind {
        case .stamp(let text):
            Text(text)
                .font(.caption)
                .foregroundStyle(.secondary)
                .frame(maxWidth: .infinity)
                .padding(.vertical, 4)
        case .chain(let nodes, let endLabel, let endText, let options):
            ChainView(nodes: nodes, endLabel: endLabel, endText: endText, options: options, sid: sid, choices: choices,
                      animate: item.fresh, answered: answered, chosen: state.chosen[item.id]) { store.act($0, sid: sid, item: item.id) }
        case .cite(let pid, let quote, let source):
            HStack(alignment: .top, spacing: 10) {
                Avatar(store.person(pid), size: 26)
                VStack(alignment: .leading, spacing: 3) {
                    Text("“\(quote)”").font(.callout.weight(.medium))
                    Label(source, systemImage: "bubble.left").font(.caption).foregroundStyle(.secondary)
                }
            }
            .padding(.horizontal, 6)
            .padding(.vertical, 2)
        case .me(let text):
            Text(text)
                .foregroundStyle(.white)
                .padding(.horizontal, 18)
                .padding(.vertical, 11)
                .background(Theme.grad, in: RoundedRectangle(cornerRadius: 24, style: .continuous))
                .shadow(color: Color(hex: 0xB81F8C, alpha: 0.24), radius: 9, y: 6)
                .frame(maxWidth: .infinity, alignment: .trailing)
                .padding(.leading, 60)
        case .ai(let message):
            AIView(message: message, sid: sid, choices: choices, animate: item.fresh, answered: answered, chosen: state.chosen[item.id]) { store.act($0, sid: sid, item: item.id) }
        case .tool(let card):
            ToolView(card: card) { if let act = card.act { store.act(act, sid: sid, item: item.id) } }
        case .browser:
            BrowserCard(phase: state.phase) { store.browserOpen = true }
        case .choices(let label, let options):
            ChoicesView(sid: sid, label: label, options: options, animate: item.fresh)
        case .web(let url):
            LiveBrowserCard(sid: sid, url: url)
        case .pending:
            HStack(spacing: 8) {
                PendingChip(icon: "fork.knife", title: "식당 예약", active: state.phase == 1, done: state.phase > 1)
                PendingChip(icon: "calendar", title: "캘린더 등록", active: state.phase == 2, done: false)
            }
        }
    }
}

/// Event → what they said → their taste → what it means for the two → proposal.
struct ChainView: View {
    let nodes: [ChainNode]
    let endLabel: String
    let endText: String
    let options: [Option]
    let sid: String
    fileprivate let choices: InlineChoices?
    let animate: Bool
    let answered: Bool
    var chosen: Act? = nil
    let onAct: (Act) -> Void

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            ForEach(Array(nodes.enumerated()), id: \.element.id) { index, node in
                HStack(alignment: .top, spacing: 12) {
                    VStack(spacing: 4) {
                        Image(systemName: node.icon)
                            .font(.system(size: 13, weight: .semibold))
                            .foregroundStyle(Theme.tint)
                            .frame(width: 30, height: 30)
                            .lift(15)
                        Rectangle().fill(Theme.sep).frame(width: 1.5).frame(maxHeight: .infinity)
                    }
                    VStack(alignment: .leading, spacing: 3) {
                        if node.evidenceItems.isEmpty {
                            Text(node.label).font(.footnote.weight(.bold)).foregroundStyle(Theme.tint).padding(.top, 6)
                        }
                        if let quote = node.quote {
                            Text("“\(quote)”").font(.callout.weight(.semibold))
                        }
                        if !node.text.isEmpty { Text(node.text).font(.subheadline).lineSpacing(3) }
                        if let card = node.card { LinkPreview(card: card).padding(.top, 4) }
                        if let evidence = node.evidence { EvidenceView(evidence: evidence).padding(.top, 4) }
                        if !node.evidenceItems.isEmpty {
                            CompactEvidence(items: node.evidenceItems).padding(.top, 2)
                        }
                        ForEach(node.bullets, id: \.self) { b in
                            Label(b, systemImage: "questionmark.bubble").font(.subheadline).lineSpacing(3)
                        }
                    }
                    .padding(.bottom, 14)
                    .fixedSize(horizontal: false, vertical: true)
                }
                .fixedSize(horizontal: false, vertical: true)
                .reveal(animate ? 0.22 * Double(index) + 0.1 : 0)
            }

            HStack(alignment: .top, spacing: 12) {
                Image(systemName: "arrow.right")
                    .font(.system(size: 13, weight: .bold))
                    .foregroundStyle(.white)
                    .frame(width: 30, height: 30)
                    .background(Theme.grad, in: Circle())
                    .shadow(color: Color(hex: 0xB81F8C, alpha: 0.3), radius: 6, y: 4)
                VStack(alignment: .leading, spacing: 4) {
                    Text(endLabel).font(.footnote.weight(.bold)).foregroundStyle(Theme.tint)
                    Text(endText).font(.subheadline).lineSpacing(3).fixedSize(horizontal: false, vertical: true)
                    if let choices {
                        ChoicesView(sid: sid, label: choices.label, options: choices.options, animate: choices.animate, embedded: true)
                            .padding(.top, 8)
                    }
                    buttons.padding(.top, 10)
                }
                .padding(14)
                .frame(maxWidth: .infinity, alignment: .leading)
                .lift(22)
            }
            .reveal(animate ? 0.22 * Double(nodes.count) + 0.18 : 0)
        }
        .padding(.horizontal, 2)
    }

    @ViewBuilder private var buttons: some View {
        let primary = options.first { $0.primary }
        let rest = options.filter { !$0.primary }
        VStack(spacing: 8) {
            if rest.count > 1, let primary {
                Button(primary.title) { onAct(primary.act) }.buttonStyle(GradButtonStyle(height: 46))
                    .modifier(Answer(answered: answered, chosen: chosen == primary.act))
                HStack(spacing: 8) {
                    ForEach(rest) { o in
                        Button(o.title) { onAct(o.act) }
                            .buttonStyle(SoftButtonStyle(height: 44, fill: false, radius: 22))
                            .modifier(Answer(answered: answered, chosen: chosen == o.act))
                            .frame(maxWidth: .infinity)
                    }
                }
            } else {
                HStack(spacing: 8) {
                    if let primary {
                        Button(primary.title) { onAct(primary.act) }.buttonStyle(GradButtonStyle(height: 46))
                            .modifier(Answer(answered: answered, chosen: chosen == primary.act))
                    }
                    ForEach(rest) { o in
                        Button(o.title) { onAct(o.act) }.buttonStyle(SoftButtonStyle(height: 46, fill: false, radius: 23))
                            .modifier(Answer(answered: answered, chosen: chosen == o.act))
                    }
                }
            }
        }
        .allowsHitTesting(!answered)
    }
}

/// 답한 뒤에는 고른 선택지만 또렷이 남는다.
private struct Answer: ViewModifier {
    let answered: Bool
    let chosen: Bool

    func body(content: Content) -> some View {
        let off = answered && !chosen
        content
            .opacity(off ? 0.38 : 1)
            .saturation(off ? 0.3 : 1)
            .animation(Theme.snappy, value: answered)
            .accessibilityAddTraits(answered && chosen ? .isSelected : [])
            .accessibilityHidden(off)
    }
}

private struct AIView: View {
    let message: AIMessage
    let sid: String
    let choices: InlineChoices?
    let animate: Bool
    let answered: Bool
    var chosen: Act? = nil
    let onAct: (Act) -> Void
    @EnvironmentObject private var store: Store

    private var isCard: Bool { message.table != nil || !message.options.isEmpty || choices != nil }

    var body: some View {
        if isCard {
            VStack(alignment: .leading, spacing: 12) {
                StreamText(text: message.text, animate: animate)
                if let table = message.table { TableView(table: table) }
                if let choices {
                    ChoicesView(sid: sid, label: choices.label, options: choices.options, animate: choices.animate, embedded: true)
                }
                if message.planLink {
                    Button { store.path.append(.plan(sid)) } label: {
                        HStack(spacing: 3) {
                            Text("계획 전체 · 근거")
                            Image(systemName: "chevron.right").font(.system(size: 11, weight: .bold))
                        }
                        .font(.subheadline.weight(.semibold))
                        .foregroundStyle(Theme.tint)
                        .frame(minHeight: 32)
                    }
                    .buttonStyle(PressStyle(scale: 0.97, dim: 0.6))
                }
                if !message.options.isEmpty {
                    VStack(spacing: 8) {
                        ForEach(Array(message.options.enumerated()), id: \.element.id) { index, option in
                            Group {
                                if option.primary {
                                    Button(option.title) { onAct(option.act) }.buttonStyle(GradButtonStyle(height: 46))
                                } else {
                                    Button(option.title) { onAct(option.act) }.buttonStyle(SoftButtonStyle())
                                }
                            }
                            .reveal(animate ? 0.2 + 0.05 * Double(index) : 0)
                            .modifier(Answer(answered: answered, chosen: chosen == option.act))
                        }
                    }
                    .allowsHitTesting(!answered)
                }
            }
            .padding(16)
            .frame(maxWidth: .infinity, alignment: .leading)
            .lift(24)
            .padding(.trailing, 28)
        } else {
            VStack(alignment: .leading, spacing: 8) {
                if !message.steps.isEmpty { StepsSummary(steps: message.steps) }
                StreamText(text: message.text, animate: animate)
                ForEach(message.links, id: \.self) { LinkPreview(card: $0).reveal(animate ? 0.5 : 0) }
                if !message.evidence.isEmpty { EvidenceStack(items: message.evidence, animate: animate) }
            }
            .padding(.horizontal, 6)
            .padding(.vertical, 2)
            .padding(.trailing, 28)
        }
    }
}

/// Reveals text a character at a time the first time it appears.
private struct StreamText: View {
    /// 글 안의 주소를 누를 수 있게 한다.
    static func linked(_ text: String) -> AttributedString {
        var out = AttributedString(text)
        guard let detector = try? NSDataDetector(types: NSTextCheckingResult.CheckingType.link.rawValue) else { return out }
        for m in detector.matches(in: text, range: NSRange(text.startIndex..., in: text)) {
            guard let url = m.url, let r = Range(m.range, in: text), let ar = Range(r, in: out) else { continue }
            out[ar].link = url
            out[ar].underlineStyle = .single
        }
        return out
    }

    let text: String
    let animate: Bool
    @State private var count = 0
    @Environment(\.accessibilityReduceMotion) private var reduce

    var body: some View {
        ZStack(alignment: .topLeading) {
            Text(text).hidden()
            if count >= text.count { Text(Self.linked(text)).tint(Theme.tint) } else { Text(String(text.prefix(count))) }
        }
        .lineSpacing(3)
        .fixedSize(horizontal: false, vertical: true)
        .accessibilityElement()
        .accessibilityLabel(text)
        .task {
            guard animate, !reduce, count == 0 else { count = text.count; return }
            for i in 1...max(1, text.count) {
                try? await Task.sleep(for: .milliseconds(14))
                count = i
            }
        }
    }
}

private struct TableView: View {
    let table: TableData

    var body: some View {
        Grid(alignment: .topLeading, horizontalSpacing: 16, verticalSpacing: 0) {
            if let header = table.header {
                GridRow {
                    ForEach(header, id: \.self) { Text($0).font(.subheadline.weight(.bold)) }
                }
                .padding(.bottom, 9)
            }
            ForEach(Array(table.rows.enumerated()), id: \.offset) { _, row in
                Divider().gridCellUnsizedAxes(.horizontal)
                GridRow {
                    ForEach(Array(row.enumerated()), id: \.offset) { _, cell in
                        cellView(cell).padding(.vertical, 9)
                    }
                }
            }
        }
        .font(.subheadline)
    }

    @ViewBuilder private func cellView(_ cell: Cell) -> some View {
        switch cell {
        case .plain(let text): Text(text).fixedSize(horizontal: false, vertical: true)
        case .bold(let text): Text(text).fontWeight(.bold)
        case .change(let old, let new):
            (Text(old).strikethrough().foregroundColor(.secondary) + Text(" ") + Text(new).fontWeight(.semibold).foregroundColor(Theme.tint))
                .fixedSize(horizontal: false, vertical: true)
        case .note(let text, let warn):
            VStack(alignment: .leading, spacing: 2) {
                Text(text)
                if !warn.isEmpty { Text(warn).fontWeight(.semibold).foregroundStyle(Theme.orangeText) }
            }
            .fixedSize(horizontal: false, vertical: true)
        }
    }
}

private struct ToolView: View {
    let card: ToolCard
    let action: () -> Void
    @State private var pop = false

    var body: some View {
        Button(action: action) {
            HStack(spacing: 12) {
                Image(systemName: card.done ? "checkmark" : card.icon)
                    .font(.system(size: 20, weight: .semibold))
                    .foregroundStyle(card.done ? Theme.greenText : Theme.tint)
                    .frame(width: 50, height: 50)
                    .background(card.done ? Color.green.opacity(0.14) : Theme.tintSoft, in: RoundedRectangle(cornerRadius: 15, style: .continuous))
                    .scaleEffect(pop ? 1 : 0.6)
                VStack(alignment: .leading, spacing: 1) {
                    Text(card.title).font(.callout.weight(.semibold)).foregroundStyle(.primary)
                    if let sub = card.sub { Text(sub).font(.footnote).foregroundStyle(.secondary) }
                }
                if card.act != nil {
                    Image(systemName: "chevron.right").font(.system(size: 12, weight: .bold)).foregroundStyle(Theme.label3)
                }
            }
            .padding(.leading, 10)
            .padding(.trailing, 18)
            .padding(.vertical, 10)
            .lift(24)
        }
        .buttonStyle(PressStyle())
        .disabled(card.act == nil)
        .onAppear { withAnimation(.spring(response: 0.4, dampingFraction: 1).delay(0.1)) { pop = true } }
    }
}

private struct PendingChip: View {
    let icon: String
    let title: String
    let active: Bool
    let done: Bool

    var body: some View {
        HStack(spacing: 10) {
            ZStack {
                if active {
                    ProgressView().controlSize(.small)
                } else {
                    Image(systemName: done ? "checkmark" : icon)
                        .font(.system(size: 17, weight: .semibold))
                        .foregroundStyle(done ? Theme.greenText : Theme.tint)
                }
            }
            .frame(width: 42, height: 42)
            .background(Theme.tintSoft, in: RoundedRectangle(cornerRadius: 13, style: .continuous))
            Text(title).font(.subheadline.weight(.semibold))
        }
        .padding(.leading, 9)
        .padding(.trailing, 16)
        .padding(.vertical, 9)
        .lift(22)
        .opacity(active || done ? 1 : 0.55)
    }
}

private struct BrowserCard: View {
    let phase: Int
    let open: () -> Void

    private var status: String {
        ["좌석 2매 선택 중", "식당 예약 중", "캘린더 등록 중"][min(phase, 2)]
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            HStack(spacing: 12) {
                Image(systemName: "globe")
                    .font(.system(size: 20, weight: .medium))
                    .foregroundStyle(Theme.tint)
                    .frame(width: 46, height: 46)
                    .background(Theme.tintSoft, in: RoundedRectangle(cornerRadius: 14, style: .continuous))
                VStack(alignment: .leading, spacing: 1) {
                    Text("브라우저").font(.callout.weight(.semibold))
                    Text(status).font(.footnote).foregroundStyle(.secondary).contentTransition(.opacity)
                }
            }
            Button(action: open) {
                SiteView(live: true)
                    .frame(width: 366, height: 520, alignment: .top)
                    .scaleEffect(0.74, anchor: .topLeading)
                    .frame(width: 271, height: 150, alignment: .topLeading)
                    .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
                    .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous).strokeBorder(Theme.sep.opacity(0.6), lineWidth: 0.5))
            }
            .buttonStyle(PressStyle())
            .accessibilityLabel("브라우저 미리보기")
            Button("브라우저 열기", action: open)
                .buttonStyle(SoftButtonStyle(height: 46, fill: true, radius: 23))
                .font(.body.weight(.semibold))
        }
        .padding(14)
        .frame(width: 299, alignment: .leading)
        .lift(24)
    }
}

struct TypingDots: View {
    @State private var on = false
    @Environment(\.accessibilityReduceMotion) private var reduce

    var body: some View {
        HStack(spacing: 5) {
            ForEach(0..<3, id: \.self) { i in
                Circle()
                    .fill(Color.secondary)
                    .frame(width: 7, height: 7)
                    .opacity(on ? 1 : 0.3)
                    .offset(y: on && !reduce ? -3 : 0)
                    .animation(.easeInOut(duration: 0.5).repeatForever(autoreverses: true).delay(0.16 * Double(i)), value: on)
            }
        }
        .padding(.horizontal, 8)
        .padding(.vertical, 12)
        .onAppear { on = true }
        .accessibilityLabel("Mindy가 입력 중")
    }
}


/// 출처 링크를 미리보기 카드로 보인다. 사이트 · 제목 · 요약 · 확인한 때.
struct LinkPreview: View {
    let card: LinkCard
    @EnvironmentObject private var store: Store

    private var host: String { URL(string: card.url)?.host() ?? card.url }

    var body: some View {
        Button { if URL(string: card.url) != nil { store.webURL = WebTarget(url: card.url) } } label: {
            HStack(alignment: .top, spacing: 12) {
                Text(String((card.site.isEmpty ? host : card.site).prefix(1)))
                    .font(.headline.weight(.bold))
                    .foregroundStyle(.white)
                    .frame(width: 44, height: 44)
                    .background(Theme.grad, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
                VStack(alignment: .leading, spacing: 3) {
                    Text(card.title).font(.subheadline.weight(.semibold)).foregroundStyle(.primary).lineLimit(2)
                    if !card.snippet.isEmpty {
                        Text(card.snippet).font(.caption).foregroundStyle(.secondary).lineLimit(2)
                    }
                    HStack(spacing: 4) {
                        Image(systemName: "link").font(.system(size: 9, weight: .bold))
                        Text([card.site, host].filter { !$0.isEmpty }.joined(separator: " · ")).lineLimit(1)
                    }
                    .font(.caption2.weight(.medium))
                    .foregroundStyle(Theme.tint)
                    .padding(.top, 1)
                    if !card.note.isEmpty {
                        Text(card.note).font(.caption2).foregroundStyle(.secondary).lineLimit(1)
                    }
                }
                .multilineTextAlignment(.leading)
                Spacer(minLength: 0)
            }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .lift(18)
        }
        .buttonStyle(PressStyle(scale: 0.98, dim: 0.8))
        .accessibilityLabel("출처 \(card.site) \(card.title)")
    }
}

/// 답을 기다리는 동안 Mindy 가 지금 무엇을 하고 있는지 한 줄씩 보인다.
struct ProgressSteps: View {
    let steps: [ProgressStep]

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            ForEach(Array(steps.enumerated()), id: \.offset) { _, step in
                HStack(spacing: 8) {
                    if step.done {
                        Image(systemName: "checkmark").font(.system(size: 10, weight: .bold)).foregroundStyle(Theme.tint)
                            .frame(width: 16, height: 16)
                    } else {
                        ProgressView().controlSize(.mini).frame(width: 16, height: 16)
                    }
                    Text(step.done ? step.label.replacingOccurrences(of: "하고 있습니다", with: "했습니다")
                                                 .replacingOccurrences(of: "읽고 있습니다", with: "읽었습니다")
                                                 .replacingOccurrences(of: "살펴보고 있습니다", with: "살펴봤습니다")
                                                 .replacingOccurrences(of: "고치고 있습니다", with: "고쳤습니다")
                                                 .replacingOccurrences(of: "모으고 있습니다", with: "모았습니다")
                                                 .replacingOccurrences(of: "잡아 두고 있습니다", with: "잡아 두었습니다")
                                   : step.label)
                        .font(.footnote)
                        .foregroundStyle(step.done ? .secondary : .primary)
                }
                .transition(.opacity.combined(with: .offset(y: 6)))
            }
        }
        .padding(.horizontal, 8)
        .padding(.vertical, 8)
        .animation(Theme.snappy, value: steps)
        .accessibilityElement(children: .combine)
    }
}

/// 답 위에 접혀 있는 "n단계 확인". 누르면 거친 단계를 펼친다.
struct StepsSummary: View {
    let steps: [String]
    @State private var open = false

    var body: some View {
        VStack(alignment: .leading, spacing: 6) {
            Button { withAnimation(Theme.snappy) { open.toggle() } } label: {
                HStack(spacing: 4) {
                    Image(systemName: "sparkle").font(.system(size: 10, weight: .bold))
                    Text("\(steps.count)단계를 거쳐 답했습니다")
                    Image(systemName: "chevron.right").font(.system(size: 9, weight: .bold)).rotationEffect(.degrees(open ? 90 : 0))
                }
                .font(.caption.weight(.medium))
                .foregroundStyle(.secondary)
                .frame(minHeight: 28)
            }
            .buttonStyle(PressStyle(scale: 0.97, dim: 0.6))
            if open {
                ForEach(steps, id: \.self) { s in
                    Label(s, systemImage: "checkmark").font(.caption).foregroundStyle(.secondary)
                }
            }
        }
    }
}
