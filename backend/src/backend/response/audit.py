"""The record of who decided what, and what happened next."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import AuditLog, Incident, Person, Plan

SYSTEM = "SYSTEM"
AGENT = "AGENT"
HUMAN = "HUMAN"


def record(
    db: Session,
    action: str,
    incident_id: int,
    *,
    summary: str,
    actor_type: str = SYSTEM,
    actor_id: int | None = None,
    plan: Plan | None = None,
    execution_id: int | None = None,
    before: dict | None = None,
    after: dict | None = None,
) -> None:
    """Add one entry to the caller's transaction, so it is saved with the change it describes."""
    db.add(
        AuditLog(
            actor_type=actor_type,
            actor_id=actor_id,
            action=action,
            entity_type="incident",
            entity_id=incident_id,
            before_state=before,
            after_state=after,
            extra_data={
                "summary": summary,
                "plan_id": plan.id if plan is not None else None,
                "execution_id": execution_id,
            },
        )
    )
    db.flush()


def list_entries(db: Session, incident_id: int | None = None, limit: int = 100) -> list[dict]:
    """Newest first, with names in place of ids."""
    statement = (
        select(AuditLog, Person.name, Incident.title)
        .outerjoin(Person, Person.id == AuditLog.actor_id)
        .outerjoin(Incident, Incident.id == AuditLog.entity_id)
        .where(AuditLog.entity_type == "incident")
        .order_by(AuditLog.id.desc())
        .limit(limit)
    )
    if incident_id is not None:
        statement = statement.where(AuditLog.entity_id == incident_id)

    return [
        {
            "id": entry.id,
            "action": entry.action,
            "actor_type": entry.actor_type,
            "actor_name": actor_name,
            "incident_id": entry.entity_id,
            "incident_title": incident_title,
            "summary": (entry.extra_data or {}).get("summary", ""),
            "plan_id": (entry.extra_data or {}).get("plan_id"),
            "execution_id": (entry.extra_data or {}).get("execution_id"),
            "created_at": entry.created_at,
        }
        for entry, actor_name, incident_title in db.execute(statement).all()
    ]
