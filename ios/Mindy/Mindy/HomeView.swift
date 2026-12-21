import SwiftUI

struct HomeView: View {
    @EnvironmentObject private var store: Store
    @Environment(\.accessibilityReduceMotion) private var reduce

    var body: some View {
        ScrollView {
            VStack(spacing: 8) {
                ForEach(Array(store.proposals.enumerated()), id: \.element.id) { index, p in
                    ProposalCard(proposal: p, open: store.openProposal == p.id)
                        .reveal(0.06 * Double(index))
                        .transition(.asymmetric(insertion: insertion(p),
                                                removal: .opacity.combined(with: .scale(scale: 0.94))))
                }
            }
            .padding(.horizontal, 16)
            .padding(.top, 6)
            .padding(.bottom, 120)
        }
        .scrollIndicators(.hidden)
            .topFade()
        .overlay {
            if store.proposals.isEmpty {
                QuietView().transition(.opacity)
            }
        }
        .safeAreaInset(edge: .top, spacing: 0) {
            RootHeader(title: store.proposals.isEmpty ? nil : "다음과 같이 행동해보세요")
        }
        .sensoryFeedback(.selection, trigger: store.openProposal)
    }

    /// 되돌린 카드는 나간 길로 돌아온다. 밀어서 보냈으면 왼쪽에서, 눌러서 보냈으면 제자리에서.
    private func insertion(_ p: Proposal) -> AnyTransition {
        guard let s = store.snoozed, s.proposal.id == p.id else { return .opacity.combined(with: .offset(y: 18)) }
        if s.swiped && !reduce { return .move(edge: .leading).combined(with: .opacity) }
        return .opacity.combined(with: .scale(scale: 0.94))
    }
}

/// 미룬 직후에 잠깐 뜨는 되돌리기.
struct UndoToast: View {
    @EnvironmentObject private var store: Store

    var body: some View {
        HStack(spacing: 14) {
            Text("나중으로 미뤘습니다").font(.subheadline)
            Button("되돌리기") { store.undoSnooze() }
                .font(.subheadline.weight(.semibold))
                .foregroundStyle(Theme.tint)
                .frame(minHeight: 44)
                .contentShape(Rectangle())
                .buttonStyle(PressStyle(scale: 0.96, dim: 0.5))
        }
        .padding(.horizontal, 18)
        .frame(height: 46)
        .background(.regularMaterial, in: Capsule())
        .overlay(Capsule().strokeBorder(Theme.sep.opacity(0.5), lineWidth: 0.5))
        .shadow(color: Color(hex: 0x3C1450, alpha: 0.16), radius: 14, y: 8)
    }
}

struct QuietView: View {
    @State private var breathe = false
    @Environment(\.accessibilityReduceMotion) private var reduce

    var body: some View {
        VStack(spacing: 8) {
            MindyMark(size: 64)
                .shadow(color: Color(hex: 0x961E96, alpha: 0.25), radius: 16, y: 10)
                .scaleEffect(breathe ? 1.04 : 0.98)
                .padding(.bottom, 14)
            Text("오늘은 조용합니다").font(.title3.weight(.semibold)).fixedSize()
            Text("새 소식이 생기면 알려드립니다.").font(.subheadline).foregroundStyle(.secondary).fixedSize()
        }
        .frame(maxWidth: .infinity)
        .padding(.bottom, 80)
        .onAppear {
            guard !reduce else { return }
            withAnimation(.easeInOut(duration: 2.4).repeatForever(autoreverses: true)) { breathe = true }
        }
    }
}

struct ProposalCard: View {
    @EnvironmentObject private var store: Store
    let proposal: Proposal
    let open: Bool

    private var person: Person { store.person(proposal.personID) }

