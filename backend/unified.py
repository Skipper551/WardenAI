"""Unified app with agent HTTP routes. No development gateway is registered here.
Start only with a real gateway registered by trusted startup code for write functionality.
"""
from backend.main import app
from backend.agent.api import router
app.include_router(router)
