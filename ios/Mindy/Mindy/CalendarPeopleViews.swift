import SwiftUI

// MARK: - Calendar

struct CalendarView: View {
    @EnvironmentObject private var store: Store
    @State private var selected = 26

    private let leading = 2 // 2026-12-01 is a Tuesday
    private let marks: Set<Int> = [15, 19, 25, 26]

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                Text("12월").font(.largeTitle.weight(.bold)).padding(.horizontal, 20).padding(.top, 34)
                Text("시연용 일정").font(.subheadline).foregroundStyle(.secondary).padding(.horizontal, 20).padding(.top, 2)

                month.padding(.horizontal, 12).padding(.top, 14)

                SectionTitle(text: selectedTitle).contentTransition(.numericText())
                Group {
                    if selected == 26 {
                        Button { store.open("concert") } label: {
                            eventRow(title: "포스트 말론 공연", sub: "지은 · 15:30 – 21:00", color: Theme.tint, dashed: !store.booked,
                                     pill: store.booked ? "예약 완료" : "미확정", done: store.booked)
                        }
                        .buttonStyle(PressStyle())
                    } else if let e = events[selected] {
                        eventRow(title: e.0, sub: e.1, color: e.2, dashed: false, pill: nil, done: false)
                    } else {
                        Text("일정이 없습니다").font(.subheadline).foregroundStyle(.secondary).padding(16)
                            .frame(maxWidth: .infinity, alignment: .leading)
                    }
                }
                .lift(22)
                .padding(.horizontal, 16)
                .transition(.opacity)
                .id(selected)

                SectionTitle(text: "이번 달")
                VStack(spacing: 0) {
                    eventRow(title: "기말 프로젝트 발표", sub: "12월 15일 화 10:00", color: .blue, dashed: false, pill: nil, done: false)
                    Divider().padding(.horizontal, 16)
                    eventRow(title: "현우 생일", sub: "12월 19일 토", color: .orange, dashed: false, pill: nil, done: false)
                    Divider().padding(.horizontal, 16)
                    eventRow(title: "공연 준비", sub: "12월 25일 금", color: .orange, dashed: false, pill: nil, done: false)
                }
                .lift(22)
                .padding(.horizontal, 16)
            }
            .padding(.bottom, 120)
        }
        .scrollIndicators(.hidden)
            .topFade()
        .safeAreaInset(edge: .top, spacing: 0) { RootHeader(showMark: true) }
        .sensoryFeedback(.selection, trigger: selected)
    }

    private var events: [Int: (String, String, Color)] {
        [15: ("기말 프로젝트 발표", "10:00", .blue), 19: ("현우 생일", "하루 종일", .orange), 25: ("공연 준비", "하루 종일", .orange)]
    }

    private var selectedTitle: String {
        let names = ["일", "월", "화", "수", "목", "금", "토"]
        return "12월 \(selected)일 \(names[(selected - 1 + leading) % 7])요일"
    }

    private var month: some View {
        VStack(spacing: 4) {
            HStack(spacing: 0) {
                ForEach(["일", "월", "화", "수", "목", "금", "토"], id: \.self) {
                    Text($0).font(.caption2).foregroundStyle(.secondary).frame(maxWidth: .infinity)
                }
            }
            LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 0), count: 7), spacing: 2) {
                ForEach(Array(0..<leading).map { -1 - $0 }, id: \.self) { _ in Color.clear.frame(height: 46) }
                ForEach(Array(1...31), id: \.self) { day in
                    let on = day == selected
                    Button {
                        withAnimation(Theme.snappy) { selected = day }
                    } label: {
                        VStack(spacing: 2) {
                            Text("\(day)")
                                .font(.body.weight(on || day == 11 ? .bold : .regular))
                                .foregroundStyle(on ? Color.white : (day == 11 ? Theme.tint : Color.primary))
                                .frame(width: 36, height: 36)
                                .background {
                                    if on { Circle().fill(Theme.grad).shadow(color: Color(hex: 0xB81F8C, alpha: 0.3), radius: 6, y: 3) }
                                }
                            Circle()
                                .fill(marks.contains(day) ? (day == 26 ? Theme.tint : Color.secondary.opacity(0.6)) : .clear)
                                .frame(width: 4, height: 4)
                        }
                        .frame(maxWidth: .infinity)
                        .frame(height: 46)
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(PressStyle(scale: 0.9, dim: 0.6))
                    .accessibilityLabel("12월 \(day)일" + (marks.contains(day) ? ", 일정 있음" : ""))
                }
            }
        }
    }

    private func eventRow(title: String, sub: String, color: Color, dashed: Bool, pill: String?, done: Bool) -> some View {
        HStack(spacing: 12) {
            Group {
                if dashed {
                    VStack(spacing: 4) { ForEach(0..<5, id: \.self) { _ in Capsule().fill(color).frame(width: 4, height: 5) } }
                } else {
                    Capsule().fill(color).frame(width: 4, height: 40)
                }
            }
            VStack(alignment: .leading, spacing: 2) {
                Text(title).font(.body.weight(.medium)).foregroundStyle(.primary)
                Text(sub).font(.subheadline).foregroundStyle(.secondary)
            }
            Spacer(minLength: 0)
            if let pill {
                Text(pill)
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(done ? Theme.greenText : Theme.orangeText)
                    .padding(.horizontal, 10)
                    .padding(.vertical, 4)
                    .background((done ? Color.green : Color.orange).opacity(0.16), in: Capsule())
                    .contentTransition(.opacity)
            }
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 12)
    }
}

