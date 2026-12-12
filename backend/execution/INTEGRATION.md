# Part 3 integration contract (synthetic demo)

Register adapters from trusted server startup code with `backend.execution.integration.configure(agent=..., gateway=...)`.

- `agent(message: str) -> iterable[ActionProposal | dict]` uses Claude and read-only tools. Do not expose write tools or the operator token to Claude.
- `gateway(proposal: ActionProposal, context: dict) -> GatewayDecision | dict` must independently validate provenance, privacy, permissions, and operational safety. Context includes actor, facility_id, proposal_id, approved, authorised_actions, device, devices, policy. The returned proposal_id must match. This synchronous contract is provisional; agree with Persons 1 and 3. No adapter is registered by default.
- The backend adds a fixed action allowlist, explicit user action scope, and approval revalidation. Parameters are currently empty only. The approval is bound to the exact pending action, actor, device version and five-minute expiry. Evidence and arbitrary text are not persisted in proposals; extend with validated evidence references if needed.
- Set `WARDEN_OPERATOR_TOKEN` locally to a random secret, never commit it. The write API expects `Authorization: Bearer <token>`. This is a single synthetic operator, not production authentication or tenant isolation. Read APIs expose synthetic facility data only. Do not deploy publicly.
- POST /api/agent: `{ "message": "Investigate cooling", "authorised_actions": ["create_incident", "restrict_remote_access"] }`. The UI must derive the action scope from an explicit operator selection, not Claude. Returns `proposals` with decision/status/proposal_id/outcome.
- POST /api/approve: `{ "proposal_id": "..." }` with the same operator token, only following a user confirmation in the UI. GET /api/device-security exposes simulated administrative configuration state. GET /api/audit and /api/configuration-history expose recorded outcomes.
- Actions operate on SQLite only. No physical control, network scanning, actual messaging, or external publishing. Report publication is a simulated dashboard record. No safety claims for real devices.
- Load a fixture before testing policies: `python -m backend.simulator.load conflicting_telemetry --confirm-reset` (stop server first).
- Unit tests use a test-only gateway stub. This is not a substitute for official e2e tests or the real gateway. The executor has additional mandatory guardrails; coordinate ablation tests with Person 3 so each intended safeguard can be isolated in a test-only process. No HTTP ablation switch is provided.
