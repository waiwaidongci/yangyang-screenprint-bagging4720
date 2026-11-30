from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from src.domain.algorithm import BATH_SINGLE_PORTION_ML
from src.enums import BathScreenStatus, BathState


class BathPlanInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    label: str = Field(min_length=3, max_length=120, pattern=r"^[^/\\]+$")
    capacity_ml: int = Field(ge=BATH_SINGLE_PORTION_ML, le=1_000_000)
    tolerance_pct: float = Field(ge=0, le=100)


class BathActualInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, allow_inf_nan=False, strict=True)
    screen_id: str = Field(min_length=1, max_length=48, pattern=r"^[A-Za-z0-9._-]+$")
    actual_ml: float = Field(ge=0, le=650)


class BathPlanItem(BaseModel):
    id: UUID
    run_id: UUID
    label: str
    state: BathState
    stop_reason: str | None
    capacity_ml: int
    tolerance_pct: float
    buffer_ml: float
    members_total: int
    conforming_members: int
    planned_ml: int
    target_ml: int
    mixed_ml: int
    opened_at: datetime | None
    created_at: datetime


class BathScreenCounts(BaseModel):
    total: int
    pending: int
    done: int
    dropped: int


class BathPlanDetail(BathPlanItem):
    screens: BathScreenCounts


class BathScreenItem(BaseModel):
    screen_id: str
    estimate_ml: float
    status: BathScreenStatus
    actual_ml: float | None
    updated_at: datetime


class BathEventItem(BaseModel):
    id: int
    kind: str
    amount_ml: int | None
    request_key: str | None
    actor: str | None
    details: dict[str, Any]
    created_at: datetime


class BathMixResult(BaseModel):
    event: BathEventItem
    plan: BathPlanItem