// MARK: - People

struct PeopleView: View {
    @EnvironmentObject private var store: Store

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                Text("사람").font(.largeTitle.weight(.bold)).padding(.horizontal, 20).padding(.top, 34)
                SectionTitle(text: "연결됨")
                VStack(spacing: 0) {
                    ForEach(Array(Mock.people.enumerated()), id: \.element.id) { index, p in
                        if index > 0 { Divider().padding(.horizontal, 16) }
                        Button { store.path.append(.person(p.id)) } label: { row(p) }
                            .buttonStyle(PressStyle())
                            .reveal(0.05 * Double(index))
                    }
                }
                .lift(22)
                .padding(.horizontal, 16)

                SectionTitle(text: "초대 보냄")
                HStack(spacing: 13) {
                    Avatar(initial: "수", color: 0x9A9DA8, size: 40)
                    VStack(alignment: .leading, spacing: 1) {
                        Text("수아 선배").font(.body.weight(.medium))
                        Text("12월 9일").font(.subheadline).foregroundStyle(.secondary)
                    }
                    Spacer()
                }
                .padding(.horizontal, 16)
                .padding(.vertical, 13)
                .lift(22)
                .padding(.horizontal, 16)
            }
            .padding(.bottom, 120)
        }
        .scrollIndicators(.hidden)
            .topFade()
        .safeAreaInset(edge: .top, spacing: 0) {
            RootHeader(showMark: true) {
                CircleButton(symbol: "plus", label: "사람 추가") {}
            }
        }
    }

    private func row(_ p: Person) -> some View {
        HStack(spacing: 13) {
            Avatar(p, size: 40)
            VStack(alignment: .leading, spacing: 1) {
                Text(p.name).font(.body.weight(.medium)).foregroundStyle(.primary)
                Text("\(p.relation) · \(p.rhythm) · \(p.last)")
                    .font(.subheadline)
                    .foregroundStyle(p.quiet ? Theme.orangeText : Color.secondary)
            }
            Spacer(minLength: 0)
            if let badge = p.badge {
                Text(badge)
                    .font(.footnote.weight(.semibold))
                    .foregroundStyle(p.badgeMuted ? Color.secondary : Theme.tint)
                    .padding(.horizontal, 10)
                    .padding(.vertical, 4)
                    .background(p.badgeMuted ? Theme.fill : Theme.tintSoft, in: Capsule())
            }
            Image(systemName: "chevron.right").font(.system(size: 13, weight: .semibold)).foregroundStyle(Theme.label3)
        }
        .padding(.horizontal, 16)
        .padding(.vertical, 13)
        .contentShape(Rectangle())
    }
}

