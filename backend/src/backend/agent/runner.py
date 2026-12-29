"""Run the graph and describe each finished step in one plain sentence."""

import time
from collections.abc import Iterator
from typing import Any

from langgraph.types import Command

from backend.agent.graph import get_graph


class NotWaiting(Exception):
    """There is no decision to make on this run."""


def _passed(result: dict | None) -> str:
    checks = (result or {}).get("checks", [])
    good = sum(item["passed"] for item in checks)
    return f"{good} of {len(checks)} checks passed"


def _plural(number: int, noun: str) -> str:
    return f"{number or 'No'} {noun}{'' if number == 1 else 's'}"


def describe(node: str, update: dict[str, Any]) -> str:
    match node:
        case "observe":
            state = update["event_state"]
            return f"{state['event']['name']}: {_plural(state['open_incident_count'], 'open incident').lower()}"
        case "detect":
            found = update["detected_problems"]
            return found[0]["title"] if len(found) == 1 else f"{_plural(len(found), 'incident')} to look at"
        case "predict":
            risk = update["predictions"]
            if not risk:
                return "Risk model offline; carrying on without it"
            return f"Escalation risk {risk['incident_probability']:.0%}" if "incident_probability" in risk else "Risk scored"
        case "retrieve":
            names = {item["document_name"].removesuffix(".md").replace("_", " ") for item in update["retrieved_context"]}
            return f"Read {', '.join(sorted(names))}" if names else "No matching guidance"
        case "analyze_impact":
            facts = [fact for item in update["incident_impacts"] for fact in item["impact_facts"]]
            return facts[0] if facts else "No further impact found"
        case "generate_plans":
            return f"{_plural(len(update['candidate_plans']), 'possible plan')}"
        case "simulate":
            plans = update["simulated_plans"]
            good = sum(plan["simulation_success"] for plan in plans)
            return f"{good} of {len(plans)} passed every check" if plans else "Nothing to simulate"
        case "select_plan":
            plan = update["selected_plan"]
            return plan["summary"] if plan else "No safe plan"
        case "reason":
            return "Explained by Gemini" if update["response_source"] == "gemini" else "Explained from the plan"
        case "approval":
            return {
                "APPROVED": "Approved",
                "REJECTED": "Rejected",
                "NO_VALID_PLAN": "Nothing to approve",
            }.get(update["approval_status"], "Could not approve")
        case "execute":
            result = update["execution_result"]
            if result.get("success"):
                return _plural(len(result["execution"]["result"]["actions"]), "step") + " carried out"
            return (result.get("execution") or {}).get("error_message") or result.get("error", "Failed")
        case "verify":
            result = update["verification_result"]
            if "execution" not in result:
                return result.get("error", "Could not check")
            return _passed(result["execution"]["result"]["verification"])
        case "recover":
            result = update["recovery_result"]
            return "Every change undone" if result.get("success") else "Could not undo; needs a person"
    return node


def succeeded(node: str, update: dict[str, Any]) -> bool:
    """False only when a step ran and did not do its job."""
    if node == "approval":
        return update["approval_status"] == "APPROVED"
    if node in ("execute", "verify", "recover"):
        key = {"execute": "execution", "verify": "verification", "recover": "recovery"}[node]
        return update[f"{key}_result"].get("success") is True
    return True


def final_result(thread_id: str) -> dict[str, Any]:
    snapshot = get_graph().get_state({"configurable": {"thread_id": thread_id}})
    values = snapshot.values
    waiting = snapshot.interrupts[0].value if snapshot.interrupts else None
    keys = (
        "response",
        "response_source",
        "selected_plan",
        "no_plan_reason",
        "predictions",
        "execution_result",
        "verification_result",
        "recovery_result",
        "approval_status",
    )
    lists = ("candidate_plans", "simulated_plans", "detected_problems", "incident_impacts", "retrieved_context")
    return {
        "thread_id": thread_id,
        "status": "AWAITING_APPROVAL" if waiting else values.get("approval_status") or "COMPLETED",
        "approval_request": waiting,
        **{key: values.get(key) for key in keys},
        **{key: values.get(key) or [] for key in lists},
    }


def _stream(graph_input: Any, thread_id: str) -> Iterator[dict[str, Any]]:
    config = {"configurable": {"thread_id": thread_id}}
    started = time.perf_counter()
    for update in get_graph().stream(graph_input, config, stream_mode="updates"):
        now = time.perf_counter()
        for node, values in update.items():
            if node == "__interrupt__":
                continue
            yield {
                "type": "step",
                "node": node,
                "ok": succeeded(node, values or {}),
                "summary": describe(node, values or {}),
                "ms": round((now - started) * 1000),
            }
        started = now
    yield {"type": "result", "result": final_result(thread_id)}


def start(
    user_request: str,
    event_id: int,
    thread_id: str,
    approved_by_person_id: int = 1,
    incident_id: int | None = None,
) -> Iterator[dict[str, Any]]:
    return _stream(
        {
            "user_request": user_request,
            "event_id": event_id,
            "incident_id": incident_id,
            "approved_by_person_id": approved_by_person_id,
        },
        thread_id,
    )


def decide(
    thread_id: str, approved: bool, plan_id: int | None = None, person_id: int | None = None
) -> Iterator[dict[str, Any]]:
    """Checked before streaming starts, so the caller can still answer with an error status."""
    snapshot = get_graph().get_state({"configurable": {"thread_id": thread_id}})
    if not snapshot.interrupts:
        raise NotWaiting("This run is not waiting for a decision.")
    return _stream(
        Command(resume={"approved": approved, "plan_id": plan_id, "person_id": person_id}), thread_id
    )
