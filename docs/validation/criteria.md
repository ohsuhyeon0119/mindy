# Design and validation against the hackathon criteria

English | [한국어](criteria.ko.md)

Mindy was built to help the user remember what matters to people and reduce the work of preparing a thoughtful response or shared plan. The following sections explain the value and execution evidence for each of the hackathon's five evaluation areas.

## Practical value

Caring for someone can involve remembering what they said, noticing the right moment, and finding what is needed to act. Mindy helps with that preparation. In the concert run, it found a Korean announcement for an artist the friend wanted to see, prepared concert and nearby restaurant options, and suggested what the user could ask the friend. In the check-in run, it identified a time to ask about an interview result.

In the birthday run, Mindy combined a birthday and budget entered by the user with the friend's running stories to prepare gift candidates. The user could consider the evidence and choose an option without starting the search from scratch. [Concert run](2026-12-22/date_course/report.md) | [Check-in run](2026-12-22/result_checkin/report.md) | [Birthday run](2026-12-22/birthday_gift/report.md)

## Judgment

A useful suggestion should not appear simply because new information exists. Mindy checks whether there is something the user can do now and whether they have already acted; it can also revisit an event later or watch for news. In the concert run, it did not report a Tokyo concert because the watch was for a Korean concert, then made a suggestion when a Korean announcement appeared. It remembered the interest and alerted the user when the conditions matched.

In the check-in run, it did not suggest contacting a friend whom the user had already asked and congratulated. It suggested contacting another friend with no later contact recorded, then resolved the existing proposal after the user reached out. These cases show the agent responding to useful opportunities while avoiding interruptions about completed work. [Concert run](2026-12-22/date_course/report.md) | [Check-in run](2026-12-22/result_checkin/report.md) | [Duplicate prevention trace](2026-12-22/traces/already_contacted_silence.json)

## Task completion

Mindy's Deep Agents read relationship memory, source messages, existing proposals, and external material to prepare a plan. The Proposal Agent delegates research to a researcher, while the Chat Supervisor passes execution requests to an executor. When approval is required, execution pauses for the user's decision.

The concert run connected remembering an interest to researching the announcement and restaurants, incorporating the user's preference and the friend's reply, and completing a simulated booking and calendar entry after approval. It shows how an opportunity can become a plan the user can carry forward. A separate iOS Simulator run also checked the check-in proposal and its resolution. [Concert run](2026-12-22/date_course/report.md) | [Approved trace](2026-12-22/traces/booking_approved.json) | [Simulator reproduction](2026-12-22/README.md#ios-simulator-reproduction)

## Personalization

Mindy considers the other person's interests alongside the user's preferences and their shared history. In the concert run, restaurant candidates changed to cooked options after the user said they could not eat raw food. When the friend later expressed a preference for standing tickets, the same proposal was updated.

In the birthday run, Mindy combined a user-entered birthday and gift budget with the friend's running stories viewed by the user. The resulting options reflected the two people's current circumstances and preferences. [Concert run](2026-12-22/date_course/report.md) | [Birthday run](2026-12-22/birthday_gift/report.md) | [Preference update test](../../backend/tests/test_preference_reassessment.py)

## Control and traceability

The user speaks to the other person and decides what to do. Before confirming a booking, Mindy shows the target, quantity, and price and waits for approval. In the concert run, the simulated booking and calendar entry followed approval; in the exhibition rejection run, neither was created. Automated tests also checked that an old approval cannot confirm a request after it has changed or been stopped.

Mindy attaches evidence to a proposal and records inputs, tool calls, approvals, and outcomes. The user can inspect the reason before deciding and see what the agent did afterward. [Approved trace](2026-12-22/traces/booking_approved.json) | [Rejection trace](2026-12-22/traces/booking_denied.json) | [Booking and approval tests](../../backend/tests/test_booking_safety.py) | [Trace index](2026-12-22/traces/index.json)

## Execution records and reproduction

The repository contains real-model concert, check-in, birthday, and approval-rejection runs, as well as a separate iOS Simulator reproduction. It also provides the results and reproduction steps for Python and Instagram connector tests that run without model calls.

[Validation methods and automated tests](README.md) | [Key-run evaluation](2026-12-22/evaluation.md) | [All execution records](2026-12-22/README.md)
