"""Each step of the loop. A node reads the state and returns only what it adds."""

import json
import logging
import os

import httpx
from langgraph.types import interrupt

from backend.agent.intent import LABELS, requested_type
from backend.agent.llm_client import LLMClient, LLMUnavailable
from backend.agent.mcp_client import NexCordMCPClient
from backend.agent.state import AgentState
from backend.config import settings
from backend.database import SessionLocal
from backend.schemas.event_state import OperationalStateRead
from backend.schemas.incident import IncidentImpactRead
from backend.services.event_service import get_event_operational_state
from backend.services.incident_service import analyze_incident_impact
from backend.services.knowledge_service import query_knowledge
from backend.services.plan_service import (
    approve_plan,
    generate_candidate_plans,
    reject_plan,
    simulate_plan,
    withdraw_approval,
)

logger = logging.getLogger(__name__)

SEVERITY = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
RISK = {"LOW": 0, "MEDIUM": 1, "HIGH": 2}


def observe_node(state: AgentState) -> dict:
    with SessionLocal() as db:
        event_state = get_event_operational_state(db, state["event_id"])
        if event_state is None:
            raise ValueError(f"Event {state['event_id']} not found")
        snapshot = OperationalStateRead.model_validate(event_state, from_attributes=True)
    return {"event_state": snapshot.model_dump(mode="json")}


def detect_node(state: AgentState) -> dict:
    """Keep only open incidents this request is about."""
    problems = [i for i in state["event_state"]["incidents"] if i["status"] == "OPEN"]
    reason = "This event has no open incidents."

    if state.get("incident_id") is not None:
        problems = [i for i in problems if i["id"] == state["incident_id"]]
        reason = "This incident is already closed."
    else:
        wanted = requested_type(state["user_request"])
        if wanted is not None:
            problems = [i for i in problems if i["type"] == wanted]
            reason = f"This event has no open {LABELS[wanted]} incident."

    problems.sort(key=lambda i: (SEVERITY.get(i["severity"].upper(), 9), i["id"]))
    return {
        "detected_problems": [
            {
                "incident_id": i["id"],
                "type": i["type"],
                "severity": i["severity"],
                "source": i["source"],
                "title": i["title"],
                "summary": i["description"],
            }
            for i in problems
        ],
        "no_plan_reason": None if problems else reason,
    }


def predict_node(state: AgentState) -> dict:
    """Ask the risk model. It informs the operator, so the loop works without it."""
    try:
        response = httpx.post(
            f"{settings.ml_url}/predict", json={"event_id": state["event_id"]}, timeout=10.0
        )
        response.raise_for_status()
        return {"predictions": response.json()["prediction"]}
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        logger.warning("Risk model unavailable: %s", exc)
        return {"predictions": None}


def retrieve_node(state: AgentState) -> dict:
    kinds = ", ".join(LABELS.get(p["type"], p["type"]) for p in state["detected_problems"])
    query = f"Guidance for {kinds or 'event operations'}. {state['user_request']}"
    try:
        with SessionLocal() as db:
            return {"retrieved_context": query_knowledge(db, query, top_k=3)["results"]}
    except Exception as exc:  # the embedding model may be missing or offline
        logger.warning("Knowledge search unavailable: %s", exc)
        return {"retrieved_context": []}


def analyze_impact_node(state: AgentState) -> dict:
    impacts = []
    with SessionLocal() as db:
        for problem in state["detected_problems"]:
            impact = analyze_incident_impact(db, problem["incident_id"])
            if impact is None:
                continue
            data = IncidentImpactRead.model_validate(impact, from_attributes=True).model_dump(mode="json")
            impacts.append(
                {
                    "incident_id": problem["incident_id"],
                    "type": problem["type"],
                    "severity": problem["severity"],
                    "impact_facts": data["impact_facts"],
                    "affected_room": data["affected_room"],
                    "affected_vendor": data["affected_vendor"],
                    "affected_person": data["affected_person"],
                    "affected_equipment": data["affected_equipment"],
                    "conflicting_reservation_count": len(data["conflicting_reservations"]),
                    "active_reservation_count": len(data["active_reservations"]),
                }
            )
    return {"incident_impacts": impacts}


def serialize_plan(plan) -> dict:
    return {
        "plan_id": plan.id,
        "incident_id": plan.incident_id,
        "summary": plan.summary,
        "rationale": plan.rationale,
        "status": plan.status,
        "risk_level": plan.risk_level,
        "estimated_cost": plan.estimated_cost,
        "estimated_delay_minutes": plan.estimated_delay_minutes,
        "expected_state": plan.expected_state,
        "actions": [
            {
                "sequence": action.sequence,
                "action_type": action.action_type,
                "description": action.description,
                "parameters": action.parameters,
            }
            for action in sorted(plan.actions, key=lambda item: item.sequence)
        ],
    }


def generate_plans_node(state: AgentState) -> dict:
    plans = []
    with SessionLocal() as db:
        for problem in state["detected_problems"]:
            plans += [serialize_plan(p) for p in generate_candidate_plans(db, problem["incident_id"]) or []]
    return {"candidate_plans": plans}


def simulate_node(state: AgentState) -> dict:
    simulated = []
    with SessionLocal() as db:
        for candidate in state.get("candidate_plans", []):
            plan = simulate_plan(db, candidate["plan_id"])
            if plan is None:
                continue
            result = plan.simulation_result or {}
            simulated.append(
                {**candidate, "simulation_result": result, "simulation_success": result.get("success", False)}
            )
    return {"simulated_plans": simulated}


