"""Work out which kind of problem a request is about.

Deliberately simple and predictable: it only ever narrows the search. If it finds
nothing, NexCord looks at every open incident instead of guessing.
"""

import re

KEYWORDS: dict[str, tuple[str, ...]] = {
    "EQUIPMENT_FAILURE": ("projector", "equipment", "device", "display", "screen", "laptop", "speaker", "microphone"),
    "CROWDING": ("crowd", "overcrowd", "capacity", "too many people", "packed"),
    "ROOM_DOUBLE_BOOKED": ("double book", "double-book", "reservation conflict", "room conflict", "booked twice"),
    "PERSON_UNAVAILABLE": ("judge", "staff", "volunteer", "mentor", "person unavailable"),
    "VENDOR_CANCELLED": ("caterer", "catering", "vendor", "supplier"),
}

LABELS: dict[str, str] = {
    "EQUIPMENT_FAILURE": "equipment failure",
    "CROWDING": "crowding",
    "ROOM_DOUBLE_BOOKED": "double booking",
    "PERSON_UNAVAILABLE": "staffing",
    "VENDOR_CANCELLED": "vendor",
}


def requested_type(request: str) -> str | None:
    """The best-supported incident type, or the first one mentioned when tied."""
    text = request.lower()
    found = []
    for incident_type, words in KEYWORDS.items():
        positions = [m.start() for word in words for m in re.finditer(rf"\b{re.escape(word)}", text)]
        if positions:
            found.append((-len(set(positions)), min(positions), incident_type))
    return min(found)[2] if found else None
