# Mindy backend

English | [한국어](README.ko.md)

Mindy's Python runtime uses four Deep Agents: Human Modeling, Proposal and Decision, Web Monitoring, and Chat Supervisor. They communicate asynchronously through a SQLite event bus. The [architecture diagram](../docs/architecture/mindy-architecture.png) shows the overall flow.

## Run

```bash
uv sync                       # Python 3.13; install dependencies
.venv/bin/python -m pytest -q # Tests without model calls
.venv/bin/python -m mindy.harness.run scenarios/date_course.yaml
```

The repository-root `../.env` supplies `OPEN_API_KEY` and, if tracing is enabled, `LANG_API_KEY`. A scenario writes its report to `data/runs/<name>/report.md` and clears that scenario's output folder when it starts.

## Scenarios

| File | Flow |
| --- | --- |
| `scenarios/date_course.yaml` | Watch for a concert, prepare and revise a plan, then request approval before a mock booking. |
| `scenarios/result_checkin.yaml` | Suggest a check-in after a result; stay silent if the user already reached out. |
| `scenarios/birthday_gift.yaml` | Use viewed stories and a supplied birthday to prepare gift candidates. |
| `scenarios/family_call.yaml`, `family_call_done.yaml` | Check whether the user kept a promise to call, using call records. |
| `scenarios/correction.yaml` | Apply a correction to memory and clean up related proposals and watches. |
| `scenarios/person_growth.yaml` | Check how a person's wiki document changes over time. |

The [scenario guide](scenarios/README.md) describes the inputs and checks. Older scenarios are in `scenarios/archive/`. Run only one instance of a given scenario at a time: simultaneous runs share an output folder.

Scenarios normally provide only external events such as messages, time, announcements, user requests, and approvals. Expected behavior is checked against stored state rather than injected into the agent's output.

## Configuration

| Change | File |
| --- | --- |
| Intervals, limits, notification timing, and waiting periods | `config/mindy.toml` |
| Agent tools, event subscriptions, models, concurrency, and subagents | `config/agents.toml` |
| Message sources, web search, booking, calendar, and notification adapters | `config/adapters.toml` |
| Shared agent principles | `prompts/charter.md` |
| User-facing wording and limits | `prompts/voice.md`, with limits in `config/mindy.toml` under `[voice]` |
| In-session progress messages | `[chat.progress]` in `config/mindy.toml` |
| Source display names and URL templates | `label` and `url_template` in `config/adapters.toml` |
| Agent and subagent responsibilities | `prompts/agents/*.md` and `prompts/subagents/*.md` |
| Event-specific procedures | `skills/<agent>/<name>/SKILL.md`; `{{hints.*}}` values come from `mindy.toml` |

Instructions and skills describe kinds of situations rather than specific validation scenarios.

## Relationship memory

The person document at `memory/people/<id>.md` contains the relationship, the person's circumstances and interests, observations, important dates, recent events, and shared plans. The structure is defined in [wiki-writing](skills/human_modeling/wiki-writing/SKILL.md).

- The three levels of a person draw on McAdams (1995). A recurring disposition requires repeated observations and is recorded more cautiously than a directly stated preference.
- Contact-frequency and initiation counts use recorded interactions, following the idea of measurable tie-strength indicators in Gilbert and Karahalios (2009); `get_person` calculates them rather than asking the model to estimate them.
- Direct statements can be recorded immediately. A single observed behavior remains under observation with its date. After observations on the configured number of different days, `stores/wiki.py` can promote it as an inference. Items still under observation are not used as proposal evidence.

## Code layout

```text
mindy/
  core/      Event bus, runtime, scheduler, collector, and notification policy
  stores/    People, source messages, proposals, watches, checks, and wiki
  agents/    Tools, middleware, response schemas, agent factory, and consumers
  ports/     Interfaces for external components
  adapters/  Mock and optional live adapters
  privacy/   Pseudonymization
  harness/   Virtual clock, scenario runner, and reproduction console
```

To add an agent, define its role in `prompts/agents/` and add its declaration to `config/agents.toml`. Add a tool in `mindy/agents/tools.py`, then list it in the agent declaration.

## User-facing text and evidence

- `prompts/voice.md` contains wording, date, currency, and evidence guidelines. It is attached only to agents marked `user_facing = true` in `config/agents.toml`.
- `mindy/agents/voice.py` checks user-facing proposals, notifications, and replies for rules such as length, internal IDs and terms, and date or currency formatting. The voice guide governs presentation, not what the agent decides.
- The user's name is pseudonymized as `p_me` for the model and substituted for display.
- Tools resolve a proposal's `evidence_refs` into `body.sources`: speaker and time for conversations, or source name, title, URL, and observation time for web material. Configure labels and URL templates in `config/adapters.toml`.

## Run with the iOS app

```bash
.venv/bin/python -m mindy.harness.console 8765
xcrun simctl launch booted com.example.mindy -mindyServer http://127.0.0.1:8765
xcrun simctl launch booted com.example.mocktalk -mockServer http://127.0.0.1:8765 -room jieun
```

