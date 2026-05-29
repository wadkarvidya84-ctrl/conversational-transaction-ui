# A2UI + AG-UI Declarative Flight Demo

This repo is a concrete agentic UI project, not a comparison lab.

It demonstrates one complete transactional flow:

1. A user asks for flights in natural language.
2. The backend streams agent activity over AG-UI.
3. The backend also streams declarative A2UI surfaces for loading, results, booking, and confirmation.
4. The React frontend hosts the A2UI renderer and forwards UI actions back into the workflow.
5. The transaction ends with a synthetic booking hold.

The domain is intentionally synthetic so the UI contract and runtime behavior stay deterministic, while the integration pattern stays realistic.

## Stack

- Google ADK for LLM orchestration and tool calls
- FastAPI SSE for the AG-UI-compatible app boundary
- AG-UI for transport, lifecycle events, and state streaming
- A2UI `v0.9` for declarative UI payloads
- Pydantic for validating domain data before UI generation
- Redis for server-side session data
- FastAPI for the backend server
- React for the frontend host

## Quick Setup

Run the setup script from the project root:

```bash
./setup.sh
```

The script creates local `.env` files only if they are missing, installs backend
and frontend dependencies, and starts Redis when Docker Compose is available.
It keeps local runnable folders such as `.venv`, `node_modules`, and build output
on your machine. Those files are ignored by git.

After setup, start the two app processes:

```bash
make backend
make frontend
```

Use this when you want to install dependencies without starting Redis:

```bash
SKIP_REDIS=1 ./setup.sh
```

## What To Demonstrate

The current frontend is designed to support an article or demo about how A2UI works with AG-UI:

- AG-UI carries the run state, tool activity, text, and custom events.
- A2UI carries the renderable UI contract.
- The frontend mostly hosts and relays rather than hand-building each screen.

The clearest demo path is:

1. Run an economy or business search prompt.
2. Show the AG-UI event stream updating through loading and recommendation phases.
3. Show the A2UI surface switching from loading to results.
4. Select a fare in the surface.
5. Complete the traveler form and submit the booking from the surface.
6. End on the confirmation surface and the returned hold code.

## Key Files

### Backend

- `backend/app/main.py`
  Main AG-UI app and FastAPI routes.
- `backend/app/a2ui.py`
  Deterministic A2UI surface builders. These functions map validated Pydantic
  view models into renderable component trees.
- `backend/app/a2ui_models.py`
  Pydantic view models used by the A2UI builders.
- `backend/app/models.py`
  Domain and state models used at the backend contract boundary.
- `backend/app/skills/flight_booking_skill.py`
  Transaction orchestration: parse intent, call domain tools, validate with
  Pydantic, cache bulky objects, and return AG-UI/A2UI payloads.
- `backend/app/prompts.py`
  Prompt policy for concise, UI-aware agent behavior.
- `backend/app/services/flight_service.py`
  Synthetic inventory and booking hold logic.
- `backend/app/mock_data/flight_offers.json`
  Editable synthetic inventory fixture.
- `backend/app/settings.py`
  Runtime configuration and live-model fallback behavior.

### Frontend

- `frontend/src/App.tsx`
  Project shell and top-level framing for the concrete demo.
- `frontend/src/components/AgentDemoWorkspace.tsx`
  Live workspace with prompt deck, event view, A2UI surface, and explanatory panels.
- `frontend/src/components/FlightSurface.tsx`
  A2UI message processing and renderer mount.
- `frontend/src/lib/agui.ts`
  Minimal AG-UI SSE client.

## Backend Setup

```bash
docker compose up -d redis
cd backend
python -m venv .venv
source .venv/bin/activate
pip install -e .
uvicorn app.main:app --reload --port 8000
```

Environment is read from `backend/.env` by default. The checked-in template is `backend/.env.example`.

```bash
LLM_PROVIDER=google
ADK_MODEL=gemini-2.5-flash
GOOGLE_API_KEY=
OPENAI_API_KEY=
ALLOW_FALLBACK_MODEL=true
LLM_EVAL_MODE=a2ui-transactional
SEARCH_PHASE_DELAY_MS=700
REDIS_URL=redis://localhost:6379/0
REDIS_TTL_SECONDS=3600
```

`GOOGLE_API_KEY` is optional for local deterministic testing. `LLM_PROVIDER` can be `google`, `openai`, or `local`.

For OpenAI through ADK's LiteLLM connector:

```bash
LLM_PROVIDER=openai
ADK_MODEL=openai/gpt-4o
OPENAI_API_KEY=...
```

For a local Gemma model through Ollama:

```bash
LLM_PROVIDER=local
ADK_MODEL=ollama_chat/gemma3:4b
```

Start Ollama separately and make sure the model is pulled before starting the backend. If you want a real model evaluation, set the relevant provider/key in `backend/.env` and use `ALLOW_FALLBACK_MODEL=false` so the app cannot silently downgrade to the scripted router.

## Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

The frontend expects `http://localhost:8000` by default.

## Runtime Modes

- `live_llm`: uses the configured Google ADK agent and tool path.
- `deterministic_fallback`: uses the local scripted model so the full transaction remains testable without external model access.

The runtime strip in the UI shows the current mode, selected model, and evaluation mode.

## Redis Cache

The backend uses Redis for bulky per-session workflow data such as full search results, quotes, and holds. Compact AG-UI/ADK state only carries IDs and routing fields.

This makes the article flow easier to explain:

```text
AG-UI STATE_SNAPSHOT:
  conversation_stage, latest_intent, latest_result_ids, selected_offer_id

Redis:
  latest_results, latest_quote, latest_hold
```

Start Redis locally:

```bash
docker compose up -d redis
```

Inspect data after a search:

```bash
docker exec declarative-ui-redis redis-cli keys 'flight-session:*'
docker exec declarative-ui-redis redis-cli get flight-session:flight-demo-thread
```

The backend also exposes readable debug endpoints:

```bash
curl http://localhost:8000/runtime/cache/flight-demo-thread/summary
curl http://localhost:8000/runtime/cache/flight-demo-thread
```

With `DEBUG_LOGGING=true`, the backend logs Redis reads and writes:

```text
cache.connected {"backend":"redis",...}
cache.write {"backend":"redis","key":"flight-session:flight-demo-thread","fields":["latest_results"],...}
cache.read {"backend":"redis","hit":true,...}
```

## How The Integration Works

### AG-UI

The backend AG-UI route streams:

- run lifecycle events
- tool call start and result events
- state snapshots
- custom `a2ui.messages` events

### A2UI

The backend surface builders author the UI as declarative messages. The frontend does not translate raw flight JSON into a hand-coded booking flow.

### Frontend Host

The React client:

1. posts one AG-UI request
2. watches the SSE stream
3. extracts `a2ui.messages`
4. calls `processMessages(...)`
5. renders the current `surfaceId`
6. forwards A2UI actions back into the next agent turn

## Notes

- A2UI is now wired to the `v0.9` message schema and React renderer.
- The LLM is optional orchestration. Deterministic routing keeps the demo usable
  without API keys.
- Generated folders such as `node_modules`, `.venv`, `__pycache__`, build info,
  and local `.env` files are intentionally ignored. Recreate them with the setup
  commands above instead of committing them.
