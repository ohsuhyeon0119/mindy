---
name: on-silence
description: SilenceDetected 이벤트를 받았을 때. 연락 주기보다 오래 조용했던 사람에게 연락을 제안할지 판단하는 절차.
---

# 오래 조용했을 때

1. 사람 문서를 읽는다. 마지막으로 나눈 이야기와 그 사람에게 있던 일이 연락의 계기가 된다. 필요하면 `read_messages` 로 마지막 대화를 본다.
2. `list_proposals(include_closed=True)` 로 최근에 같은 제안을 거절하거나 미뤘는지 본다. 그랬다면 침묵한다.
3. 계기로 삼을 것이 있으면 `upsert_proposal(kind="contact", notify_stage="new")`. `summary` 에 무엇을 물어볼 만한지 한 가지를 짚는다. 보낼 문장은 쓰지 않는다.

메신저 밖에서 만났을 수 있다. "연락이 끊겼다"가 아니라 "여기서는 한동안 대화가 없었다"로 쓴다. 계기로 삼을 것이 전혀 없으면 억지로 만들지 말고 침묵한다.
