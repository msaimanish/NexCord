"""Failed equipment: assign a spare from stock."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import Equipment, EventEquipment, Plan
from backend.response.actions import new_action
from backend.response.playbooks.base import change, check, count, outcome


def _assigned(db: Session, event_id: int, equipment_id: int) -> int | None:
    return db.scalar(
        select(EventEquipment.quantity).where(
            EventEquipment.event_id == event_id, EventEquipment.equipment_id == equipment_id
        )
    )


def propose(db: Session, impact: dict) -> list[Plan]:
    event, equipment = impact["event"], impact["affected_equipment"]
    if equipment is None or equipment.status != "AVAILABLE" or equipment.available_quantity < 1:
        return []
    assigned = _assigned(db, event.id, equipment.id)
    if assigned is None:
        return []

    spare = equipment.available_quantity
    return [
        Plan(
            incident_id=impact["incident"].id,
            summary=f"Allocate a backup {equipment.name} to {event.name}",
            rationale=(
                f"{event.name} has {assigned} assigned and one has failed. "
                f"There {'is' if spare == 1 else 'are'} {count(spare, 'spare')} in stock, so one can go without causing a shortage."
            ),
            status="PROPOSED",
            risk_level="LOW",
            estimated_cost=0,
            estimated_delay_minutes=5,
            expected_state={
                "event_id": event.id,
                "equipment_id": equipment.id,
                "equipment_name": equipment.name,
                "original_assigned_quantity": assigned,
                "expected_assigned_quantity": assigned + 1,
                "original_available_quantity": spare,
                "expected_available_quantity": spare - 1,
                "changes": [
                    change(f"{equipment.name}s at {event.name}", assigned, assigned + 1),
                    change("Spares in stock", spare, spare - 1),
                ],
            },
            actions=[
                new_action(
                    1,
                    "ASSIGN_BACKUP_EQUIPMENT",
                    f"Assign one spare {equipment.name} to {event.name}.",
                    {"event_id": event.id, "equipment_id": equipment.id, "quantity": 1},
                )
            ],
        )
    ]


def simulate(db: Session, plan: Plan, impact: dict) -> dict:
    expected = plan.expected_state
    equipment = db.get(Equipment, expected["equipment_id"])
    assigned = _assigned(db, expected["event_id"], equipment.id)
    return outcome(
        [
            check("in_service", equipment.status == "AVAILABLE", f"{equipment.name} is {equipment.status.lower()}."),
            check(
                "spare_in_stock",
                equipment.available_quantity >= 1,
                f"Stock has {count(equipment.available_quantity, 'spare')}; 1 needed.",
            ),
            check(
                "plan_is_current",
                assigned == expected["original_assigned_quantity"]
                and equipment.available_quantity == expected["original_available_quantity"],
                "Stock and assignments match what the plan was based on.",
            ),
        ],
        plan,
    )


def verify(db: Session, plan: Plan) -> dict:
    expected = plan.expected_state
    equipment = db.get(Equipment, expected["equipment_id"])
    assigned = _assigned(db, expected["event_id"], equipment.id)
    return outcome(
        [
            check(
                "assigned",
                assigned == expected["expected_assigned_quantity"],
                f"{assigned} assigned; expected {expected['expected_assigned_quantity']}.",
            ),
            check(
                "stock",
                equipment.available_quantity == expected["expected_available_quantity"],
                f"{equipment.available_quantity} in stock; expected {expected['expected_available_quantity']}.",
            ),
        ],
        plan,
    )