The console is at `http://127.0.0.1:8765`. To reproduce lock-screen notifications, allow notifications in the Simulator app and start the console with:

```bash
DEVELOPER_DIR=/Applications/Xcode.app/Contents/Developer MINDY_SIMULATOR_PUSH=1 \
  .venv/bin/python -m mindy.harness.console 8765
```

Only notifications approved by the backend's notification policy are delivered. Tapping one opens the proposal. Lock-screen text hides private details by default; add `MINDY_SIMULATOR_PUSH_SHOW_DETAILS=1` to show the title and body in a demo. This path uses `xcrun simctl push` and supports the Simulator only. Remote notifications on a physical iPhone require APNs registration and a server-side sender, which are not implemented. If notifications were denied, re-enable them in iOS settings.

| Endpoint | Purpose |
| --- | --- |
| `GET /api/app` | Mindy app state, including proposals, evidence, notifications, chat, approvals, bookings, calendar, progress, and names |
| `POST /api/act` | User messages, approvals and rejections, name, clock movement, and published notices |
| `GET /control/state`, `POST /control/message` | MockTalk room state and messages |
| `POST /api/remote`, `GET /api/remote/<app>` | Queue of demo controls consumed by the app |

The `stream` field in `/api/app` contains the reply text received so far. The app shows a typing indicator until text arrives. The server listens only on `127.0.0.1`. Mindy asks for the user's name when connected and no name is known. The mock Calendar and People tabs do not reflect server state.

## Optional: live conversation collection and web search

Mock messages and web data are the defaults. The scenario runner and console use mock adapters even when live adapter environment variables are set. The following path runs separately, with user-selected collection targets; real files and personal configuration are excluded from Git.

1. Use the KakaoTalk connector to save permitted one-to-one chats to `connectors/kakao/home/data/<alias>.jsonl`. Mindy reads saved files by default. Optionally set `refresh_command` to the connector's absolute path to request periodic reads of mapped rooms. The connector's read-only and unread-room guards apply; no messages are sent.
2. Prepare `home/dm/<conversation ID>.json` and `home/stories/<user>/` saved by Instagram Reader and its local receiver. Reader targets conversations and stories the user has already viewed. See the [KakaoTalk connector](../connectors/kakao/README.md) and `../connectors/instagram/reader/`.
3. Run `python -m mindy.live setup` and select sources, storage paths, and people. Give each person an ID beginning with `p_`, then map their rooms and stories. Setup creates `config/adapters.local.toml` without overwriting an existing file. For manual editing, see `config/adapters.local.example.toml`. This personal configuration is excluded from Git.
4. Run `python -m mindy.live serve`. Only registered people and mapped files are collected, using the real clock. The default server is `http://127.0.0.1:8766`. Once the app is installed, connect the Simulator with `xcrun simctl launch booted com.example.mindy -mindyServer http://127.0.0.1:8766`. Live data is stored separately in `data/live`. Real data may be sent to the model and incur API costs.

For Instagram, run `cd ../connectors/instagram && npm run receiver`. Enable developer mode in Chrome's extension manager and load `reader/` as an unpacked extension. Open a signed-in Instagram tab and use Reader to sync. It saves files under `home/dm/` and `home/stories/`; enter the DM's numeric ID and story username in the mapping above. Reader syncs already-viewed chats and stories and may save items locally even if they are not mapped to Mindy. Mindy ingests only configured items. Collection may fail depending on the site and account state.

For Simulator lock-screen notifications in live mode, grant notification permission and start the server with `MINDY_SIMULATOR_PUSH=1 python -m mindy.live serve`. Lock-screen text hides details by default. Physical iPhone notifications require a separate APNs implementation.

Live mode does not use mock web sources, bookings, or calendar. Live web search is used only if configured. Real booking and calendar integrations are not implemented, so the server does not report a successful real booking. The messenger button opens the associated KakaoTalk or Instagram app; it does not open a specific conversation or send a message. Depending on app installation and URL support, the user may need to open it manually. The People tab shows registered people and relationship memory; the real calendar remains disconnected.

When KakaoTalk messages or Instagram DMs do not provide an exact message timestamp, the collector records observation time and marks older collected material accordingly. It tells agents when the original timestamp is unknown and excludes such messages from last-contact and time-range calculations. Stored messages are deduplicated using stable IDs; senders that cannot be identified are skipped. Collection covers only what the connector preserves and currently assumes one-to-one conversations.

The `browser` adapter uses Playwright Chromium to open configured website search pages and read results and articles. It supports URL-template searches and entering a query into a search field. Only configured allowed origins and GET/HEAD requests pass through, in a fresh browser session. Install Chromium with `uv run playwright install chromium` and configure the site's URL and CSS selectors. Login requirements, site changes, and automation restrictions can require further configuration and validation.

Selected real messages and images can be sent to the model and, when enabled, LangSmith tracing. Story-image analysis also sends images to the configured model. Check the collection and tracing settings before using real data.

The live web adapter is read-only. Real ticket-site actions and payment are not implemented. Demo bookings, calendar changes, and browser selections use mock data and playback.
