"""Password-protected test deployment: frontend, backend and agent API in one process.

Every request needs HTTP Basic auth with DEMO_PASSWORD (any username). For /api and /health the
browser's Basic credentials are swapped for the operator bearer token here, on the server, so the
token never reaches the browser. Everything else is the built frontend.

Uses the agent dev app (backend.agent.dev.app): the team app plus the agent router, the STAND-IN
security gateway and the AGENT_DEV_SCENARIO fixture, because backend.main registers no gateway yet.
"""
import base64
import os
import secrets
from pathlib import Path

from starlette.responses import PlainTextResponse
from starlette.staticfiles import StaticFiles

PASSWORD = os.environ.get("DEMO_PASSWORD", "")
if len(PASSWORD) < 8:
    raise SystemExit("Set DEMO_PASSWORD (at least 8 characters) before starting the deployment.")
os.environ.setdefault("WARDEN_OPERATOR_TOKEN", secrets.token_urlsafe(32))
TOKEN = os.environ["WARDEN_OPERATOR_TOKEN"]

from backend.agent.dev.app import app as backend_app  # noqa: E402

# The database starts empty on every boot, so load the recorded security test results
# (evidence/green-run.txt and red-run.txt) into it each time. If the evidence is missing or does
# not verify, the site shows its honest empty state instead.
try:
    import runpy

    runpy.run_path(str(Path(__file__).resolve().parent.parent / "scripts" / "import_security_metrics.py"), run_name="__main__")
except Exception as error:  # noqa: BLE001
    print(f"Security metrics not imported: {error!r}")

DIST = Path(os.environ.get("FRONTEND_DIST", Path(__file__).resolve().parent.parent / "frontend" / "dist"))
frontend = StaticFiles(directory=DIST, html=True)
DENIED = PlainTextResponse("Password required", status_code=401, headers={"WWW-Authenticate": 'Basic realm="WardenAI test"'})


def _authorised(headers: list[tuple[bytes, bytes]]) -> bool:
    value = dict(headers).get(b"authorization", b"").decode("latin-1")
    if not value.lower().startswith("basic "):
        return False
    try:
        _, _, given = base64.b64decode(value[6:]).decode("utf-8").partition(":")
    except ValueError:
        return False
    return secrets.compare_digest(given.encode(), PASSWORD.encode())


async def app(scope, receive, send):
    if scope["type"] == "lifespan":
        return await backend_app(scope, receive, send)
    if scope["type"] != "http":
        return
    if not _authorised(scope["headers"]):
        return await DENIED(scope, receive, send)
    path = scope["path"]
    if path == "/health" or path.startswith("/api/"):
        headers = [(k, v) for k, v in scope["headers"] if k != b"authorization"]
        headers.append((b"authorization", f"Bearer {TOKEN}".encode()))
        return await backend_app({**scope, "headers": headers}, receive, send)
    return await frontend(scope, receive, send)
