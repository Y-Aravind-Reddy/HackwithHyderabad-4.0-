# Deal Intel: a deal-intelligence agent with persistent memory

Deal Intel is an AI sales assistant that remembers every call. Before a rep talks to a customer, it recalls what was said about objections, competitors, pricing, and stakeholders across the whole deal cycle, and uses only the relevant history to brief the rep. Memory is stored in [Hindsight](https://hindsight.ai/oss/) (agent memory by Vectorize), so answers improve as the account history grows.

The app ships with three fictional enterprise accounts and a seed script that loads realistic call history, so the difference between "without memory" and "with memory" is visible from the first question.

**Stack:** Python 3.12, FastAPI, `hindsight-client` 1.3.2 (official SDK), Groq (OpenAI-compatible API), plain HTML/CSS/JS frontend, pytest.

**Choice of backend:** FastAPI (Python). The Hindsight SDK is Python, and FastAPI keeps the agent, memory layer, and HTTP routes in one process with one dependency set.

---

## Architecture

```
          Browser (frontend/)
  +-----------------------------------------+
  | Accounts | Chat + mode toggle | Memory  |
  +-----------------------------------------+
                    | JSON over HTTP
                    v
  +-----------------------------------------+
  |  FastAPI  (backend/app/main.py)         |
  |  /api/chat  /api/compare  /health       |
  |  /api/accounts/{id}/memory  /reset      |
  +-----------------------------------------+
        |                              |
        v                              v
  DealAgent (agent.py)          GroqClient (llm.py)
  recall -> answer -> retain    forced tool call
        |                       -> JSON fallback
        |                       -> fallback model
        v
  MemoryStore protocol (memory.py)       <- the only place Hindsight is used
        |
        v
  HindsightMemory --> hindsight_client.Hindsight
        |                  aretain / arecall / alist_memories / adelete_bank
        v
  Hindsight server (self-hosted or Hindsight Cloud)
        one memory bank per account: deal-<account-id>

  Seed: scripts/seed_history.py -> same HindsightMemory.retain (real historical timestamps)
```

### Request flow for one question (with memory)

```
rep question
   |
   |-- 1. RECALL   HindsightMemory.recall(account, question, limit=6)      -> top relevant memories
   |-- 2. PROMPT   system = CRM record + "[M1] (date, topic) ..." history   (only recalled items)
   |-- 3. ANSWER   GroqClient.complete_brief(...)  -> answer, topic, cited memories
   '-- 4. RETAIN   HindsightMemory.retain(account, "Rep note about <account>: <question>",
                       metadata={account_id, account_name, topic, date, source}, timestamp=now)
```

"Without memory" runs steps 2 and 3 with only the CRM record. It does no recall and no retain, so the comparison stays clean.

---

## Where and how Hindsight is used

All Hindsight calls live in one file: [backend/app/memory.py](backend/app/memory.py). Nothing else imports `hindsight_client`.

| Purpose | Call (SDK, async) | File and function |
|---|---|---|
| Retain an exchange | `client.aretain(bank_id, content, metadata, timestamp, tags)` | [backend/app/memory.py](backend/app/memory.py) `HindsightMemory.retain`, called by [backend/app/agent.py](backend/app/agent.py) `DealAgent._retain_exchange` |
| Recall before answering | `client.arecall(bank_id, query, max_tokens, budget)` | [backend/app/memory.py](backend/app/memory.py) `HindsightMemory.recall`, called by [backend/app/agent.py](backend/app/agent.py) `DealAgent.ask` |
| Show retained memories in the UI | `client.alist_memories(bank_id, limit)` | [backend/app/memory.py](backend/app/memory.py) `HindsightMemory.list_memories`, via `GET /api/accounts/{id}/memory` |
| Reset an account | `client.adelete_bank(bank_id)` | [backend/app/memory.py](backend/app/memory.py) `HindsightMemory.reset`, via `POST /api/accounts/{id}/reset` |
| Seed history | `retain` with historical `timestamp` | [scripts/seed_history.py](scripts/seed_history.py) |

- **Bank per account:** `bank_id_for("northwind-freight") == "deal-northwind-freight"`.
- **Metadata on every retain:** `account_id`, `account_name`, `topic` (pricing, objection, competitor, ...), `date`, `source` (`chat` or `seed`). Hindsight returns these on recall and list, and the UI shows them.
- **Connection:** `Hindsight(base_url=HINDSIGHT_BASE_URL, api_key=HINDSIGHT_API_KEY, timeout=HINDSIGHT_TIMEOUT)`. The SDK sends the key as a Bearer token.
- **Failure handling:** SDK errors are wrapped as `MemoryUnavailableError`. A recall outage still answers the question and shows a warning. A 404 on list or reset counts as an empty bank.

### How the agent uses function calling (and falls back)

[backend/app/llm.py](backend/app/llm.py) calls Groq at `https://api.groq.com/openai/v1` with the primary model (`MODEL_NAME`, default `openai/gpt-oss-120b`):

1. Forced tool call `record_brief` (`topic`, `answer`, `memories_used`).
2. If the call is rejected (Groq 400 `tool_use_failed`) or its arguments do not parse, the same model is asked again with plain JSON instructions and the JSON is parsed out of the text.
3. If the text is not JSON, it is kept as a plain-text answer with topic `general`.
4. Timeouts, 429, and 5xx responses are retried once. If the primary model still fails, the call moves to `FALLBACK_MODEL_NAME` (default `qwen/qwen3-32b`).
5. If nothing works, the API returns HTTP 502 with the reason.

---

## Project layout

```
backend/app/
  main.py       FastAPI app, routes, error mapping, serves frontend/
  agent.py      DealAgent: recall -> answer -> retain; compare mode
  memory.py     MemoryStore protocol + HindsightMemory (only Hindsight code)
  llm.py        Groq client, tool-call and JSON fallbacks, model chain
  accounts.py   CRM account profiles (static)
  config.py     Environment-variable settings
frontend/       index.html, styles.css, app.js (no build step)
scripts/
  seed_data.py       Synthetic call history for 3 accounts (dated 2026)
  seed_history.py    Loads the history into Hindsight (--reset to clear first)
tests/            pytest: memory layer, LLM fallbacks, agent logic, API
Dockerfile, render.yaml, DEPLOY.md, DEMO_SCRIPT.md, .env.example
```

---

## Setup

### Prerequisites

- Python 3.10 or newer (3.12 is used in the Docker image)
- A Groq API key: https://console.groq.com
- A Hindsight server, either:
  - **Local:** Docker, using the official image `images.hindsight.ai/hindsight:latest` (API on port 8888), or `pip install hindsight-api` and run `hindsight-api`. Set `HINDSIGHT_API_LLM_PROVIDER=groq` and `HINDSIGHT_API_LLM_API_KEY` to your Groq key so the memory server can extract facts with Groq. Check the Hindsight docs for the current variable names.
  - **Hindsight Cloud:** sign up at https://ui.hindsight.ai and copy the base URL and API key.

### 1. Install

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env               # then edit .env
```

### 2. Configure

Set these in `.env` (or your host's environment settings). Never hard-code them.

| Variable | Required | Default | Purpose |
|---|---|---|---|
| `GROQ_API_KEY` | yes | none | Groq API key |
| `GROQ_BASE_URL` | no | `https://api.groq.com/openai/v1` | OpenAI-compatible endpoint |
| `MODEL_NAME` | no | `openai/gpt-oss-120b` | Primary model |
| `FALLBACK_MODEL_NAME` | no | `qwen/qwen3-32b` | Used if the primary fails |
| `HINDSIGHT_BASE_URL` | yes | `http://localhost:8888` | Hindsight server or Cloud URL |
| `HINDSIGHT_API_KEY` | Cloud only | empty | Bearer key for Hindsight |
| `HINDSIGHT_TIMEOUT` | no | `20` | Seconds per Hindsight call |
| `LLM_TIMEOUT` | no | `45` | Seconds per Groq call |
| `RECALL_LIMIT` | no | `6` | Max memories injected per answer |

### 3. Start Hindsight (local option)

```bash
docker run -p 8888:8888 -p 9999:9999 \
  -e HINDSIGHT_API_LLM_PROVIDER=groq \
  -e HINDSIGHT_API_LLM_API_KEY=$GROQ_API_KEY \
  images.hindsight.ai/hindsight:latest
```

Port 8888 is the API. Port 9999 is the Hindsight control-plane UI, which is useful for inspecting banks during the demo.

### 4. Load the seed history

```bash
python -m scripts.seed_history --reset
```

This retains 18 dated call notes across the three accounts. Each retain is an extraction call on the Hindsight server, so the first run can take a minute or two.

### 5. Run the app

```bash
uvicorn backend.app.main:app --reload --port 8000
```

Open http://localhost:8000. Check the health endpoint at http://localhost:8000/health.

### 6. Run the tests

```bash
pytest -q
```

The tests mock Hindsight and Groq. They need no keys and no network.

---

## How to demo

Open the app with the seed history loaded and "With memory" selected. Ask the same question in "Side by side" mode.

**What to look for:** the "without memory" column answers from the CRM record alone. The "with memory" column cites numbered history items (`[M1]`, `[M2]`), and the right-hand panel shows the recalled memories with their dates and topics. Both columns come from the same model.

The three example interactions are below. Each one lists the seeded facts the memory-backed answer should draw on. These are the facts the seed contains. **They are not recorded output.** Run the demo to see the actual answers.

### Example 1: Northwind, prepare for the CFO

> What should I prepare before my call with Marcus Lee tomorrow?

- **Without memory:** a generic checklist (ROI, pricing, security) with no account specifics.
- **With memory:** should bring up that Marcus objected to per-seat pricing ($560k at list for 310 seats), that he asked for a 3-year TCO comparison and a firm number before budget lock, that the ROI model ($1.1M over 3 years) was sent in June with no reply, and that RouteGrid's $360k quote is the competitor reference.

### Example 2: Helix, a discount request

> Procurement wants another discount. What is our position?

- **Without memory:** a standard "offer a multi-year discount" answer.
- **With memory:** should point to the 25% request in May, the rep's 10% approval limit, the 8% offer plus EU hosting at no charge, and Clarion's on-prem pitch at $150k as the leverage Tomas is using.

### Example 3: Brightline, a go-live slip

> Elena asked whether we can slip go-live. What do I tell her?

- **Without memory:** advice to be flexible and check dependencies.
- **With memory:** should bring up the Nov 1 to Jan 10 freeze, the Oct 31 deadline for all rollout, Sam's request for a 3-store pilot, the September pilot start leaving seven weeks, and the 8% discount ceiling if Elena pushes on price.

**Learning over time:** each with-memory question is stored as a rep note, so the history for that account grows with what reps ask about. The agent's own answers are not stored, because they restate facts already in memory. Run `Reset memory` on an account to return it to the seed history and CRM record only.

**What gets retained:** the rep's question, with the account name and topic in the metadata. The seed history holds the call facts. To add new facts through the app, a rep can type them into the question (for example, "Marcus said the budget is approved for Q2").

---

## Deploy

See [DEPLOY.md](DEPLOY.md) for Render and Railway steps. The app is a single Docker image with a `/health` endpoint. Hindsight needs its own service (the Docker image above) or a Hindsight Cloud account.

## Limitations

- No user authentication. Anyone with the URL can read and reset the demo accounts, so do not deploy with real customer data.
- Accounts are static fictional data in [backend/app/accounts.py](backend/app/accounts.py). Real CRM integration is not included.
- The `qwen/qwen3-32b` fallback ID could not be confirmed in Groq's model list during this build. If Groq rejects it, set `FALLBACK_MODEL_NAME` to a model your Groq account lists (for example from https://console.groq.com/docs/models).
