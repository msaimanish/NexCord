"""The only operations a plan may perform, each paired with the way to undo it.

`execute` returns everything `undo` needs, because the world may have moved on
by the time a plan has to be reversed. Neither one commits: the lifecycle does.
"""

from collections.abc import Callable
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import (
    Equipment,
    EventEquipment,
    EventPerson,
    EventVendor,
    PlanAction,
    Reservation,
    Room,
)


def _locked(db: Session, model, id_: int):
    row = db.get(model, id_, with_for_update=True, populate_existing=True)
    if row is None:
        raise ValueError(f"{model.__name__} {id_} not found")
    return row


def active_overlaps(db: Session, room_id: int, start: datetime, end: datetime) -> list[Reservation]:
    return list(
        db.scalars(
            select(Reservation).where(
                Reservation.room_id == room_id,
                Reservation.status == "ACTIVE",
                Reservation.start_time < end,
                Reservation.end_time > start,
            )
        )
    )


# Rooms


def _create_reservation(db: Session, p: dict) -> dict:
    start = datetime.fromisoformat(p["start_time"])
    end = datetime.fromisoformat(p["end_time"])
    # Held until this step commits, so two plans cannot both find the room free.
    _locked(db, Room, p["room_id"])
    if active_overlaps(db, p["room_id"], start, end):
        raise ValueError(f"Room {p['room_id']} already has a reservation at that time.")

    reservation = Reservation(
        event_id=p["event_id"], room_id=p["room_id"], start_time=start, end_time=end, status="ACTIVE"
    )
    db.add(reservation)
    db.flush()
    return {
        "reservation_id": reservation.id,
        "event_id": reservation.event_id,
        "room_id": reservation.room_id,
        "start_time": p["start_time"],
        "end_time": p["end_time"],
        "status": "ACTIVE",
    }


def _undo_create_reservation(db: Session, done: dict) -> dict:
    _locked(db, Reservation, done["reservation_id"]).status = "CANCELLED"
    return {"reservation_id": done["reservation_id"], "status": "CANCELLED"}


def _cancel_reservation(db: Session, p: dict) -> dict:
    found = list(
        db.scalars(
            select(Reservation)
            .where(
                Reservation.event_id == p["event_id"],
                Reservation.room_id == p["room_id"],
                Reservation.status == "ACTIVE",
            )
            .with_for_update()
        )
    )
    if len(found) != 1:
        raise ValueError(f"Expected one active reservation to cancel, found {len(found)}.")

    found[0].status = "CANCELLED"
    return {
        "reservation_id": found[0].id,
        "event_id": p["event_id"],
        "room_id": p["room_id"],
        "status": "CANCELLED",
    }


def _undo_cancel_reservation(db: Session, done: dict) -> dict:
    _locked(db, Reservation, done["reservation_id"]).status = "ACTIVE"
    return {"reservation_id": done["reservation_id"], "status": "ACTIVE"}


# Equipment


def _assign_backup_equipment(db: Session, p: dict) -> dict:
    quantity = int(p.get("quantity", 1))
    equipment = _locked(db, Equipment, p["equipment_id"])
    if equipment.available_quantity < quantity:
        raise ValueError(f"{equipment.available_quantity} available, {quantity} needed.")

    assignment = db.scalar(
        select(EventEquipment)
        .where(EventEquipment.event_id == p["event_id"], EventEquipment.equipment_id == equipment.id)
        .with_for_update()
    )
    if assignment is None:
        raise ValueError(f"The event no longer has any {equipment.name} assigned.")

    assignment.quantity += quantity
    equipment.available_quantity -= quantity
    return {
        "assignment_id": assignment.id,
        "event_id": p["event_id"],
        "equipment_id": equipment.id,
        "equipment_name": equipment.name,
        "quantity": quantity,
        "status": "ASSIGNED",
        "event_assigned_quantity": assignment.quantity,
        "remaining_available_quantity": equipment.available_quantity,
    }


