import SwiftUI
import WebKit

// 백엔드와 연결된 동안 쓰는 화면 조각: 근거 카드, 고를 후보, 앱 안의 웹 화면.

// MARK: 근거

/// 근거 하나를 종류에 맞는 카드로 보인다. 글과 섞이지 않게 따로 둔다.
struct EvidenceView: View {
    let evidence: Evidence

    private var icon: String {
        switch evidence.kind {
        case "conversation": return "bubble.left.fill"
        case "call": return "phone.fill"
        case "story": return "camera.fill"
        default: return "person.fill"
        }
    }

    var body: some View {
        if let card = evidence.card {
            LinkPreview(card: card)
        } else {
            HStack(alignment: .top, spacing: 12) {
                if evidence.kind == "story", let url = URL(string: evidence.image), !evidence.image.isEmpty {
                    AsyncImage(url: url) { image in
                        image.resizable().scaledToFill()
                    } placeholder: {
                        Theme.tintSoft
                    }
                    .frame(width: 64, height: 96)
                    .clipShape(RoundedRectangle(cornerRadius: 12, style: .continuous))
                    .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous).strokeBorder(Theme.grad, lineWidth: 2))
                    .accessibilityLabel("스토리 사진")
                } else {
                    Image(systemName: icon)
                        .font(.system(size: 15, weight: .semibold))
                        .foregroundStyle(Theme.tint)
                        .frame(width: 44, height: 44)
                        .background(Theme.tintSoft, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
                }
                VStack(alignment: .leading, spacing: 4) {
                    Text(evidence.label).font(.caption.weight(.semibold)).foregroundStyle(Theme.tint)
                    if evidence.kind == "story", let cut = evidence.text.range(of: " / 적힌 글: ") {
                        // 수집기가 남긴 "사진: … / 적힌 글: …" 을 올린 글과 사진에서 읽은 것으로 나눠 보인다
                        Text("“\(evidence.text[cut.upperBound...])”")
                            .font(.subheadline.weight(.semibold))
                            .fixedSize(horizontal: false, vertical: true)
                        Text("사진에서 읽은 것 · " + evidence.text[..<cut.lowerBound].replacingOccurrences(of: "사진: ", with: ""))
                            .font(.caption)
                            .foregroundStyle(.secondary)
                            .lineLimit(3)
                    } else if !evidence.text.isEmpty {
                        Text(evidence.kind == "conversation" ? "“\(evidence.text)”" : evidence.text)
                            .font(.subheadline.weight(evidence.kind == "conversation" ? .semibold : .regular))
                            .foregroundStyle(.primary)
                            .fixedSize(horizontal: false, vertical: true)
                    }
                }
                Spacer(minLength: 0)
            }
            .padding(12)
            .frame(maxWidth: .infinity, alignment: .leading)
            .lift(18)
            .accessibilityElement(children: .combine)
        }
    }
}

/// 답 아래에 붙는 근거 묶음. "근거 n" 머리말 아래에 카드가 쌓인다.
struct EvidenceStack: View {
    let items: [Evidence]
    let animate: Bool

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            Label("근거 \(items.count)", systemImage: "checkmark.seal.fill")
                .font(.caption.weight(.bold))
                .foregroundStyle(.secondary)
                .padding(.top, 4)
            ForEach(Array(items.enumerated()), id: \.offset) { index, e in
                EvidenceView(evidence: e).reveal(animate ? 0.35 + 0.12 * Double(index) : 0)
            }
        }
    }
}

/// 제안의 흐름을 가리지 않으면서 모든 출처를 다시 확인할 수 있게 한다.
struct CompactEvidence: View {
    let items: [Evidence]
    @State private var expanded = false

    var body: some View {
        DisclosureGroup(isExpanded: $expanded) {
            VStack(alignment: .leading, spacing: 8) {
                ForEach(Array(items.enumerated()), id: \.offset) { _, item in
                    EvidenceView(evidence: item)
                }
            }
            .padding(.top, 8)
        } label: {
            Text("참고한 근거 \(items.count)건")
                .font(.footnote.weight(.semibold))
                .foregroundStyle(Theme.tint)
                .frame(minHeight: 30, alignment: .leading)
        }
        .tint(Theme.tint)
        .accessibilityHint("대화와 출처를 확인합니다")
    }
}

