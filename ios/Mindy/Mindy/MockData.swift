import Foundation

/// All data in this file is fictional mock data for the design build.
enum Mock {
    static let people: [Person] = [
        Person(id: "jieun", name: "지은", initial: "지", color: 0xC4365A, relation: "친구",
               rhythm: "매일 대화", last: "오늘", badge: "제안 2",
               since: "서로 호감이 있는 사이", lastTalk: "마지막 대화 오늘 오후 9:38",
               channels: ["카카오톡", "Instagram"],
               days: [true, true, true, false, true, true, true, true, false, true, true, true, true, true],
               rhythmNote: "보통 매일 대화합니다. 최근 2주 중 12일 대화했습니다.",
               upcoming: [DatedItem(date: "12월 25일", title: "공연 준비", sub: "D-14"),
                          DatedItem(date: "12월 26일", title: "콘서트 데이트", sub: "Post Malone 내한 공연", opensConcert: true)],
               memos: [Memo(quote: "Post Malone 내한하면 꼭 가보고 싶어.", icon: "bubble.left", note: "11월 28일 · 좋아하는 가수로 기억"),
                       Memo(quote: "파스타는 매일 먹어도 안 질려.", icon: "bubble.left", note: "10월 3일 · 좋아하는 음식으로 기억"),
                       Memo(quote: "여기 딸기 케이크 또 먹고 싶다", icon: "camera", note: "11월 20일 스토리 · 좋아하는 디저트로 기억")],
               history: [DatedItem(date: "11월 14일", title: "전시 데이트", sub: "예약 완료 · 테스트 미술관"),
                         DatedItem(date: "10월 24일", title: "감기 안부", sub: "직접 연락함"),
                         DatedItem(date: "9월 17일", title: "대화 연결", sub: "지은 동의")]),
        Person(id: "hyunwoo", name: "현우", initial: "현", color: 0x3E7BD6, relation: "친구",
               rhythm: "주 2회", last: "2시간 전", badge: "준비 중 1", badgeMuted: true,
               since: "친구 · 고등학교 때부터", lastTalk: "마지막 대화 오늘 오후 7:12",
               channels: ["카카오톡", "Instagram"],
               days: [false, true, false, false, true, false, false, true, false, false, true, false, true, true],
               rhythmNote: "보통 주 2회 대화합니다. 최근 2주 중 6일 대화했습니다.",
               upcoming: [DatedItem(date: "12월 19일", title: "생일", sub: "D-8")],
               memos: [Memo(quote: "요즘 러닝 시작했는데 장비가 하나도 없어.", icon: "bubble.left", note: "오늘 · 관심사로 기억"),
                       Memo(quote: "첫 5km 완주!", icon: "camera", note: "어제 스토리 · 러닝 기록으로 기억")],
               history: [DatedItem(date: "11월 2일", title: "이사 축하", sub: "직접 연락함")]),
        Person(id: "mom", name: "엄마", initial: "엄", color: 0x2E9C7A, relation: "가족",
               rhythm: "주 2회", last: "9일째 조용", quiet: true,
               since: "가족", lastTalk: "마지막 대화 12월 2일",
               channels: ["카카오톡"],
               days: [true, false, true, false, true, false, false, false, false, false, false, false, false, false],
               rhythmNote: "보통 주 2회 대화합니다. 9일째 대화가 없습니다.",
               memos: [Memo(quote: "요즘 무릎이 좀 시큰거려.", icon: "bubble.left", note: "12월 2일 · 건강으로 기억")],
               history: [DatedItem(date: "11월 21일", title: "생신 저녁", sub: "예약 완료 · 테스트 한정식")]),
        Person(id: "taeyun", name: "태윤", initial: "태", color: 0x8A6FD1, relation: "친구",
               rhythm: "주 1회", last: "23일째 조용", quiet: true,
               since: "친구 · 대학 동기", lastTalk: "마지막 대화 11월 18일",
               channels: ["카카오톡"],
               days: [false, false, false, false, false, false, false, false, false, false, false, false, false, false],
               rhythmNote: "보통 주 1회 대화합니다. 23일째 대화가 없습니다.",
               memos: [Memo(quote: "이직 준비하느라 요즘 정신이 없네.", icon: "bubble.left", note: "11월 18일 · 근황으로 기억")]),
    ]

