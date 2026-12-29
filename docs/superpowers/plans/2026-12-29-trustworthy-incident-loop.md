# Trustworthy incident loop: implementation plan

**Goal:** Deliver the approved design on `refine/trustworthy-incident-loop`.
**Spec:** `docs/superpowers/specs/2026-12-29-trustworthy-incident-loop-design.md`
**Execution:** in one session, test first where there is behaviour to test.

## Constraints

- Keep existing REST paths, MCP tool names and result shapes.
- No destructive test may run against a database whose name lacks `test` or `eval`.
- Voice never calls approve.

## Tasks

- [ ] **1. Response package.** `backend/response/{playbooks/*,actions,lifecycle,audit}.py`; `services/plan_service.py` re-exports. Tests: verified status persists in a new session; incident resolves; second commit refused; recovery after a failed check restores the exact prior state for all four playbooks; second recovery refused; 120 expected people never go to an 80-seat room.
- [ ] **2. Agent.** `agent/intent.py`, `agent/nodes.py`, slim `agent/graph.py`, streaming routes. Tests: judge request yields a person plan; no fallback to another incident; no Gemini key still answers; resuming a finished run is a 409.
- [ ] **3. Setup.** Knowledge loads at startup, MCP hosts from env, seed additions, Next.js 16.5.3.
- [ ] **4. Workspace.** `frontend/lib/*` (types, sources, voice) and `frontend/components/*`. Tests: negated approvals reject.
- [ ] **5. Replay.** `backend/scripts/record_replay.py` writes `frontend/public/replay/*.json` from real runs.
- [ ] **6. Scenarios and CI.** Reproducible harness from a fresh seed; new cases for equipment, people, vendors, failed checks.
- [ ] **7. README and screenshots.**

## Review focus

- Two people approve at once: one execution.
- The backend stops mid-run: the screen says so and never shows success.
- An incident already resolved: no new plan.
- A replacement who is busy at that hour is never proposed.
- The operator says something unrelated while a plan waits: nothing is approved or lost.