// MARK: 고를 후보

struct ChoicesView: View {
    @EnvironmentObject private var store: Store
    let sid: String
    let label: String
    let options: [ChoiceOption]
    let animate: Bool
    var embedded = false

    private var selected: String { store.liveSelected(sid) }
    /// 후보가 새로 바뀌었으면 예전 카드는 고를 수 없다
    private var current: Bool {
        store.liveLast?.proposals.first { $0.id == sid }?.choices?.options.map(\.ref) == options.map(\.ref)
    }

    var body: some View {
        Group {
            if embedded {
                choices
            } else {
                choices.padding(14).frame(maxWidth: .infinity, alignment: .leading).lift(24)
            }
        }
        .opacity(current ? 1 : 0.6)
        .animation(Theme.snappy, value: selected)
        .sensoryFeedback(.selection, trigger: selected)
    }

    private var choices: some View {
        VStack(alignment: .leading, spacing: 2) {
            HStack(spacing: 6) {
                Text(label).font(.footnote.weight(.bold))
                Spacer()
                Text(current ? "하나를 선택" : "이전 후보").font(.caption).foregroundStyle(.secondary)
            }
            .foregroundStyle(Theme.tint)
            .padding(.bottom, 4)
            ForEach(Array(options.enumerated()), id: \.element.id) { index, o in
                let on = current && selected == o.ref
                HStack(spacing: 0) {
                    Button { store.liveChoose(sid, o.ref) } label: {
                        HStack(alignment: .center, spacing: 9) {
                        Image(systemName: on ? "checkmark.circle.fill" : "circle")
                            .font(.system(size: 19))
                            .foregroundStyle(on ? Theme.tint : Color.secondary.opacity(0.5))
                            .contentTransition(.symbolEffect(.replace))
                        VStack(alignment: .leading, spacing: 2) {
                            Text(o.title).font(.subheadline.weight(.semibold)).foregroundStyle(.primary)
                                .fixedSize(horizontal: false, vertical: true)
                            HStack(spacing: 6) {
                                if o.price > 0 { Text(LiveText.won(o.price)).fontWeight(.semibold).monospacedDigit() }
                                if o.price > 0, !o.near.isEmpty { Text("·") }
                                if !o.near.isEmpty { Text(o.near) }
                            }
                            .font(.caption)
                            .foregroundStyle(on ? Theme.tint : .secondary)
                        }
                        .multilineTextAlignment(.leading)
                        Spacer(minLength: 0)
                        }
                        .padding(.leading, 10)
                        .padding(.vertical, 7)
                        .frame(maxWidth: .infinity, minHeight: 48, alignment: .leading)
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(PressStyle(scale: 0.98, dim: 0.85))
                    .disabled(!current)
                    .accessibilityAddTraits(on ? .isSelected : [])
                    if !o.url.isEmpty, let url = URL(string: o.url) {
                        Button { store.webURL = WebTarget(url: o.url) } label: {
                            Image(systemName: "arrow.up.right")
                                .font(.system(size: 12, weight: .semibold))
                                .foregroundStyle(Theme.tint)
                                .frame(width: 44, height: 44)
                        }
                        .accessibilityLabel("\(o.title) 페이지 열기")
                        .accessibilityHint(url.absoluteString)
                    }
                }
                .background(on ? Theme.tintSoft : Color.primary.opacity(0.035), in: RoundedRectangle(cornerRadius: 12, style: .continuous))
                .reveal(animate ? 0.12 * Double(index) + 0.1 : 0)
                .padding(.top, 4)
            }
        }
    }
}

// MARK: 앱 안의 웹 화면

struct WebTarget: Identifiable, Hashable {
    let url: String
    /// 에이전트가 조작 중인 화면이면 아래에 그 사실을 알린다
    var agent = false
    var id: String { url }
}

struct WebView: UIViewRepresentable {
    let url: String

