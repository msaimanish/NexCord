import assert from "node:assert/strict";
import { test } from "node:test";
import { loopView, outcomeOf } from "../lib/loop.ts";
import type { NodeName, RunResult, Step } from "../lib/types.ts";

const step = (node: NodeName, ok = true): Step => ({ node, ok, summary: node, ms: 1 });
const analysis = (["observe", "detect", "predict", "retrieve", "analyze_impact", "generate_plans", "simulate", "select_plan", "reason"] as const).map((node) => step(node));
const state = (view: ReturnType<typeof loopView>, id: string) => view.stations.find((item) => item.id === id)?.state;

const result = (extra: Partial<RunResult>): RunResult => ({
  thread_id: "t", status: "APPROVED", response: null, response_source: null, selected_plan: null, simulated_plans: [],
  no_plan_reason: null, detected_problems: [], predictions: null, retrieved_context: [],
  execution_result: null, verification_result: null, recovery_result: null, ...extra,
});
const ok = { success: true };

test("a station with several steps stays active until the last one finishes", () => {
  const view = loopView([step("observe"), step("detect"), step("predict")], "analysing");
  assert.equal(state(view, "assess"), "active");
  assert.equal(state(view, "plan"), "todo");
});

test("nothing past the gate moves while a decision is waiting", () => {
  const view = loopView(analysis, "waiting");
  assert.equal(view.gate, "waiting");
  assert.equal(state(view, "execute"), "todo");
});

test("a rejection leaves the gate open and the rest skipped", () => {
  const view = loopView([...analysis, step("approval", false)], "done");
  assert.equal(view.gate, "refused");
  assert.equal(state(view, "execute"), "skipped");
});

test("a failed check is shown as failed, then undone", () => {
  const steps = [...analysis, step("approval"), step("execute"), step("verify", false)];
  assert.equal(loopView(steps, "acting").undo, "running");
  const view = loopView([...steps, step("recover")], "done");
  assert.equal(state(view, "execute"), "done");
  assert.equal(state(view, "verify"), "failed");
  assert.equal(view.undo, "done");
});

test("a failed step never lights up verify", () => {
  const view = loopView([...analysis, step("approval"), step("execute", false)], "acting");
  assert.equal(state(view, "verify"), "todo");
  assert.equal(view.undo, "running");
});

test("the outcome says fixed only when the check passed", () => {
  assert.equal(outcomeOf(result({ execution_result: ok, verification_result: ok }))?.title, "Fixed and verified");
  assert.equal(outcomeOf(result({ execution_result: ok, verification_result: { success: false }, recovery_result: ok }))?.title, "Undone");
  assert.equal(outcomeOf(result({ execution_result: { success: false }, recovery_result: { success: false, error: "x" } }))?.title, "Needs you now");
  assert.equal(outcomeOf(result({ execution_result: { success: false, error: "MCP down." } }))?.title, "Did not run");
  assert.equal(outcomeOf(result({ execution_result: { success: false, started: true, error: "Lost." } }))?.title, "Not confirmed");
  assert.equal(outcomeOf(result({ execution_result: ok, verification_result: { success: false, error: "MCP down." } }))?.title, "Not verified");
  assert.equal(outcomeOf(result({ status: "REJECTED" }))?.title, "Rejected");
  assert.equal(outcomeOf(result({ status: "APPROVAL_FAILED", no_plan_reason: "Taken." }))?.tone, "bad");
  assert.equal(outcomeOf(result({ status: "AWAITING_APPROVAL" })), null);
});
