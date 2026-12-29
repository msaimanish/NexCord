"""A plan's life: proposed, simulated, approved, executed, then verified or undone.

Every function returns `(result, error)` or a plain result, commits its own work,
and takes a lock on the plan before changing its status, so two operators acting
at once cannot run the same plan twice.
"""

from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from backend.models import Execution, Incident, Person, Plan, PlanAction
from backend.repositories.execution_repository import create_execution, get_execution
from backend.repositories.plan_repository import create_plan, get_plan, list_plans_for_incident
from backend.response import actions, audit
from backend.response.playbooks import playbook_for
from backend.services.incident_service import analyze_incident_impact

ROOM_TYPES = ("ROOM_DOUBLE_BOOKED", "CROWDING")


def _now() -> datetime:
    return datetime.now(UTC)


def _lock_plan(db: Session, plan_id: int) -> Plan | None:
    return db.get(Plan, plan_id, with_for_update=True, populate_existing=True)


def _retire(db: Session, incident_id: int, *statuses: str) -> None:
    """Take unused plans out of play. One statement, so it cannot overwrite a plan that just started."""
    db.execute(
        update(Plan)
        .where(Plan.incident_id == incident_id, Plan.status.in_(statuses))
        .values(status="SUPERSEDED")
    )


def _before_after(plan: Plan) -> tuple[dict, dict]:
    changes = (plan.expected_state or {}).get("changes", [])
    return (
        {item["label"]: item["before"] for item in changes},
        {item["label"]: item["after"] for item in changes},
    )


def generate_candidate_plans(db: Session, incident_id: int) -> list[Plan] | None:
    """Plans still worth considering. None means there is no such incident."""
    # Serialise planning per incident, so two runs cannot propose the same plan twice.
    incident = db.get(Incident, incident_id, with_for_update=True, populate_existing=True)
    if incident is None:
        db.rollback()
        return None
    playbook = playbook_for(incident.type)
    if incident.status != "OPEN" or playbook is None:
        db.rollback()
        return []

    # An approval that never ran is out of date by now, so it must not run later.
    _retire(db, incident_id, "APPROVED")
    impact = analyze_incident_impact(db, incident_id)
    current = []
    for plan in list_plans_for_incident(db, incident_id):
        if plan.status != "PROPOSED":
            continue
        # Plans from older versions cannot show what they change, so propose those afresh.
        described = "changes" in (plan.expected_state or {})
        if described and playbook.simulate(db, plan, impact)["success"]:
            current.append(plan)
        else:
            plan.status = "SUPERSEDED"

    if not current:
        for plan in playbook.propose(db, impact):
            create_plan(db, plan)
            audit.record(
                db, "plan.proposed", incident_id, summary=plan.summary, actor_type=audit.AGENT, plan=plan
            )
            current.append(plan)
    db.commit()
    return current


def simulate_plan(db: Session, plan_id: int) -> Plan | None:
    plan = get_plan(db, plan_id)
    if plan is None:
        return None
    impact = analyze_incident_impact(db, plan.incident_id)
    playbook = playbook_for(impact["incident"].type)
    plan.simulation_result = playbook.simulate(db, plan, impact)
    db.commit()
    return plan


def _no_longer_holds(db: Session, plan: Plan) -> str | None:
    impact = analyze_incident_impact(db, plan.incident_id)
    incident = impact["incident"]
    if incident.status != "OPEN":
        return "This incident is already closed."
    result = playbook_for(incident.type).simulate(db, plan, impact)
    if result["success"]:
        return None
    reasons = " ".join(item["details"] for item in result["checks"] if not item["passed"])
    return f"Things changed while this plan was waiting. {reasons}"


