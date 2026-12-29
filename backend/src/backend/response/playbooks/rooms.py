"""Double bookings and crowding: move the event to a room that fits it."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import Event, Plan, Reservation, Room
from backend.response.actions import active_overlaps, new_action
from backend.response.playbooks.base import change, check, count, outcome
from backend.services.room_service import find_available_rooms


def required_capacity(impact: dict) -> int:
    """The larger of planned attendance and observed occupancy (venue rules)."""
    room = impact["affected_room"]
    observed = [
        incident.extra_data["observed_occupancy"]
        for incident in impact["incidents"]
        if incident.type == "CROWDING"
        and incident.status == "OPEN"
        and incident.room_id == (room.id if room else None)
        and isinstance((incident.extra_data or {}).get("observed_occupancy"), int)
    ]
    return max([impact["event"].expected_attendees or 1, *observed])


def propose(db: Session, impact: dict) -> list[Plan]:
    event, source = impact["event"], impact["affected_room"]
    if source is None:
        return []

    needed = required_capacity(impact)
    plans = []
    for room in find_available_rooms(db, event.start_time, event.end_time, needed):
        if room.id == source.id:
            continue
        plans.append(
            Plan(
                incident_id=impact["incident"].id,
                summary=f"Move {event.name} from {source.name} to {room.name}",
                rationale=(
                    f"{room.name} seats {room.capacity} and is free for the whole event. "
                    f"{event.name} needs {needed} seats; {source.name} has {source.capacity}."
                ),
                status="PROPOSED",
                risk_level="LOW",
                estimated_cost=0,
                estimated_delay_minutes=0,
                expected_state={
                    "event_id": event.id,
                    "source_room_id": source.id,
                    "source_room": source.name,
                    "target_room_id": room.id,
                    "target_room": room.name,
                    "required_capacity": needed,
                    "changes": [
                        change("Room", source.name, room.name),
                        change("Seats", source.capacity, room.capacity),
                    ],
                },
                actions=[
                    new_action(
                        1,
                        "CREATE_RESERVATION",
                        f"Reserve {room.name} for {event.name}, at the same time.",
                        {
                            "event_id": event.id,
                            "room_id": room.id,
                            "start_time": event.start_time.isoformat(),
                            "end_time": event.end_time.isoformat(),
                        },
                    ),
                    new_action(
                        2,
                        "CANCEL_RESERVATION",
                        f"Cancel the {event.name} reservation in {source.name}.",
                        {"event_id": event.id, "room_id": source.id},
                    ),
                ],
            )
        )
    return plans


def _held(db: Session, event_id: int, room_id: int) -> int:
    rows = db.scalars(
        select(Reservation.id).where(
            Reservation.event_id == event_id,
            Reservation.room_id == room_id,
            Reservation.status == "ACTIVE",
        )
    )
    return len(rows.all())


def simulate(db: Session, plan: Plan, impact: dict) -> dict:
    expected = plan.expected_state
    event = impact["event"]
    room = db.get(Room, expected["target_room_id"])
    needed = required_capacity(impact)
    clashes = active_overlaps(db, room.id, event.start_time, event.end_time)
    held = _held(db, event.id, expected["source_room_id"])
    return outcome(
        [
            check("room_open", room.status == "AVAILABLE", f"{room.name} is {room.status.lower()}."),
            check("room_fits", room.capacity >= needed, f"{room.name} seats {room.capacity}; {needed} needed."),
            check(
                "room_free",
                not clashes,
                f"{room.name} is free for the whole event."
                if not clashes
                else f"{room.name} has {count(len(clashes), 'overlapping reservation')}.",
            ),
            check(
                "current_booking",
                held == 1,
                f"{event.name} holds {count(held, 'reservation')} in {expected['source_room']}.",
            ),
        ],
        plan,
    )


def verify(db: Session, plan: Plan) -> dict:
    expected = plan.expected_state
    event = db.get(Event, expected["event_id"])
    source, target = expected["source_room"], expected["target_room"]
    new = _held(db, event.id, expected["target_room_id"])
    old = _held(db, event.id, expected["source_room_id"])
    others = [
        item
        for item in active_overlaps(db, expected["target_room_id"], event.start_time, event.end_time)
        if item.event_id != event.id
    ]
    return outcome(
        [
            check("new_booking", new == 1, f"{event.name} holds {count(new, 'reservation')} in {target}."),
            check("old_booking", old == 0, f"{event.name} holds {count(old, 'reservation')} in {source}."),
            check("no_clash", not others, f"{target} has {count(len(others), 'overlapping event')}."),
        ],
        plan,
    )
