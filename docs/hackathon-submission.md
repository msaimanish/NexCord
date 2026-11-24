## Project title

**NexCord: A Human-in-the-Loop Incident Commander for Live Events**

## Primary track

Alexa+ — self-hosted MCP server / project-owned UI demonstration.

## Short tagline

A human-in-the-loop incident commander that turns live-event disruptions into simulated, approval-gated actions and verifies the outcome through MCP tools.

## Project description

Live events rely on rooms, staff, vendors, schedules and equipment being available at the right time. A failed projector, room conflict, unavailable team member or overcrowded room can create cascading operational problems. Responders need more than a chatbot suggestion: they need a plan grounded in operational context, an understanding of its impact, and a controlled way to carry it out.

NexCord is an agentic incident-response system for event operations. It gathers event and resource context, retrieves relevant operational knowledge, proposes candidate plans, simulates their impact, and pauses for explicit human approval. After approval, the backend invokes constrained tools through a self-hosted Model Context Protocol (MCP) server over Streamable HTTP, then verifies the resulting state. Plan, execution and verification history are persisted for inspection.

The demo uses a seeded Robotics Final scenario with a projector failure. NexCord proposes allocating a backup projector, simulates the resource change, waits for operator approval, executes the approved action and checks the resulting assignment.

## Built with

Next.js, React, TypeScript, Python, FastAPI, LangGraph, MCP over Streamable HTTP, PostgreSQL, pgvector, SQLAlchemy, Alembic, PyTorch/Torchvision, OpenCV, Docker Compose and Google Gemini.

## Known limitations

- NexCord is a prototype, not a certified emergency-response or life-safety system.
- The demonstration uses seeded/sample event data, not a live venue.
- The project demonstrates its self-hosted MCP server through its own UI/client; it is not a native Alexa+ device or partner-console integration.
- Kubernetes/Helm and the additional hardening phase were excluded.

## Product feedback — draft

Edit based on the tool versions and issues actually experienced.

### MCP Python SDK / self-hosted Streamable HTTP

- **Used for:** Exposing event-operations tools to the agent through a self-hosted MCP server.
- **Worked well:** A common tool interface helped keep agent orchestration separate from execution and verification operations.
- **Needs work:** The required protocol-version support should be clearly surfaced in startup diagnostics and in the test tooling. Documentation should make it easy to exercise `initialize`, `tools/list` and a safe `tools/call` against Streamable HTTP.
- **Onboarding:** A self-hosted server and project-owned client/UI were practical for demonstrating the workflow without partner-only Alexa+ tools.
- **Build again?:** Yes, for an interoperable tool interface, after verifying compatibility with the required protocol revision.

### Alexa+ track / developer experience

- **Used for:** Targeting the track through a self-hosted MCP server, demonstrated through NexCord's own frontend/client.
- **Worked well:** The track's self-hosted MCP path made it possible to build and demonstrate an agentic tool integration without dedicated Amazon hardware.
- **Needs work:** Make partner-only tool/simulator access boundaries and the expected testing path clearer to hackathon participants.
- **Onboarding:** The practical path was implementing the open MCP surface and demonstrating it through a project-owned UI.
- **Build again?:** Yes for the MCP interoperability model; native Alexa+ integration would require access to the partner tooling.

## Final blocker before submitting

Verify the MCP server supports/negotiates MCP protocol version **2025-11-25 or later** over Streamable HTTP and capture evidence of `initialize`, `tools/list` and at least one appropriate `tools/call`. Do not claim Alexa+ native integration. The current project demonstrates the self-hosted MCP approach through its own UI/client.
