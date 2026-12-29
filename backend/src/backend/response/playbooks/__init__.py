"""One playbook per kind of incident. An incident type with no playbook gets no plan."""

from backend.models import Plan
from backend.response.playbooks import equipment, people, rooms, vendors
from backend.response.playbooks.base import Playbook

PLAYBOOKS: dict[str, Playbook] = {
    "ROOM_DOUBLE_BOOKED": rooms,
    "CROWDING": rooms,
    "EQUIPMENT_FAILURE": equipment,
    "PERSON_UNAVAILABLE": people,
    "VENDOR_CANCELLED": vendors,
}


def playbook_for(incident_type: str) -> Playbook | None:
    return PLAYBOOKS.get(incident_type)


__all__ = ["PLAYBOOKS", "Plan", "Playbook", "playbook_for"]
