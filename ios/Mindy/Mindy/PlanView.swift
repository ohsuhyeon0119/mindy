import SwiftUI

/// 현재 세션의 제안을 보여 준다. 서버에서 제안이 갱신되면 열린 화면에도 반영한다.
struct PlanView: View {
    @EnvironmentObject private var store: Store
    @Environment(\.dismiss) private var dismiss
    let sid: String

    private var liveProposal: LiveState.Proposal? {
        store.liveLast?.proposals.first { $0.id == sid }
    }

    var body: some View {
        ZStack {
            Wash()
            ScrollView {
                VStack(alignment: .leading, spacing: 20) {
                    if store.live != nil {
                        if let proposal = liveProposal {
                            liveContent(proposal)
                        } else {
                            unavailable
                        }
                    } else if let proposal = Mock.proposals.first(where: { $0.id == sid }) {
                        mockContent(proposal)
                    } else {
                        unavailable
                    }

                    Button("대화로 돌아가기") { dismiss() }
                        .buttonStyle(SoftButtonStyle(height: 50, fill: true, radius: 20))
                        .padding(.top, 4)
                }
                .padding(.horizontal, 20)
                .padding(.top, 10)
                .padding(.bottom, 32)
                .frame(maxWidth: .infinity, alignment: .leading)
            }
            .scrollIndicators(.hidden)
            .topFade()
        }
        .safeAreaInset(edge: .top, spacing: 0) {
            HStack(spacing: 12) {
                CircleButton(symbol: "chevron.left", label: "대화로 돌아가기") { dismiss() }
                Text("제안 상세").font(.headline)
                Spacer()
            }
            .padding(.horizontal, 16)
            .padding(.top, 4)
            .padding(.bottom, 6)
        }
    }

    @ViewBuilder
    private func liveContent(_ proposal: LiveState.Proposal) -> some View {
        hero(title: proposal.title, person: proposal.person_name,
             relation: proposal.relation, status: LiveText.statusLabel(proposal.status))

        if !proposal.summary.isEmpty || !proposal.rationale.isEmpty {
            section("제안한 이유", icon: "sparkles") {
                if !proposal.summary.isEmpty {
                    detailText(proposal.summary)
                }
                if !proposal.rationale.isEmpty {
                    if !proposal.summary.isEmpty { Divider().padding(.vertical, 4) }
                    detailText(proposal.rationale)
                }
            }
        }

        if !proposal.plan.isEmpty {
            section("함께 살펴볼 다음 단계", icon: "list.number") {
                ForEach(Array(proposal.plan.enumerated()), id: \.offset) { index, step in
                    HStack(alignment: .top, spacing: 10) {
                        Text("\(index + 1)")
                            .font(.caption.weight(.bold))
                            .foregroundStyle(Theme.tint)
                            .frame(width: 24, height: 24)
                            .background(Theme.tintSoft, in: Circle())
                        detailText(step)
                    }
                }
            }
        }

        if let asks = proposal.ask_them, !asks.isEmpty {
            section("직접 물어볼 것", icon: "bubble.left.and.bubble.right") {
                ForEach(Array(asks.enumerated()), id: \.offset) { _, question in
                    Label {
                        detailText(question)
                    } icon: {
                        Image(systemName: "bubble.left").foregroundStyle(Theme.tint)
                    }
                }
            }
        }

        if let choices = proposal.choices, !choices.options.isEmpty {
            ChoicesView(sid: sid, label: choices.label,
                        options: choices.options.map(\.model), animate: false)
        }

        if let execution = proposal.execution {
            section(proposal.status == "COMPLETED" ? "예약 결과" : "준비한 예약 정보", icon: "ticket") {
                if !execution.title.isEmpty { detailText(execution.title) }
                if !execution.date.isEmpty { detailText(LiveText.date(execution.date)) }
                let option = [execution.option, execution.quantity > 0 ? "수량 \(execution.quantity)" : ""]
                    .filter { !$0.isEmpty }.joined(separator: " ")
                if !option.isEmpty { detailText(option) }
                if let total = execution.total {
                    detailText(LiveText.won(total))
                }
            }
        }

        if proposal.cost > 0, proposal.cost != proposal.execution?.total {
            section("예상 비용", icon: "creditcard") {
                detailText(LiveText.won(proposal.cost))
            }
        }

        if let sources = proposal.sources, !sources.isEmpty {
            CompactEvidence(items: sources.map(\.evidence))
                .padding(16)
                .frame(maxWidth: .infinity, alignment: .leading)
                .lift(22)
        }
    }

    @ViewBuilder
    private func mockContent(_ proposal: Proposal) -> some View {
        hero(title: proposal.title, person: Mock.person(proposal.personID).name,
             relation: "", status: store.session(sid).status)
        if case .chain(let nodes, let endLabel, let endText, _) = Mock.opening(sid) {
            ForEach(nodes) { node in
                section(node.label, icon: node.icon) {
                    if let quote = node.quote {
                        Text("“\(quote)”").font(.subheadline.weight(.semibold))
                    }
                    if !node.text.isEmpty { detailText(node.text) }
                }
            }
            section(endLabel, icon: "arrow.right") {
                detailText(endText)
            }
        }
    }

    private func hero(title: String, person: String, relation: String, status: String?) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            HStack(spacing: 8) {
                Text(String(person.prefix(1)))
                    .font(.subheadline.weight(.bold))
                    .foregroundStyle(.white)
                    .frame(width: 30, height: 30)
                    .background(Theme.grad, in: Circle())
                Text([person, relation].filter { !$0.isEmpty }.joined(separator: "  "))
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(Theme.tint)
                if let status, !status.isEmpty {
                    Text(status).font(.caption.weight(.medium)).foregroundStyle(.secondary)
                }
            }
            Text(title).font(.title2.weight(.bold)).fixedSize(horizontal: false, vertical: true)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .accessibilityElement(children: .combine)
    }

    private func section<Content: View>(
        _ title: String, icon: String, @ViewBuilder content: () -> Content
    ) -> some View {
        VStack(alignment: .leading, spacing: 10) {
            Label(title, systemImage: icon)
                .font(.footnote.weight(.bold))
                .foregroundStyle(Theme.tint)
            content()
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(16)
        .lift(22)
    }

    private func detailText(_ text: String) -> some View {
        Text(text)
            .font(.subheadline)
            .lineSpacing(3)
            .fixedSize(horizontal: false, vertical: true)
            .frame(maxWidth: .infinity, alignment: .leading)
    }

    private var unavailable: some View {
        VStack(alignment: .leading, spacing: 8) {
            Text("제안을 불러올 수 없습니다").font(.title3.weight(.bold))
            Text("대화로 돌아가 다시 확인해 주세요.").font(.subheadline).foregroundStyle(.secondary)
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.vertical, 12)
    }
}
