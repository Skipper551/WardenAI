# WardenAI frontend

One operations screen: live device status, agent chat, streaming tool calls, the agent's
explanations and gateway decisions, approval, before/after device security state and security tests.

React + TypeScript + Vite, Tailwind, lucide-react, Recharts.

## Run

Start the backend (from the repo root), with `WARDEN_OPERATOR_TOKEN` set in your shell or in the repo-root `.env`:

```bash
AGENT_DEV_SCENARIO=conflicting_telemetry python -m uvicorn backend.agent.dev.app:app --port 8000
```

Then:

```bash
cd frontend && npm install && npm run dev
```

The Vite dev server proxies `/api` and `/health` to `http://localhost:8000` (override with
`WARDEN_API_URL`) and adds `Authorization: Bearer $WARDEN_OPERATOR_TOKEN` there. The token is read
from the process environment or the repo-root `.env` without a `VITE_` prefix, so it never reaches
the browser bundle. Investigations need `ANTHROPIC_API_KEY` on the backend.

Without a backend: `VITE_USE_MOCKS=true npm run dev`. The fixtures in `src/fixtures` were captured
from the backend's own endpoints; the agent session was recorded through the real workflow,
stand-in gateway and executor with scripted Claude responses, so its wording is sample text.

## Layout

- `src/pages/Overview.tsx` (`#/`): facility status on one screen: health lanes, open incidents, latest gateway decisions, every device's reading
- `src/pages/Operations.tsx` (`#/operations`): one incident on one screen. Left: the device it is about, with controller vs room sensor and tabs for explanations, untrusted content, verification and security tests. Centre: the conversation with the agent (tool calls and replies stream in, input fixed at the bottom). Right: the agent's decision with Approve / Reject pinned at the bottom, and the before/after table
- On screens 1024 px and wider both pages fill the window exactly; new content scrolls inside its panel or flags a tab, so nothing moves. Narrower screens stack the panels
- `src/components/`: panels (AgentChat, InvestigationLog, IncidentPanel, GatewayVerdict, BeforeAfter, SecurityEvidence, ...)
- `src/services/api.ts`: all backend calls and the mock switch; `src/services/agentStream.ts`: fetch-based SSE reader
- `src/hooks/useAgentSession.ts`: folds the agent event stream into screen state
- `src/types/`: shapes from `backend/models.py` and `backend/agent/schemas.py`