    func makeUIView(context: Context) -> WKWebView {
        let view = WKWebView()
        view.isOpaque = false
        view.backgroundColor = .clear
        view.scrollView.contentInsetAdjustmentBehavior = .never
        if let u = URL(string: url) { view.load(URLRequest(url: u)) }
        return view
    }

    func updateUIView(_ view: WKWebView, context: Context) {}
}

/// 에이전트가 열어 둔 예매 화면을 대화 안에서 그대로 보여 준다. 누르면 크게 열린다.
struct LiveBrowserCard: View {
    @EnvironmentObject private var store: Store
    let sid: String
    let url: String

    private var done: Bool { store.liveLast?.browser[sid]?.done ?? false }
    private var waiting: Bool { store.liveLast?.approvals.contains { $0.session_id == sid } ?? false }
    private var status: String { done ? "예매를 마쳤습니다" : waiting ? "좌석을 잡아 두고 승인을 기다립니다" : "예매 화면을 조작하고 있습니다" }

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
                Spacer(minLength: 0)
                if !done { ProgressView().controlSize(.small) }
            }
            .animation(Theme.snappy, value: status)
            VStack(spacing: 0) {
                HStack(spacing: 5) {
                    Image(systemName: "lock.fill").font(.system(size: 9))
                    Text(URL(string: url).map { ($0.host() ?? "") + $0.path() } ?? url).font(.system(size: 11)).lineLimit(1)
                }
                .foregroundStyle(.secondary)
                .frame(maxWidth: .infinity)
                .frame(height: 26)
                .background(Color(uiColor: .secondarySystemBackground))
                WebView(url: url).frame(height: 300).allowsHitTesting(false)
            }
            .clipShape(RoundedRectangle(cornerRadius: 14, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 14, style: .continuous).strokeBorder(Theme.sep.opacity(0.6), lineWidth: 0.5))
            .contentShape(Rectangle())
            .onTapGesture { store.webURL = WebTarget(url: url, agent: !done) }
            .accessibilityLabel("예매 화면 미리보기. \(status)")
            Button("브라우저 크게 보기") { store.webURL = WebTarget(url: url, agent: !done) }
                .buttonStyle(SoftButtonStyle(height: 46, fill: true, radius: 23))
                .font(.body.weight(.semibold))
        }
        .padding(14)
        .frame(maxWidth: .infinity, alignment: .leading)
        .lift(24)
        .padding(.trailing, 28)
    }
}

/// 출처 링크나 예매 화면을 앱 안에서 연다.
struct WebSheet: View {
    @Environment(\.dismiss) private var dismiss
    let target: WebTarget

    var body: some View {
        VStack(spacing: 0) {
            HStack {
                CircleButton(symbol: "xmark", label: "닫기") { dismiss() }
                Spacer()
                VStack(spacing: 1) {
                    Text("앱 내 브라우저").font(.callout.weight(.bold))
                    Text(URL(string: target.url)?.host() ?? "").font(.caption).foregroundStyle(.secondary)
                }
                Spacer()
                Color.clear.frame(width: 44, height: 44)
            }
            .padding(.horizontal, 16)
            .padding(.top, 10)
            .padding(.bottom, 10)
            WebView(url: target.url).allowsHitTesting(!target.agent)
        }
        .background(Theme.base.ignoresSafeArea())
        .safeAreaInset(edge: .bottom) {
            if target.agent {
                HStack(spacing: 10) {
                    MindyMark(size: 38, circle: true)
                    Text("Mindy가 조작 중입니다. 결제는 승인 뒤에만 합니다.")
                        .font(.footnote.weight(.medium))
                        .foregroundStyle(.white)
                    Spacer(minLength: 0)
                }
                .padding(.horizontal, 10)
                .frame(height: 56)
                .background(Color(hex: 0x1C1C1E), in: Capsule())
                .shadow(color: .black.opacity(0.3), radius: 16, y: 8)
                .padding(.horizontal, 14)
                .padding(.bottom, 4)
            }
        }
    }
}