    static func person(_ id: String) -> Person {
        people.first { $0.id == id } ?? people[0]
    }

    static let proposals: [Proposal] = [
        Proposal(id: "concert", personID: "jieun", title: "지은과 공연 이야기하기", action: "공연 이야기하기", topic: "콘서트 계획",
                 meta: "지은 · 친구 · 12월 26일",
                 purpose: "함께 관심을 나눌 수 있는 순간을 찾았습니다.",
                 quote: "Post Malone 내한하면 꼭 가보고 싶어.", quoteSource: "지은이 한 말 · 11월 28일",
                 what: "지은에게 공연을 함께 볼지 물어보세요.",
                 why: "함께 가자고 이야기했던 공연의 예매 정보가 공개됐습니다.",
                 sub: "지은 · 12월 26일", steps: 4, hasPlan: true),
        Proposal(id: "nudge", personID: "jieun", title: "시험 끝난 지은에게 안부 묻기", action: "안부 묻기", topic: "안부",
                 meta: "지은 · 친구 · 오늘 안에",
                 purpose: "중요한 일을 마친 지은에게 안부를 물어볼 때입니다.",
                 quote: "내일 오후 2시에 시험 보는데 너무 걱정돼.", quoteSource: "지은이 한 말 · 어제",
                 what: "메신저를 열어 직접 안부를 전합니다.",
                 why: "시험이 오후 4시에 끝났고, 아직 주고받은 말이 없습니다.",
                 sub: "지은 · 시험이 끝난 오늘"),
        Proposal(id: "gift", personID: "hyunwoo", title: "현우 생일 선물 고르기", action: "생일 선물 고르기", topic: "생일 선물",
                 meta: "현우 · 친구 · 생일 D-8",
                 purpose: "오래 가는 우정을 위해 다음 행동을 권합니다.",
                 quote: "요즘 러닝 시작했는데 장비가 하나도 없어.", quoteSource: "현우가 한 말 · 오늘",
                 what: "러닝 용품 중에서 선물 후보를 골라 드립니다.",
                 why: "생일이 8일 남았고, 첫 5km 완주 스토리를 확인했습니다.",
                 sub: "현우 · 12월 19일 생일"),
        Proposal(id: "reach", personID: "taeyun", title: "태윤에게 먼저 연락하기", action: "먼저 연락하기", topic: "연락",
                 meta: "태윤 · 친구 · 23일째 조용",
                 purpose: "멀어지지 않도록 다음 행동을 권합니다.",
                 what: "메신저를 열어 먼저 안부를 건넵니다.",
                 why: "보통 주 1회 대화했는데 23일째 조용합니다.",
                 sub: "태윤 · 23일째 조용"),
    ]

    // MARK: Session openings (event → proposal)

