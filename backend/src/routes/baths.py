from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Query

from src.cache import write_allowed
from src.enums import BathScreenStatus, BathState, Role
from src.errors import Problem
from src.principal import current_user, require
from src.schemas.baths import (BathActualInput, BathEventItem, BathMixResult, BathPlanDetail,
                               BathPlanInput, BathPlanItem, BathScreenItem)
from src.services import baths


run_router = APIRouter(prefix="/runs/{run_id}", tags=["Bath consolidation"])
router = APIRouter(prefix="/bath-plans", tags=["Bath consolidation"])


@run_router.post("/bath-plans", response_model=BathPlanDetail, status_code=201)
def create_plan(run_id: UUID, data: BathPlanInput, user=Depends(require(Role.ANALYST))):
    if not write_allowed(f"bath-plan:{user['id']}", 20):
        raise Problem(429, "bath_plan_limited", "Bath plan quota reached.")
    return baths.create_plan(run_id, data, user["id"])


@router.get("", response_model=list[BathPlanItem])
def list_plans(
    run_id: UUID | None = None,
    state: BathState | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
    _user=Depends(current_user),
):
    return baths.list_plans(run_id, state, limit, offset)


@router.get("/{plan_id}", response_model=BathPlanDetail)
def detail(plan_id: UUID, _user=Depends(current_user)):
    """Read back a tank's original portion and its current prepared volume."""
    return baths.detail(plan_id)


@router.get("/{plan_id}/screens", response_model=list[BathScreenItem])
def screens(
    plan_id: UUID,
    status: BathScreenStatus | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
    _user=Depends(current_user),
):
    return baths.list_screens(plan_id, status, limit, offset)


@router.get("/{plan_id}/events", response_model=list[BathEventItem])
def events(
    plan_id: UUID,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
    _user=Depends(current_user),
):
    return baths.list_events(plan_id, limit, offset)


@router.post("/{plan_id}/actuals", response_model=BathPlanDetail)
def report_actual(plan_id: UUID, data: BathActualInput, user=Depends(require(Role.ANALYST))):
    if not write_allowed(f"bath-actual:{user['id']}", 30):
        raise Problem(429, "bath_actual_limited", "Actuals quota reached.")
    return baths.report_actual(plan_id, data, user["id"])


@router.post("/{plan_id}/mixes", response_model=BathMixResult)
def mix(
    plan_id: UUID,
    key: Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=96)],
    user=Depends(require(Role.ANALYST)),
):
    if not write_allowed(f"bath-mix:{user['id']}", 30):
        raise Problem(429, "bath_mix_limited", "Mix quota reached.")
    return baths.mix(plan_id, key, user["id"])
