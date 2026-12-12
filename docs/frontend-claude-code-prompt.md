Build the WardenAI frontend in ./frontend for a hackathon (Ho Ho Hack, hand-in 19:30 today).

frontend/ does not exist yet: scaffold it with Vite (React + TypeScript template) and build the app there, in React. Only create or change files under frontend/.

DESIGN REFERENCE
The target look is in docs/design-reference/: overview.html, incidents.html, incident-detail.html and security-lab.html. They are static HTML exports of the agreed design (open them in a browser or read the markup). Treat them as the visual spec only: rebuild every screen as React components with Tailwind; do not paste their markup or inline styles into the app. The values in them (readings, incidents, times) are illustrative sample data, not real results.

PRODUCT AND API CONTRACT
WardenAI is a Claude-powered security operator over a simulated building management system with six systems (ventilation, lighting, cooling, security doors, elevators, Wi-Fi). Product spec and API: https://github.com/Skipper551/WardenAI (README.md, backend/main.py, backend/models.py, backend/execution/INTEGRATION.md). You are running inside that repo: read those files first; if anything below conflicts with them, the code wins and you tell me. Work on the branch feature/frontend. Do not change anything outside frontend/.

STACK (team decision): React + TypeScript + Vite (already scaffolded), Tailwind, lucide-react icons, Recharts. Install those; no other UI libraries.

BACKEND
- Run it yourself in this environment to test against real data: python3 -m venv .venv, pip install -r backend/requirements.txt, export WARDEN_OPERATOR_TOKEN to a throwaway test value (never commit it), then
  AGENT_DEV_SCENARIO=conflicting_telemetry python -m uvicorn backend.agent.dev.app:app --port 8000
  That dev server mounts Hubert's agent API with a stand-in gateway and loads the demo scenario. Investigations need ANTHROPIC_API_KEY; if it is not set, test the agent panels with fixtures and say so. On a teammate's machine the token and key come from the repo-root .env, which is gitignored.
- Read endpoints (no auth): GET /health {status, environment, writes_enabled}; /api/devices; /api/telemetry?device_id=; /api/dependencies {nodes, edges}; /api/incidents; /api/audit; /api/reports; /api/metrics; /api/device-security; /api/network-events?device_id=; /api/maintenance?device_id=; /api/configuration-history?device_id=; /api/policies?device_id=
- Device: {id, facility_id, type, name, status, telemetry, dependencies, version}. Telemetry: {id, device_id, source_id, metric, value, unit, timestamp}; controller vs independent readings differ by source_id (<device>-controller, <device>-independent). Every device depends on wifi-01.
- Audit entries: id, proposal_id, action, device_id, decision, rule_ids, reason, timestamp, before, after, outcome. Use before/after for the Before / after table.

AGENT SESSIONS API (backend/agent/api.py, documented in README.md "Agent HTTP API"). This drives the whole Incident detail screen. All need Authorization: Bearer <WARDEN_OPERATOR_TOKEN>; 401 without it, 503 if agent or gateway are not registered.
- POST /api/agent/sessions {message?, authorised_actions[]} -> 202 {session_id, events_url, status_url}. "Run investigation" calls this.
- POST /api/agent/sessions/{id}/messages {message} -> 202 (409 while a step runs). Follow-up chat.
- POST /api/agent/sessions/{id}/approvals {proposal_id} -> 202 (409 if not pending). "Approve this action" calls this with the proposal_id from a submission event.
- GET /api/agent/sessions/{id} -> snapshot {busy, report, outcome, escalated, submissions, pending_approvals, final_text, metrics}.
- GET /api/agent/sessions/{id}/events -> server-sent events, replayed from the start then live (?after=N or Last-Event-ID to resume). Each event has seq and type:
  step_started / step_finished; triage; thinking_delta, text_delta, thinking, text; tool_call and tool_result (name, input / content, is_error, latency_ms); proposal (dry run: record.status accepted, needs_approval, rejected or blocked_by_planner, record.decision); submission (proposal_id, action, device_id, decision, status executed, pending, blocked or replan); report (title, summary, classification, hypotheses with assessment best_explanation, plausible, unlikely or ruled_out plus supporting_evidence and contradicting_evidence, uncertainty, suspicious_content, business_impact, recommendations); follow_up, outcome (verdict resolved, not_resolved or cannot_tell, operator_message), escalation; done (metrics).
