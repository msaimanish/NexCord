import assert from "node:assert/strict";
import { test } from "node:test";
import { readLines } from "../lib/live.ts";
import type { Step } from "../lib/types.ts";

const body = (...chunks: string[]) =>
  new ReadableStream<Uint8Array>({
    start(controller) {
      const encoder = new TextEncoder();
      chunks.forEach((chunk) => controller.enqueue(encoder.encode(chunk)));
      controller.close();
    },
  });

test("lines split across chunks are put back together", async () => {
  const steps: Step[] = [];
  const result = await readLines(body('{"type":"step","node":"obs', 'erve","ok":true,"summary":"x","ms":1}\n{"type":"result",', '"result":{"status":"REJECTED"}}'), (step) => steps.push(step));
  assert.equal(steps[0].node, "observe");
  assert.equal(result.status, "REJECTED");
});

test("a run that stops early is an error, not a success", async () => {
  await assert.rejects(readLines(body('{"type":"step","node":"observe","ok":true,"summary":"x","ms":1}\n'), () => {}), /closed before/);
  await assert.rejects(readLines(body('{"type":"error","message":"Stopped."}\n'), () => {}), /Stopped/);
});
