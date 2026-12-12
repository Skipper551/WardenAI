"""Stateless illustrative comparisons; not measured safeguard effectiveness."""
from fastapi import APIRouter, Query
from backend.simulator.physics import ThermalComparison
from backend.simulator.world import DualWorld
from backend.simulator.scenarios import SCENARIOS
from typing import Literal
router=APIRouter(prefix='/api/simulation',tags=['simulation'])
@router.get('/impact')
def impact(ticks:int=Query(10,ge=0,le=100), recovery_ticks:int=Query(10,ge=0,le=100)):
    lab=ThermalComparison()
    for _ in range(ticks): lab.step(0.0,1.0)
    for _ in range(recovery_ticks): lab.step(1.0,1.0)
    return lab.snapshot()
@router.get('/comparison')
def comparison(ticks:int=Query(3,ge=0,le=100)):
    lab=DualWorld()
    for _ in range(ticks): lab.step()
    return lab.summary()
