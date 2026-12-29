from typing import Any, TypedDict


class AgentState(TypedDict, total=False):
    # What was asked
    user_request: str
    event_id: int
    incident_id: int | None
    approved_by_person_id: int

    # What NexCord learned
    event_state: dict[str, Any]
    detected_problems: list[dict[str, Any]]
    predictions: dict[str, Any] | None
    retrieved_context: list[dict[str, Any]]
    incident_impacts: list[dict[str, Any]]

    # What it suggests
    candidate_plans: list[dict[str, Any]]
    simulated_plans: list[dict[str, Any]]
    selected_plan: dict[str, Any] | None
    no_plan_reason: str | None
    response: str
    response_source: str

    # What was decided, and what happened
    approval_status: str | None
    execution_result: dict[str, Any] | None
    verification_result: dict[str, Any] | None
    recovery_result: dict[str, Any] | None
