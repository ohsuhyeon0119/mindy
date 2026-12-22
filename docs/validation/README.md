# Mindy validation

English | [한국어](README.ko.md)

We checked whether Mindy suggests actions at useful moments, stays quiet when the user has already acted, and pauses or continues execution according to the user's approval. Validation is divided into scenarios with real model calls, app reproduction, and automated tests without model calls. These methods test different things; their results are not combined into an agent accuracy score.

See [design and validation against the hackathon criteria](criteria.md) for the design choices and evidence for each evaluation area.

## Results at a glance

| Method | Scope | Result | Evidence |
| --- | --- | --- | --- |
| Real-model scenarios | Fictional concert, check-in, birthday gift, and approval-rejection inputs | 20 state checks passed across 4 runs | [Run reports](2026-12-22/README.md), [key-run evaluation](2026-12-22/evaluation.md) |
| iOS Simulator | Separate check-in run through the console and app | 4 checks passed in that run | [Stage state and screenshots](2026-12-22/README.md#ios-simulator-reproduction) |
| Python automated tests | Events, approval, notifications, collection, mock isolation, and related behavior | 56 passed, 0 failed, 0 skipped | [Per-test results](2026-12-22/automated/pytest.junit.xml), [environment](2026-12-22/automated/metadata.json) |
| Instagram connector tests | Reader, HTML export, release compliance, package reproducibility | 4 test groups passed | [Output](2026-12-22/automated/instagram-test.log) |
| Key traces | Action, silence, proposal resolution, gift, approval, and rejection | 6 execution trees archived | [Trace index](2026-12-22/traces/index.json) |

Each real-model scenario above is one archived run from December 22, 2026. The 20 checks are state assertions within those four runs. The people, messages, stories, web content, and bookings are fictional; agent decisions used real model calls.

## Real-model scenarios

| Scenario | Flow checked | Checks | Full run |
| --- | --- | --- | --- |
| Concert plan | Remember an interest, watch for a Korean concert, ignore an overseas mismatch, revise restaurant choices, update from conversation, and book in the mock environment after approval | 9/9 | [Concert](2026-12-22/date_course/report.md) |
| Check-in after a result | Recheck after a result is due, stay silent for a friend already contacted, suggest contacting another, and resolve after contact | 4/4 | [Check-in](2026-12-22/result_checkin/report.md) |
| Birthday gift | Combine a user-entered birthday, interests from viewed stories, and a budget to suggest gifts | 5/5 | [Birthday](2026-12-22/birthday_gift/report.md) |
| Rejected approval | Start from a prepared fictional exhibition proposal, pause for approval, then confirm no booking or calendar entry after rejection | 2/2 | [Rejection](2026-12-22/audit_exhibition_denied/report.md) |

Scenarios supply inputs such as messages, time changes, announcements, user requests, and approvals. The run records agent tool calls, and checks compare resulting state, including memory, proposals, notifications, and bookings, with expected conditions. The rejection test begins with a prepared proposal; it does not validate the entire flow from conversation collection through proposal creation. See the [scenario files and authoring rules](../../backend/scenarios/README.md) and [approval boundary scenarios](../../backend/tests/scenarios/README.md).

In the check-in run, both friends awaited results, but Mindy did not suggest contacting the friend whom the user had already asked and congratulated. In the concert run, restaurant candidates changed after the user said they could not eat raw food. The [key-run evaluation](2026-12-22/evaluation.md) explains the evidence and results for each case.

## Automated tests

On December 22, 2026, Python 3.13.14 and pytest 9.2.0 ran against code at `dd1c580ef0de66b41616777ad1e5020f343aa0ab`. All 56 tests passed without model calls. The browser test used Chromium and a local fixture site. Live-source tests use temporary files, stubbed models, and other test fixtures.

| Test file | Cases | Main checks |
| --- | --- | --- |
| [Booking and approval](../../backend/tests/test_booking_safety.py) | 17 | Reject confirmation without approval, prevent approval after rejection, require reapproval after changes, prevent duplicate booking. |
| [Core events and policy](../../backend/tests/test_core.py) | 12 | Delivery and ordering, retries, deduplication, notification limits, rejection, and recording conflicts between emitted events and final labels. |
| [Live-mode configuration](../../backend/tests/test_live_mode.py) | 9 | Person mappings, rejecting unregistered inputs, and connecting events to app state with stubbed models. |
| [External message ingestion](../../backend/tests/test_external_messages.py) | 6 | Configured file ingestion, deduplication, malformed data, and unconfigured sources. |
| [Mock isolation](../../backend/tests/test_mock_isolation.py) | 5 | Reproduction remains mock-only even when live adapters are configured in the environment. |
| [Simulator notifications](../../backend/tests/test_simulator_notifications.py) | 3 | Lock-screen text, delivery failure, and duplicate stages. |
| [Browser source](../../backend/tests/test_browser_source.py) | 2 | Search and page retrieval on a local site, plus rejection of disallowed origins. |
| [Reproduction console](../../backend/tests/test_console_reproduction.py) | 1 | Console port and mock page configuration. |
| [Preference update](../../backend/tests/test_preference_reassessment.py) | 1 | A changed preference enters the memory-update flow. |

Parameterized cases count separately. The [JUnit report](2026-12-22/automated/pytest.junit.xml) contains each test name and duration; only the machine's hostname attribute was removed for publication. [Metadata](2026-12-22/automated/metadata.json) records the command, source commit, versions, and result. The four Instagram groups cover Reader, HTML export security, release compliance, and package determinism; see the [test code](../../connectors/instagram/tests/) and [output](2026-12-22/automated/instagram-test.log).

Run the automated checks from the repository root with the commands below. They do not call a model. The browser integration test may skip if Chromium is unavailable.

```bash
cd backend
uv sync
.venv/bin/python -m pytest -q
cd ../connectors/instagram
npm test
```

For a new real-model scenario run, follow the [reproduction guide](../../README.md#reproduction). Model API charges apply and results may vary. Rerunning a scenario clears its working output directory, so copy results you want to keep first.
