# Execution records: December 22, 2026

English | [한국어](README.ko.md)

These records use the submission code and fictional people, conversations, stories, outside data, and bookings. Agents made real model calls. The report screenshots and these records are from separate runs. See the [evaluation of key runs](evaluation.md) for what the agent did in each case.

| Run | What was checked | Result | Full report |
| --- | --- | --- | --- |
| Concert plan | Proposal after external news, preference and conversation updates, simulated booking after approval | 9/9 expected checks | [Concert](date_course/report.md) |
| Check-in after a result | Timing, silence after prior contact, resolving the proposal | 4/4 expected checks | [Check-in](result_checkin/report.md) |
| Birthday gift | Gift proposals using a supplied birthday and interests from stories and conversation | 5/5 expected checks | [Birthday](birthday_gift/report.md) |
| Rejected approval | No external action after rejecting a prepared exhibition proposal | 2/2 expected checks | [Rejection](audit_exhibition_denied/report.md) |

The rejection is a partial test starting with a prepared proposal. Details remain in the original reports and are discussed in the evaluation.

## Key traces

Each JSON is a LangSmith execution tree with nested tool calls. Inputs, tool calls, responses, and errors are retained; only the user's local project path was replaced with `<project>/`. [The index](traces/index.json) includes original LangSmith URLs and run IDs. Those URLs require workspace access.

| Case | Trace | Full run |
| --- | --- | --- |
| Check-in proposal | [checkin_proposal.json](traces/checkin_proposal.json) | [Check-in](result_checkin/report.md) |
| Silence after prior contact | [already_contacted_silence.json](traces/already_contacted_silence.json) | [Check-in](result_checkin/report.md) |
| Resolution after contact | [contact_resolved.json](traces/contact_resolved.json) | [Check-in](result_checkin/report.md) |
| Birthday gift | [birthday_gift.json](traces/birthday_gift.json) | [Birthday](birthday_gift/report.md) |
| Approved mock booking | [booking_approved.json](traces/booking_approved.json) | [Concert](date_course/report.md) |
| Rejected approval | [booking_denied.json](traces/booking_denied.json) | [Rejection](audit_exhibition_denied/report.md) |

Each run folder's `mindy.db`, `world.json`, `outbox.jsonl`, and `memory/` preserve its fictional state. A new run may differ; the archived folder is separate from the backend's working output folder.

## iOS Simulator reproduction

The check-in scenario was also executed separately with an iOS Simulator and the reproduction console. Scenario steps supplied user input and conversation while virtual time advanced; all four expected checks passed. The screenshots, stage JSON, and final database in `simulator_checkin` belong to this Simulator run, not the CLI runs or LangSmith traces above.

| Before a proposal | Check-in proposal | After contact |
| --- | --- | --- |
| ![Home before proposal](simulator_checkin/01_initial.png) | ![Check-in home card](simulator_checkin/02_proposal.png) | ![Home after resolution](simulator_checkin/04_resolved.png) |

Stage results: [before proposal](simulator_checkin/01_initial.json), [proposal](simulator_checkin/02_proposal.json), [duplicate prevention](simulator_checkin/03_no_duplicate.json), [resolved](simulator_checkin/04_resolved.json). Original reports and trace content remain in Korean.