def select_plan_node(state: AgentState) -> dict:
    """Most serious incident first, then lowest risk, delay and cost. Unknown cost ranks last."""
    severity = {
        p["incident_id"]: SEVERITY.get(p["severity"].upper(), 9) for p in state.get("detected_problems", [])
    }

    def rank(plan: dict) -> tuple:
        delay, cost = plan.get("estimated_delay_minutes"), plan.get("estimated_cost")
        return (
            severity.get(plan["incident_id"], 9),
            RISK.get(plan.get("risk_level"), 9),
            float("inf") if delay is None else delay,
            float("inf") if cost is None else cost,
            plan["plan_id"],
        )

    passed = [plan for plan in state.get("simulated_plans", []) if plan["simulation_success"]]
    if passed:
        return {"selected_plan": min(passed, key=rank)}
    return {
        "selected_plan": None,
        "approval_status": "NO_VALID_PLAN",
        "no_plan_reason": state.get("no_plan_reason")
        or "NexCord found no replacement that passes every check, so it is not proposing one.",
    }


PROMPT = """You are NexCord, helping an operator run a live event.

The operator asked: {request}

Facts, as JSON. Use nothing else:
{facts}

Write at most 90 words of plain prose for someone in a hurry. No headings, no lists, no Markdown.
Say what is wrong and why it matters, then what the selected plan does and why it is the best option.
If there is no selected plan, say so and give the reason.
Nothing has been carried out. Never say or imply that it has. Do not invent facts or promises.
If the facts include relevant guidance, name the rule that applies."""


def _plain_summary(state: AgentState) -> str:
    problems, plan = state.get("detected_problems", []), state.get("selected_plan")
    if plan is None:
        lead = f"{problems[0]['title']}. " if problems else ""
        return lead + state["no_plan_reason"]
    problem = next(p for p in problems if p["incident_id"] == plan["incident_id"])
    checks = len(plan["simulation_result"]["checks"])
    return (
        f"{problem['title']}. {plan['summary']}. {plan['rationale']} "
        f"The plan passed all {checks} checks."
    )


def reason_node(state: AgentState) -> dict:
    """Explain the choice. The words are Gemini's when it is available; the plan never is."""
    fallback = {"response": _plain_summary(state), "response_source": "nexcord"}
    if os.getenv("NEXCORD_EVAL_MODE") == "1":
        return fallback
    facts = {
        "event": state["event_state"]["event"],
        "problems": state.get("detected_problems"),
        "impact": [i["impact_facts"] for i in state.get("incident_impacts", [])],
        "risk_model": state.get("predictions"),
        "guidance": [c["content"] for c in state.get("retrieved_context", [])],
        "selected_plan": state.get("selected_plan"),
        "other_plans_that_passed": [
            p["summary"]
            for p in state.get("simulated_plans", [])
            if p["simulation_success"] and p != state.get("selected_plan")
        ],
        "no_plan_reason": state.get("no_plan_reason"),
    }
    try:
        text = LLMClient().generate(
            PROMPT.format(request=state["user_request"], facts=json.dumps(facts, indent=1))
        )
        return {"response": text.strip(), "response_source": "gemini"}
    except LLMUnavailable as exc:
        logger.warning("Gemini unavailable, using the plain summary: %s", exc)
        return fallback


def approval_node(state: AgentState) -> dict:
    """Stop here until a person decides. They may pick any plan that passed simulation."""
    selected = state.get("selected_plan")
    if selected is None:
        return {"approval_status": "NO_VALID_PLAN"}

    decision = interrupt(
        {"type": "approval_required", "message": "Approve this plan?", "plan": selected}
    )
    if not isinstance(decision, dict):
        decision = {"approved": decision}

    person_id = decision.get("person_id") or state["approved_by_person_id"]
    choice = decision.get("plan_id") or selected["plan_id"]
    chosen = next(
        (p for p in state["simulated_plans"] if p["plan_id"] == choice and p["simulation_success"]), None
    )
    if chosen is None:
        return {"approval_status": "APPROVAL_FAILED", "no_plan_reason": "That plan is not one of the options."}

    with SessionLocal() as db:
        # Only an exact True is a yes.
        if decision.get("approved") is not True:
            reject_plan(db, chosen["plan_id"], person_id)
            return {"approval_status": "REJECTED", "selected_plan": chosen}
        plan, error = approve_plan(db, chosen["plan_id"], person_id)
    if plan is None:
        return {"approval_status": "APPROVAL_FAILED", "selected_plan": chosen, "no_plan_reason": error}
    return {"approval_status": "APPROVED", "selected_plan": chosen}


def execute_node(state: AgentState) -> dict:
    plan_id = state["selected_plan"]["plan_id"]
    result = NexCordMCPClient().call("commit_plan", {"plan_id": plan_id})
    if result.get("unreachable"):
        # The call may have failed before or after the plan started, so look instead of guessing.
        with SessionLocal() as db:
            withdrawn = withdraw_approval(db, plan_id, result["error"])
        result["started"] = not withdrawn
        result["error"] += (
            " Nothing was changed, and the approval was withdrawn."
            if withdrawn
            else " The plan had already started, so check what changed before doing anything else."
        )
    return {"execution_result": result}


def _execution_id(state: AgentState) -> int:
    return state["execution_result"]["execution"]["id"]


def verify_node(state: AgentState) -> dict:
    return {
        "verification_result": NexCordMCPClient().call(
            "verify_execution", {"execution_id": _execution_id(state)}
        )
    }


def recover_node(state: AgentState) -> dict:
    return {
        "recovery_result": NexCordMCPClient().call(
            "recover_execution", {"execution_id": _execution_id(state)}
        )
    }
