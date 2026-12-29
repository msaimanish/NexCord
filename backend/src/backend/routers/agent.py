import json
import logging
from collections.abc import Iterator
from typing import Any

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from backend.agent import runner
from backend.database import SessionLocal
from backend.services.event_service import get_event
from backend.services.incident_service import get_incident

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/agent", tags=["Agent"])


class AgentRunRequest(BaseModel):
    user_request: str = Field(min_length=1, max_length=2000)
    event_id: int
    thread_id: str = Field(min_length=1, max_length=200)
    approved_by_person_id: int = 1
    # Set this to keep the run on one incident. Otherwise the request decides.
    incident_id: int | None = None


class AgentResumeRequest(BaseModel):
    thread_id: str
    approved: bool
    # Any plan that passed simulation in this run. Defaults to the recommended one.
    plan_id: int | None = None
    person_id: int | None = None


def _start(request: AgentRunRequest) -> Iterator[dict[str, Any]]:
    # A short session of its own: a run can take seconds, and must not hold a transaction open.
    with SessionLocal() as db:
        if get_event(db, request.event_id) is None:
            raise HTTPException(status_code=404, detail="Event not found")
        if request.incident_id is not None:
            incident = get_incident(db, request.incident_id)
            if incident is None or incident.event_id != request.event_id:
                raise HTTPException(status_code=404, detail="Incident not found for this event")
    return runner.start(**request.model_dump())


def _decide(request: AgentResumeRequest) -> Iterator[dict[str, Any]]:
    try:
        return runner.decide(**request.model_dump())
    except runner.NotWaiting as exc:
        raise HTTPException(status_code=409, detail=str(exc))


def _last(events: Iterator[dict[str, Any]]) -> dict[str, Any]:
    result = {}
    for event in events:
        result = event
    return result["result"]


def _lines(events: Iterator[dict[str, Any]]) -> StreamingResponse:
    """One JSON object per line: every step as it finishes, then the result."""

    def body() -> Iterator[str]:
        try:
            for event in events:
                yield json.dumps(event, default=str) + "\n"
        except Exception:
            logger.exception("Agent run failed")
            yield json.dumps({"type": "error", "message": "The run stopped before it finished."}) + "\n"

    return StreamingResponse(body(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store"})


@router.post("/run")
def run_agent(request: AgentRunRequest):
    return _last(_start(request))


@router.post("/resume")
def resume_agent(request: AgentResumeRequest):
    return _last(_decide(request))


@router.post("/run/stream")
def stream_run(request: AgentRunRequest):
    return _lines(_start(request))


@router.post("/resume/stream")
def stream_resume(request: AgentResumeRequest):
    return _lines(_decide(request))
