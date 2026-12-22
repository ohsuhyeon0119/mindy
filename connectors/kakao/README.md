# KakaoTalk connector: read-only

English | [한국어](README.ko.md)

This experimental personal connector lets Mindy read messages from the macOS KakaoTalk app. It wraps the open-source [agent-kakao](https://github.com/seunggabi/agent-kakao) project and restricts sending, editing, deleting, leaving rooms, and changing settings. The unread-room guard is intended to prevent the connector from marking unread conversations as read.

The submission's default reproduction path uses mock messages. This optional connector interacts with a personal account; automation may be restricted by the service's terms.

## How it reads

It reads the visible app through the macOS Accessibility API. Reading a closed room can mark messages as read, so a live screen read requires `--live` and room-opening reads must pass the unread guard. The user's own chat has no other recipient.

## Read-only controls

| Layer | Mechanism | Effect |
| --- | --- | --- |
| 1 | Command allowlist in `kakao_connector.py` | Rejects write commands. |
| 2 | `home/config.json`: `send_enabled=false`, `safe_mode=strict`, `send_any=false` | Rejects sending paths; the agent cannot lower safe mode. |
| 3 | Pinned upstream commit, separate virtual environment, no self-update | Keeps the connector installation tied to the selected version. |
| 4 | Unread guard on `OPENING_READS` commands | Checks `unread --folder 안읽음` before opening a room. Unread rooms are refused and an unavailable unread list fails closed. Already-open rooms and the user's own chat are exceptions. |

Run `./kakao verify` to check these controls without sending a message. The unread guard's unread, read, and unavailable cases are simulated in that check.

## Install

```bash
./setup.sh  # Fetch the pinned commit, install in a venv, lock settings, and verify
```

Requirements: macOS, Python 3.13 (uv recommended), the signed-in KakaoTalk Mac app, and Accessibility permission for the terminal.

## Usage

```bash
./kakao verify                    # Verify the configured controls
./kakao status                    # Platform, settings, and open window
./kakao doctor                    # Diagnostics
./kakao folders                   # List room folders without opening a room
./kakao allow-room me "<title>"    # Manually allow a room for read-only access
./kakao read me --live            # Read the allowed room
./kakao search "query"             # Search saved logs without accessing KakaoTalk
```

Run `./kakao help` for allowed commands. Write commands are blocked.

## Local files

- `home/config.json`: locked settings.
- `home/data/`: collected private message logs, excluded from Git.
- `vendor/` and `.venv/`: third-party source and virtual environment, excluded from Git.

The repository includes the wrapper, configuration template, and scripts, not collected conversations.

## Mindy integration

The connector passes collected data to the backend with `source=kakao`, coverage, `observed_at`, and `consent_scope`. A screen read may cover only part of a conversation. The backend can process this through the same event contract as mock and file-based sources. See the [live setup guide](../../backend/README.md#optional-live-conversation-collection-and-web-search).
