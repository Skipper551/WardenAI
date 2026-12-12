"""HTTP API for the chat UI: start an investigation, chat, approve, and stream live events.

Person 2 mounts it in backend/main.py, after the integration is configured:

    from backend.agent.api import router as agent_router
    app.include_router(agent_router)

It reuses the app's CORS settings and the same operator check as POST /api/agent (bearer
WARDEN_OPERATOR_TOKEN, 503 until agent and gateway are registered). Every proposal still goes
through the team executor and the registered gateway. Endpoints are documented in README.md
(Agent -> HTTP API).

Sessions live in memory in this process, which is enough for a single-instance demo.
"""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import threading
import time
import uuid
from collections import OrderedDict
from typing import Any, Callable

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, field_validator

from backend.execution import integration as team_integration

from .schemas import ACTIONS
from .workflow import Workflow

router = APIRouter(prefix="/api/agent/sessions", tags=["agent"])

MAX_SESSIONS = 50
HEARTBEAT_S = 15.0


# --- auth (same rules as backend/main.py `operator`) ----------------------------------

def _operator(authorization: str | None) -> str:
    if not team_integration.ready():
        raise HTTPException(503, "Agent and security gateway integration pending")
    token = os.environ.get("WARDEN_OPERATOR_TOKEN")
    if not token or not secrets.compare_digest(authorization or "", "Bearer " + token):
        raise HTTPException(401, "Operator authentication required")
    return "demo-operator"


# --- request bodies --------------------------------------------------------------------

class StartRequest(BaseModel):
    message: str | None = Field(None, description="Operator request. Omit to run the monitor on current state.")
    # Explicit UI selection, as in POST /api/agent. Empty means nothing can be executed.
    authorised_actions: list[str] = []

    @field_validator("authorised_actions")
    @classmethod
    def _known(cls, v: list[str]) -> list[str]:
        unknown = sorted(set(v) - set(ACTIONS))
        if unknown:
            raise ValueError(f"Unknown actions: {', '.join(unknown)}")
        return v


class MessageRequest(BaseModel):
    message: str = Field(min_length=1)


class ApprovalRequest(BaseModel):
    proposal_id: str


# --- sessions --------------------------------------------------------------------------

class LiveSession:
    """A workflow plus its event log. Steps run in a background thread, one at a time."""

    def __init__(self, actor: str, authorised_actions: list[str],
                 workflow_factory: Callable[..., Workflow] = Workflow):
        self.id = uuid.uuid4().hex[:16]
        self.actor = actor
        self.created = time.time()
        self.events: list[dict[str, Any]] = []
        self.cond = threading.Condition()
        self.busy = False
        self.last_error: str | None = None
        self.workflow = workflow_factory(actor=actor, authorised_actions=authorised_actions, on_event=self.emit)

    def emit(self, event: dict[str, Any]) -> None:
        with self.cond:
            self.events.append({"seq": len(self.events) + 1, "time": time.time(), **event})
            self.cond.notify_all()

    def start(self, step: str, fn: Callable[[], Any]) -> None:
        with self.cond:
            if self.busy:
                raise HTTPException(409, "The agent is still working on this session")
            self.busy = True
        self.emit({"type": "step_started", "step": step})
        threading.Thread(target=self._run, args=(step, fn), daemon=True, name=f"agent-{self.id}").start()

    def _run(self, step: str, fn: Callable[[], Any]) -> None:
        error = None
        try:
            fn()
        except Exception as e:  # surfaced as an event; the session stays usable
            error = f"{type(e).__name__}: {e}"
        with self.cond:  # an RLock: clear busy and log step_finished atomically, so no stream closes in between
            self.busy = False
            self.last_error = error
            self.emit({"type": "step_finished", "step": step, "error": error,
                       "pending_approvals": self.workflow.pending()})

    def snapshot(self) -> dict[str, Any]:
        wf = self.workflow
        last = wf.results[-1] if wf.results else None
        report = next((r.report for r in reversed(wf.results) if r.report), None)
        outcome = next((r.outcome for r in reversed(wf.results) if r.outcome), None)
        return {
            "session_id": self.id,
            "busy": self.busy,
            "last_error": self.last_error,
            "events": len(self.events),
            "triage": wf.results[0].triage.model_dump(mode="json") if wf.results and wf.results[0].triage else None,
            "report": report.model_dump(mode="json") if report else None,
            "outcome": outcome.model_dump(mode="json") if outcome else None,
            "escalated": bool(last and last.escalated),
            "final_text": last.final_text if last else "",
            "submissions": wf.submissions(),
            "pending_approvals": wf.pending(),
            "metrics": wf.session.metrics.summary(),
        }


