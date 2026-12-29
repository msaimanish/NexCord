"""Record real runs for the web demo.

    DATABASE_URL=.../nexcord_eval python -m scripts.record_replay

Every incident in the seed is run through the real agent, then decided every way a
visitor can decide it: each plan approved, rejected, and approved with something going
wrong straight after. Each recording starts from a freshly seeded database.

Start the API and the risk model on the same database first to include risk scores.
"""

import json
from collections.abc import Iterator
from contextlib import redirect_stdout
from datetime import UTC, datetime
from io import StringIO
from pathlib import Path

from backend.agent import runner
from backend.agent.mcp_client import NexCordMCPClient
from backend.database import SessionLocal
from backend.ingest_knowledge import main as ingest_knowledge
from backend.mcp_server import mcp
from backend.models import Person
from backend.response.audit import list_entries
from backend.schemas.event import EventRead
from backend.schemas.incident import IncidentRead
from backend.services.event_service import list_events
from backend.services.incident_service import analyze_incident_impact, list_incidents
from evaluation import disturb
from evaluation.reset import reset_database

OUTPUT = Path(__file__).resolve().parents[2] / "frontend" / "lib" / "recording.json"
ORGANIZER = 1

# What the button on screen asks. Keep in step with frontend/lib/format.ts.
REQUESTS = {
    "ROOM_DOUBLE_BOOKED": "This room is double booked. Find somewhere else for this event.",
    "CROWDING": "This room is overcrowded. Find one with enough space.",
    "EQUIPMENT_FAILURE": "This equipment has failed. Get the event running again.",
    "PERSON_UNAVAILABLE": "This person cannot make it. Find a replacement.",
    "VENDOR_CANCELLED": "This vendor has cancelled. Find another one.",
}
TWISTS = {
    "ROOM_DOUBLE_BOOKED": ("room", "Another event takes the new room at the same moment."),
    "CROWDING": ("room", "Another event takes the new room at the same moment."),
    "EQUIPMENT_FAILURE": ("equipment", "Someone takes another spare without telling anyone."),
    "PERSON_UNAVAILABLE": ("person", "The replacement gets booked for another event at the same time."),
    "VENDOR_CANCELLED": ("vendor", "The new vendor is suspended right after you approve."),
}


# Part of the API's answer, but not shown on screen.
UNUSED = {"candidate_plans", "approval_request", "incident_impacts"}


def dump(schema, rows) -> list[dict]:
    return [schema.model_validate(row, from_attributes=True).model_dump(mode="json") for row in rows]


def audit_since(count: int) -> tuple[list[dict], int]:
    with SessionLocal() as db:
        entries = list(reversed(list_entries(db, limit=500)))
    return json.loads(json.dumps(entries[count:], default=str)), len(entries)


def collect(events: Iterator[dict], after_execute=None) -> dict:
    steps, result = [], None
    for event in events:
        if event["type"] == "result":
            result = event["result"]
        else:
            steps.append({key: event[key] for key in ("node", "ok", "summary", "ms")})
            # The next step has not started yet: the stream waits for us.
            if after_execute and event["node"] == "execute":
                after_execute()
    kept = {key: value for key, value in result.items() if key not in UNUSED}
    return {"steps": steps, "result": json.loads(json.dumps(kept, default=str))}


def fresh_event() -> None:
    reset_database()
    with redirect_stdout(StringIO()):
        ingest_knowledge()


def play(incident: dict, plan_id: int | None = None, approved: bool = True, twist: str | None = None) -> dict:
    """Run one incident from a clean database, and one decision when asked for."""
    fresh_event()
    thread = f"replay-{incident['id']}-{datetime.now(UTC).timestamp()}"
    request = REQUESTS[incident["type"]]
    start = collect(runner.start(request, incident["event_id"], thread, ORGANIZER, incident["id"]))
    start["audit"], seen = audit_since(0)
    # One name per incident, so any decision recorded for it can follow this start.
    start["result"]["thread_id"] = f"replay-{incident['id']}"
    if plan_id is None:
        return start

    def disturbance() -> None:
        with SessionLocal() as db:
            disturb.after_execution(db, twist, plan_id)

    decision = collect(
        runner.decide(thread, approved, plan_id, ORGANIZER), disturbance if twist else None
    )
    decision["result"]["thread_id"] = f"replay-{incident['id']}"
    decision["audit"], _ = audit_since(seen)
    with SessionLocal() as db:
        decision["resolved"] = [item.id for item in list_incidents(db) if item.status == "RESOLVED"]
    return decision


def main() -> None:
    NexCordMCPClient.target = mcp
    fresh_event()
    with SessionLocal() as db:
        incidents = dump(IncidentRead, list_incidents(db))
        events = dump(EventRead, list_events(db))
        facts = {i["id"]: analyze_incident_impact(db, i["id"])["impact_facts"] for i in incidents}
        operator = db.get(Person, ORGANIZER).name

    play(incidents[0])  # warm up, so recorded timings do not include loading models

    runs = {}
    for incident in incidents:
        start = play(incident)
        plans = [p for p in start["result"]["simulated_plans"] if p["simulation_success"]]
        if not start["result"]["retrieved_context"] or not start["result"]["predictions"]:
            raise SystemExit("Knowledge search or the risk model did not answer. Nothing was saved.")
        kind, description = TWISTS[incident["type"]]
        best = start["result"]["selected_plan"]
        runs[incident["id"]] = {
            "request": REQUESTS[incident["type"]],
            "start": start,
            "decisions": {
                **{str(p["plan_id"]): play(incident, p["plan_id"]) for p in plans},
                **({"reject": play(incident, best["plan_id"], approved=False)} if best else {}),
            },
            "twist": {
                "plan_id": best["plan_id"],
                "description": description,
                "decision": play(incident, best["plan_id"], twist=kind),
            }
            if best
            else None,
        }
        outcomes = {
            key: [step["node"] for step in value["steps"]][-1] for key, value in runs[incident["id"]]["decisions"].items()
        }
        print(incident["title"], outcomes, runs[incident["id"]]["twist"]["decision"]["steps"][-1]["summary"])

    OUTPUT.write_text(
        json.dumps(
            {
                "recorded_at": datetime.now(UTC).isoformat(),
                "operator": operator,
                "incidents": incidents,
                "events": events,
                "facts": facts,
                "runs": runs,
            },
            indent=1,
        )
        + "\n"
    )
    print(f"Wrote {OUTPUT} ({OUTPUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
