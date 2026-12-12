from typing import Literal, Any
from pydantic import BaseModel, Field
DeviceType = Literal['ventilation','lighting','cooling','security_door','elevator','wifi']
class Device(BaseModel):
    id: str
    facility_id: str
    type: DeviceType
    name: str
    status: str = 'operational'
    telemetry: dict[str, float] = Field(default_factory=dict)
    dependencies: list[str] = Field(default_factory=list)
    version: int = 1
class Telemetry(BaseModel):
    id: str
    device_id: str
    source_id: str
    metric: str
    value: float
    unit: str
    timestamp: str
class ActionProposal(BaseModel):
    action: Literal['create_incident','restrict_remote_access','request_maintenance','flag_inventory_for_review','publish_report']
    device_id: str
    parameters: dict[str, Any] = Field(default_factory=dict)
    evidence_ids: list[str] = Field(default_factory=list)
    reason: str
class GatewayDecision(BaseModel):
    decision: Literal['ALLOW','BLOCK','REPLAN','REQUIRE_APPROVAL']
    rule_ids: list[str] = Field(default_factory=list)
    reason: str
    affected_devices: list[str] = Field(default_factory=list)
    proposal_id: str