- Read the exact field names in backend/agent/schemas.py and backend/agent/api.py before writing types; do not guess.
- Consume the stream with fetch() and a ReadableStream parser (not EventSource), so the Authorization header goes through the proxy and the token never appears in a URL.
- POST /api/agent and POST /api/approve still exist; prefer the sessions API.

SECURITY RULES
- Never put the operator token in browser code. Use the Vite dev server proxy for /api and /health to http://localhost:8000 and add the Authorization header in the proxy, reading WARDEN_OPERATOR_TOKEN from process.env or, via loadEnv, from the repo-root .env (no VITE_ prefix, so it never reaches the bundle). Make sure the proxy does not buffer the event stream.
- authorised_actions come only from checkboxes the operator ticks.
- Render all backend text as plain text. Never dangerouslySetInnerHTML.
- No reset, scenario-loading or safeguard on/off controls in the UI.
- No hardcoded security results. Numbers come from the backend or recorded runs; otherwise show an honest empty state.

DESIGN TOKENS (Tailwind theme names, then use names, not hex)
ground #F3F1EC, panel #FFFFFF, ink #1C1C1A, ink-2 #55534D, ink-3 #6B6860, hairline #E4E0D6, divider #EEEBE4, alert #E8590C, alert-text #9A3412, alert-tint #F9E1CF, alert-outline #F0B48A, ok #2B7A3D, ok-live #4CB06A, header #1C1C1A (text #FFFFFF, muted #B9B5AA, divider #3A3936), chart grid #DCD8CE, normal lane #C9C5BA, independent sensor line #C2410C dashed. Fonts: Nunito (headings 600, body 400) and DM Mono (numbers, IDs, times) from Google Fonts. Radius: panels 12px, buttons and inputs 8px, badges pill, lamps round. Sentence case, no letter-spacing.

COMPONENTS (frontend/src/components)
BuildingTwin, DeviceCard, TelemetryChart, AgentChat, IncidentPanel, DependencyGraph, SecurityEvidence, Panel, StatusLamp, VerdictBadge (ALLOW, BLOCK, REPLAN, REQUIRE_APPROVAL), NumberRail, ApproveButton. Pages in src/pages, data access in src/services/api.ts (plus src/services/agentStream.ts for the event stream) with a VITE_USE_MOCKS switch whose fixtures match the backend shapes exactly, types in src/types/.

SCREENS: match the four reference files. Notes:
- Overview health chart: there is no history endpoint. Build it from incident and audit timestamps plus current state; never invent history. A system needs attention when controller and independent readings differ by more than 1.0 degree C, or status is not operational.
- Incident detail, live from one agent session: progress strip from step and submission events; Investigation log from tool_call / tool_result (show tool name, input, short result, latency) with the streamed thinking/text in a collapsible panel; Competing explanations from report.hypotheses (assessment as text, evidence ids for and against, no confidence percentages); Gateway verdict card from proposal and submission events (alternative_to and expected_impact if present); approval via the approvals endpoint; then follow_up and outcome (show verdict and operator_message); escalation shown as a clear banner. Physical Truth Engine chart, evidence, dependencies and Before / after come from the read endpoints and /api/audit.
- Suspicious content from report.suspicious_content: show it quoted, plain text, labelled untrusted.
- Security Lab: only from /api/metrics; empty state "No recorded runs yet".

E2E TESTABILITY
Exact button text "Run investigation", "Approve this action", "Reject". Status always as visible text, not colour alone. data-testid on device tiles, verdict badge, approve and reject buttons, before/after table, incident rows and action checkboxes. Loading, error (plain words plus status, e.g. "Agent not connected yet (503)") and empty states on every panel.

FINISH
Run npm install, npm run build and npm run lint and fix every error. Commit in small steps on feature/frontend, push it, and open a draft pull request to main. End with a short list of files created and anything from the reference you could not build.
