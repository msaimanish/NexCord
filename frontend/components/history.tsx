import { day } from "@/lib/format";
import type { AuditEntry } from "@/lib/types";
import { Timeline } from "./timeline";

export function History({ entries }: { entries: AuditEntry[] }) {
  const days = Map.groupBy(entries, (entry) => day(entry.created_at));
  return (
    <main className="mx-auto w-full max-w-3xl px-5 py-10 sm:px-8">
      <h1 className="text-2xl font-semibold tracking-tight text-white">History</h1>
      <p className="mt-2 text-zinc-400">Every plan, decision, check and undo, and who was behind it.</p>
      {entries.length === 0 && (
        <p className="mt-10 border-t border-zinc-800 pt-6 text-zinc-300">Nothing yet. Open an incident and ask NexCord for a plan.</p>
      )}
      {[...days].map(([date, items]) => (
        <section key={date} className="mt-10">
          <h2 className="border-b border-zinc-800 pb-2 text-sm font-medium text-zinc-300">{date}</h2>
          <Timeline entries={items} showIncident />
        </section>
      ))}
    </main>
  );
}
