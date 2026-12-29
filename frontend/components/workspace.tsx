"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { askFor, clock, sentence } from "@/lib/format";
import type { Phase } from "@/lib/loop";
import type { AuditEntry, EventInfo, Incident, RunResult, Source, Step } from "@/lib/types";
import { interpret } from "@/lib/voice";
import { Composer } from "./composer";
import { DecisionPanel } from "./decision-panel";
import { History } from "./history";
import { IncidentList } from "./incident-list";
import { LoopLine } from "./loop-line";
import { RunView } from "./run-view";
import { Timeline } from "./timeline";

type Run = {
  request: string;
  phase: Phase;
  steps: Step[];
  result: RunResult | null;
  choice: number | null;
  twistOn: boolean;
  error: string | null;
};
type Data = { incidents: Incident[]; events: EventInfo[]; history: AuditEntry[]; operator: string };

const REFRESH_MS = 15_000;

export function Workspace({ source, onRestart }: { source: Source; onRestart?: () => void }) {
  const [data, setData] = useState<Data | null>(null);
  const [offline, setOffline] = useState(false);
  const [view, setView] = useState<"incidents" | "history">("incidents");
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [runs, setRuns] = useState<Record<number, Run>>({});
  const [facts, setFacts] = useState<Record<number, string[]>>({});
  const [draft, setDraft] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [speaking, setSpeaking] = useState(false);
  const approveRef = useRef<HTMLButtonElement>(null);

  const refresh = useCallback(async () => {
    try {
      const [incidents, events, history, operator] = await Promise.all([source.incidents(), source.events(), source.history(), source.operator()]);
      setData({ incidents, events, history, operator });
      setOffline(false);
    } catch {
      setOffline(true);
    }
  }, [source]);

  useEffect(() => {
    void refresh();
    if (!source.live) return;
    const timer = setInterval(() => document.visibilityState === "visible" && void refresh(), REFRESH_MS);
    return () => clearInterval(timer);
  }, [refresh, source.live]);

  const incident = data?.incidents.find((item) => item.id === selectedId) ?? null;
  const incidentStatus = incident?.status;
  useEffect(() => {
    if (selectedId === null) return;
    let current = true;
    source.facts(selectedId).then(
      (found) => current && setFacts((all) => ({ ...all, [selectedId]: found })),
      () => undefined,
    );
    return () => {
      current = false;
    };
  }, [source, selectedId, incidentStatus]);

  useEffect(() => () => window.speechSynthesis?.cancel(), []);

  function speak(text: string) {
    if (!("speechSynthesis" in window)) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = "en-IN";
    utterance.onend = utterance.onerror = () => setSpeaking(false);
    window.speechSynthesis.speak(utterance);
    setSpeaking(true);
  }

  function hush() {
    window.speechSynthesis?.cancel();
    setSpeaking(false);
  }

  const patch = (id: number, change: (run: Run) => Run) => setRuns((all) => (all[id] ? { ...all, [id]: change(all[id]) } : all));

  async function ask(text: string, wholeEvent: boolean, aloud = false) {
    if (!incident) return;
    const id = incident.id;
    hush();
    setNotice(null);
    setDraft("");
    setRuns((all) => ({
      ...all,
      [id]: { request: text, phase: "analysing", steps: [], result: null, choice: null, twistOn: false, error: null },
    }));
    try {
      const result = await source.run({ text, eventId: incident.event_id, incidentId: wholeEvent ? null : id }, (step) =>
        patch(id, (run) => ({ ...run, steps: [...run.steps, step] })),
      );
      // A question about the whole event can lead to a different incident: follow it there.
      const home = result.selected_plan?.incident_id ?? id;
      setRuns((all) => {
        const { [id]: run, ...rest } = all;
        const phase: Phase = result.status === "AWAITING_APPROVAL" ? "waiting" : "done";
        return { ...rest, [home]: { ...run, phase, result, choice: result.selected_plan?.plan_id ?? null } };
      });
      if (home !== id) setSelectedId((now) => (now === id ? home : now));
      if (aloud && result.response) speak(result.response);
      await refresh();
    } catch (error) {
      patch(id, (run) => ({ ...run, phase: "done", error: error instanceof Error ? error.message : "The run stopped." }));
    }
  }

  async function decide(approved: boolean) {
    const run = selectedId === null ? undefined : runs[selectedId];
    if (selectedId === null || !run?.result || run.choice === null || run.phase !== "waiting") return;
    const id = selectedId;
    hush();
    setNotice(null);
    patch(id, (now) => ({ ...now, phase: "acting" }));
    try {
      const result = await source.decide({ threadId: run.result.thread_id, approved, planId: run.choice, twist: run.twistOn }, (step) =>
        patch(id, (now) => ({ ...now, steps: [...now.steps, step] })),
      );
      patch(id, (now) => ({ ...now, phase: "done", result }));
    } catch (error) {
      const reason = error instanceof Error ? error.message : "The connection was lost.";
      patch(id, (now) => ({
        ...now,
        phase: "done",
        result: null,
        error: `${reason} NexCord may still have acted on your decision, so check the record below before asking again.`,
      }));
    }
    await refresh();
  }

  function heard(transcript: string, wholeEvent: boolean) {
    const waiting = selectedId !== null && runs[selectedId]?.phase === "waiting";
    const meaning = interpret(transcript, waiting);
    if (meaning.kind === "request") void ask(meaning.text, wholeEvent, true);
    else if (meaning.kind === "reject") void decide(false);
    else if (meaning.kind === "wants-approval") {
      setNotice(`Heard "${transcript}". Voice can reject, but approving takes a click.`);
      approveRef.current?.focus();
    } else {
      setDraft(meaning.text);
      setNotice(`Heard "${transcript}". A plan is waiting, so nothing was sent.`);
    }
  }

  const run = incident ? runs[incident.id] : undefined;
  const event = data?.events.find((item) => item.id === incident?.event_id);
  const plan = run?.result?.simulated_plans.find((item) => item.plan_id === run.choice) ?? null;
  const busy = run?.phase === "analysing" || run?.phase === "acting";
  const waiting = new Set(Object.entries(runs).filter(([, item]) => item.phase === "waiting").map(([id]) => Number(id)));
  const record = data?.history.filter((entry) => entry.incident_id === incident?.id) ?? [];

  const select = (id: number | null) => {
    hush();
    setNotice(null);
    setDraft("");
    setSelectedId(id);
    window.scrollTo(0, 0);
  };

  const tab = (id: "incidents" | "history", label: string) => (
    <button
      type="button"
      aria-current={view === id ? "page" : undefined}
      onClick={() => setView(id)}
      className={`rounded-lg px-3 py-1.5 text-sm font-medium ${view === id ? "bg-white text-black" : "text-zinc-300 hover:text-white"}`}
    >
      {label}
    </button>
  );

  return (
    <div className="flex min-h-dvh flex-col lg:h-dvh">
      <header className="flex flex-wrap items-center gap-x-6 gap-y-3 border-b border-zinc-800 px-5 py-3">
        <div className="flex items-center gap-3">
          <span aria-hidden className="flex size-9 items-center justify-center rounded-xl bg-white text-sm font-bold text-black">N</span>
          <span className="text-lg font-semibold tracking-tight text-white">NexCord</span>
          <span className="text-sm text-zinc-400 max-md:hidden">GITAM TechFest 2026</span>
        </div>
        <nav aria-label="Views" className="flex gap-1">
          {tab("incidents", "Incidents")}
          {tab("history", "History")}
        </nav>
        <div className="flex items-center gap-4 text-sm sm:ml-auto">
          {source.live ? (
            <span role="status" className={offline ? "text-red-400" : "text-zinc-400 max-sm:sr-only"}>
              {offline ? "Can't reach NexCord" : data ? "Connected" : "Connecting"}
            </span>
          ) : (
            <>
              <span className="text-zinc-400">Recorded from real runs, not live</span>
              <button type="button" onClick={onRestart} className="font-medium whitespace-nowrap text-white underline underline-offset-4">Start over</button>
            </>
          )}
        </div>
      </header>

      {offline && (
        <p role="alert" className="border-b border-red-400/30 bg-red-400/10 px-5 py-3 text-sm text-red-200">
          The NexCord API is not answering{data ? ", so this may be out of date" : ". Start it, and this page will connect by itself"}.
          {!data && (
            <>
              {" "}
              <Link href="/replay" className="font-medium text-white underline underline-offset-4">Watch recorded runs instead</Link>
            </>
          )}
        </p>
      )}

      {view === "history" ? (
        <div className="relative min-h-0 flex-1 lg:overflow-y-auto">
          <History entries={data?.history ?? []} />
        </div>
      ) : (
        <div className={`grid min-h-0 flex-1 grid-cols-[minmax(0,1fr)] content-start lg:grid-cols-[15rem_minmax(0,1fr)_20rem] lg:content-stretch xl:grid-cols-[19rem_minmax(0,1fr)_23rem] ${plan && run?.phase !== "done" ? "max-lg:pb-52" : ""}`}>
          <div className={`relative border-zinc-800 lg:overflow-y-auto lg:border-r ${incident ? "max-lg:hidden" : ""}`}>
            {data && <IncidentList {...{ incidents: data.incidents, events: data.events, selectedId, waiting }} onSelect={select} />}
          </div>

          {incident ? (
            <>
              <main className="flex min-h-0 min-w-0 flex-col max-lg:contents">
                <div className="min-w-0 relative flex-1 px-5 py-6 sm:px-8 lg:overflow-y-auto">
                  <button type="button" onClick={() => select(null)} className="mb-5 text-sm font-medium text-zinc-300 underline underline-offset-4 lg:hidden">
                    All incidents
                  </button>
                  <h1 className="text-3xl font-semibold tracking-tight text-balance text-white">{incident.title}</h1>
                  <p className="mt-2 text-zinc-400">
                    {event && `${event.name}, ${clock(event.start_time)} to ${clock(event.end_time)}. `}
                    {sentence(incident.severity)} severity. {incident.status === "OPEN" ? "Open" : "Closed"}.
                  </p>
                  {incident.description && <p className="mt-3 max-w-prose text-zinc-200">{incident.description}</p>}

                  <div className="my-8">
                    <LoopLine steps={run?.steps ?? []} phase={run?.phase ?? "idle"} />
                    <p role="status" className="mt-4 min-h-6 text-sm text-zinc-300">
                      {statusLine(run)}
                    </p>
                  </div>

                  {run?.error && <p role="alert" className="mb-8 border-l-2 border-red-400 pl-4 text-red-200">{run.error}</p>}

                  {incident.status === "OPEN" && (!run || run.phase === "done") && (
                    <button type="button" onClick={() => void ask(askFor(incident.type), false)} className="mb-9 rounded-lg bg-white px-5 py-3 font-medium text-black hover:bg-zinc-200">
                      {run ? "Look for a plan again" : "Find a plan"}
                    </button>
                  )}

                  {run && (
                    <RunView
                      steps={run.steps}
                      result={run.result}
                      choice={run.choice}
                      choosable={run.phase === "waiting"}
                      speaking={speaking}
                      onChoose={(planId) => patch(incident.id, (now) => ({ ...now, choice: planId, twistOn: false }))}
                      onSpeak={() => (speaking ? hush() : run.result?.response && speak(run.result.response))}
                    />
                  )}

                  {!run && (facts[incident.id]?.length ?? 0) > 0 && (
                    <section className="border-t border-zinc-800 pt-5">
                      <h2 className="font-medium text-white">What we know</h2>
                      <ul className="mt-3 max-w-prose space-y-2 text-zinc-300">
                        {facts[incident.id].map((fact) => <li key={fact}>{fact}</li>)}
                      </ul>
                    </section>
                  )}

                  {record.length > 0 && (
                    <section className="mt-9 border-t border-zinc-800 pt-5">
                      <h2 className="font-medium text-white">The record so far</h2>
                      <Timeline entries={record} />
                    </section>
                  )}
                </div>
                {source.live && (
                  <div className="max-lg:order-last">
                    <Composer
                      eventName={event?.name ?? "this event"}
                      incidentOpen={incident.status === "OPEN"}
                      busy={busy}
                      draft={draft}
                      onDraft={setDraft}
                      onAsk={(text, wholeEvent) => void ask(text, wholeEvent)}
                      onVoice={heard}
                    />
                  </div>
                )}
              </main>
              <aside className="border-zinc-800 max-lg:border-t lg:relative lg:overflow-y-auto lg:border-l">
                <DecisionPanel
                  phase={run?.phase ?? "idle"}
                  plan={plan}
                  result={run?.result ?? null}
                  operator={data?.operator ?? ""}
                  notice={notice}
                  twist={plan ? (source.twist?.(incident.id, plan.plan_id) ?? null) : null}
                  twistOn={run?.twistOn ?? false}
                  approveRef={approveRef}
                  onTwist={(on) => patch(incident.id, (now) => ({ ...now, twistOn: on }))}
                  onDecide={(approved) => void decide(approved)}
                />
              </aside>
            </>
          ) : (
            <main className="px-5 py-16 max-lg:row-start-1 max-lg:pt-8 max-lg:pb-2 sm:px-10 lg:col-span-2">
              <h1 className="max-w-xl text-3xl font-semibold tracking-tight text-balance text-white">
                {data ? "Pick an incident. NexCord finds a fix, and waits for your yes." : offline ? "Waiting for the API" : "Loading incidents"}
              </h1>
              <div className="mt-10 max-w-3xl max-lg:hidden">
                <LoopLine steps={[]} phase="idle" />
              </div>
            </main>
          )}
        </div>
      )}
    </div>
  );
}

const stop = (text: string) => (text.endsWith(".") ? text : `${text}.`);

function statusLine(run: Run | undefined): string {
  if (!run) return "Not started.";
  if (run.error) return "Stopped.";
  if (run.phase === "waiting") return "Waiting for you. Nothing has changed yet.";
  const last = run.steps.at(-1);
  if (run.phase === "done") return last ? stop(last.summary) : "";
  return last ? stop(last.summary) : "Looking at the event.";
}