class SessionStore:
    def __init__(self, limit: int = MAX_SESSIONS):
        self.limit = limit
        self._items: OrderedDict[str, LiveSession] = OrderedDict()
        self._lock = threading.Lock()

    def add(self, s: LiveSession) -> None:
        with self._lock:
            self._items[s.id] = s
            while len(self._items) > self.limit:
                idle = next((k for k, v in self._items.items() if not v.busy), None)
                if idle is None:
                    break
                self._items.pop(idle)

    def get(self, session_id: str, actor: str) -> LiveSession:
        s = self._items.get(session_id)
        if s is None or s.actor != actor:
            raise HTTPException(404, "Unknown session")
        return s


sessions = SessionStore()


# --- endpoints -------------------------------------------------------------------------

@router.post("", status_code=202)
def start(request: StartRequest, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    """Create a session and start investigating. Returns at once; follow the events stream."""
    actor = _operator(authorization)
    s = LiveSession(actor, request.authorised_actions)
    sessions.add(s)
    s.start("investigation", lambda: s.workflow.investigate(request.message))
    return {"session_id": s.id, "events_url": f"{router.prefix}/{s.id}/events", "status_url": f"{router.prefix}/{s.id}"}


@router.post("/{session_id}/messages", status_code=202)
def message(session_id: str, request: MessageRequest,
            authorization: str | None = Header(default=None)) -> dict[str, Any]:
    """A chat message in an existing session; the agent keeps the conversation and its proposal history."""
    s = sessions.get(session_id, _operator(authorization))
    s.start("message", lambda: s.workflow.investigate(request.message))
    return {"session_id": s.id, "accepted": True}


@router.post("/{session_id}/approvals", status_code=202)
def approve(session_id: str, request: ApprovalRequest,
            authorization: str | None = Header(default=None)) -> dict[str, Any]:
    """Approve a pending proposal. The executor re-checks it; once the batch settles the agent re-checks the device."""
    s = sessions.get(session_id, _operator(authorization))
    if not any(p["proposal_id"] == request.proposal_id for p in s.workflow.pending()):
        raise HTTPException(409, "No matching pending proposal in this session")
    s.start("approval", lambda: s.workflow.approve(request.proposal_id))
    return {"session_id": s.id, "accepted": True}


@router.get("/{session_id}")
def status(session_id: str, authorization: str | None = Header(default=None)) -> dict[str, Any]:
    """Current state: busy flag, report, outcome, submissions, pending approvals, metrics."""
    return sessions.get(session_id, _operator(authorization)).snapshot()


@router.get("/{session_id}/events")
async def events(session_id: str, request: Request, after: int = Query(0, ge=0),
                 follow: bool = Query(True, description="false: close once the agent is idle and all events are sent."),
                 token: str | None = Query(None, description="For EventSource, which cannot send headers."),
                 authorization: str | None = Header(default=None),
                 last_event_id: str | None = Header(default=None)) -> StreamingResponse:
    """Server-sent events: every event from `after` (or Last-Event-ID) on, then live ones as they happen."""
    if authorization is None and token is not None:
        authorization = f"Bearer {token}"
    s = sessions.get(session_id, _operator(authorization))
    start_at = int(last_event_id) if last_event_id and last_event_id.isdigit() else after

    async def stream():
        sent = start_at
        last_beat = time.monotonic()
        yield "retry: 2000\n\n"
        while not await request.is_disconnected():
            batch = s.events[sent:]
            for e in batch:
                yield f"id: {e['seq']}\ndata: {json.dumps(e, default=str)}\n\n"
            sent += len(batch)
            if not follow and not s.busy and sent >= len(s.events):
                break
            if not batch:
                if time.monotonic() - last_beat > HEARTBEAT_S:
                    yield ": keep-alive\n\n"
                    last_beat = time.monotonic()
                await asyncio.sleep(0.1)

    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
