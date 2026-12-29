# NexCord Architecture

NexCord is a human-in-the-loop incident commander for live-event operations. Its core lifecycle is **observe → assess → propose → simulate → approve → execute → verify**.

## Components

```mermaid
flowchart TD
    Operator[Operator browser] --> Frontend[Next.js workspace]
    Frontend --> API[FastAPI backend]
    API --> Agent[LangGraph loop]
    Agent -->|commit, verify, recover| MCP[MCP server: Streamable HTTP]
    Agent --> ML[Risk model]
    Agent --> Response[Response package]
    MCP --> Response
    Response --> DB[(PostgreSQL + pgvector)]
    ML -->|reads event state| API
```

The agent and the MCP server share one set of rules, the `response` package:

- **`playbooks/`**: one module per kind of incident, each with `propose`, `simulate` and `verify`. An incident type without a playbook gets no plan.
- **`actions.py`**: the only operations a plan may perform. Each is paired with its undo, and an action without one cannot be planned.
- **`lifecycle.py`**: moves a plan between states, under a row lock.
- **`audit.py`**: records each decision in the same transaction as the change it describes.

## A plan's life

```mermaid
stateDiagram-v2
    [*] --> PROPOSED
    PROPOSED --> APPROVED: a person approves
    PROPOSED --> SUPERSEDED: no longer valid, or the incident is closed
    APPROVED --> SUPERSEDED: it could not start
    APPROVED --> EXECUTING
    EXECUTING --> EXECUTED: every step ran
    EXECUTING --> FAILED: a step failed
    EXECUTED --> VERIFIED: every check passed, incident closed
    EXECUTED --> FAILED: a check failed
    FAILED --> RECOVERED: every change undone
    FAILED --> RECOVERY_FAILED: needs a person
```

A rejected plan stays `PROPOSED`, with the rejection on record, so the operator can change their mind.

## Decisions worth knowing

- **The gate is saved.** The run pauses in a LangGraph checkpoint in Postgres, so it survives a restart. A decision counts once: answering a finished run returns 409.
- **Approval simulates again.** A plan can wait for hours. If its room, person, vendor or stock is no longer available, it is refused and nothing changes.
- **Only an exact `true` approves.** Voice can reject a plan or ask for approval, but the click is always a person's.
- **Each step commits by itself**, with the details needed to undo it. Recovery undoes them last first, in one transaction: all of it or none.
- **Verify can fail without a rollback.** If the check itself could not run, for example because the MCP server is down, the change may be fine. NexCord says it is unverified and leaves it to a person.
- **Moving an event out of a room** also closes its other double booking or crowding incidents in that room.
- **Gemini, the risk model and knowledge search are optional.** The loop carries on without any of them. None of them can create, choose or approve a plan.

## API for the loop

| Endpoint | Purpose |
|---|---|
| `POST /api/v1/agent/run/stream` | Run up to the gate. One JSON object per line: each step as it finishes, then the result |
| `POST /api/v1/agent/resume/stream` | Send the decision and stream the rest |
| `POST /api/v1/agent/run`, `/resume` | The same, answered in one piece |
| `GET /api/v1/audit` | The record, newest first. Add `?incident_id=` for one incident |

## Replay

`backend/scripts/record_replay.py` runs every sample incident through the real agent and saves each possible decision to `frontend/lib/recording.json`. The replay uses the same screen as the live app, with the recording in place of the API. Steps are spaced out so people can follow them; the timings shown are the recorded ones. Record again after changing plans, checks or wording.

## Important boundaries and limitations

- NexCord is a prototype, not a certified life-safety or emergency-response system.
- There are no logins or roles. Decisions are recorded under the sample organizer.
- The local demo uses seeded/sample event data, not a connected real-world venue.
- Native Alexa+ device/partner-console integration was not implemented; NexCord demonstrates its self-hosted MCP server through the project's own UI/client.

## Technology summary

Next.js, React, TypeScript, Python, FastAPI, LangGraph, MCP over Streamable HTTP, PostgreSQL, pgvector, SQLAlchemy, Alembic, PyTorch/Torchvision, OpenCV, Docker Compose.