def _undo_assign_backup_equipment(db: Session, done: dict) -> dict:
    equipment = _locked(db, Equipment, done["equipment_id"])
    assignment = _locked(db, EventEquipment, done["assignment_id"])
    assignment.quantity -= done["quantity"]
    equipment.available_quantity += done["quantity"]
    return {"equipment_id": equipment.id, "quantity": done["quantity"], "status": "RELEASED"}


# People


def _reassign_person(db: Session, p: dict) -> dict:
    assignment = db.scalar(
        select(EventPerson)
        .where(
            EventPerson.event_id == p["event_id"],
            EventPerson.person_id == p["from_person_id"],
            EventPerson.assignment_role == p["assignment_role"],
        )
        .with_for_update()
    )
    if assignment is None:
        raise ValueError("The original assignment no longer exists.")

    assignment.person_id = p["to_person_id"]
    return {**p, "assignment_id": assignment.id, "status": "REASSIGNED"}


def _undo_reassign_person(db: Session, done: dict) -> dict:
    _locked(db, EventPerson, done["assignment_id"]).person_id = done["from_person_id"]
    return {"assignment_id": done["assignment_id"], "person_id": done["from_person_id"], "status": "RESTORED"}


# Vendors


def _replace_vendor(db: Session, p: dict) -> dict:
    old = db.scalar(
        select(EventVendor)
        .where(
            EventVendor.event_id == p["event_id"],
            EventVendor.vendor_id == p["from_vendor_id"],
            EventVendor.service_type == p["service_type"],
            EventVendor.status == "ASSIGNED",
        )
        .with_for_update()
    )
    if old is None:
        raise ValueError("The original vendor assignment no longer exists.")

    old.status = "CANCELLED"
    new = EventVendor(
        event_id=p["event_id"],
        vendor_id=p["to_vendor_id"],
        service_type=p["service_type"],
        status="ASSIGNED",
    )
    db.add(new)
    db.flush()
    return {**p, "old_assignment_id": old.id, "new_assignment_id": new.id, "status": "REPLACED"}


def _undo_replace_vendor(db: Session, done: dict) -> dict:
    _locked(db, EventVendor, done["new_assignment_id"]).status = "CANCELLED"
    _locked(db, EventVendor, done["old_assignment_id"]).status = "ASSIGNED"
    return {"assignment_id": done["old_assignment_id"], "status": "RESTORED"}


# action type: (do, undo, name of the undo step)
ACTIONS: dict[str, tuple[Callable, Callable, str]] = {
    "CREATE_RESERVATION": (_create_reservation, _undo_create_reservation, "DELETE_CREATED_RESERVATION"),
    "CANCEL_RESERVATION": (_cancel_reservation, _undo_cancel_reservation, "RESTORE_RESERVATION"),
    "ASSIGN_BACKUP_EQUIPMENT": (
        _assign_backup_equipment,
        _undo_assign_backup_equipment,
        "RELEASE_BACKUP_EQUIPMENT",
    ),
    "REASSIGN_PERSON": (_reassign_person, _undo_reassign_person, "RESTORE_PERSON"),
    "REPLACE_VENDOR": (_replace_vendor, _undo_replace_vendor, "RESTORE_VENDOR"),
}


def new_action(sequence: int, action_type: str, description: str, parameters: dict) -> PlanAction:
    """Build a step. An action without an undo cannot be planned at all."""
    return PlanAction(
        sequence=sequence,
        action_type=action_type,
        description=description,
        parameters=parameters,
        compensation={"action_type": ACTIONS[action_type][2]},
        status="PENDING",
    )


def execute(db: Session, action: PlanAction) -> dict:
    if action.action_type not in ACTIONS:
        raise ValueError(f"Unsupported action type: {action.action_type}")
    result = ACTIONS[action.action_type][0](db, action.parameters or {})
    db.flush()
    return {"action_type": action.action_type, **result}


def undo(db: Session, action: PlanAction, done: dict) -> dict:
    result = ACTIONS[action.action_type][1](db, done)
    db.flush()
    return {"action_type": ACTIONS[action.action_type][2], **result}
