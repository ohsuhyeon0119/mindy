import SwiftUI

/// No sign-up: name → connect channels (mock) → pick people → describe each relationship in plain words.
struct OnboardingView: View {
    @EnvironmentObject private var store: Store

    @State private var forward = true
    @State private var name = ""
    @State private var connected: Set<String> = []
    @State private var login: Service?
    @State private var picked: Set<String> = ["jieun", "hyunwoo", "mom", "taeyun"]
    @State private var notes: [String: String] = [:]
    @FocusState private var nameFocused: Bool
    @Environment(\.accessibilityReduceMotion) private var reduce

    private var step: Int { store.onboardingStep }

    var body: some View {
        ZStack {
            Wash()
            VStack(spacing: 0) {
                topBar
                ZStack {
                    switch step {
                    case 0: nameStep
                    case 1: connectStep
                    case 2: peopleStep
                    default: relationStep
                    }
                }
                .transition(reduce ? .opacity : .asymmetric(
                    insertion: .move(edge: forward ? .trailing : .leading).combined(with: .opacity),
                    removal: .move(edge: forward ? .leading : .trailing).combined(with: .opacity)))
                .id(step)
                .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .top)

                Button(action: next) {
                    Text(buttonTitle).contentTransition(.numericText())
                }
                .buttonStyle(GradButtonStyle())
                .disabled(!canContinue)
                .animation(Theme.snappy, value: canContinue)
                .padding(.horizontal, 20)
                .padding(.top, 8)
                .padding(.bottom, 10)
            }
        }
        .sheet(item: $login) { service in
            LoginSheet(service: service) {
                withAnimation(Theme.spring) { _ = connected.insert(service.id) }
            }
            .presentationDetents([.height(360)])
            .presentationDragIndicator(.visible)
            .presentationCornerRadius(32)
        }
        .sensoryFeedback(.selection, trigger: step)
        .sensoryFeedback(.success, trigger: connected.count)
        .onAppear {
            if step > 0 { name = "민준"; connected = ["google", "talk"] }
            if step > 2 {
                notes = ["jieun": "서로 호감이 있는 친구야. 공연 보러 다니는 걸 좋아해.",
                         "hyunwoo": "고등학교 때부터 친한 친구. 일요일마다 같이 러닝해.",
                         "mom": "따로 살아서 자주 못 봬. 전화는 주로 주말에 해."]
            }
        }
    }

    private var buttonTitle: String {
        if store.live != nil { return "시작하기" }
        switch step {
        case 2: return "\(picked.count)명 선택 · 다음"
        case 3: return "시작하기"
        default: return "다음"
        }
    }

    private var canContinue: Bool {
        switch step {
        case 0: return !name.trimmingCharacters(in: .whitespaces).isEmpty
        case 1: return !connected.isEmpty
        case 2: return !picked.isEmpty
        default: return true
        }
    }

    private func next() {
        nameFocused = false
        if step == 3 || store.live != nil {
            store.finishOnboarding(name: name)
        } else {
            forward = true
            withAnimation(Theme.spring) { store.onboardingStep += 1 }
        }
    }

    private func back() {
        forward = false
        withAnimation(Theme.spring) { store.onboardingStep -= 1 }
    }

    private var topBar: some View {
        HStack(spacing: 14) {
            CircleButton(symbol: "chevron.left", label: "이전", action: back)
                .opacity(step == 0 ? 0 : 1)
                .disabled(step == 0)
            HStack(spacing: 5) {
                ForEach(0..<4, id: \.self) { i in
                    Capsule()
                        .fill(i <= step ? AnyShapeStyle(Theme.grad) : AnyShapeStyle(Theme.fill2))
                        .frame(height: 4)
                }
            }
            .animation(Theme.spring, value: step)
            .accessibilityElement()
            .accessibilityLabel("4단계 중 \(step + 1)단계")
            Color.clear.frame(width: 44, height: 44)
        }
        .padding(.horizontal, 16)
        .padding(.top, 4)
    }

    private func title(_ text: String) -> some View {
        Text(text)
            .font(.title.weight(.bold))
            .lineSpacing(2)
            .frame(maxWidth: .infinity, alignment: .leading)
            .padding(.horizontal, 22)
            .accessibilityAddTraits(.isHeader)
    }

    // MARK: 1 · Name

    private var nameStep: some View {
        VStack(alignment: .leading, spacing: 0) {
            MindyMark(size: 76)
                .shadow(color: Color(hex: 0x961E96, alpha: 0.28), radius: 16, y: 12)
                .padding(.horizontal, 22)
                .padding(.top, 34)
                .padding(.bottom, 22)
                .reveal(0.05)
            title("Mindy입니다.\n어떻게 불러 드릴까요?").reveal(0.15)
            TextField("이름", text: $name)
                .task(id: store.injectedName) {
                    guard let text = store.injectedName else { return }
                    name = ""
                    for ch in text { name.append(ch); try? await Task.sleep(for: .milliseconds(90)) }
                    try? await Task.sleep(for: .milliseconds(700))
                    store.injectedName = nil
                    if canContinue { next() }
                }
                .font(.title3.weight(.semibold))
                .focused($nameFocused)
                .submitLabel(.next)
                .onSubmit { if canContinue { next() } }
                .textContentType(.givenName)
                .padding(.horizontal, 20)
                .frame(height: 58)
                .lift(20)
                .overlay(RoundedRectangle(cornerRadius: 20, style: .continuous).strokeBorder(Theme.tint.opacity(nameFocused ? 1 : 0), lineWidth: 2))
                .animation(Theme.snappy, value: nameFocused)
                .padding(.horizontal, 20)
                .padding(.top, 22)
                .reveal(0.25)
        }
    }

    // MARK: 2 · Connect

    private var connectStep: some View {
        VStack(spacing: 0) {
            title("어디에서 사람들과\n이야기하나요?").padding(.top, 18)
            VStack(spacing: 0) {
                ForEach(Array(Mock.services.enumerated()), id: \.element.id) { index, service in
                    if index > 0 { Divider().padding(.horizontal, 16) }
                    HStack(spacing: 13) {
                        ServiceIcon(id: service.id)
                        VStack(alignment: .leading, spacing: 1) {
                            Text(service.name).font(.body.weight(.semibold))
                            Text(service.sub).font(.footnote).foregroundStyle(.secondary)
                        }
                        Spacer()
                        if connected.contains(service.id) {
                            Label("연결됨", systemImage: "checkmark")
                                .font(.subheadline.weight(.semibold))
                                .foregroundStyle(Theme.greenText)
                                .transition(.scale(scale: 0.6).combined(with: .opacity))
                        } else {
                            Button("연결") { login = service }
                                .font(.subheadline.weight(.semibold))
                                .foregroundStyle(.primary)
                                .padding(.horizontal, 16)
                                .frame(height: 36)
                                .background(Theme.fill, in: Capsule())
                                .frame(minHeight: 44)
                                .contentShape(Rectangle())
                                .buttonStyle(PressStyle(scale: 0.94, dim: 0.6))
                                .transition(.opacity)
                        }
                    }
                    .padding(.horizontal, 16)
                    .padding(.vertical, 9)
                }
            }
            .lift(24)
            .padding(.horizontal, 16)
            .padding(.top, 20)
        }
    }

    // MARK: 3 · People

    private var peopleStep: some View {
        ScrollView {
            VStack(spacing: 0) {
                title("누구와의 관계를\n챙길까요?").padding(.top, 18)
                VStack(spacing: 0) {
                    ForEach(Array(Mock.contacts.enumerated()), id: \.element.id) { index, c in
                        if index > 0 { Divider().padding(.horizontal, 16) }
                        let on = picked.contains(c.id)
                        Button {
                            withAnimation(Theme.snappy) {
                                if on { picked.remove(c.id) } else { picked.insert(c.id) }
                            }
                        } label: {
                            HStack(spacing: 13) {
                                Avatar(initial: c.initial, color: c.color, size: 40)
                                VStack(alignment: .leading, spacing: 1) {
                                    Text(c.name).font(.body.weight(.semibold)).foregroundStyle(.primary)
                                    Text(c.source).font(.footnote).foregroundStyle(.secondary)
                                }
                                Spacer()
                                ZStack {
                                    Circle().strokeBorder(Theme.label3, lineWidth: 1.5).opacity(on ? 0 : 1)
                                    Circle().fill(Theme.grad).scaleEffect(on ? 1 : 0.3).opacity(on ? 1 : 0)
                                    Image(systemName: "checkmark").font(.system(size: 12, weight: .heavy)).foregroundStyle(.white)
                                        .scaleEffect(on ? 1 : 0.3).opacity(on ? 1 : 0)
                                }
                                .frame(width: 26, height: 26)
                            }
                            .padding(.horizontal, 16)
                            .padding(.vertical, 11)
                            .contentShape(Rectangle())
                        }
                        .buttonStyle(PressStyle())
                        .accessibilityAddTraits(on ? .isSelected : [])
                    }
                }
                .lift(24)
                .padding(.horizontal, 16)
                .padding(.top, 20)
                .padding(.bottom, 16)
            }
        }
        .scrollIndicators(.hidden)
        .sensoryFeedback(.selection, trigger: picked)
    }

    // MARK: 4 · Relationship in plain words

    private var relationStep: some View {
        ScrollView {
            VStack(spacing: 10) {
                title("어떤 사이인지\n알려 주세요").padding(.top, 18).padding(.bottom, 10)
                ForEach(Mock.contacts.filter { picked.contains($0.id) }) { c in
                    let text = notes[c.id] ?? ""
                    VStack(alignment: .leading, spacing: 9) {
                        HStack(spacing: 9) {
                            Avatar(initial: c.initial, color: c.color, size: 30)
                            Text(c.name).font(.callout.weight(.semibold))
                            if let rel = Mock.relation(from: text) {
                                RelChip(text: rel).transition(.scale(scale: 0.6, anchor: .leading).combined(with: .opacity))
                            }
                        }
                        .animation(Theme.snappy, value: Mock.relation(from: text))
                        TextField("예: 대학 동기, 요즘 연락이 뜸함", text: Binding(get: { notes[c.id] ?? "" }, set: { notes[c.id] = $0 }), axis: .vertical)
                            .font(.callout)
                            .lineLimit(1...4)
                            .accessibilityLabel("\(c.name)과의 관계")
                    }
                    .padding(.horizontal, 16)
                    .padding(.vertical, 14)
                    .frame(maxWidth: .infinity, alignment: .leading)
                    .lift(22)
                    .padding(.horizontal, 16)
                }
            }
            .padding(.bottom, 16)
        }
        .scrollIndicators(.hidden)
        .scrollDismissesKeyboard(.interactively)
    }
}

