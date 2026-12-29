import { typeLabel } from "@/lib/format";
import type { EventInfo, Incident } from "@/lib/types";

const RANK: Record<string, number> = { CRITICAL: 0, HIGH: 1, MEDIUM: 2, LOW: 3 };

type Props = {
  incidents: Incident[];
  events: EventInfo[];
  selectedId: number | null;
  waiting: Set<number>;
  onSelect: (id: number) => void;
};

export function IncidentList({ incidents, events, selectedId, waiting, onSelect }: Props) {
  const open = incidents
    .filter((item) => item.status === "OPEN")
    .sort((a, b) => (RANK[a.severity] ?? 9) - (RANK[b.severity] ?? 9) || a.id - b.id);
  const closed = incidents.filter((item) => item.status !== "OPEN");
  const eventName = (id: number) => events.find((event) => event.id === id)?.name ?? "";

  const row = (incident: Incident) => {
    const selected = incident.id === selectedId;
    return (
      <li key={incident.id}>
        <button
          type="button"
          aria-current={selected || undefined}
          onClick={() => onSelect(incident.id)}
          className={`w-full border-l-2 px-5 py-3.5 text-left outline-offset-[-2px] ${
            selected ? "border-white bg-zinc-900" : "border-transparent hover:bg-zinc-900/60"
          }`}
        >
          <span className={`block font-medium ${incident.status === "OPEN" ? "text-white" : "text-zinc-400"}`}>{incident.title}</span>
          <span className="mt-1 block text-sm text-zinc-400">
            {eventName(incident.event_id)}
            {incident.status === "OPEN" && (
              <>
                {", "}
                <span className={RANK[incident.severity] <= 1 ? "text-zinc-100" : undefined}>{incident.severity.toLowerCase()} severity</span>
              </>
            )}
          </span>
          {waiting.has(incident.id) && <span className="mt-1 block text-sm font-medium text-amber-300">Waiting for you</span>}
          <span className="sr-only">{typeLabel(incident.type)}</span>
        </button>
      </li>
    );
  };

  return (
    <nav aria-label="Incidents" className="py-5">
      <h2 className="px-5 text-sm font-medium text-zinc-300">{open.length ? `${open.length} open` : "Nothing open"}</h2>
      {open.length === 0 && <p className="mt-2 px-5 text-sm text-zinc-400">New incidents appear here by themselves.</p>}
      <ul className="mt-2">{open.map(row)}</ul>
      {closed.length > 0 && (
        <>
          <h2 className="mt-6 px-5 text-sm font-medium text-zinc-300">{closed.length} closed</h2>
          <ul className="mt-2">{closed.map(row)}</ul>
        </>
      )}
    </nav>
  );
}