    // 왼쪽으로 밀어 미루기
    @State private var x: CGFloat = 0
    @State private var live = LiveValue(0)
    @State private var dragStart: CGFloat?
    @State private var horizontal: Bool?
    @State private var width: CGFloat = 360
    @State private var crossed = false
    @Environment(\.accessibilityReduceMotion) private var reduce

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            header
            if open { details }
        }
        .frame(maxWidth: .infinity, alignment: .topLeading)
        .padding(14)
        .clipShape(RoundedRectangle(cornerRadius: 24, style: .continuous))
        .lift(24, strong: open)
        .contentShape(RoundedRectangle(cornerRadius: 24, style: .continuous))
        .onGeometryChange(for: CGFloat.self) { $0.size.width } action: { width = $0 }
        .modifier(LiveOffset(x: x, liveX: live))
        .background(alignment: .trailing) { hint }
        .simultaneousGesture(swipe)
        .sensoryFeedback(.impact(weight: .light), trigger: crossed) { _, now in now }
        .accessibilityElement(children: .contain)
        .accessibilityAction(named: "나중에") { store.snooze(proposal.id, undoable: true) }
    }

    /// 카드가 비켜난 자리에 드러나, 놓으면 어떻게 되는지 미리 알려 준다.
    private var hint: some View {
        let shown = max(0, min(1, -x / 90))
        return Label("나중에", systemImage: "clock")
            .font(.subheadline.weight(.semibold))
            .foregroundStyle(crossed ? Theme.tint : Color.secondary)
            .opacity(shown)
            .scaleEffect(0.86 + 0.14 * shown, anchor: .trailing)
            .padding(.trailing, 20)
            .animation(Theme.snappy, value: crossed)
            .accessibilityHidden(true)
    }

    private func place(_ value: CGFloat) {
        var t = Transaction()
        t.disablesAnimations = true
        withTransaction(t) { x = value }
        live.value = value
    }

    private var swipe: some Gesture {
        DragGesture(minimumDistance: 12)
            .onChanged { value in
                if horizontal == nil { horizontal = abs(value.translation.width) > abs(value.translation.height) * 1.2 }
                guard horizontal == true else { return }
                store.dragBegan()
                if dragStart == nil { dragStart = live.value - value.translation.width }
                let raw = (dragStart ?? 0) + value.translation.width
                place(raw > 0 ? Theme.rubber(raw, dimension: width) : raw)
                crossed = raw < -width * 0.5
            }
            .onEnded { value in
                defer { dragStart = nil; horizontal = nil }
                guard horizontal == true, dragStart != nil else { return }
                store.dragEnded()
                let velocity = value.velocity.width
                let away = x + Theme.project(velocity) < -width * 0.5
                let target: CGFloat = away ? -(width + 48) : 0
                withAnimation(reduce ? .easeOut(duration: 0.2) : Theme.flick(from: x, to: target, velocity: velocity)) { x = target }
                crossed = false
                guard away else { return }
                let id = proposal.id
                Task {
                    try? await Task.sleep(for: .milliseconds(170))
                    store.snooze(id, undoable: true, swiped: true)
                }
            }
    }

    // 접힌 상태와 열린 상태에서 똑같이 유지되는 줄
    private var header: some View {
        Button {
            guard !store.dragging else { return }
            withAnimation(Theme.spring) { store.openProposal = open ? nil : proposal.id }
        } label: {
            HStack(spacing: 12) {
                Avatar(person, size: 36)
                VStack(alignment: .leading, spacing: 1) {
                    Text(proposal.title).font(.callout.weight(.semibold)).lineLimit(1)
                    Text(proposal.meta).font(.footnote).foregroundStyle(.secondary)
                }
                Spacer(minLength: 4)
                Image(systemName: "chevron.down")
                    .font(.system(size: 13, weight: .bold))
                    .foregroundStyle(Theme.label3)
                    .rotationEffect(.degrees(open ? 180 : 0))
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(PressStyle(scale: 0.985, dim: 0.7))
        .accessibilityHint(open ? "접기" : "펼치기")
    }

    private var details: some View {
        VStack(alignment: .leading, spacing: 0) {
            Text(proposal.purpose)
                .font(.footnote)
                .foregroundStyle(.secondary)
                .fixedSize(horizontal: false, vertical: true)
                .padding(.top, 14)

            if let quote = proposal.quote {
                HStack(alignment: .top, spacing: 10) {
                    RoundedRectangle(cornerRadius: 1.5).fill(Theme.tint).frame(width: 3)
                    VStack(alignment: .leading, spacing: 3) {
                        Text("“\(quote)”").font(.callout.weight(.semibold))
                        if let src = proposal.quoteSource {
                            Text(src).font(.caption).foregroundStyle(.secondary)
                        }
                    }
                }
                .fixedSize(horizontal: false, vertical: true)
                .padding(.top, 10)
            }

            VStack(alignment: .leading, spacing: 8) {
                fact("무엇을", proposal.what)
                fact("왜 지금", proposal.why)
            }
            .padding(.top, 12)

            HStack(spacing: 4) {
                Button("살펴보기") { if !store.dragging { store.open(proposal.id) } }
                    .buttonStyle(GradButtonStyle(height: 44, fill: false))
                Button("나중에") { if !store.dragging { store.snooze(proposal.id, undoable: true) } }
                    .font(.subheadline)
                    .foregroundStyle(.secondary)
                    .frame(minWidth: 64, minHeight: 44)
                    .contentShape(Rectangle())
                    .buttonStyle(PressStyle(scale: 0.96, dim: 0.5))
            }
            .padding(.top, 14)
        }
        .padding(.horizontal, 4)
        .padding(.bottom, 4)
        .transition(.opacity)
    }

    private func fact(_ label: String, _ text: String) -> some View {
        HStack(alignment: .firstTextBaseline, spacing: 10) {
            Text(label)
                .font(.caption.weight(.medium))
                .foregroundStyle(.secondary)
                .frame(width: 44, alignment: .leading)
            Text(text).font(.subheadline).fixedSize(horizontal: false, vertical: true)
        }
    }
}
