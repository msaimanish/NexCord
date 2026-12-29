"""The whole loop, through the HTTP API and the real MCP server (in process)."""

import json
from itertools import count

import numpy as np
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from backend.agent.intent import requested_type
from backend.agent.mcp_client import NexCordMCPClient
from backend.main import app
from backend.mcp_server import mcp
from backend.models import AuditLog, Equipment, Incident, Plan, Reservation
from backend.services import knowledge_service

ROBOTICS_FINAL = 3
threads = count()
client = TestClient(app)


@pytest.fixture(autouse=True)
def in_process_mcp(monkeypatch):
    monkeypatch.setattr(NexCordMCPClient, "target", mcp)


def run(request: str, event_id: int = ROBOTICS_FINAL, **extra) -> dict:
    body = {"user_request": request, "event_id": event_id, "thread_id": f"test-{next(threads)}", **extra}
    response = client.post("/api/v1/agent/run", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def decide(result: dict, approved: bool, **extra) -> dict:
    response = client.post(
        "/api/v1/agent/resume", json={"thread_id": result["thread_id"], "approved": approved, **extra}
    )
    assert response.status_code == 200, response.text
    return response.json()


@pytest.mark.parametrize(
    ("request_text", "action"),
    [
        ("The robotics judge is unavailable, find a replacement", "REASSIGN_PERSON"),
        ("Projector failure in C-204", "ASSIGN_BACKUP_EQUIPMENT"),
        ("The room is double booked", "CREATE_RESERVATION"),
        ("C-204 is overcrowded", "CREATE_RESERVATION"),
    ],
)
def test_the_plan_answers_the_question(request_text, action):
    result = run(request_text)
    assert result["status"] == "AWAITING_APPROVAL"
    assert result["selected_plan"]["actions"][0]["action_type"] == action


def test_no_safe_plan_never_turns_into_a_different_plan(db):
    """Asking about the judge used to propose moving rooms."""
    for projector in db.scalars(select(Equipment)):
        projector.available_quantity = 0
    db.commit()
    result = run("The projector failed")
    assert result["status"] == "NO_VALID_PLAN"
    assert result["selected_plan"] is None
    assert result["candidate_plans"] == []
    assert "Projector failure in C-204" in result["response"]


def test_asking_about_something_that_is_not_happening():
    result = run("The caterer cancelled")
    assert result["status"] == "NO_VALID_PLAN"
    assert result["no_plan_reason"] == "This event has no open vendor incident."


def test_a_named_incident_beats_the_words(incident):
    result = run("projector projector projector", incident_id=incident("PERSON_UNAVAILABLE").id)
    assert result["selected_plan"]["actions"][0]["action_type"] == "REASSIGN_PERSON"


def test_approve_execute_verify(db, incident):
    done = decide(run("Projector failure"), True)
    assert done["status"] == "APPROVED"
    assert done["execution_result"]["success"] is True
    assert done["verification_result"]["success"] is True
    assert done["recovery_result"] is None
    assert incident("EQUIPMENT_FAILURE").status == "RESOLVED"

    again = run("Projector failure")
    assert again["status"] == "NO_VALID_PLAN", "a fixed incident must not be fixed twice"


def test_reject_changes_nothing_and_is_recorded(db):
    waiting = run("Projector failure")
    before = db.scalar(select(Equipment.available_quantity).where(Equipment.name == "Projector"))
    done = decide(waiting, False)
    assert done["status"] == "REJECTED"
    assert done["execution_result"] is None
    db.expire_all()
    assert db.scalar(select(Equipment.available_quantity).where(Equipment.name == "Projector")) == before
    assert db.scalar(select(AuditLog.actor_type).where(AuditLog.action == "plan.rejected")) == "HUMAN"


def test_the_operator_may_choose_another_plan(db):
    waiting = run("The room is double booked")
    other = next(p for p in waiting["simulated_plans"] if p != waiting["selected_plan"])
    done = decide(waiting, True, plan_id=other["plan_id"])
    assert done["selected_plan"]["plan_id"] == other["plan_id"]
    assert done["verification_result"]["success"] is True
    assert db.get(Plan, other["plan_id"]).status == "VERIFIED"


def test_a_plan_from_elsewhere_is_refused():
    done = decide(run("Projector failure"), True, plan_id=9999)
    assert done["status"] == "APPROVAL_FAILED"
    assert done["execution_result"] is None


def _cancel_booking(db):
    db.scalar(select(Reservation).where(Reservation.event_id == ROBOTICS_FINAL)).status = "CANCELLED"
    db.commit()


def test_a_plan_that_went_stale_while_waiting_is_refused(db):
    waiting = run("The room is double booked")
    _cancel_booking(db)
    done = decide(waiting, True)
    assert done["status"] == "APPROVAL_FAILED"
    assert "Things changed while this plan was waiting." in done["no_plan_reason"]
    assert done["execution_result"] is None


def test_a_step_that_fails_is_rolled_back(db, monkeypatch):
    waiting = run("The room is double booked")
    real = NexCordMCPClient.call

    def booking_vanishes_first(self, tool, arguments):
        if tool == "commit_plan":
            _cancel_booking(db)
        return real(self, tool, arguments)

    monkeypatch.setattr(NexCordMCPClient, "call", booking_vanishes_first)
    done = decide(waiting, True)
    assert done["execution_result"]["success"] is False
    assert done["verification_result"] is None
    assert done["recovery_result"]["success"] is True
    db.expire_all()
    active = select(Reservation).where(Reservation.event_id == ROBOTICS_FINAL, Reservation.status == "ACTIVE")
    assert db.scalars(active).all() == []


def test_a_decision_counts_once():
    waiting = run("Projector failure")
    decide(waiting, True)
    repeat = client.post("/api/v1/agent/resume", json={"thread_id": waiting["thread_id"], "approved": True})
    assert repeat.status_code == 409


def test_deciding_on_an_unknown_run():
    response = client.post("/api/v1/agent/resume", json={"thread_id": "nobody", "approved": True})
    assert response.status_code == 409


def test_it_works_without_gemini_or_the_risk_model():
    result = run("Projector failure")
    assert result["response_source"] == "nexcord"
    assert result["predictions"] is None
    assert "The plan passed all 3 checks." in result["response"]


def test_mcp_down_is_reported_not_hidden(db, monkeypatch, incident):
    waiting = run("Projector failure")
    monkeypatch.setattr(NexCordMCPClient, "target", "http://127.0.0.1:9/mcp")
    done = decide(waiting, True)
    assert done["execution_result"]["success"] is False
    assert "could not be reached" in done["execution_result"]["error"]
    assert done["execution_result"]["started"] is False
    assert done["verification_result"] is None
    assert incident("EQUIPMENT_FAILURE").status == "OPEN"
    assert db.get(Plan, done["selected_plan"]["plan_id"]).status == "SUPERSEDED"


def test_losing_contact_after_the_plan_ran_is_not_called_unchanged(db, monkeypatch):
    waiting = run("Projector failure")
    real = NexCordMCPClient.call

    def runs_then_drops(self, tool, arguments):
        real(self, tool, arguments)
        return {"success": False, "unreachable": True, "error": "The MCP server could not be reached."}

    monkeypatch.setattr(NexCordMCPClient, "call", runs_then_drops)
    done = decide(waiting, True)
    assert done["execution_result"]["started"] is True
    assert "already started" in done["execution_result"]["error"]
    assert db.get(Plan, done["selected_plan"]["plan_id"]).status == "EXECUTED"


def test_streaming_reports_every_step_then_the_result():
    body = {"user_request": "Projector failure", "event_id": ROBOTICS_FINAL, "thread_id": "stream-1"}
    lines = client.post("/api/v1/agent/run/stream", json=body).text.splitlines()
    events = [json.loads(line) for line in lines]
    assert [e["node"] for e in events[:-1]] == [
        "observe", "detect", "predict", "retrieve", "analyze_impact",
        "generate_plans", "simulate", "select_plan", "reason",
    ]  # fmt: skip
    assert all(e["summary"] for e in events[:-1])
    assert events[-1]["result"]["status"] == "AWAITING_APPROVAL"


def test_unknown_event_or_mismatched_incident_is_a_404(incident):
    base = {"user_request": "Help", "thread_id": "x"}
    assert client.post("/api/v1/agent/run", json={**base, "event_id": 99}).status_code == 404
    wrong = {**base, "event_id": ROBOTICS_FINAL, "incident_id": incident("VENDOR_CANCELLED").id}
    assert client.post("/api/v1/agent/run", json=wrong).status_code == 404


def test_approving_through_the_wrong_incident_changes_nothing(db, incident):
    plan = run("Projector failure")["selected_plan"]
    wrong = incident("VENDOR_CANCELLED").id
    url = f"/api/v1/incidents/{wrong}/plans/{plan['plan_id']}/approve"
    assert client.post(url, json={"approved_by_person_id": 1}).status_code == 400
    assert db.get(Plan, plan["plan_id"]).status == "PROPOSED"


def test_audit_endpoint_names_the_person(incident):
    decide(run("Projector failure"), True)
    entries = client.get("/api/v1/audit", params={"incident_id": incident("EQUIPMENT_FAILURE").id}).json()
    approval = next(e for e in entries if e["action"] == "plan.approved")
    assert approval["actor_name"] == "Ananya Rao"
    assert entries[0]["action"] == "incident.resolved"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Find a new judge", "PERSON_UNAVAILABLE"),
        ("the caterer pulled out", "VENDOR_CANCELLED"),
        ("The AI Workshop is overcrowded. Find a room with enough capacity.", "CROWDING"),
        ("The Robotics Final has a room conflict.", "ROOM_DOUBLE_BOOKED"),
        ("What is going on?", None),
        ("I misjudged the time", None),
    ],
)
def test_intent(text, expected):
    assert requested_type(text) == expected


def test_incident_dates_survive(db):
    assert all(i.detected_at for i in db.scalars(select(Incident)))


def test_guidance_reaches_the_answer(db, monkeypatch):
    class FakeModel:
        def encode(self, texts, **_):
            one = np.ones(384) / np.sqrt(384)
            return one if isinstance(texts, str) else np.stack([one] * len(texts))

    monkeypatch.setattr(knowledge_service, "get_embedding_model", FakeModel)
    document = knowledge_service.PROJECT_ROOT / "data" / "knowledge" / "venue_rules.md"
    first = knowledge_service.ingest_document(db, document).id
    assert knowledge_service.ingest_document(db, document).id == first, "loading again must not duplicate"

    context = run("The room is double booked")["retrieved_context"]
    assert {item["document_name"] for item in context} == {"venue_rules.md"}
