"""Things that go wrong outside NexCord, for scenarios, tests and replays."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import (
    Equipment,
    Event,
    EventEquipment,
    EventPerson,
    EventVendor,
    Incident,
    Plan,
    Reservation,
    Vendor,
)


def operations(db: Session) -> dict[str, list]:
    """Everything a plan is allowed to change, as plain values."""
    db.expire_all()
    return {
        "reservations": sorted(
            (r.event_id, r.room_id) for r in db.scalars(select(Reservation)) if r.status == "ACTIVE"
        ),
        "stock": sorted((e.id, e.available_quantity) for e in db.scalars(select(Equipment))),
        "equipment": sorted((a.event_id, a.equipment_id, a.quantity) for a in db.scalars(select(EventEquipment))),
        "people": sorted((a.event_id, a.person_id, a.assignment_role) for a in db.scalars(select(EventPerson))),
        "vendors": sorted(
            (a.event_id, a.vendor_id, a.service_type)
            for a in db.scalars(select(EventVendor))
            if a.status == "ASSIGNED"
        ),
    }


def prepare(db: Session, fixture: dict, event_id: int, observed: int | None) -> None:
    """Conditions a scenario needs on top of the seed."""
    if fixture.get("type") == "crowding":
        booking = db.get(Reservation, fixture["source_reservation_id"])
        db.add(
            Incident(
                event_id=event_id,
                room_id=booking.room_id,
                type="CROWDING",
                severity="HIGH",
                status="OPEN",
                source="COMPUTER_VISION",
                title="Room exceeds expected occupancy",
                extra_data={"observed_occupancy": observed},
            )
        )
    elif fixture.get("type") == "no_spares":
        for equipment in db.scalars(select(Equipment)):
            equipment.available_quantity = 0
    db.commit()


def before_execution(db: Session, fixture: dict) -> None:
    """The original booking disappears, so the second step of a room move fails."""
    db.get(Reservation, fixture["source_reservation_id"]).status = "CANCELLED"
    db.commit()


def after_execution(db: Session, kind: str, plan_id: int, revert: bool = False) -> None:
    """Break the result of a plan that just ran, or take that disturbance away again."""
    expected = db.get(Plan, plan_id).expected_state
    if kind == "equipment":
        db.get(Equipment, expected["equipment_id"]).available_quantity += 1 if revert else -1
    elif kind == "vendor":
        db.get(Vendor, expected["to_vendor_id"]).status = "ACTIVE" if revert else "SUSPENDED"
    elif kind == "person":
        workshop = db.scalar(select(Event).where(Event.name == "AI Workshop"))
        row = {"event_id": workshop.id, "person_id": expected["to_person_id"], "assignment_role": "LAST MINUTE"}
        if revert:
            db.delete(db.scalar(select(EventPerson).filter_by(**row)))
        else:
            db.add(EventPerson(**row))
    elif kind == "room":
        event = db.get(Event, expected["event_id"])
        row = {"event_id": 1, "room_id": expected["target_room_id"], "status": "ACTIVE"}
        if revert:
            db.scalar(
                select(Reservation).filter_by(**row).where(Reservation.start_time == event.start_time)
            ).status = "CANCELLED"
        else:
            db.add(Reservation(**row, start_time=event.start_time, end_time=event.end_time))
    db.commit()