private struct ServiceIcon: View {
    let id: String

    var body: some View {
        Group {
            switch id {
            case "google":
                Text("G").font(.system(size: 24, weight: .heavy, design: .rounded)).foregroundStyle(Color(hex: 0x4285F4))
                    .frame(width: 44, height: 44)
                    .background(.white, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
                    .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous).strokeBorder(.black.opacity(0.12), lineWidth: 0.5))
            case "talk":
                Text("TALK").font(.system(size: 11, weight: .heavy)).foregroundStyle(Color(hex: 0x191600))
                    .frame(width: 44, height: 44)
                    .background(Color(hex: 0xFEE500), in: RoundedRectangle(cornerRadius: 12, style: .continuous))
            case "instagram":
                Image(systemName: "camera").font(.system(size: 21, weight: .semibold)).foregroundStyle(.white)
                    .frame(width: 44, height: 44)
                    .background(LinearGradient(colors: [Color(hex: 0xFDC04A), Color(hex: 0xFD5949), Color(hex: 0xD6249F), Color(hex: 0x4A5BE0)],
                                               startPoint: .bottomLeading, endPoint: .topTrailing),
                                in: RoundedRectangle(cornerRadius: 12, style: .continuous))
            default:
                Image(systemName: "message.fill").font(.system(size: 21)).foregroundStyle(.white)
                    .frame(width: 44, height: 44)
                    .background(Color.green, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
            }
        }
        .accessibilityHidden(true)
    }
}

