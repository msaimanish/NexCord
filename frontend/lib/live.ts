import type { AuditEntry, Decision, EventInfo, Incident, RunRequest, RunResult, Source, Step } from "./types.ts";

const API = `${process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8000"}/api/v1`;
const ORGANIZER_ID = 1;

async function get<T>(path: string): Promise<T> {
  const response = await fetch(`${API}${path}`, { cache: "no-store" });
  if (!response.ok) throw new Error(`NexCord answered with status ${response.status}.`);
  return response.json();
}

type Line = ({ type: "step" } & Step) | { type: "result"; result: RunResult } | { type: "error"; message: string };

/** Read one JSON object per line as they arrive. Lines can be split across chunks. */
export async function readLines(body: ReadableStream<Uint8Array>, onStep: (step: Step) => void): Promise<RunResult> {
  const reader = body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  let result: RunResult | null = null;

  const take = (text: string) => {
    if (!text.trim()) return;
    const line = JSON.parse(text) as Line;
    if (line.type === "error") throw new Error(line.message);
    if (line.type === "result") result = line.result;
    else onStep(line);
  };

  for (;;) {
    const { done, value } = await reader.read();
    buffer += decoder.decode(value, { stream: !done });
    const lines = buffer.split("\n");
    buffer = lines.pop() ?? "";
    lines.forEach(take);
    if (done) break;
  }
  take(buffer);
  if (!result) throw new Error("The connection closed before the run finished.");
  return result;
}

async function stream(path: string, body: object, onStep: (step: Step) => void): Promise<RunResult> {
  const response = await fetch(`${API}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!response.ok || !response.body) {
    const problem = await response.json().catch(() => null);
    throw new Error(typeof problem?.detail === "string" ? problem.detail : `NexCord answered with status ${response.status}.`);
  }
  return readLines(response.body, onStep);
}

export const liveSource: Source = {
  live: true,
  incidents: () => get<Incident[]>("/incidents"),
  events: () => get<EventInfo[]>("/events"),
  facts: async (id) => (await get<{ impact_facts: string[] }>(`/incidents/${id}/impact`)).impact_facts,
  history: () => get<AuditEntry[]>("/audit?limit=200"),
  operator: async () => (await get<{ name: string }>(`/people/${ORGANIZER_ID}`)).name,
  run: (request: RunRequest, onStep) =>
    stream(
      "/agent/run/stream",
      {
        user_request: request.text,
        event_id: request.eventId,
        incident_id: request.incidentId,
        thread_id: crypto.randomUUID(),
        approved_by_person_id: ORGANIZER_ID,
      },
      onStep,
    ),
  decide: (decision: Decision, onStep) =>
    stream(
      "/agent/resume/stream",
      { thread_id: decision.threadId, approved: decision.approved, plan_id: decision.planId, person_id: ORGANIZER_ID },
      onStep,
    ),
};