struct PersonView: View {
    @EnvironmentObject private var store: Store
    @Environment(\.dismiss) private var dismiss
    let person: Person
    @State private var shown = false

    var body: some View {
        ZStack {
            Wash()
            ScrollView {
                VStack(alignment: .leading, spacing: 0) {
                    profile
                    if !person.days.isEmpty {
                        SectionTitle(text: "연락 리듬")
                        rhythm
                    }
                    if !person.upcoming.isEmpty {
                        SectionTitle(text: "다가오는 날")
                        dated(person.upcoming)
                    }
                    if !person.memos.isEmpty {
                        SectionTitle(text: "기억한 말")
                        VStack(spacing: 8) {
                            ForEach(Array(person.memos.enumerated()), id: \.element.id) { index, memo in
                                VStack(alignment: .leading, spacing: 5) {
                                    Text("“\(memo.quote)”").font(.callout.weight(.medium))
                                    Label(memo.note, systemImage: memo.icon).font(.footnote).foregroundStyle(.secondary)
                                }
                                .frame(maxWidth: .infinity, alignment: .leading)
                                .padding(.horizontal, 16)
                                .padding(.vertical, 12)
                                .lift(18)
                                .reveal(0.15 + 0.07 * Double(index))
                            }
                        }
                        .padding(.horizontal, 16)
                    }
                    if !person.history.isEmpty {
                        SectionTitle(text: "함께한 일")
                        dated(person.history)
                    }
                }
                .padding(.bottom, 40)
            }
            .scrollIndicators(.hidden)
            .topFade()
        }
        .safeAreaInset(edge: .top, spacing: 0) {
            HStack {
                CircleButton(symbol: "chevron.left", label: "사람 목록") { dismiss() }
                Spacer()
                Button("편집") {}.font(.body).foregroundStyle(.primary).frame(minWidth: 44, minHeight: 44)
                    .buttonStyle(PressStyle(scale: 0.96, dim: 0.5))
            }
            .padding(.horizontal, 16)
            .padding(.top, 4)
        }
        .onAppear { withAnimation(Theme.spring.delay(0.15)) { shown = true } }
    }

    private var profile: some View {
        VStack(spacing: 4) {
            Avatar(person, size: 84)
                .shadow(color: Color(hex: person.color, alpha: 0.35), radius: 14, y: 8)
                .scaleEffect(shown ? 1 : 0.8)
            Text(person.name).font(.title.weight(.bold)).padding(.top, 8)
            Text(person.since).font(.subheadline).foregroundStyle(.secondary)
            Text(person.lastTalk).font(.subheadline).foregroundStyle(.secondary)
            HStack(spacing: 6) {
                ForEach(person.channels, id: \.self) { c in
                    Label(c, systemImage: c == "Instagram" ? "camera" : "bubble.left")
                        .font(.footnote.weight(.medium))
                        .padding(.horizontal, 10)
                        .padding(.vertical, 5)
                        .background(Theme.fill, in: Capsule())
                }
            }
            .padding(.top, 8)
        }
        .frame(maxWidth: .infinity)
        .padding(.top, 2)
    }

    private var rhythm: some View {
        VStack(alignment: .leading, spacing: 9) {
            HStack(spacing: 4) {
                ForEach(Array(person.days.enumerated()), id: \.offset) { index, on in
                    Capsule()
                        .fill(on ? AnyShapeStyle(Theme.grad) : AnyShapeStyle(Theme.fill2))
                        .frame(height: 6)
                        .scaleEffect(x: shown ? 1 : 0.2, anchor: .leading)
                        .opacity(shown ? 1 : 0)
                        .animation(Theme.spring.delay(0.2 + 0.03 * Double(index)), value: shown)
                }
            }
            .accessibilityHidden(true)
            Text(person.rhythmNote).font(.footnote).foregroundStyle(person.quiet ? Theme.orangeText : Color.secondary)
        }
        .padding(.horizontal, 20)
    }