/// Mock account sheet. Any id and password connects.
private struct LoginSheet: View {
    let service: Service
    let onConnect: () -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var account = ""
    @State private var password = ""
    @State private var busy = false
    @FocusState private var focus: Int?

    var body: some View {
        VStack(alignment: .leading, spacing: 8) {
            HStack(spacing: 12) {
                ServiceIcon(id: service.id)
                Text("\(service.name) 연결").font(.title3.weight(.bold))
            }
            .padding(.bottom, 8)
            TextField("아이디", text: $account)
                .textInputAutocapitalization(.never)
                .autocorrectionDisabled()
                .focused($focus, equals: 0)
                .submitLabel(.next)
                .onSubmit { focus = 1 }
                .padding(.horizontal, 16).frame(height: 52)
                .background(Theme.fill, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
            SecureField("비밀번호", text: $password)
                .focused($focus, equals: 1)
                .submitLabel(.done)
                .padding(.horizontal, 16).frame(height: 52)
                .background(Theme.fill, in: RoundedRectangle(cornerRadius: 16, style: .continuous))
            Button {
                busy = true
                Task {
                    try? await Task.sleep(for: .milliseconds(350))
                    onConnect()
                    dismiss()
                }
            } label: {
                if busy { ProgressView().tint(.white) } else { Text("연결") }
            }
            .buttonStyle(GradButtonStyle())
            .disabled(account.isEmpty || password.isEmpty || busy)
            .padding(.top, 8)
            Spacer(minLength: 0)
        }
        .padding(.horizontal, 20)
        .padding(.top, 30)
        .onAppear { focus = 0 }
    }
}
