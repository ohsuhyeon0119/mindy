<div align="center">

# Mindy

An agent that helps you care for the people in your life.

English | [한국어](README.ko.md)

[Overview](#overview) | [Architecture](#architecture) | [Getting started](#getting-started) | [Reproduction](#reproduction) | [Execution records](#execution-records)

</div>

![Mindy notices an interest in conversation, prepares an opportunity, and suggests an action](docs/images/mindy-concept.png)

## Overview

Mindy is a personal agent that helps you remember what matters to people and act on it. It keeps track of details from conversations and stories, watches for relevant news or dates, and suggests what you could do next. You decide what to do and speak to the other person yourself.

<table>
<tr>
<td width="52%">
<p>For example, a friend mentions wanting to see a favorite artist perform. Mindy can remember that interest, monitor for a relevant announcement, and prepare a suggestion with concert details and nearby places to eat.</p>
<p>As the user shares preferences or the conversation moves forward, Mindy updates the proposal. It checks whether the user has already acted and can choose to stay quiet. In the demo, a simulated reservation waits for the user's approval.</p>
<p><em>The screens show a fictional scenario. The current app interface is in Korean.</em></p>
</td>
<td width="48%" align="center"><img src="docs/images/mindy-app-overview.png" alt="Mindy home cards and proposal details" width="440"></td>
</tr>
</table>

Mindy was built by team 지구최강에이전트 for the LangChain Personal Agent Hackathon.

Demo video: <!-- Add YouTube URL here -->

## What Mindy does

- Keeps a relationship wiki with preferences, important events, and plans from conversations and stories the user has allowed it to read.
- Checks new messages, dates, and external updates without waiting for the user to ask.
- Looks up relevant information and explains why it made a suggestion.
- Updates suggestions as conversations or preferences change, avoids duplicates, and waits for approval before taking an external action.

The examples below use fictional people and data. The captured screens and the archived validation runs were produced separately.

| Conversation | Proposal | Evidence | Approval |
| --- | --- | --- | --- |
| ![Conversation](docs/screenshots/conversation.png) | ![Proposal](docs/screenshots/proposal.png) | ![Evidence](docs/screenshots/rationale.png) | ![Approval request](docs/screenshots/approval.png) |

## Architecture

![Mindy architecture: sources and event bus connect agents, relationship memory, and proposals](docs/architecture/mindy-architecture.png)

The diagram's labels are in Korean. Conversations and external updates enter through an event bus. Human Modeling maintains a relationship wiki, and Web Monitoring looks for relevant news. The Proposal Agent checks the available context and decides whether to suggest something, check again later, or wait for news. The Chat Supervisor answers the user and updates proposals on request. Agents can read the wiki, original sources, and existing proposals. Proposed actions appear in the app; reservations wait for the user's approval.

| Component | Implementation |
| --- | --- |
| Agents and orchestration | LangChain Deep Agents and LangGraph, with configured tools, prompts, and subagents |
| Backend | Python, SQLite event bus, relationship wiki, proposal and source stores |
| App | SwiftUI iOS app with a home feed, proposal sessions, and approval requests |
| Reproduction | Scenario runner, virtual clock, mock sources, MockTalk, and MockGram |
| Optional connectors | Read-only KakaoTalk and Instagram collection, plus web search using Playwright |

See the [backend guide](backend/README.md) for agent configuration, tools, data sources, and notification setup. The detailed backend and scenario guides are currently in Korean.

## Getting started

The recommended path uses mock sources. No KakaoTalk or Instagram account is needed. Agent decisions use real model calls, so an OpenAI API key is required, usage is billed, and results can vary between runs. The app, example data, and recorded outputs are currently in Korean.

Requirements: Python 3.13, [uv](https://docs.astral.sh/uv/), and an OpenAI API key. Viewing the iOS app also requires macOS, Xcode, and an iOS Simulator.

```bash
git clone https://github.com/ohsuhyeon0119/mindy.git
cd mindy
```

Create a `.env` file in the repository root:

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
.venv/bin/python -m mindy.harness.run scenarios/result_checkin.yaml
.venv/bin/python -m mindy.harness.run scenarios/birthday_gift.yaml
```

The runner writes its report to `backend/data/runs/<scenario>/report.md`, including inputs, events, tool calls, decisions, and checks. A rerun clears that scenario's output directory, so copy any results you want to keep first. Do not run two instances of the same scenario simultaneously. See the [scenario guide](backend/scenarios/README.md) for inputs and checks.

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
4. Follow the scenario in the console and inspect the home card, session, evidence, and approval screen in Mindy. The [iOS guide](backend/README.md#ios-앱과-함께-돌리기) includes Simulator lock-screen notification setup.

Reloading a scenario clears `backend/data/runs/console`. The demo's reservation and browser playback use mock data; they do not place a real order or payment.

## Execution records

The following runs use fictional inputs and real model calls. The JSON files contain agent inputs and outputs and the tool calls recorded in each LangSmith trace. They are accessible from this public repository without a LangSmith account.

| Case | What happened | Trace |
| --- | --- | --- |
| Check-in | A friend had not been contacted after an interview result, so Mindy proposed checking in. | [JSON](docs/validation/2026-12-22/traces/checkin_proposal.json) |
| Already contacted | The user had already asked and congratulated the friend; Mindy did not duplicate the suggestion. | [JSON](docs/validation/2026-12-22/traces/already_contacted_silence.json) |
| Resolved | A new conversation led Mindy to resolve the existing suggestion. | [JSON](docs/validation/2026-12-22/traces/contact_resolved.json) |
| Birthday gift | Mindy proposed gifts using a birthday and the friend's interests. | [JSON](docs/validation/2026-12-22/traces/birthday_gift.json) |
| Approved booking | After approval, Mindy made a simulated concert reservation and calendar entry. | [JSON](docs/validation/2026-12-22/traces/booking_approved.json) |
| Rejected booking | A rejected exhibition reservation stopped the booking and calendar action. | [JSON](docs/validation/2026-12-22/traces/booking_denied.json) |

[Validation index and scenario reports](docs/validation/2026-12-22/README.md) | [Simulator run and screenshots](docs/validation/2026-12-22/README.md#ios-simulator-재현) | [LangSmith trace index](docs/validation/2026-12-22/traces/index.json)

The original LangSmith URLs require workspace access. The rejection case starts from a prepared proposal and tests the approval boundary; it is not a full end-to-end exhibition scenario. In the archived concert run, all nine checks passed, but two final decision labels disagreed with emitted events. The birthday trace also records one invalid tool call before execution continued. These details remain in the records.

## Optional live sources

Mock reproduction remains isolated from live connector settings. To configure live sources, run `uv run python -m mindy.live setup` from `backend/`, then `uv run python -m mindy.live serve`. See the [live connector setup](backend/README.md#선택-사항-실제-대화-수집과-웹-검색), [KakaoTalk connector](connectors/kakao/README.md), and [Instagram connector](connectors/instagram/README.md).

The KakaoTalk connector was checked against the user's own chat through backend ingestion. Previously saved Instagram DMs and stories were checked through ingestion; fetching new account data was not validated in that run. The Playwright adapter was tested entering a query and reading results on a public website. Live-site behavior depends on the account, site, and configuration. Actual ticket purchase, payment, calendar integration, and real iPhone push notifications are not implemented.

## Repository

```text
backend/       Agents, adapters, configuration, scenarios, and tests
ios/           Mindy, MockTalk, and MockGram iOS projects
connectors/    Optional KakaoTalk and Instagram collectors
docs/          Architecture, screenshots, and archived execution records
```

Real collected data, credentials, video source files, and intermediate media are excluded. Model outputs can vary; the archived checks do not guarantee identical results on every run. In mock mode the Calendar and People tabs are demonstration screens. Live mode shows registered people and relationship memory, but does not connect a real calendar.
