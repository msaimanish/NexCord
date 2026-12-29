"""Someone cannot make it: hand their role to a person who is free."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import Event, EventPerson, Incident, Person, Plan
from backend.response.actions import new_action
from backend.response.playbooks.base import change, check, count, outcome
from backend.services.person_service import check_person_availability


def _reported_away(db: Session, person_id: int) -> bool:
    return (
        db.scalar(
            select(Incident.id).where(
                Incident.person_id == person_id,
                Incident.type == "PERSON_UNAVAILABLE",
                Incident.status == "OPEN",
            )
        )
        is not None
    )


def _holds_role(db: Session, event_id: int, person_id: int, role: str) -> bool:
    return (
        db.scalar(
            select(EventPerson.id).where(
                EventPerson.event_id == event_id,
                EventPerson.person_id == person_id,
                EventPerson.assignment_role == role,
            )
        )
        is not None
    )


def _free(db: Session, person: Person, event: Event) -> bool:
    if _reported_away(db, person.id):
        return False
    return check_person_availability(db, person.id, event.start_time, event.end_time)["available"]


def propose(db: Session, impact: dict) -> list[Plan]:
    event, away = impact["event"], impact["affected_person"]
    if away is None:
        return []
    role = db.scalar(
        select(EventPerson.assignment_role).where(
            EventPerson.event_id == event.id, EventPerson.person_id == away.id
        )
    )
    if role is None:
        return []

    same_role = db.scalars(
        select(Person).where(Person.role == away.role, Person.id != away.id).order_by(Person.name)
    )
    plans = []
    for person in same_role.all():
        if not _free(db, person, event):
            continue
        plans.append(
            Plan(
                incident_id=impact["incident"].id,
                summary=f"Assign {person.name} in place of {away.name}",
                rationale=(
                    f"{person.name} is also a {person.role.lower()} and has nothing else during {event.name}. "
                    "Confirm with them before approving: NexCord does not contact people."
                ),
                status="PROPOSED",
                risk_level="MEDIUM",
                estimated_cost=0,
                estimated_delay_minutes=0,
                expected_state={
                    "event_id": event.id,
                    "from_person_id": away.id,
                    "to_person_id": person.id,
                    "assignment_role": role,
                    "changes": [change(role.capitalize(), away.name, person.name)],
                },
                actions=[
                    new_action(
                        1,
                        "REASSIGN_PERSON",
                        f"Give the {role.lower()} role to {person.name}.",
                        {
                            "event_id": event.id,
                            "from_person_id": away.id,
                            "to_person_id": person.id,
                            "assignment_role": role,
                        },
                    )
                ],
            )
        )
    return plans


def simulate(db: Session, plan: Plan, impact: dict) -> dict:
    expected, event = plan.expected_state, impact["event"]
    away, person = db.get(Person, expected["from_person_id"]), db.get(Person, expected["to_person_id"])
    role = expected["assignment_role"]
    free = _free(db, person, event)
    return outcome(
        [
            check("same_role", person.role == away.role, f"{person.name} is a {person.role.lower()}."),
            check(
                "available",
                free,
                f"{person.name} is free during {event.name}."
                if free
                else f"{person.name} is not free during {event.name}.",
            ),
            check(
                "current_assignment",
                _holds_role(db, event.id, away.id, role),
                f"{away.name} still holds the {role.lower()} role.",
            ),
        ],
        plan,
    )


def verify(db: Session, plan: Plan) -> dict:
    expected = plan.expected_state
    event = db.get(Event, expected["event_id"])
    away, person = db.get(Person, expected["from_person_id"]), db.get(Person, expected["to_person_id"])
    role = expected["assignment_role"]
    assigned = _holds_role(db, event.id, person.id, role)
    released = not _holds_role(db, event.id, away.id, role)
    availability = check_person_availability(db, person.id, event.start_time, event.end_time)
    clashes = [item for item in availability["conflicts"] if item["event_id"] != event.id]
    return outcome(
        [
            check("assigned", assigned, f"{person.name} {'holds' if assigned else 'does not hold'} the role."),
            check("released", released, f"{away.name} {'no longer holds' if released else 'still holds'} the role."),
            check("no_clash", not clashes, f"{person.name} has {count(len(clashes), 'clashing assignment')}."),
        ],
        plan,
    )
