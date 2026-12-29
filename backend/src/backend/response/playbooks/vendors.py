"""A vendor cancels: hand the job to another vendor of the same kind."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.models import Event, EventVendor, Plan, Vendor
from backend.response.actions import new_action
from backend.response.playbooks.base import change, check, count, outcome
from backend.services.vendor_service import check_vendor_availability


def _assigned(db: Session, event_id: int, vendor_id: int, service: str) -> bool:
    return (
        db.scalar(
            select(EventVendor.id).where(
                EventVendor.event_id == event_id,
                EventVendor.vendor_id == vendor_id,
                EventVendor.service_type == service,
                EventVendor.status == "ASSIGNED",
            )
        )
        is not None
    )


def propose(db: Session, impact: dict) -> list[Plan]:
    event, gone = impact["event"], impact["affected_vendor"]
    if gone is None:
        return []
    service = db.scalar(
        select(EventVendor.service_type).where(
            EventVendor.event_id == event.id,
            EventVendor.vendor_id == gone.id,
            EventVendor.status == "ASSIGNED",
        )
    )
    if service is None:
        return []

    same_kind = db.scalars(
        select(Vendor)
        .where(Vendor.vendor_type == gone.vendor_type, Vendor.id != gone.id)
        .order_by(Vendor.reliability_score.desc(), Vendor.name)
    )
    label = service.replace("_", " ").capitalize()
    plans = []
    for vendor in same_kind.all():
        if not check_vendor_availability(db, vendor.id, event.start_time, event.end_time)["available"]:
            continue
        plans.append(
            Plan(
                incident_id=impact["incident"].id,
                summary=f"Replace {gone.name} with {vendor.name}",
                rationale=(
                    f"{vendor.name} offers the same service and is free during {event.name}. "
                    f"Agree the price with {vendor.contact_name} before approving: NexCord does not contact vendors."
                ),
                status="PROPOSED",
                risk_level="MEDIUM",
                estimated_cost=None,
                estimated_delay_minutes=0,
                expected_state={
                    "event_id": event.id,
                    "from_vendor_id": gone.id,
                    "to_vendor_id": vendor.id,
                    "service_type": service,
                    "changes": [change(label, gone.name, vendor.name)],
                },
                actions=[
                    new_action(
                        1,
                        "REPLACE_VENDOR",
                        f"Assign {vendor.name} to {event.name} and release {gone.name}.",
                        {
                            "event_id": event.id,
                            "from_vendor_id": gone.id,
                            "to_vendor_id": vendor.id,
                            "service_type": service,
                        },
                    )
                ],
            )
        )
    return plans


def simulate(db: Session, plan: Plan, impact: dict) -> dict:
    expected, event = plan.expected_state, impact["event"]
    gone, vendor = db.get(Vendor, expected["from_vendor_id"]), db.get(Vendor, expected["to_vendor_id"])
    availability = check_vendor_availability(db, vendor.id, event.start_time, event.end_time)
    return outcome(
        [
            check("same_service", vendor.vendor_type == gone.vendor_type, f"{vendor.name} offers the same service."),
            check("available", availability["available"], f"{availability['reason']}."),
            check(
                "current_assignment",
                _assigned(db, event.id, gone.id, expected["service_type"]),
                f"{gone.name} still holds the job on record.",
            ),
        ],
        plan,
    )


def verify(db: Session, plan: Plan) -> dict:
    expected = plan.expected_state
    event, service = db.get(Event, expected["event_id"]), expected["service_type"]
    gone, vendor = db.get(Vendor, expected["from_vendor_id"]), db.get(Vendor, expected["to_vendor_id"])
    assigned = _assigned(db, event.id, vendor.id, service)
    released = not _assigned(db, event.id, gone.id, service)
    booked = check_vendor_availability(db, vendor.id, event.start_time, event.end_time)["conflicts"]
    clashes = [item for item in booked if item["event_id"] != event.id]
    return outcome(
        [
            check("assigned", assigned, f"{vendor.name} {'is' if assigned else 'is not'} assigned."),
            check("released", released, f"{gone.name} {'is released' if released else 'is still assigned'}."),
            check("vendor_active", vendor.status == "ACTIVE", f"{vendor.name} is {vendor.status.lower()}."),
            check("no_clash", not clashes, f"{vendor.name} has {count(len(clashes), 'clashing booking')}."),
        ],
        plan,
    )
