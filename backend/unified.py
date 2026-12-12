"""Unified synthetic application with registered deterministic gateway."""
from backend.main import app
from backend.agent.api import router
from backend.agent.integration import agent_adapter
from backend.execution.integration import configure
from backend.security.gateway import security_gateway
configure(agent=agent_adapter, gateway=security_gateway)
app.include_router(router)
