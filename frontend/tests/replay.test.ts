import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { askFor } from "../lib/format.ts";
import { outcomeOf } from "../lib/loop.ts";
import { replaySource, type Recording } from "../lib/replay.ts";

const recording = JSON.parse(readFileSync(new URL("../lib/recording.json", import.meta.url), "utf8")) as Recording;
const fresh = () => replaySource(recording, 0);
const none = () => undefined;

for (const incident of recording.incidents) {
  const ask = { text: "", eventId: incident.event_id, incidentId: incident.id };

  test(`${incident.title}: every choice on screen was recorded`, async () => {
    assert.equal(recording.runs[incident.id].request, askFor(incident.type), "the recorded question is the one the button asks");
    const first = await fresh().run(ask, none);
    assert.equal(first.status, "AWAITING_APPROVAL");
    assert.ok(first.retrieved_context.length > 0 && first.predictions, "guidance and the risk score were recorded");
    for (const plan of first.simulated_plans.filter((item) => item.simulation_success)) {
      const source = fresh();
      const { thread_id: threadId } = await source.run(ask, none);
      const done = await source.decide({ threadId, approved: true, planId: plan.plan_id }, none);
      assert.equal(outcomeOf(done)?.title, "Fixed and verified");
      assert.equal(done.selected_plan?.plan_id, plan.plan_id);
      assert.equal((await source.incidents()).find((item) => item.id === incident.id)?.status, "RESOLVED");
    }
  });

  test(`${incident.title}: rejecting and going wrong both leave it open`, async () => {
    const source = fresh();
    const { thread_id: threadId, selected_plan: plan } = await source.run(ask, none);
    assert.ok(plan && source.twist?.(incident.id, plan.plan_id));
    assert.equal(outcomeOf(await source.decide({ threadId, approved: false, planId: plan.plan_id }, none))?.title, "Rejected");
    assert.equal(outcomeOf(await source.decide({ threadId, approved: true, planId: plan.plan_id, twist: true }, none))?.title, "Undone");
    assert.ok((await source.incidents()).every((item) => item.status === "OPEN"));
    const ids = (await source.history()).map((entry) => entry.id);
    assert.equal(new Set(ids).size, ids.length);
  });
}
