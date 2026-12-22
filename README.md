<div align="center">

# <img src="ios/Mindy/Mindy/Assets.xcassets/MindyIcon.imageset/mindy.png" width="40" height="40" alt=""> Mindy

An agent that helps you care for the people in your life.

English | [한국어](README.ko.md)

[Overview](#overview) | [Architecture](#architecture) | [Tech stack](#tech-stack) | [Getting started](#getting-started) | [Reproduction](#reproduction) | [Evaluation and validation](#evaluation-and-validation) | [Execution records](#execution-records)

</div>

![Mindy notices an interest in conversation, prepares an opportunity, and suggests an action](docs/images/mindy-concept.png)

## Overview

Mindy is a personal agent that finds moments to act in the context of a relationship, and prepares and suggests next steps the user can take themselves.

<table>
<tr>
<td width="52%">
<p>Remembering the small preferences and experiences someone shares, and showing interest at the right moment, can be a way to show that you care. But as everyday conversations accumulate, it is easy to forget their context or miss the moment to act. Mindy was designed to address this problem. Without the user having to ask each time, it looks for opportunities in conversations, the passage of time, and changes in outside information. When needed, it researches and proposes a concrete plan, then acts with the user's permission.</p>
<p>The concert date, check-in, and birthday gift scenarios and their execution records illustrate how Mindy works, what has been implemented, and its limitations.</p>
<p><em>The screens show a fictional scenario. The current app interface is in Korean.</em></p>
</td>
<td width="48%" align="center"><img src="docs/images/mindy-app-overview.png" alt="Mindy home cards and proposal details" width="440"></td>
</tr>
</table>

Mindy was built by team 지구최강에이전트 for the LangChain Personal Agent Hackathon.

## The problem

It is difficult to keep track of every conversation and date, even when you want to remember a loved one's passing interests or important events. And even when you remember, you may still be unsure when to bring something up or what to prepare.

Mindy remembers preferences and important dates from conversations and stories the user has allowed it to read. When relevant news appears or a date approaches, it considers whether it is time to reach out, then finds and suggests the information needed.

| Before Mindy | With Mindy |
| --- | --- |
| Remember what someone mentioned and search for related news yourself. | Mindy remembers the conversation and alerts you when relevant news appears. |
| Work out when to reach out and what to prepare. | Mindy suggests actions based on your history together and prepares options to consider. |
| Rework your plans as the situation changes. | Mindy updates the proposal using your preferences and new conversations. |

## App screens

These app screens use fictional people and data. The execution records below are from separate runs.

| Interest in conversation | Concert proposal | Supporting evidence | Awaiting approval |
| --- | --- | --- | --- |
| ![Conversation about a concert](docs/screenshots/conversation.png) | ![Concert proposal](docs/screenshots/proposal.png) | ![Evidence for the proposal](docs/screenshots/rationale.png) | ![Booking approval request](docs/screenshots/approval.png) |

| Friend's story | Birthday gift proposal | Follow-up after a result |
| --- | --- | --- |
| ![A friend's story viewed by the user](docs/screenshots/story.png) | ![Birthday gift options](docs/screenshots/birthday.png) | ![Check-in proposal](docs/screenshots/checkin.png) |

## Architecture

![Mindy architecture: sources and event bus connect agents, relationship memory, and proposals](docs/architecture/mindy-architecture.png)

The diagram's labels are in Korean. Conversations, stories, outside news, and the passage of time generate events through the collector and scheduler. A SQLite-backed event bus delivers each event to its subscribers. The agents read the relationship wiki, existing proposals, and source material before deciding what to do. New proposals appear as home cards, where the user can inspect the evidence and request changes.

The agents are built with LangChain Deep Agents. The [agent factory](backend/mindy/agents/factory.py) uses `create_deep_agent` to assemble the models, tools, prompts, skills, and memory permissions declared in [agent configuration](backend/config/agents.toml). Agents communicate through the [event bus](backend/mindy/core/bus.py). Event handling and tool implementations are in [consumers.py](backend/mindy/agents/consumers.py) and [tools.py](backend/mindy/agents/tools.py).

| Agent | Responsibility and implementation | Code |
| --- | --- | --- |
| Human Modeling | Reads new conversations and stories to identify preferences, events, and shared plans. It checks the original messages and existing documents before updating the relationship wiki, distinguishing what was said from what is inferred. | [Prompt](backend/prompts/agents/human_modeling.md), [wiki-writing skill](backend/skills/human_modeling/wiki-writing/SKILL.md), [wiki store](backend/mindy/stores/wiki.py) |
| Proposal | Checks relationship memory, messages, user preferences, and existing proposals before deciding whether to suggest an action. It can schedule another check or watch for news when a suggestion is premature. It delegates research to the researcher subagent. | [Prompt](backend/prompts/agents/proposal.md), [decision skills](backend/skills/proposal/), [researcher](backend/prompts/subagents/researcher.md) |
| Web Monitoring | Searches for updates matching a registered watch and checks the source. When it finds a match, it emits an event for the Proposal Agent. | [Prompt](backend/prompts/agents/web_monitoring.md), [source-vetting skill](backend/skills/web_monitoring/source-vetting/SKILL.md) |
| Chat Supervisor | Answers questions about a proposal and provides evidence. It requests memory or proposal updates when the user shares a preference or asks for a change. Execution is delegated to the executor subagent, which pauses before the booking confirmation tool for user approval. | [Prompt](backend/prompts/agents/chat.md), [session skill](backend/skills/chat/session-guide/SKILL.md), [executor](backend/prompts/subagents/executor.md) |

The [wiki store](backend/mindy/stores/wiki.py) holds relationship memory, and the [proposal store](backend/mindy/stores/proposals.py) records proposals and their state. The [collector](backend/mindy/core/collector.py) groups messages and publishes events. The demo performs reservations and calendar registration in the mock environment.

## Tech stack

| Area | Technology |
| --- | --- |
| Agents | LangChain Deep Agents, LangChain, LangGraph, OpenAI models |
| Backend and storage | Python 3.13, SQLite, file-based relationship wiki |
| iOS app | Swift, SwiftUI, Xcode, iOS Simulator |
| Web and collection | Playwright, KakaoTalk and Instagram connectors |
| Reproduction and testing | Virtual clock, mock scenarios, pytest, LangSmith traces |

See the [backend guide](backend/README.md) for configuration and execution details.

## Getting started

Mock reproduction requires no real accounts or personal data. The scenario runner and console use mock sources regardless of live adapter settings. The people, conversations, stories, concerts, restaurants, and bookings are fictional. Agents make real model calls, so API costs apply and results can vary between runs. The app, example data, and recorded outputs are currently in Korean.

Requirements: Python 3.13, [uv](https://docs.astral.sh/uv/), and an OpenAI API key. Viewing the iOS app also requires macOS, Xcode, and an iOS Simulator.

```bash
git clone https://github.com/ohsuhyeon0119/mindy.git
cd mindy
git checkout submission-2026-12-22
```

The submitted commit is pinned by the `submission-2026-12-22` tag. Run `git rev-parse submission-2026-12-22` to see its hash.

Create a `.env` file in the repository root. The names `OPENAI_API_KEY` and `LANGSMITH_API_KEY` are also recognized. Do not share it or commit it to the repository.

```dotenv
OPEN_API_KEY=your_openai_api_key
# Optional, for LangSmith tracing:
LANG_API_KEY=your_langsmith_api_key
```

Install dependencies and run tests without model calls:

```bash
cd backend
uv sync
.venv/bin/python -m pytest -q
```

## Reproduction

### Run a scenario

From `backend/`, run one scenario at a time. Each command calls the model:

```bash
.venv/bin/python -m mindy.harness.run scenarios/date_course.yaml
.venv/bin/python -m mindy.harness.run scenarios/birthday_gift.yaml
.venv/bin/python -m mindy.harness.run scenarios/result_checkin.yaml
.venv/bin/python -m mindy.harness.run tests/scenarios/approval_denied.yaml
```

The runner writes its report to `backend/data/runs/<scenario>/report.md`, including inputs, events, tool calls, decisions, and checks. The rejection scenario writes to the `audit_exhibition_denied` folder. A rerun clears that scenario's output directory, so copy any results you want to keep first. Do not run two instances of the same scenario simultaneously. See the [scenario guide](backend/scenarios/README.md) for inputs and checks.

### Explore the iOS app

1. From `backend/`, start the mock console:

   ```bash
   .venv/bin/python -m mindy.harness.console 8765
   ```

2. Open [localhost:8765](http://127.0.0.1:8765), select a scenario, and load it. Advance one step or to the next check to deliver fictional messages, change the virtual clock, and publish mock updates.
3. Open `ios/Mindy/Mindy.xcodeproj` and `ios/MockTalk/MockTalk.xcodeproj` in Xcode. Build and install both apps on the same iPhone Simulator, then quit them and launch them with the console URL:

   ```bash
   xcrun simctl launch booted com.example.mindy -mindyServer http://127.0.0.1:8765
   xcrun simctl launch booted com.example.mocktalk -mockServer http://127.0.0.1:8765 -room jieun
   ```

   For stories, build `ios/MockGram/MockGram.xcodeproj` and supply the same `-mockServer` argument. Without the server argument, Mindy uses its own mock data instead of the running console.
4. Follow the scenario in the console and inspect the home card, session, evidence, and approval screen in Mindy. The [iOS guide](backend/README.md#run-with-the-ios-app) includes Simulator lock-screen notification setup.

Reloading a scenario clears `backend/data/runs/console`. The demo's reservation and browser playback use mock data; they do not place a real order or payment.

## Evaluation and validation

We examined whether Mindy helps the user care for people, recognizes useful moments, and follows through in line with the user's choices. The following examples show what we considered important for each area.

### Practical value

Mindy's help goes beyond remembering what someone said. It finds related news and prepares options and questions for the user, reducing the work of turning an interest into an action. In the concert run, it found a Korean announcement for an artist the friend wanted to see and suggested concert and restaurant options. In the birthday run, it prepared gifts matching the friend's running interests and the user's budget. In the check-in run, it identified a time to ask about an interview result. [Concert run](docs/validation/2026-12-22/date_course/report.md) | [Birthday run](docs/validation/2026-12-22/birthday_gift/report.md) | [Check-in run](docs/validation/2026-12-22/result_checkin/report.md)

### Judgment

Instead of notifying on every new detail, Mindy checks whether there is a reason to act and whether the user has already acted. In the concert run, it distinguished a Tokyo concert from the watched Korean announcement. In the check-in run, it did not repeat a suggestion for a friend already contacted; for another friend, it made a suggestion and resolved it after reading their subsequent conversation. This helps surface useful opportunities without interrupting the user about completed tasks. [Concert run](docs/validation/2026-12-22/date_course/report.md) | [Check-in run](docs/validation/2026-12-22/result_checkin/report.md)

### Task completion

Deep Agents read memory and source messages, research what is needed, and prepare a proposal. They then use the user's requests and choices to prepare execution and record the outcome. In the concert run, Mindy remembered the interest, checked the announcement, and revised the plan using the user's preference and the friend's reply. After approval, it completed a simulated booking and calendar entry. This connects an opportunity to steps the user can actually carry out. [Concert run](docs/validation/2026-12-22/date_course/report.md) | [Simulator reproduction](docs/validation/2026-12-22/README.md#ios-simulator-reproduction)

### Personalization

The right suggestion depends on the people involved, their preferences, and what they have already discussed. In the concert run, restaurant options changed to cooked food after the user said they could not eat raw food, and the friend's preference for standing tickets was incorporated. In the birthday run, Mindy combined a user-entered birthday and budget with the friend's running stories. Updating the proposal to fit both people makes the prepared options more useful. [Concert run](docs/validation/2026-12-22/date_course/report.md) | [Birthday run](docs/validation/2026-12-22/birthday_gift/report.md)

### Control and traceability

The user decides what to do and speaks to the other person. Mindy shows the booking target and waits for approval before confirmation; the user can also inspect the evidence and tool calls behind a proposal. In the concert run, the simulated booking and calendar entry followed approval. In a separate exhibition run, rejection produced neither. Automated tests also checked that an earlier approval cannot confirm a changed or stopped request. This keeps the decision with the user and makes it possible to inspect what happened afterward. [Approved trace](docs/validation/2026-12-22/traces/booking_approved.json) | [Rejection trace](docs/validation/2026-12-22/traces/booking_denied.json) | [Approval tests](backend/tests/test_booking_safety.py)

Four real-model scenarios passed 20 state checks. Separately, 56 Python tests and four Instagram connector test groups ran without model calls. See [criterion-by-criterion evaluation](docs/validation/criteria.md) for the cases, and the [validation guide](docs/validation/README.md) for per-test results and reproduction instructions.

## Execution records

These runs were performed on December 22, 2026, using fictional inputs and real model calls. The JSON files contain agent inputs and outputs and the tool calls recorded in each LangSmith trace. They are accessible from this public repository without a LangSmith account.

| Case | What happened | Trace |
| --- | --- | --- |
| Check-in | A friend had not been contacted after an interview result, so Mindy proposed checking in. | [JSON](docs/validation/2026-12-22/traces/checkin_proposal.json) · [LangSmith](https://smith.langchain.com/public/e944db65-a74d-4465-b78a-f856aad43c3d/r) |
| Already contacted | The user had already asked and congratulated the friend; Mindy did not duplicate the suggestion. | [JSON](docs/validation/2026-12-22/traces/already_contacted_silence.json) · [LangSmith](https://smith.langchain.com/public/391e74f1-ab20-45ff-acc6-06bd795c68ad/r) |
| Resolved | A new conversation led Mindy to resolve the existing suggestion. | [JSON](docs/validation/2026-12-22/traces/contact_resolved.json) · [LangSmith](https://smith.langchain.com/public/5f9d1dfe-e691-4740-896d-76e212c4c346/r) |
| Birthday gift | Mindy proposed gifts using a birthday and the friend's interests. | [JSON](docs/validation/2026-12-22/traces/birthday_gift.json) · [LangSmith](https://smith.langchain.com/public/83d86452-a839-4fb3-a0b7-edcafa13b485/r) |
| Approved booking | After approval, Mindy made a simulated concert reservation and calendar entry. | [JSON](docs/validation/2026-12-22/traces/booking_approved.json) · [LangSmith](https://smith.langchain.com/public/c4f2d9cc-45b0-4900-b53c-a311b1290731/r) |
| Rejected booking | A rejected exhibition reservation stopped the booking and calendar action. | [JSON](docs/validation/2026-12-22/traces/booking_denied.json) · [LangSmith](https://smith.langchain.com/public/f1c586fa-05ea-492b-93d5-a66ac14ec87f/r) |

[Evaluation of key runs](docs/validation/2026-12-22/evaluation.md) | [Validation index and scenario reports](docs/validation/2026-12-22/README.md) | [Simulator run and screenshots](docs/validation/2026-12-22/README.md#ios-simulator-reproduction) | [LangSmith trace index](docs/validation/2026-12-22/traces/index.json)

The LangSmith links are public share links, and the same traces are archived as JSON in the repository. The rejection case starts from a prepared proposal and tests the approval boundary; it is not a full end-to-end exhibition scenario.

## Optional live sources

Use the mock environment above for hackathon evaluation. With separate setup, Mindy can collect KakaoTalk conversation files, saved Instagram DMs, and stories viewed by the user. It can also read search results and pages from configured websites. Personal data and account settings are excluded from the repository. See [live conversation collection and web search setup](backend/README.md#optional-live-conversation-collection-and-web-search) for configuration and limitations.

Live sources require separate configuration and are not used by the mock console. From `backend/`, run `uv run python -m mindy.live setup` to configure sources and map people, then run `uv run python -m mindy.live serve` and connect the iOS Simulator to `http://127.0.0.1:8766`. The Playwright adapter was tested entering a query and reading results on a public website. Real ticket booking and payment have not been implemented or tested. The KakaoTalk connector was checked against the user's own chat through backend ingestion. Previously saved Instagram DMs and stories were checked through ingestion; fetching new account data was not validated in that run. Other accounts and environments need their own setup and verification.

## Repository

```text
backend/       Agents, adapters, configuration, scenarios, and tests
ios/           Mindy, MockTalk, and MockGram iOS projects
connectors/    Optional KakaoTalk and Instagram collectors
docs/          Architecture, screenshots, archived execution records, the submission report, and the demo video
```

The submission report and demo video are in [docs/submission](docs/submission/). Video editing sources, intermediate media, and personally collected files are excluded.

## Known limitations

- Remote push notifications for a physical iPhone are not implemented. Simulator lock-screen notifications use `simctl push`.
- The Calendar and People tabs in mock reproduction are demonstration screens. Live mode shows registered people and relationship memory in the People tab, but does not connect a real calendar.