    static func opening(_ id: String) -> ChatItem.Kind {
        switch id {
        case "concert":
            return .chain([
                ChainNode(icon: "ticket", label: "계기", text: "Post Malone 내한 공연이 오늘 공개됐습니다. 12월 26일 토요일 LiveStage 홀이고, 지금 예매할 수 있습니다."),
                ChainNode(icon: "bubble.left", label: "지은이 한 말", quote: "Post Malone 내한하면 꼭 가보고 싶어.", text: "11월 28일 카카오톡에서 한 말입니다. 그 뒤로 이 공연 소식을 찾고 있었습니다."),
                ChainNode(icon: "person", label: "지은의 취향", text: "가장 자주 이야기하는 가수가 Post Malone입니다. 파스타를 좋아하고, 공연 전에는 여유 있게 식사하는 편입니다."),
                ChainNode(icon: "heart", label: "두 사람에게", text: "함께 가자고 나눈 이야기를 떠올려 공연 소식을 전하고, 아직 마음이 같은지 물어볼 수 있습니다."),
            ], endLabel: "그래서 제안", endText: "공연에 함께 갈지 먼저 물어보고, 서로 뜻이 맞으면 좌석과 식사를 정해 보세요.",
               options: [Option(title: "계획 보기", act: .openPlan, primary: true), Option(title: "나중에", act: .later)])
        case "nudge":
            return .chain([
                ChainNode(icon: "clock", label: "계기", text: "지은의 시험이 오후 4시에 끝났습니다. 30분이 지났고, 아직 주고받은 메시지는 없습니다."),
                ChainNode(icon: "bubble.left", label: "지은이 한 말", quote: "내일 오후 2시에 시험 보는데 너무 걱정돼.", text: "어제 카카오톡에서 한 말입니다. 이번 학기에 가장 부담스러워하던 시험입니다."),
                ChainNode(icon: "person", label: "지은의 성향", text: "큰일이 끝난 직후에 먼저 연락받는 걸 좋아합니다. 결과를 묻기보다 수고했다는 말을 반가워하는 편입니다."),
                ChainNode(icon: "heart", label: "두 사람에게", text: "걱정하던 걸 기억하고 있었다는 걸 전할 수 있습니다. 오늘을 넘기면 그 의미가 줄어듭니다."),
            ], endLabel: "그래서 제안", endText: "지금 안부를 물어보는 걸 제안합니다. 메시지는 직접 보내 주세요.",
               options: [Option(title: "메신저 열기", act: .openMessenger, primary: true), Option(title: "이미 연락했어", act: .contacted), Option(title: "저녁에 다시", act: .evening)])
        case "gift":
            return .chain([
                ChainNode(icon: "gift", label: "계기", text: "현우의 생일이 8일 남았습니다. 12월 19일 토요일입니다."),
                ChainNode(icon: "bubble.left", label: "현우가 한 말", quote: "요즘 러닝 시작했는데 장비가 하나도 없어.", text: "오늘 카카오톡에서 한 말입니다. 어제는 첫 5km 완주 스토리를 올렸습니다."),
                ChainNode(icon: "person", label: "현우의 취향", text: "오래 쓰는 실용적인 선물을 반가워하는 편입니다. 새로 시작한 일에는 장비부터 알아보는 성격입니다."),
                ChainNode(icon: "heart", label: "두 사람에게", text: "새로 시작한 일을 알아봐 주는 선물이 됩니다. 같이 뛰자는 말을 꺼내기에도 좋습니다."),
            ], endLabel: "그래서 제안", endText: "러닝 용품 중에서 선물 후보를 골라 드립니다. 예산은 50,000원 안으로 잡았습니다.",
               options: [Option(title: "후보 보기", act: .showGifts, primary: true), Option(title: "나중에", act: .later)])
        default:
            return .chain([
                ChainNode(icon: "clock", label: "계기", text: "태윤과 23일째 대화가 없습니다. 보통은 주 1회 이야기했습니다."),
                ChainNode(icon: "bubble.left", label: "태윤이 한 말", quote: "이직 준비하느라 요즘 정신이 없네.", text: "11월 18일 카카오톡에서 한 마지막 말입니다."),
                ChainNode(icon: "person", label: "태윤의 성향", text: "바쁠 때는 먼저 연락하지 않는 편입니다. 가벼운 안부에는 금방 답합니다."),
                ChainNode(icon: "heart", label: "두 사람에게", text: "한 달을 넘기면 다시 말을 꺼내기가 어려워집니다. 지금은 짧은 안부로 충분합니다."),
            ], endLabel: "그래서 제안", endText: "먼저 안부를 건네는 걸 제안합니다. 메시지는 직접 보내 주세요.",
               options: [Option(title: "메신저 열기", act: .openMessenger, primary: true), Option(title: "이미 연락했어", act: .contacted), Option(title: "저녁에 다시", act: .evening)])
        }
    }

