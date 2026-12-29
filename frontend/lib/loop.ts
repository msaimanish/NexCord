import type { NodeName, RunResult, Step } from "./types.ts";

export type Phase = "idle" | "analysing" | "waiting" | "acting" | "done";
export type StationState = "todo" | "active" | "done" | "failed" | "skipped";

type Station = { id: string; label: string; nodes: NodeName[] };

export const BEFORE: Station[] = [
  { id: "observe", label: "Observe", nodes: ["observe"] },
  { id: "detect", label: "Detect", nodes: ["detect"] },
  { id: "assess", label: "Assess", nodes: ["predict", "retrieve", "analyze_impact"] },
  { id: "plan", label: "Plan", nodes: ["generate_plans"] },
  { id: "simulate", label: "Simulate", nodes: ["simulate"] },
  { id: "choose", label: "Choose", nodes: ["select_plan", "reason"] },
];

export const AFTER: Station[] = [
  { id: "execute", label: "Execute", nodes: ["execute"] },
  { id: "verify", label: "Verify", nodes: ["verify"] },
];

export type Gate = "open" | "waiting" | "closed" | "refused";
export type Undo = "none" | "running" | "done" | "failed";

export type LoopView = {
  stations: { id: string; label: string; state: StationState }[];
  gate: Gate;
  undo: Undo;
};

/** What the loop looks like, worked out only from steps that really finished. */
export function loopView(steps: Step[], phase: Phase): LoopView {
  const seen = new Map(steps.map((step) => [step.node, step]));
  const approval = seen.get("approval");
  const running = phase === "analysing" || phase === "acting";
  let activeTaken = false;

  const stations = [...BEFORE, ...AFTER].map((station) => {
    const finished = station.nodes.map((node) => seen.get(node)).filter((step) => step !== undefined);
    const beyondGate = AFTER.some((item) => item.id === station.id);
    let state: StationState = "todo";
    if (finished.some((step) => !step.ok)) state = "failed";
    else if (finished.length === station.nodes.length) state = "done";
    else if (running && !activeTaken && !seen.has("recover")) {
      const allowed = beyondGate ? approval?.ok === true && !failedBefore(seen) : phase === "analysing";
      if (allowed) {
        state = "active";
        activeTaken = true;
      }
    }
    if (state === "todo" && phase === "done") state = "skipped";
    return { id: station.id, label: station.label, state };
  });

  const recovery = seen.get("recover");
  let undo: Undo = "none";
  if (recovery) undo = recovery.ok ? "done" : "failed";
  else if (phase === "acting" && failedBefore(seen)) undo = "running";

  let gate: Gate = "open";
  if (approval) gate = approval.ok ? "closed" : "refused";
  else if (phase === "waiting") gate = "waiting";

  return { stations, gate, undo };
}

function failedBefore(seen: Map<NodeName, Step>): boolean {
  return seen.get("execute")?.ok === false || seen.get("verify")?.ok === false;
}

export type Tone = "good" | "bad" | "undone" | "neutral";
export type Outcome = { tone: Tone; title: string; detail: string };

/** The one sentence an operator needs once a run is over. Null while it is not. */
export function outcomeOf(result: RunResult): Outcome | null {
  const { status, execution_result: ran, verification_result: checked, recovery_result: undone } = result;
  if (status === "AWAITING_APPROVAL") return null;
  if (status === "REJECTED") {
    return { tone: "neutral", title: "Rejected", detail: "Nothing was changed. The incident is still open." };
  }
  if (status === "NO_VALID_PLAN") {
    return { tone: "neutral", title: "No safe plan", detail: result.no_plan_reason ?? "Nothing was changed." };
  }
  if (status !== "APPROVED" || !ran) {
    return {
      tone: "bad",
      title: "Not approved",
      detail: `${result.no_plan_reason ?? "The approval could not be recorded."} Nothing was changed.`,
    };
  }
  if (undone) {
    return undone.success
      ? {
          tone: "undone",
          title: "Undone",
          detail: `${ran.success ? "The result did not pass its checks" : "A step failed"}, so NexCord put everything back. The incident is still open.`,
        }
      : {
          tone: "bad",
          title: "Needs you now",
          detail: `The plan went wrong and could not be undone: ${undone.error ?? undone.execution?.error_message ?? "unknown reason"}`,
        };
  }
  if (!ran.success) {
    return { tone: "bad", title: "Did not run", detail: `${ran.error ?? "The plan could not start."} Check the incident before trying again.` };
  }
  if (checked?.success) {
    return { tone: "good", title: "Fixed and verified", detail: "The change is in place, and every check on the result passed." };
  }
  return {
    tone: "bad",
    title: "Not verified",
    detail: `The change was made, but NexCord could not check it: ${checked?.error ?? "unknown reason"} Please check it yourself.`,
  };
}