def approve_plan(db: Session, plan_id: int, approved_by_person_id: int) -> tuple[Plan | None, str | None]:
    plan = _lock_plan(db, plan_id)
    error = None
    if plan is None:
        error = "Plan not found"
    elif plan.status != "PROPOSED":
        error = f"Plan cannot be approved from status {plan.status}"
    elif not plan.simulation_result:
        error = "Plan must be simulated before approval"
    elif not plan.simulation_result.get("success"):
        error = "Plan simulation did not succeed"
    elif db.get(Person, approved_by_person_id) is None:
        error = "Approving person not found"
    else:
        # A plan can wait hours for an answer, so make sure it still holds now.
        error = _no_longer_holds(db, plan)
    if error:
        db.rollback()
        return None, error

    plan.status = "APPROVED"
    plan.approved_by_person_id = approved_by_person_id
    plan.approved_at = _now()
    audit.record(
        db,
        "plan.approved",
        plan.incident_id,
        summary=plan.summary,
        actor_type=audit.HUMAN,
        actor_id=approved_by_person_id,
        plan=plan,
    )
    db.commit()
    return plan, None


def reject_plan(db: Session, plan_id: int, rejected_by_person_id: int) -> tuple[Plan | None, str | None]:
    """Record a no. The plan stays available in case the operator changes their mind."""
    plan = get_plan(db, plan_id)
    if plan is None:
        return None, "Plan not found"
    audit.record(
        db,
        "plan.rejected",
        plan.incident_id,
        summary=plan.summary,
        actor_type=audit.HUMAN,
        actor_id=rejected_by_person_id,
        plan=plan,
    )
    db.commit()
    return plan, None


def withdraw_approval(db: Session, plan_id: int, reason: str) -> bool:
    """Cancel an approved plan that never started. False when it did start."""
    plan = _lock_plan(db, plan_id)
    if plan is None or plan.status != "APPROVED":
        db.rollback()
        return False
    plan.status = "SUPERSEDED"
    audit.record(db, "plan.withdrawn", plan.incident_id, summary=reason, plan=plan)
    db.commit()
    return True


def commit_plan(db: Session, plan_id: int) -> tuple[Execution | None, str | None]:
    """Run an approved plan, one step at a time, stopping at the first that fails."""
    plan = _lock_plan(db, plan_id)
    if plan is None:
        db.rollback()
        return None, "Plan not found"
    if plan.status != "APPROVED":
        status = plan.status
        db.rollback()
        return None, f"Plan cannot be executed from status {status}"

    execution = Execution(plan_id=plan.id, execution_type="ORIGINAL", status="RUNNING", started_at=_now())
    create_execution(db, execution)
    plan.status = "EXECUTING"
    db.commit()

    execution_id, done, failure = execution.id, [], None
    steps = sorted(plan.actions, key=lambda item: item.sequence)
    for step_id, sequence, action_type in [(s.id, s.sequence, s.action_type) for s in steps]:
        step = {"sequence": sequence, "action_id": step_id, "action_type": action_type}
        try:
            action = db.get(PlanAction, step_id)
            result = actions.execute(db, action)
            action.status = "EXECUTED"
            done.append({**step, "status": "EXECUTED", "result": result})
            # Saved together with the change, so the record always matches what really ran.
            db.get(Execution, execution_id).result = {"success": False, "actions": list(done)}
            db.commit()
        except Exception as exc:  # any failure must leave a record that recovery can use
            db.rollback()
            db.get(PlanAction, step_id).status = "FAILED"
            failure = {**step, "error": str(exc)}
            break

    plan, execution = db.get(Plan, plan_id), db.get(Execution, execution_id)
    execution.completed_at = _now()
    execution.result = {"success": failure is None, "actions": done}
    if failure is None:
        execution.status, plan.status = "SUCCEEDED", "EXECUTED"
    else:
        execution.status, plan.status = "FAILED", "FAILED"
        execution.error_message = failure["error"]
        execution.result = {**execution.result, "failed_action": failure}
    before, after = _before_after(plan)
    audit.record(
        db,
        "plan.executed" if failure is None else "plan.failed",
        plan.incident_id,
        summary=plan.summary if failure is None else failure["error"],
        plan=plan,
        execution_id=execution_id,
        before=before,
        after=after if failure is None else None,
    )
    db.commit()
    return execution, None


