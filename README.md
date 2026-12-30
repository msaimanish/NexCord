# NexCord

**An incident commander for live events. It finds a fix, proves it on paper, and waits for a human yes.**

**[Try the demo](https://nexcord-kappa.vercel.app)** in your browser. Nothing to install.

A projector dies, a judge drops out, two events land in the same room. NexCord looks at the whole event, works out what is safe to change, and shows you the plan with its before and after. Nothing happens until a person approves it. Then it carries the plan out, checks the real result, and undoes everything if the check fails.

![A double booking in NexCord. The loop is broken at "You decide", with the plan and Approve and Reject buttons on the right.](docs/images/decision.jpg)

## The loop

**Observe, detect, assess, plan, simulate, choose, _you decide_, execute, verify.**

| Step | What happens |
|---|---|
| Observe, detect | Reads the event's rooms, people, vendors, equipment and open incidents, and keeps to the one you asked about |
| Assess | Scores the risk, finds matching guidance in the venue's own documents, and works out who is affected |
| Plan, simulate | Builds plans from what is really free, then tests each one against the current state |
| Choose | Ranks the plans that passed by risk, delay and cost, and explains the pick |
| **You decide** | The run stops here and is saved. Voice can say no, but a yes always takes a click. On a yes, the plan is tested once more, in case things changed while it waited |
| Execute | Runs the approved steps through the MCP server, one at a time |
| Verify | Compares the real result with what the plan promised, then closes the incident |
| Undo | If a step or a check fails, reverses every change and leaves the incident open |

If nothing safe is possible, NexCord says so. It never offers a fix for a different problem.

![A failed check in NexCord. The loop turns back from Verify, and the outcome says Undone.](docs/images/undone.jpg)

## What it can fix

| Incident | Response | It checks that |
|---|---|---|
| Double booking, crowding | Move the event to another room | The room is open, free for the whole event, and seats the larger of planned and observed attendance |
| Equipment failure | Assign a spare | A spare is in stock |
| Someone unavailable | Hand their role to a person with the same role | They are free and have not been reported away |
| Vendor cancelled | Assign another vendor of the same kind | They are active and not booked elsewhere |

NexCord updates the event's records. It does not call vendors or message people, and it says so in the plan.

## Try it

### Watch recorded runs

Open the [online demo](https://nexcord-kappa.vercel.app), or run it yourself with Node 24. It needs no database, API key or Docker.

```bash
cd frontend && npm ci && npm run dev
```

Open [localhost:3000/replay](http://localhost:3000/replay). These are recordings of real runs. Approve, reject, or tick **Make it go wrong** to see a failed check being undone. `npm run build:demo` turns it into a static site in `frontend/out`.

### Run all of it

You need Docker with Compose.

```bash
git clone https://github.com/msaimanish/NexCord.git && cd NexCord
```

```bash
cp .env.example .env
```

Set `POSTGRES_PASSWORD` in `.env`, then:

```bash
docker compose up --build -d --wait
```

Open [localhost:3000](http://localhost:3000). The first start takes a few minutes: it creates the database, seeds a sample event and loads the guidance documents.

`GEMINI_API_KEY` is optional. With it, Gemini words the explanations. Without it, NexCord writes them from the plan. Gemini never creates, picks or approves a plan.

Upgrading keeps your existing local database.

To check a running copy, `python3 scripts/smoke_test.py` fixes every sample incident through the live API. It changes the sample event, so use `docker compose down -v` afterwards if you want it back as it was. That **deletes everything in the local database**.

## How it is built

```mermaid
flowchart LR
    You[Operator] --> UI[Next.js workspace]
    UI -->|steps streamed as they finish| API[FastAPI + LangGraph]
    API -->|execute, verify, undo| MCP[MCP server]
    API --> ML[Risk model]
    API --> DB[(PostgreSQL + pgvector)]
    MCP --> DB
```

| Folder | What is in it |
|---|---|
| [`backend/src/backend/response`](backend/src/backend/response) | One playbook per incident type, the actions with their undo, and the plan lifecycle |
| [`backend/src/backend/agent`](backend/src/backend/agent) | The LangGraph loop and its human gate |
| [`backend/src/backend/mcp_server.py`](backend/src/backend/mcp_server.py) | 12 MCP tools. There is none for approving |
| [`backend/evaluation`](backend/evaluation) | 64 scenarios and their runner |
| [`frontend`](frontend) | The workspace and the replay |
| [`ml`](ml) | XGBoost risk model, and person detection for occupancy |

More in [docs/architecture.md](docs/architecture.md).

## Tests

```bash
cd backend && uv sync --group test && uv run pytest
```

```bash
cd frontend && npm test
```

The backend tests use a real Postgres, embedded, so there is nothing to set up. They cover the promises above: approval is required, two people approving at once run a plan once, failed checks restore the exact earlier state, and every decision is recorded.

The scenarios run the whole loop, each from a freshly seeded database. All 64 pass, including 17 where something goes wrong and must be undone ([results](backend/evaluation/results.json)). They cover one sample event and skip Gemini, so they show the logic holds, not how it would do at a real venue. To run them, point `DATABASE_URL` at a migrated database with `eval` in its name, because it gets wiped:

```bash
cd backend && uv run python -m evaluation.runner --all
```

## Limits

- This is a prototype. There are no logins: every decision is recorded under the sample organizer, Ananya Rao. Keep it on localhost.
- The risk model is trained on made-up data. Treat its score as a hint. It never affects which plan is chosen.
- Person detection was tried on sample images, not a live camera.
- It is not an emergency or life-safety system.

GITAM TechFest 2026 is used as an example event. NexCord is designed for incident management across live events.

[MIT License](LICENSE).
