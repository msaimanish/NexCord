import assert from "node:assert/strict";
import { test } from "node:test";
import { interpret } from "../lib/voice.ts";

// Every one of these used to run the plan, or start a new request.
for (const text of ["do not approve it", "don't approve that", "Don’t go ahead", "don't execute it", "no", "wait, stop", "cancel that", "reject it", "not okay", "please do not approve"]) {
  test(`"${text}" says no`, () => assert.deepEqual(interpret(text, true), { kind: "reject" }));
}

for (const text of ["approve", "yes go ahead", "do it", "okay"]) {
  test(`"${text}" still needs a click`, () => assert.deepEqual(interpret(text, true), { kind: "wants-approval" }));
}

test("other speech while a plan waits never decides anything", () => {
  assert.equal(interpret("where is the projector", true).kind, "unclear");
  assert.equal(interpret("the projector is not working", true).kind, "unclear");
  assert.equal(interpret("I was going to ask whether you could approve the other one instead", true).kind, "unclear");
});

test("with nothing waiting, speech is a request", () => {
  assert.deepEqual(interpret(" the projector does not work ", false), { kind: "request", text: "the projector does not work" });
});
