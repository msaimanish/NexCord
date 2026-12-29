import type { AuditEntry, EventInfo, Incident, RunResult, Source, Step } from "./types.ts";

type Recorded = { steps: Step[]; result: RunResult };
type RecordedDecision = Recorded & { audit: AuditEntry[]; resolved: number[] };

export type RecordedRun = {
  request: string;
  start: Recorded & { audit: AuditEntry[] };
  /** Keyed by plan id, or "reject". */
  decisions: Record<string, RecordedDecision>;
  /** The same approval, with something going wrong right afterwards. */
  twist: { plan_id: number; description: string; decision: RecordedDecision } | null;
};

export type Recording = {
  recorded_at: string;
  operator: string;
  incidents: Incident[];
  events: EventInfo[];
  facts: Record<string, string[]>;
  runs: Record<string, RecordedRun>;
};

const wait = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

/**
 * Plays back real runs. Steps are spaced out so a person can follow them;
 * the timings shown are the recorded ones.
 */
export function replaySource(recording: Recording, pace = 420): Source {
  let incidents = recording.incidents;
  let history: AuditEntry[] = [];
  const current = new Map<string, string>();
  // NexCord proposes again only after the last plan was used up.
  const proposed = new Set<string>();

  const add = (entries: AuditEntry[]) => {
    const next = history.length + 1;
    history = [...entries.map((entry, index) => ({ ...entry, id: next + index })).reverse(), ...history];
  };
  const play = async (steps: Step[], onStep: (step: Step) => void) => {
    for (const step of steps) {
      await wait(pace);
      onStep(step);
    }
  };

  return {
    live: false,
    incidents: async () => incidents,
    events: async () => recording.events,
    facts: async (id) => recording.facts[id] ?? [],
    history: async () => history,
    operator: async () => recording.operator,
    twist: (incidentId, planId) => {
      const twist = recording.runs[String(incidentId)]?.twist;
      return twist?.plan_id === planId ? twist.description : null;
    },
    async run({ incidentId }, onStep) {
      const run = recording.runs[String(incidentId)];
      if (!run) throw new Error("There is no recording for this incident.");
      await play(run.start.steps, onStep);
      current.set(run.start.result.thread_id, String(incidentId));
      if (!proposed.has(String(incidentId))) add(run.start.audit);
      proposed.add(String(incidentId));
      return run.start.result;
    },
    async decide({ threadId, approved, planId, twist }, onStep) {
      const run = recording.runs[current.get(threadId) ?? ""];
      const decision = twist && approved ? run?.twist?.decision : run?.decisions[approved ? String(planId) : "reject"];
      if (!decision) throw new Error("There is no recording for this choice.");
      await play(decision.steps, onStep);
      incidents = incidents.map((item) => (decision.resolved.includes(item.id) ? { ...item, status: "RESOLVED" } : item));
      add(decision.audit);
      if (approved) proposed.delete(current.get(threadId) ?? "");
      return decision.result;
    },
  };
}