    private func dated(_ items: [DatedItem]) -> some View {
        VStack(spacing: 0) {
            ForEach(Array(items.enumerated()), id: \.element.id) { index, item in
                if index > 0 { Divider().padding(.horizontal, 16) }
                Button {
                    if item.opensConcert { store.open("concert") }
                } label: {
                    HStack(spacing: 12) {
                        Text(item.date).font(.subheadline.weight(.medium)).foregroundStyle(.secondary).frame(width: 72, alignment: .leading)
                        VStack(alignment: .leading, spacing: 1) {
                            Text(item.title).font(.body).foregroundStyle(.primary)
                            Text(item.sub).font(.subheadline).foregroundStyle(.secondary)
                        }
                        Spacer(minLength: 0)
                        if item.opensConcert {
                            Image(systemName: "chevron.right").font(.system(size: 13, weight: .semibold)).foregroundStyle(Theme.label3)
                        }
                    }
                    .padding(.horizontal, 16)
                    .padding(.vertical, 12)
                    .contentShape(Rectangle())
                }
                .buttonStyle(PressStyle())
                .disabled(!item.opensConcert)
            }
        }
        .lift(22)
        .padding(.horizontal, 16)
    }
}

// 실제 데이터 모드에서는 시연용 사람과 일정을 표시하지 않는다.
struct RealPeopleView: View {
    @EnvironmentObject private var store: Store

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                Text("사람").font(.largeTitle.weight(.bold))
                if let people = store.liveLast?.people, !people.isEmpty {
                    ForEach(people) { p in
                        Button { store.path.append(.person(p.id)) } label: {
                            HStack(spacing: 13) {
                                Avatar(store.person(p.id), size: 40)
                                VStack(alignment: .leading, spacing: 3) {
                                    Text(p.name).font(.body.weight(.medium)).foregroundStyle(.primary)
                                    if !p.relation.isEmpty { Text(p.relation).font(.subheadline).foregroundStyle(.secondary) }
                                }
                                Spacer()
                                Image(systemName: "chevron.right").foregroundStyle(.secondary)
                            }
                            .padding(16).lift(20)
                        }
                        .buttonStyle(PressStyle())
                    }
                } else {
                    Text("연결된 사람이 없습니다. 백엔드 설정에서 대상을 추가해 주세요.")
                        .font(.subheadline).foregroundStyle(.secondary)
                }
            }
            .padding(.horizontal, 20).padding(.top, 34).padding(.bottom, 120)
        }
        .safeAreaInset(edge: .top, spacing: 0) { RootHeader(showMark: true) }
    }
}

struct RealPersonView: View {
    @EnvironmentObject private var store: Store
    @Environment(\.dismiss) private var dismiss
    let personID: String

    var body: some View {
        let person = store.liveLast?.people.first { $0.id == personID }
        ZStack {
            Wash()
            ScrollView {
                VStack(alignment: .leading, spacing: 16) {
                    HStack(spacing: 14) {
                        Avatar(store.person(personID), size: 64)
                        VStack(alignment: .leading, spacing: 4) {
                            Text(person?.name ?? "알 수 없음").font(.title2.weight(.bold))
                            Text(person?.relation ?? "").foregroundStyle(.secondary)
                        }
                    }
                    Text("관계 기억").font(.headline).padding(.top, 12)
                    Text(person?.memory.isEmpty == false ? person!.memory : "아직 기억한 내용이 없습니다.")
                        .font(.body).frame(maxWidth: .infinity, alignment: .leading)
                        .padding(16).lift(20).textSelection(.enabled)
                }
                .padding(20)
            }
        }
        .safeAreaInset(edge: .top, spacing: 0) {
            HStack { CircleButton(symbol: "chevron.left", label: "사람 목록") { dismiss() }; Spacer() }
                .padding(.horizontal, 16).padding(.top, 4)
        }
    }
}

struct RealCalendarView: View {
    var body: some View {
        VStack(alignment: .leading, spacing: 12) {
            Text("캘린더").font(.largeTitle.weight(.bold))
            Text("실제 캘린더는 아직 연결되지 않았습니다.")
                .font(.subheadline).foregroundStyle(.secondary)
            Spacer()
        }
        .frame(maxWidth: .infinity, alignment: .leading)
        .padding(.horizontal, 20).padding(.top, 34)
        .safeAreaInset(edge: .top, spacing: 0) { RootHeader(showMark: true) }
    }
}
