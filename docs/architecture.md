# NexCord Architecture

NexCord is a human-in-the-loop incident commander for live-event operations. Its core lifecycle is **observe → assess → propose → simulate → approve → execute → verify**.

## Components

```mermaid
flowchart TD
    Operator[Operator browser] --> Frontend[Next.js frontend]
    Operator --> API[FastAPI backend]
    API --> Agent[LangGraph incident workflow]
    API --> MCP[MCP server: Streamable HTTP]
    API --> ML[ML / CV service]
    Agent --> MCP
    API --> DB[(PostgreSQL + pgvector)]
    MCP --> DB
    ML --> API
    DB --> History[Plans, executions, verification and audit history]
```

## Request and decision flow

1. The operator opens an event and incident in the frontend.
2. The backend retrieves event, incident, room, equipment, people and other operational state from PostgreSQL. Retrieval and ML components provide supporting context where configured.
3. The agent proposes a response and candidate plan actions.
4. The application simulates the proposed changes against available resources and constraints before execution.
5. The operator explicitly approves the selected plan. Proposal generation alone does not authorize action.
6. The backend calls the self-hosted MCP server over Streamable HTTP for constrained tool execution.
7. The system verifies the resulting state and records execution/verification information. Recovery behavior is available where supported.

## Important boundaries and limitations

- NexCord is a prototype, not a certified life-safety or emergency-response system.
- A human approval gate is part of the designed workflow; do not describe it as comprehensive enterprise authorization/RBAC.
- The local demo uses seeded/sample event data, not a connected real-world venue.
- Native Alexa+ device/partner-console integration was not implemented; NexCord demonstrates its self-hosted MCP server through the project's own UI/client.

## Technology summary

Next.js, React, TypeScript, Python, FastAPI, LangGraph, MCP over Streamable HTTP, PostgreSQL, pgvector, SQLAlchemy, Alembic, PyTorch/Torchvision, OpenCV, Docker Compose.
