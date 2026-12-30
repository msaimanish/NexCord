# NexCord: make the loop trustworthy

Approved 2026-12-29, with the web demo.

## Why

NexCord's promise is that nothing changes without a human yes, and that every change is checked and can be undone. Running it showed places where that did not hold. This work makes the promise true, then makes the interface worthy of it.

## What stays

The name, the N mark, the black-and-white interface, voice, the sample tech event scenario, and the stack: LangGraph, MCP, FastAPI, Postgres with pgvector, Gemini, Next.js.

## What changes

1. **Decisions.** Voice can reject but never approve. "Do not approve" is a rejection.
2. **Verify and recover.** Verified results are saved. A failed check can be undone, once, for every kind of action.
3. **The right problem.** A run targets the incident it was asked about. If there is no safe plan, it says so and proposes nothing else.
4. **Closing the loop.** A verified fix resolves its incident and retires the leftover plans.
5. **Venue rules.** A room must fit the larger of planned attendance and observed occupancy.
6. **People and vendors.** Judge and caterer incidents get replacement plans.
7. **Audit.** Every proposal, decision, execution, check and recovery is recorded and shown.
8. **Honest failure.** A missing Gemini key or risk service degrades the answer. It does not break the run.
9. **One workspace.** Incidents, the loop, the plans and the decision share one screen. History comes from the database.
10. **Replay.** The same interface plays recordings of real runs, as a static site with no backend.

## Not doing

Login and roles, contacting real vendors, live cameras, or deploying anything. Publishing the replay is a separate decision.

## Approaches considered

- **Patch the bugs in place.** Quickest, but each incident type is branched through one 3,300-line file, so two more types would make it worse.
- **Playbooks (chosen).** One small file per incident type, with a shared lifecycle for approve, execute, verify and recover.
- **Let the model write plans.** More flexible, but plans would no longer be checkable by construction, which is the point of NexCord.
