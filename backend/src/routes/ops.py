from typing import Annotated

from fastapi import APIRouter, Depends, Query

from src.cache import client
from src.database import pool
from src.domain import bath, contract, decision
from src.enums import Role
from src.models import audit
from src.principal import require


router = APIRouter(tags=["Operations"])


@router.get("/healthz")
def health():
    with pool.connection() as conn:
        conn.execute("SELECT 1").fetchone()
    client.ping()
    return {"status": "healthy", "project": contract.SLUG, "postgres": "ready", "redis": "ready"}


@router.get("/api/workflow")
def workflow():
    return {
        "project": contract.SLUG, "title": contract.TITLE, "method": contract.METHOD,
        "team": contract.TEAM, "workflow": contract.WORKFLOW, "downstream": contract.DOWNSTREAM,
        "resource": f"/api/{contract.RESOURCE}", "sample_file": contract.SAMPLE_FILE,
        "observation": contract.Observation.model_json_schema(),
        "parameters": contract.Parameters.model_json_schema(),
        "handoff_rule": decision.RULE,
        "consolidation": {
            "create": "/api/runs/{run_id}/bath-plans", "resource": "/api/bath-plans",
            "portion_rule": "sum each ensemble member's screen estimates, then take the 90th "
                            "percentile plus the calibration buffer",
            "step_ml": bath.PORTION_STEP_ML,
            "idempotency": "each tank top-up requires a unique Idempotency-Key",
        },
    }


@router.get("/api/audit")
def recent_audit(
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    _user=Depends(require(Role.REVIEWER)),
):
    with pool.connection() as conn:
        return audit.recent(conn, limit)
