# Advanced synthetic simulation (additive)

Run the existing fixture loader offline, then start FastAPI and run `python -m backend.simulator.live --interval 2 --ticks 60` in a second terminal with the same environment and database. This replays the latest synthetic readings at a new simulated time, preserving relative source staleness and bounded history. It is not a physics model or a recovery simulation. Do not reset fixtures while the live writer is running. Sort telemetry by timestamp, not ID, for charts.

After an integrated agent executes an action, use `python -m backend.execution.verification PROPOSAL_ID` to independently inspect current persisted state. This is not hardware verification or a security certification. The verifier returns not_executed, verified or failed. No new mutation endpoints or changes to teammates' adapters are introduced. To expose verification in the existing authenticated API, coordinate with the security owner; never expose tenant-private audit records publicly.

Run `python -m pytest backend/tests -v`. Existing tests use a gateway stub, not Claude or the official e2e tool. Actual agent/gateway wiring and tenant authentication/isolation remain pending.