def verify_execution(db: Session, execution_id: int) -> tuple[Execution | None, str | None]:
    """Check the real state against the plan's promise, and close the incident if it holds."""
    execution = get_execution(db, execution_id)
    if execution is None:
        return None, "Execution not found"
    plan = _lock_plan(db, execution.plan_id)
    db.refresh(execution)
    if execution.status == "VERIFIED":
        db.rollback()
        return execution, None
    if execution.status != "SUCCEEDED" or execution.execution_type != "ORIGINAL":
        status = execution.status
        db.rollback()
        return None, f"Execution cannot be verified from status {status}"

    incident = db.get(Incident, plan.incident_id)
    result = playbook_for(incident.type).verify(db, plan)
    result["expected_state"] = plan.expected_state
    execution.result = {**(execution.result or {}), "verification": result}
    if result["success"]:
        execution.status, plan.status = "VERIFIED", "VERIFIED"
        summary = plan.summary
    else:
        execution.status, plan.status = "VERIFICATION_FAILED", "FAILED"
        summary = " ".join(item["details"] for item in result["checks"] if not item["passed"])
    audit.record(
        db,
        "plan.verified" if result["success"] else "plan.verification_failed",
        plan.incident_id,
        summary=summary,
        plan=plan,
        execution_id=execution_id,
    )
    if result["success"]:
        _resolve(db, incident, plan)
    db.commit()
    return execution, None


def _resolve(db: Session, incident: Incident, plan: Plan) -> None:
    """Close the incident, any other that the same change settles, and their leftover plans."""
    settled = [incident]
    if incident.type in ROOM_TYPES:
        # Leaving the room ends every booking clash and crowding problem this event had there.
        settled += db.scalars(
            select(Incident).where(
                Incident.id != incident.id,
                Incident.event_id == incident.event_id,
                Incident.room_id == incident.room_id,
                Incident.type.in_(ROOM_TYPES),
                Incident.status == "OPEN",
            )
        ).all()

    for item in settled:
        item.status = "RESOLVED"
        item.resolved_at = _now()
        _retire(db, item.id, "PROPOSED", "APPROVED")
        audit.record(
            db,
            "incident.resolved",
            item.id,
            summary=item.title if item is incident else f"{item.title}: settled by {plan.summary}",
            plan=plan,
        )


def recover_execution(db: Session, execution_id: int) -> tuple[Execution | None, str | None]:
    """Undo every step that ran, last first. All of it happens, or none of it does."""
    execution = get_execution(db, execution_id)
    if execution is None:
        return None, "Execution not found"
    plan_id = execution.plan_id
    plan = _lock_plan(db, plan_id)
    db.refresh(execution)
    error = None
    if plan.status == "RECOVERED":
        error = "Execution has already been recovered"
    elif execution.status not in ("FAILED", "VERIFICATION_FAILED") or execution.execution_type != "ORIGINAL":
        error = f"Execution cannot be recovered from status {execution.status}"
    if error:
        db.rollback()
        return None, error

    started = _now()
    done = [item for item in (execution.result or {}).get("actions", []) if item["status"] == "EXECUTED"]
    undone, failure = [], None
    try:
        for item in reversed(done):
            action = db.get(PlanAction, item["action_id"])
            undone.append(
                {
                    "sequence": item["sequence"],
                    "action_id": item["action_id"],
                    "action_type": item["action_type"],
                    "compensation": actions.undo(db, action, item["result"]),
                }
            )
            action.status = "UNDONE"
    except Exception as exc:
        db.rollback()
        undone, failure = [], str(exc)

    plan = db.get(Plan, plan_id)
    recovery = Execution(
        plan_id=plan_id,
        execution_type="RECOVERY",
        status="SUCCEEDED" if failure is None else "FAILED",
        started_at=started,
        completed_at=_now(),
        error_message=failure,
        result={"success": failure is None, "compensated_actions": undone},
    )
    create_execution(db, recovery)
    plan.status = "RECOVERED" if failure is None else "RECOVERY_FAILED"
    audit.record(
        db,
        "plan.recovered" if failure is None else "plan.recovery_failed",
        plan.incident_id,
        summary=f"Undid: {plan.summary}" if failure is None else failure,
        plan=plan,
        execution_id=recovery.id,
    )
    db.commit()
    return recovery, None
