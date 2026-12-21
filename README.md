<div align="center">

# <img src="ios/Mindy/Mindy/Assets.xcassets/MindyIcon.imageset/mindy.png" width="40" height="40" alt=""> Mindy

An agent that helps you care for the people in your life.

English | [한국어](README.ko.md)

[Overview](#overview) | [Architecture](#architecture) | [Tech stack](#tech-stack) | [Getting started](#getting-started) | [Reproduction](#reproduction) | [Execution records](#execution-records)

</div>

![Mindy notices an interest in conversation, prepares an opportunity, and suggests an action](docs/images/mindy-concept.png)

## Overview

Mindy is a personal agent that helps you remember what matters to people and act on it. It keeps track of details from conversations and stories, watches for relevant news or dates, and suggests what you could do next. You decide what to do and speak to the other person yourself.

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

See the [backend guide](backend/README.md) for configuration and execution details. The detailed backend and scenario guides are currently in Korean.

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

The original LangSmith URLs require workspace access. The rejection case starts from a prepared proposal and tests the approval boundary; it is not a full end-to-end exhibition scenario.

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

Real collected data, credentials, video source files, and intermediate media are excluded.

## Known limitations

- Model decisions can vary for the same input, and one successful scenario run does not guarantee repeated success.
- Remote push notifications for a physical iPhone are not implemented. Simulator lock-screen notifications use `simctl push`.
- The Calendar and People tabs in mock reproduction are demonstration screens. Live mode shows registered people and relationship memory in the People tab, but does not connect a real calendar.
