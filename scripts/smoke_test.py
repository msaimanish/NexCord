"""Use a running copy of NexCord the way its web page does, and check every answer.

    python3 scripts/smoke_test.py

It fixes the sample incidents, so it changes the sample event. The two extra modes
split the work around a restart: `before-restart` leaves a plan waiting for approval,
and `after-restart` approves that same plan.
"""

import json
import sys
import urllib.error
import urllib.request

API = "http://127.0.0.1:8000"
SITE = "http://127.0.0.1:3000"
WAITING = "smoke-test-waiting"


def call(path: str, body: dict | None = None) -> str:
    request = urllib.request.Request(
        API + path,
        data=json.dumps(body).encode() if body else None,
        headers={"Content-Type": "application/json", "Origin": SITE},
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        allowed = response.headers.get("access-control-allow-origin")
        assert allowed == SITE, f"the web page may not call {path}"
        return response.read().decode()


def get(path: str):
    return json.loads(call("/api/v1" + path))


def stream(path: str, body: dict) -> dict:
    lines = [json.loads(line) for line in call("/api/v1/agent" + path, body).splitlines()]
    assert lines[-1]["type"] == "result", lines[-1]
    return lines[-1]["result"]


def ask(incident: dict, thread: str) -> dict:
    result = stream(
        "/run/stream",
        {
            "user_request": "What should we do?",
            "event_id": incident["event_id"],
            "incident_id": incident["id"],
            "thread_id": thread,
        },
    )
    assert result["status"] == "AWAITING_APPROVAL", f"{incident['title']}: {result['no_plan_reason']}"
    assert result["predictions"], "the risk model did not answer"
    assert result["retrieved_context"], "no guidance was found"
    return result


def decide(thread: str, approved: bool) -> dict:
    return stream("/resume/stream", {"thread_id": thread, "approved": approved})


def open_incidents() -> list[dict]:
    return [item for item in get("/incidents") if item["status"] == "OPEN"]


def check_site() -> None:
    for page in ("/", "/replay"):
        with urllib.request.urlopen(SITE + page, timeout=30) as response:
            assert "NexCord" in response.read().decode(), f"{page} did not load"
    print("The web page loads")


def reject_and_leave_waiting() -> None:
    incidents = open_incidents()
    assert incidents, "nothing is open, so there is nothing to test"
    ask(incidents[0], "smoke-test-reject")
    assert decide("smoke-test-reject", False)["status"] == "REJECTED"
    assert len(open_incidents()) == len(incidents), "rejecting must change nothing"
    print("Rejecting changes nothing")
    ask(incidents[0], WAITING)
    print(f"Waiting for approval: {incidents[0]['title']}")


def approve(thread: str, title: str) -> None:
    done = decide(thread, True)
    assert done["execution_result"]["success"], done["execution_result"]
    assert done["verification_result"]["success"], done["verification_result"]
    print(f"Fixed and verified: {title}: {done['selected_plan']['summary']}")


def approve_waiting_and_fix_the_rest() -> None:
    history = get("/audit")
    assert any(entry["action"] == "plan.rejected" for entry in history), "the history was lost"
    approve(WAITING, "the plan that was waiting")
    try:
        decide(WAITING, True)
        raise AssertionError("a decision was accepted twice")
    except urllib.error.HTTPError as error:
        assert error.code == 409, error.code
    while incidents := open_incidents():
        thread = f"smoke-test-{incidents[0]['id']}"
        ask(incidents[0], thread)
        approve(thread, incidents[0]["title"])
        assert len(open_incidents()) < len(incidents), "a verified fix must close its incident"
    print("Every incident is closed")


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "all"
    check_site()
    if mode in ("all", "before-restart"):
        reject_and_leave_waiting()
    if mode in ("all", "after-restart"):
        approve_waiting_and_fix_the_rest()
