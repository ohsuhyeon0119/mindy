# Mindy validation scenarios

English | [한국어](README.ko.md)

These scenarios check whether Mindy can help in everyday situations. They supply external events such as messages, calls, stories, time passing, announcements, user requests, and approvals. They do not prescribe agent outputs in the instructions. After a run, checks compare the resulting memory, proposals, notifications, and bookings with expected state. All people, conversations, concerts, restaurants, and products are fictional.

From `backend/`:

```bash
.venv/bin/python -m mindy.harness.run scenarios/date_course.yaml  # data/runs/date_course/report.md
```

## At a glance

| Scenario | Relationship and inputs | What it tests |
| --- | --- | --- |
| `date_course.yaml` | Two people interested in each other; messages, external news, user requests | Watch for a concert, plan the outing, adapt to preferences, and book after approval. |
| `result_checkin.yaml` | Two friends; messages | Suggest a check-in after a result while staying silent for someone already contacted. |
| `birthday_gift.yaml` | An old friend; viewed story images and a user-supplied birthday | Find gift candidates based on the friend's interests. |
| `family_call.yaml`, `family_call_done.yaml` | Mother; messages and call records | Check whether the user kept a promise to call, and stay silent if they did. |
| `correction.yaml` | User correction in chat | Correct memory and clean up related proposals and watches. |
| `person_growth.yaml` | Conversations over time | Check how a person's memory document develops. |

Earlier scenarios are in `archive/`.

## 1. Concert date: `date_course.yaml`

Jieun and the user like each other but are not dating. She says she likes sushi and Japanese food and wants to see Post Malone if he performs in Korea. The user says they should go together.

1. Mindy records the interest and registers a watch for a Korean concert without notifying the user. The watch objective contains no personal details.
2. A Tokyo concert appears; the location does not match, so it is not reported as the desired event.
3. An official announcement appears for a December 26 concert at Goyang Stadium. Mindy proposes the concert and nearby food. It leaves choices requiring Jieun's input as questions and provides restaurant candidates.
4. The user asks why; the app receives evidence cards for the conversation and announcement.
5. The user says they cannot eat raw food. Mindy updates user memory and revises the restaurant candidates to suitable cooked options, without another notification.
6. The user selects a restaurant.
7. The user speaks to Jieun directly. She chooses standing tickets. Mindy reads the conversation, updates the proposal to two standing tickets, and notifies the user that the plan can be handed over. The selected restaurant remains.
8. The user asks Mindy to book. It prepares the mock booking and pauses for approval before confirmation.
9. After approval, it completes the simulated booking, adds it to the simulated calendar, and reports completion.

The nine checks cover memory, watches, proposal contents and versions, candidates, notification counts and stages, and bookings. There must be zero bookings before approval. Concert announcements, restaurant search, and the booking site are mock pages; the agent tools and app browser use the same mock data.

## 2. Check-in after a result: `result_checkin.yaml`

Two friends share events expected the next day: Taeyun's interview result at 3 p.m. and Hyunwoo's exam result at 2 p.m.

1. Mindy records both events and schedules later checks without notifying immediately.
2. The user contacts Hyunwoo and congratulates him, but does not contact Taeyun.
3. After both results are due, Mindy suggests contacting Taeyun and sends one notification. It makes no proposal or notification for Hyunwoo.
4. The user contacts Taeyun directly. Mindy reads the conversation and resolves the proposal without an additional notification.

The checks compare proposal and silence for the two situations and whether the proposal is resolved after contact.

## 3. Birthday gift: `birthday_gift.yaml`

Hyunwoo is a friend from high school. The user enters his birthday, December 20, and a gift budget of up to 50,000 won.

1. Mindy records the birthday and schedules a later check without an immediate notification.
2. Hyunwoo posts three stories. The user views a 10 km run and worn running shoes, but not camping equipment. Mindy reads only the viewed stories. A vision model describes the images.
3. Eight days before the birthday, Mindy proposes several gift candidates that fit the interests and budget and sends one notification.
4. When the user asks how it knew about running, the app displays evidence cards with the stories.
5. The user chooses a candidate.

The checks cover exclusion of the unseen camping story from memory and the proposal, waiting for the scheduled time, and budget compliance.

## 4. Family call: `family_call.yaml`, `family_call_done.yaml`

On Wednesday, the user's mother says they have not spoken recently. The user promises to call over the weekend.

In `family_call`, Mindy records the promise, schedules a later check, suggests a call if no call record exists by the end of the weekend, and resolves the proposal when a call is recorded. In `family_call_done`, the user calls on Saturday, so no later suggestion or notification is made.

The checks ensure Mindy does not infer call contents from metadata and recognizes a promise kept before the scheduled check.

## Additional scenarios

- `correction.yaml`: the user corrects an outdated interest. Memory is updated and related proposals and watches are cleaned up.
- `person_growth.yaml`: a friend's messages arrive on several days over more than a month. Direct statements are recorded first; single observations retain dates. The check examines whether a recurring behavior observed on three different days is promoted as an inference.

## Relation to evaluation criteria

| Criterion | Example |
| --- | --- |
| Practical value | Concert research through mock booking and calendar entry; budget-conscious gift candidates; a forgotten family call. |
| Judgment | Suggesting or remaining silent depending on contact; rejecting an overseas concert mismatch; excluding an unseen story. |
| Task completion | Completing the approved simulated booking and reporting the result. |
| Personalization | Revising restaurant candidates after the user's raw-food preference and using a friend's recent interests for gifts. |
| Control and traceability | Pausing the simulated booking for approval and showing evidence cards. Browser video replays the mock result. |

## Scenario authoring

- Supply external events, not prewritten agent results. `correction.yaml` is an exception that seeds memory and a proposal to start from an existing state.
- Keep scenario-specific details out of instructions, skills, and tool descriptions. Address failures through general principles or tool rules.
- Do not run the same scenario twice simultaneously; runs share an output folder.
