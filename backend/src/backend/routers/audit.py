from datetime import datetime

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.dependencies import get_db
from backend.response.audit import list_entries

router = APIRouter(prefix="/audit", tags=["Audit"])


class AuditEntryRead(BaseModel):
    id: int
    action: str
    actor_type: str
    actor_name: str | None
    incident_id: int
    incident_title: str | None
    summary: str
    plan_id: int | None
    execution_id: int | None
    created_at: datetime


@router.get("", response_model=list[AuditEntryRead])
def get_audit(
    incident_id: int | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    db: Session = Depends(get_db),
):
    """Every proposal, decision, execution, check and recovery, newest first."""
    return list_entries(db, incident_id, limit)
