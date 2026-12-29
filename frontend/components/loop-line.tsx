import { AFTER, BEFORE, loopView, type Phase, type StationState } from "@/lib/loop";
import type { Step } from "@/lib/types";

const DOT: Record<StationState, string> = {
  todo: "border-zinc-600 bg-ink",
  skipped: "border-zinc-700 bg-ink",
  active: "border-white bg-ink animate-pulse ring-4 ring-white/15",
  done: "border-white bg-white",
  failed: "border-red-400 bg-red-400",
};

const LABEL: Record<StationState, string> = {
  todo: "text-zinc-400",
  skipped: "text-zinc-500",
  active: "text-white",
  done: "text-zinc-200",
  failed: "text-red-400",
};

const STATE_WORD: Record<StationState, string> = {
  todo: "not started",
  skipped: "not run",
  active: "in progress",
  done: "done",
  failed: "failed",
};

function Track({ on, side }: { on: boolean; side: "left" | "right" }) {
  return (
    <span className={`absolute top-1/2 h-0.5 w-1/2 -translate-y-1/2 ${side === "left" ? "left-0" : "right-0"} ${on ? "bg-white" : "bg-zinc-700"}`} />
  );
}

/** The whole loop on one line. It is physically broken where a person has to decide. */
export function LoopLine({ steps, phase }: { steps: Step[]; phase: Phase }) {
  const { stations, gate, undo } = loopView(steps, phase);
  const closed = gate === "closed";
  const before = stations.slice(0, BEFORE.length);
  const after = stations.slice(BEFORE.length);
  const analysed = before.at(-1)?.state === "done";
  const blade = gate === "waiting" ? "bg-amber-300" : gate === "refused" ? "bg-zinc-500" : closed ? "bg-white" : "bg-zinc-600";
  const gateText = { open: "You", waiting: "You decide", closed: "Approved", refused: "Rejected" }[gate];
  const undoColor = undo === "failed" ? "border-red-400 text-red-400" : "border-sky-400 text-sky-400";
  // Back from the station that failed to the gate, in ninths of the line.
  const from = after[1]?.state === "failed" ? 8.5 : 7.5;

  return (
    <div className="@container relative pt-7">
      {undo !== "none" && (
        <div
          className={`undo-arc absolute top-4 h-6 rounded-t-xl border-2 border-b-0 ${undoColor}`}
          style={{ left: `${(6.5 / 9) * 100}%`, width: `${((from - 6.5) / 9) * 100}%` }}
        >
          <span className="absolute -top-5 left-1/2 -translate-x-1/2 text-xs font-medium whitespace-nowrap">
            {{ running: "Undoing", done: "Undone", failed: "Undo failed" }[undo]}
          </span>
          <span className="absolute -bottom-1 -left-[5px] border-x-4 border-t-[6px] border-x-transparent border-t-current" />
        </div>
      )}
      <ol className="grid" style={{ gridTemplateColumns: `repeat(${BEFORE.length + AFTER.length + 1}, minmax(0, 1fr))` }}>
        {before.map((station, index) => (
          <Cell key={station.id} {...station} left={index > 0 && before[index - 1].state === "done"} first={index === 0} />
        ))}
        <li className="flex flex-col items-center gap-2">
          <span className="relative block h-6 w-full">
            <span className={`absolute top-1/2 left-0 h-0.5 w-[14%] -translate-y-1/2 ${analysed ? "bg-white" : "bg-zinc-700"}`} />
            <span className={`absolute top-1/2 right-0 h-0.5 w-[14%] -translate-y-1/2 ${closed ? "bg-white" : "bg-zinc-700"}`} />
            <span data-closed={closed} className={`blade absolute top-[calc(50%-1px)] left-[14%] h-0.5 w-[72%] ${blade}`} />
            <span className={`absolute top-1/2 left-[14%] size-1.5 -translate-x-1/2 -translate-y-1/2 rounded-full ${analysed ? "bg-white" : "bg-zinc-600"}`} />
            <span className={`absolute top-1/2 right-[14%] size-1.5 translate-x-1/2 -translate-y-1/2 rounded-full ${closed ? "bg-white" : "bg-zinc-600"}`} />
          </span>
          <span className={`text-center text-xs font-medium ${gate === "waiting" ? "text-amber-300" : closed ? "text-white" : "text-zinc-400"} @max-md:sr-only @max-xl:text-[11px]`}>
            {gateText}
          </span>
        </li>
        {after.map((station, index) => (
          <Cell
            key={station.id}
            {...station}
            left={index === 0 ? closed : after[index - 1].state === "done"}
            last={index === after.length - 1}
          />
        ))}
      </ol>
    </div>
  );
}

function Cell({
  label,
  state,
  left,
  first = false,
  last = false,
}: {
  label: string;
  state: StationState;
  left: boolean;
  first?: boolean;
  last?: boolean;
}) {
  return (
    <li className="flex flex-col items-center gap-2">
      <span className="relative block h-6 w-full">
        {!first && <Track side="left" on={left} />}
        {!last && <Track side="right" on={state === "done"} />}
        <span className={`absolute top-1/2 left-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 ${DOT[state]}`} />
      </span>
      <span className={`text-xs ${LABEL[state]} @max-md:sr-only @max-xl:text-[11px]`}>
        {label}
        <span className="sr-only">, {STATE_WORD[state]}</span>
      </span>
    </li>
  );
}
