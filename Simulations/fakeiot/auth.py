"""Optional bearer-token auth with three scopes (enabled with run_all.py --auth / run.py --auth).

  read     every GET route except ground truth
  operate  device command / data / shell        (give the security gateway read+operate; the agent read or nothing)
  lab      truth, integrity, faults, outage, chaos, reset, step, scenarios   (experimenters and tests only)

Tokens live in fakeiot_tokens.json next to run_all.py, created with random tokens on first use.
Keep that file out of version control.
"""
from __future__ import annotations

import hmac
import json
import secrets
from pathlib import Path

SCOPES = ("read", "operate", "lab")
ALL = frozenset(SCOPES)
DEFAULT_TOKENS = [("reader", ["read"]), ("gateway", ["read", "operate"]), ("lab", ["read", "operate", "lab"])]


class Identity:
    def __init__(self, name, scopes):
        self.name, self.scopes = name, frozenset(scopes)

    def can(self, scope):
        return scope in self.scopes


ANONYMOUS = Identity("anonymous", ALL)


class TokenStore:
    def __init__(self, path):
        self.path = Path(path)
        if not self.path.exists():
            data = {"note": "FakeIoT API tokens (local simulation). Send as 'Authorization: Bearer <token>'.",
                    "tokens": [{"name": n, "token": secrets.token_urlsafe(24), "scopes": s} for n, s in DEFAULT_TOKENS]}
            self.path.write_text(json.dumps(data, indent=2), encoding="utf-8")
        data = json.loads(self.path.read_text(encoding="utf-8"))
        self.tokens = []
        for t in data.get("tokens", []):
            bad = [s for s in t.get("scopes", []) if s not in SCOPES]
            if bad or not t.get("token"):
                raise ValueError(f"{self.path}: bad token entry {t.get('name')!r} (scopes must be {SCOPES})")
            self.tokens.append((t["token"], Identity(t.get("name", "token"), t["scopes"])))

    def lookup(self, token):
        if not token:
            return None
        found = None
        for tok, ident in self.tokens:        # compare all, constant time per entry
            if hmac.compare_digest(tok.encode(), str(token).encode()):
                found = ident
        return found

    def token_for(self, name):
        return next((tok for tok, ident in self.tokens if ident.name == name), None)
