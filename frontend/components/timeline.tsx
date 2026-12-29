import { auditLabel, auditTone, clock } from "@/lib/format";
import type { AuditEntry } from "@/lib/types";

const TONE = { good: "text-emerald-400", bad: "text-red-400", undone: "text-sky-400", neutral: "text-zinc-100" };

function who(entry: AuditEntry): string {
  return entry.actor_name ?? { AGENT: "NexCord", SYSTEM: "NexCord", HUMAN: "Someone" }[entry.actor_type];
}

export function Timeline({ entries, showIncident = false }: { entries: AuditEntry[]; showIncident?: boolean }) {
  return (
    <ul className="divide-y divide-zinc-800/80">
      {entries.map((entry) => (
        <li key={entry.id} className="grid grid-cols-[5rem_1fr] gap-x-4 py-3 text-sm">
          <time dateTime={entry.created_at} className="text-zinc-400 tabular-nums">
            {clock(entry.created_at)}
          </time>
          <div className="min-w-0">
            <p>
              <span className={`font-medium ${TONE[auditTone(entry.action)]}`}>{auditLabel(entry.action)}</span>
              <span className="text-zinc-400"> by {who(entry)}</span>
            </p>
            <p className="mt-0.5 text-zinc-300">{entry.summary}</p>
            {showIncident && entry.incident_title && entry.incident_title !== entry.summary && (
              <p className="mt-0.5 text-zinc-400">{entry.incident_title}</p>
            )}
          </div>
        </li>
      ))}
    </ul>
  );
}
