# Test deployment

One container: Paweł's company1 FakeIoT simulation, the backend with the agent API, and the built
frontend, behind a password. The browser sends the password; the server swaps it for the operator
token on `/api` and `/health`, so the token never reaches the browser.

It runs the agent dev app: the team app plus the agent router, the **stand-in** security gateway
and the `conflicting_telemetry` fixture, because `backend/main.py` registers no gateway yet. State
is in memory and a temporary database, so a restart resets the demo.

## Environment variables

| Name | Needed | What |
|---|---|---|
| `DEMO_PASSWORD` | yes | Password for the browser prompt (any username), at least 8 characters |
| `ANTHROPIC_API_KEY` | for investigations | Without it the screens load but every investigation fails |
| `AGENT_DEV_SCENARIO` | no | Fixture to load, default `conflicting_telemetry` |

Set a spending limit on the Anthropic key: anyone with the password can start investigations.

## Render

New > Web Service > connect `Skipper551/WardenAI`. Runtime Docker, Dockerfile path
`deploy/Dockerfile`, build context `.` (repo root). Add the variables above. Render sets `PORT`.

## Railway

New project from the GitHub repo, add the variable `RAILWAY_DOCKERFILE_PATH=deploy/Dockerfile`
and the variables above. Generate a public domain under the service's networking settings.

## Locally

```bash
docker build -f deploy/Dockerfile -t wardenai .
docker run -p 8080:8080 -e DEMO_PASSWORD=change-me-please -e ANTHROPIC_API_KEY=... wardenai
```