    // MARK: Concert session script

    static func won(_ n: Int) -> String {
        let f = NumberFormatter()
        f.numberStyle = .decimal
        return (f.string(from: NSNumber(value: n)) ?? "\(n)") + "원"
    }

    static var updateItems: [ChatItem.Kind] {
        [
            .stamp("오늘 오후 9:39"),
            .cite(personID: "jieun", quote: "이번에는 지정석에서 편하게 보는 게 좋을 것 같아.", source: "지은 · 카카오톡 · 오늘 오후 9:38"),
            .ai(AIMessage(text: "방금 대화에 맞춰 지정석으로 변경했습니다. 도착 시간도 한 시간 늦췄어요.",
                          table: TableData(header: ["항목", "변경"], rows: [
                            [.plain("티켓"), .change(old: "스탠딩", new: "지정석 2매 · 190,000원")],
                            [.plain("도착"), .change(old: "16:00", new: "17:00")],
                          ]))),
            .ai(AIMessage(text: "현재 계획입니다.",
                          table: TableData(rows: [
                            [.plain("15:30"), .plain("파스타 식사")],
                            [.plain("17:00"), .plain("공연장 도착 · 지정석")],
                            [.plain("18:00"), .plain("Post Malone 내한 공연")],
                            [.bold("합계"), .plain("240,000원 · 예산 이내")],
                          ]), planLink: true)),
            askBooking(text: "이대로 예약할까요?", full: true),
        ]
    }

    static func askBooking(text: String, full: Bool) -> ChatItem.Kind {
        var options = [Option(title: "이대로 예약해줘", act: .bookNow)]
        if full {
            options.append(Option(title: "식당 다른 곳도 찾아줘", act: .findRestaurant))
            options.append(Option(title: "이 계획은 접을게", act: .drop))
        } else {
            options.append(Option(title: "아직", act: .notYet))
        }
        return .ai(AIMessage(text: text, options: options))
    }

    static var restaurantItems: [ChatItem.Kind] {
        [
            .me("식당은 좀 더 조용한 곳으로 찾아줘"),
            .ai(AIMessage(text: "찾아보겠습니다.")),
            .tool(ToolCard(icon: "magnifyingglass", title: "파스타 식당 6곳 검색", sub: "15:30 예약 · 조용한 좌석 확인")),
            .ai(AIMessage(text: "조건에 맞는 곳은 두 곳입니다. 어디로 할까요?",
                          table: TableData(header: ["식당", "특징"], rows: [
                            [.plain("테스트 오스테리아"), .note("창가석 · 도보 8분\n합계 244,000원", warn: "")],
                            [.plain("파스타 룸 테스트"), .note("룸 · 도보 15분", warn: "예산 2,000원 초과")],
                          ]),
                          options: [Option(title: "테스트 오스테리아", act: .pick("테스트 오스테리아")),
                                    Option(title: "파스타 룸 테스트", act: .pick("파스타 룸 테스트")),
                                    Option(title: "지금 식당 그대로", act: .keepRestaurant)])),
        ]
    }

    static func approvalItem(restaurant: String) -> ChatItem.Kind {
        .ai(AIMessage(text: "승인하면 아래 세 가지를 진행합니다.",
                      table: TableData(rows: [
                        [.plain("티켓"), .plain("지정석 2매 · 190,000원")],
                        [.plain("식당"), .plain("\(restaurant) 15:30 · 2인")],
                        [.plain("캘린더"), .plain("12월 26일 15:30 – 21:00 등록")],
                      ]),
                      options: [Option(title: "승인하고 예약", act: .approve, primary: true),
                                Option(title: "아직", act: .notYet),
                                Option(title: "이 계획은 접을게", act: .drop)]))
    }

