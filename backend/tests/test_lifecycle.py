"""Nothing changes without a yes; every change is checked; every change can be undone."""

import threading

import pytest
from sqlalchemy import select

from backend.database import SessionLocal
from backend.models import (
    AuditLog,
    Equipment,
    Event,
    EventEquipment,
    EventPerson,
    EventVendor,
    Execution,
    Incident,
    Person,
    Plan,
    Reservation,
    Room,
    Vendor,
)
from backend.services import plan_service as service

ORGANIZER = 1
TYPES = ["EQUIPMENT_FAILURE", "ROOM_DOUBLE_BOOKED", "CROWDING", "PERSON_UNAVAILABLE", "VENDOR_CANCELLED"]


def operations(db) -> dict:
    """Everything a plan is allowed to touch, as plain values."""
    db.expire_all()
    return {
        "reservations": sorted(
            (r.event_id, r.room_id) for r in db.scalars(select(Reservation)) if r.status == "ACTIVE"
        ),
        "equipment": sorted((e.id, e.available_quantity) for e in db.scalars(select(Equipment))),
        "assigned": sorted((a.event_id, a.equipment_id, a.quantity) for a in db.scalars(select(EventEquipment))),
        "people": sorted((a.event_id, a.person_id, a.assignment_role) for a in db.scalars(select(EventPerson))),
        "vendors": sorted(
            (a.event_id, a.vendor_id, a.service_type)
            for a in db.scalars(select(EventVendor))
            if a.status == "ASSIGNED"
        ),
    }


def approved(db, incident) -> Plan:
    plan = service.generate_candidate_plans(db, incident.id)[0]
    assert service.simulate_plan(db, plan.id).simulation_result["success"] is True
    plan, error = service.approve_plan(db, plan.id, ORGANIZER)
    assert error is None
    return plan


def break_result(db, incident_type: str, plan: Plan) -> None:
    """Something outside NexCord changes right after the plan runs."""
    if incident_type == "EQUIPMENT_FAILURE":
        db.get(Equipment, plan.expected_state["equipment_id"]).available_quantity -= 1
    elif incident_type in ("ROOM_DOUBLE_BOOKED", "CROWDING"):
        event = db.get(Event, plan.expected_state["event_id"])
        db.add(
            Reservation(
                event_id=1,
                room_id=plan.expected_state["target_room_id"],
                start_time=event.start_time,
                end_time=event.end_time,
                status="ACTIVE",
            )
        )
    elif incident_type == "PERSON_UNAVAILABLE":
        workshop = db.scalar(select(Event).where(Event.name == "AI Workshop"))
        db.add(
            EventPerson(
                event_id=workshop.id,
                person_id=plan.expected_state["to_person_id"],
                assignment_role="WORKSHOP MENTOR",
            )
        )
    else:
        db.get(Vendor, plan.expected_state["to_vendor_id"]).status = "SUSPENDED"
    db.commit()


@pytest.mark.parametrize("incident_type", TYPES)
def test_a_verified_fix_is_saved_and_closes_the_incident(db, incident, incident_type):
    target = incident(incident_type)
    plan = approved(db, target)
    execution, _ = service.commit_plan(db, plan.id)
    service.verify_execution(db, execution.id)

    with SessionLocal() as later:
        assert later.get(Execution, execution.id).status == "VERIFIED"
        assert later.get(Plan, plan.id).status == "VERIFIED"
        closed = later.get(Incident, target.id)
        assert closed.status == "RESOLVED"
        assert closed.resolved_at is not None
        assert service.generate_candidate_plans(later, target.id) == []
        leftovers = later.scalars(select(Plan).where(Plan.incident_id == target.id, Plan.status == "PROPOSED"))
        assert leftovers.all() == []


