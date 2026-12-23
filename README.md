# Dellivery NDR Rescue

An agent that contacts customers after a failed delivery, fixes the problem in chat, and writes the result back to Dellivery's transport system (TMS).

Built for the India AI Open, Round 2 (Forward Deployed Engineer). See the [discovery note](docs/discovery.md) for the problem, scope and decisions.

## Feature status

| Feature | Status |
|---|---|
| M1 Discovery note | Done |
| M2 TMS client: retries, rate limit, pagination, idempotent writes | Done |
| M3 Conversation agent | Not started |
| M4 Write-back and timeline | Client methods only |
| M5 Ops console | Not started |
| M6 Safety | TMS client logs contain no customer data. The rest is not started |

## Setup

Needs Python 3.11.

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r backend/requirements-dev.txt
cp .env.example .env             # then add your TMS sandbox key
```

## Tests

```bash
cd backend
pytest                           # offline, uses a fake TMS
```

The live tests call the real sandbox and take about a minute. They need `TMS_API_KEY` in the environment:

```bash
set -a; source ../.env; set +a   # bash or Git Bash
pytest -m live
```

One of them drops the response to a successful booking, then checks the TMS recorded it only once.

## AI usage log

| Date | Tool | What it did | What I did |
|---|---|---|---|
| 23 Dec 2026 | Claude Code (Claude Opus 5.6) | Analysed the pilot pack, tested the sandbox, and wrote the TMS client, tests, discovery note and this README | Chose the stack, LLM provider, hosting, agent design, reminder timing and pacing |