    static func resultItems(restaurant: String) -> [ChatItem.Kind] {
        [
            .tool(ToolCard(icon: "ticket", title: "지정석 2매 예매 완료", sub: "예약번호 LS-TEST-4821", done: true)),
            .tool(ToolCard(icon: "fork.knife", title: "\(restaurant) 15:30", sub: "예약번호 OS-TEST-0937", done: true)),
            .tool(ToolCard(icon: "calendar", title: "캘린더에 등록", sub: "12월 26일 15:30 – 21:00", done: true, act: .openCalendar)),
            .ai(AIMessage(text: "예약을 모두 마쳤습니다. 지은에게는 직접 알려 주세요.",
                          options: [Option(title: "메신저 열기", act: .openMessenger), Option(title: "캘린더 보기", act: .openCalendar)])),
        ]
    }

    static var giftItems: [ChatItem.Kind] {
        [
            .tool(ToolCard(icon: "magnifyingglass", title: "러닝 용품 12개 검색", sub: "50,000원 이하 · 입문자용")),
            .ai(AIMessage(text: "후보는 세 가지입니다. 어느 것으로 할까요?",
                          table: TableData(header: ["선물", "특징"], rows: [
                            [.plain("러닝 벨트"), .plain("휴대폰 수납 · 29,000원")],
                            [.plain("러닝 양말 3켤레"), .plain("쿠션 · 24,000원")],
                            [.plain("스포츠 타월 세트"), .plain("속건 · 19,000원")],
                          ]),
                          options: [Option(title: "러닝 벨트", act: .pickGift("러닝 벨트")),
                                    Option(title: "러닝 양말 3켤레", act: .pickGift("러닝 양말 3켤레")),
                                    Option(title: "스포츠 타월 세트", act: .pickGift("스포츠 타월 세트"))])),
        ]
    }

    // MARK: Onboarding

    static let services: [Service] = [
        Service(id: "google", name: "Google", sub: "캘린더 · 연락처"),
        Service(id: "talk", name: "카카오톡", sub: "대화"),
        Service(id: "instagram", name: "Instagram", sub: "DM · 스토리"),
        Service(id: "sms", name: "문자 메시지", sub: "대화"),
    ]

    static let contacts: [Contact] = [
        Contact(id: "jieun", name: "지은", initial: "지", color: 0xC4365A, source: "카카오톡 · Instagram · 매일"),
        Contact(id: "hyunwoo", name: "현우", initial: "현", color: 0x3E7BD6, source: "카카오톡 · Instagram · 주 2회"),
        Contact(id: "mom", name: "엄마", initial: "엄", color: 0x2E9C7A, source: "카카오톡 · 주 2회"),
        Contact(id: "taeyun", name: "태윤", initial: "태", color: 0x8A6FD1, source: "카카오톡 · 주 1회"),
        Contact(id: "sua", name: "수아 선배", initial: "수", color: 0x8A8E9A, source: "카카오톡 · 월 2회"),
        Contact(id: "seojun", name: "서준", initial: "서", color: 0xD08A2E, source: "Instagram · 월 1회"),
        Contact(id: "harin", name: "하린", initial: "하", color: 0x5A8F9C, source: "카카오톡 · 월 1회"),
    ]

    /// Reads a relationship label out of free text. Stand-in for the model.
    static func relation(from text: String) -> String? {
        let rules: [(String, [String])] = [
            ("연인", ["여자친구", "남자친구", "여친", "남친", "애인", "사귀", "사귄", "연인"]),
            ("가족", ["엄마", "아빠", "어머니", "아버지", "가족", "동생", "누나", "언니", "오빠", "형", "따로 살"]),
            ("동료", ["회사", "동료", "팀장", "선배", "후배", "교수"]),
            ("친구", ["친구", "동기", "동창", "베프"]),
        ]
        for (label, keys) in rules where keys.contains(where: text.contains) {
            return label
        }
        return nil
    }
}
