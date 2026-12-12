"""Adapters for teammates. Both must be registered by trusted server startup code."""
from backend.execution.service import ExecutionService

agent_adapter = None
security_adapter = None

def configure(*, agent, gateway):
    global agent_adapter, security_adapter
    agent_adapter, security_adapter = agent, gateway

def ready(): return callable(agent_adapter) and callable(security_adapter)

def service():
    if not ready(): raise RuntimeError('Integration pending')
    return ExecutionService(security_adapter)