@pytest.mark.parametrize("incident_type", TYPES)
def test_a_failed_check_is_undone_exactly_once(db, incident, incident_type):
    target = incident(incident_type)
    plan = approved(db, target)
    before = operations(db)
    execution, _ = service.commit_plan(db, plan.id)
    assert operations(db) != before
    break_result(db, incident_type, plan)
    disturbed = operations(db)

    checked, _ = service.verify_execution(db, execution.id)
    assert checked.status == "VERIFICATION_FAILED"
    recovery, error = service.recover_execution(db, execution.id)
    assert error is None and recovery.status == "SUCCEEDED"

    after = operations(db)
    # Only the outside change is left: undoing it by hand gives the exact prior state.
    if incident_type == "EQUIPMENT_FAILURE":
        db.get(Equipment, plan.expected_state["equipment_id"]).available_quantity += 1
        db.commit()
        assert operations(db) == before
    elif incident_type in ("ROOM_DOUBLE_BOOKED", "CROWDING"):
        after["reservations"].remove((1, plan.expected_state["target_room_id"]))
        assert after == before
    elif incident_type == "PERSON_UNAVAILABLE":
        extra = [row for row in after["people"] if row not in before["people"]]
        assert extra == [(2, plan.expected_state["to_person_id"], "WORKSHOP MENTOR")]
        assert all(row in after["people"] for row in before["people"])
    else:
        assert after == before
    assert after != disturbed or incident_type == "VENDOR_CANCELLED"

    assert db.get(Incident, target.id).status == "OPEN"
    again, error = service.recover_execution(db, execution.id)
    assert again is None and "recovered" in error


def test_nothing_runs_without_approval(db, incident):
    before = operations(db)
    plan = service.generate_candidate_plans(db, incident("EQUIPMENT_FAILURE").id)[0]
    service.simulate_plan(db, plan.id)
    execution, error = service.commit_plan(db, plan.id)
    assert execution is None and "PROPOSED" in error
    assert operations(db) == before


def test_two_commits_at_once_execute_once(db, incident):
    plan = approved(db, incident("EQUIPMENT_FAILURE"))
    projector = plan.expected_state["equipment_id"]
    before = db.get(Equipment, projector).available_quantity
    plan_id = plan.id
    db.commit()
    outcomes = []
    barrier = threading.Barrier(2)

    def commit():
        with SessionLocal() as session:
            barrier.wait()
            outcomes.append(service.commit_plan(session, plan_id)[0] is not None)

    threads = [threading.Thread(target=commit) for _ in range(2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(outcomes) == [False, True]
    db.expire_all()
    assert db.get(Equipment, projector).available_quantity == before - 1


def test_a_room_must_fit_planned_attendance(db, incident):
    """data/knowledge/venue_rules.md: the larger of planned and observed attendance."""
    plans = service.generate_candidate_plans(db, incident("ROOM_DOUBLE_BOOKED").id)
    rooms = [db.get(Room, plan.expected_state["target_room_id"]) for plan in plans]
    assert [room.name for room in rooms] == ["C-301", "Main Auditorium"]
    assert all(room.capacity >= 120 for room in rooms)


def test_moving_out_also_settles_the_crowding_in_the_old_room(db, incident):
    plan = approved(db, incident("ROOM_DOUBLE_BOOKED"))
    execution, _ = service.commit_plan(db, plan.id)
    service.verify_execution(db, execution.id)
    assert incident("CROWDING").status == "RESOLVED"
    assert incident("EQUIPMENT_FAILURE").status == "OPEN"


def test_a_busy_judge_is_never_proposed(db, incident):
    plans = service.generate_candidate_plans(db, incident("PERSON_UNAVAILABLE").id)
    names = [db.get(Person, plan.expected_state["to_person_id"]).name for plan in plans]
    assert names == ["Kavya Iyer"]


def test_no_replacement_means_no_plan(db, incident):
    db.scalar(select(Vendor).where(Vendor.name == "Spice Route Catering")).status = "SUSPENDED"
    db.commit()
    assert service.generate_candidate_plans(db, incident("VENDOR_CANCELLED").id) == []


def test_the_audit_log_tells_the_whole_story(db, incident):
    target = incident("EQUIPMENT_FAILURE")
    plan = approved(db, target)
    execution, _ = service.commit_plan(db, plan.id)
    service.verify_execution(db, execution.id)
    rows = db.scalars(
        select(AuditLog).where(AuditLog.entity_type == "incident", AuditLog.entity_id == target.id).order_by(AuditLog.id)
    ).all()
    assert [row.action for row in rows] == [
        "plan.proposed",
        "plan.approved",
        "plan.executed",
        "plan.verified",
        "incident.resolved",
    ]
    assert (rows[1].actor_type, rows[1].actor_id) == ("HUMAN", ORGANIZER)
