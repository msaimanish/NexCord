import { type RefObject } from "react";
import { cost, delay, sentence } from "@/lib/format";
import { outcomeOf, type Phase } from "@/lib/loop";
import type { Plan, RunResult } from "@/lib/types";
import { Checks } from "./checks";

const TONE = { good: "text-emerald-400", bad: "text-red-400", undone: "text-sky-400", neutral: "text-white" };

type Props = {
  phase: Phase;
  plan: Plan | null;
  result: RunResult | null;
  operator: string;
  notice: string | null;
  twist: string | null;
  twistOn: boolean;
  approveRef: RefObject<HTMLButtonElement | null>;
  onTwist: (on: boolean) => void;
  onDecide: (approved: boolean) => void;
};

export function DecisionPanel(props: Props) {
  const { phase, plan, result, operator, notice, twist, twistOn, approveRef, onTwist, onDecide } = props;
  const outcome = phase === "done" && result ? outcomeOf(result) : null;

  if (outcome && result) {
    const checks = result.verification_result?.execution?.result?.verification?.checks ?? [];
    return (
      <section aria-label="Outcome" className="px-5 py-6 sm:px-8 lg:px-6">
        <h2 className={`text-xl font-semibold tracking-tight ${TONE[outcome.tone]}`}>{outcome.title}</h2>
        <p className="mt-2 text-zinc-300">{outcome.detail}</p>
        {result.selected_plan && result.status !== "NO_VALID_PLAN" && !result.execution_result?.started && <Changes plan={result.selected_plan} done={result.execution_result?.success === true && !result.recovery_result} />}
        {checks.length > 0 && (
          <div className="mt-6">
            <h3 className="mb-3 text-sm font-medium text-white">What NexCord checked afterwards</h3>
            <Checks checks={checks} />
          </div>
        )}
      </section>
    );
  }

  if (!plan) {
    return (
      <section aria-label="Your decision" className="px-5 py-6 sm:px-8 lg:px-6">
        <h2 className="text-xl font-semibold tracking-tight text-white">Your decision</h2>
        <p className="mt-2 text-zinc-400">
          {phase === "analysing" ? "NexCord is still working. Nothing changes without you." : "Nothing to decide yet. Ask for a plan, and it will wait here for you."}
        </p>
      </section>
    );
  }

  const acting = phase === "acting";
  return (
    <section aria-label="Your decision" className="px-5 py-6 sm:px-8 lg:px-6">
      <h2 className="text-xl font-semibold tracking-tight text-white">{plan.summary}</h2>
      <p className="mt-2 text-sm text-zinc-400">
        {sentence(plan.risk_level)} risk. {delay(plan)}. {cost(plan)}.
      </p>
      <Changes plan={plan} done />
      <div className="mt-6">
        <h3 className="mb-3 text-sm font-medium text-white">If you approve, NexCord will</h3>
        <ol className="list-decimal space-y-2 pl-4 text-sm text-zinc-300 marker:text-zinc-500">
          {plan.actions.map((action) => (
            <li key={action.sequence}>{action.description}</li>
          ))}
          <li>Check the result, and undo everything if a check fails.</li>
        </ol>
      </div>
      {twist && (
        <label className="mt-6 flex gap-3 border-t border-zinc-800 pt-5 text-sm text-zinc-300">
          <input type="checkbox" checked={twistOn} disabled={acting} onChange={(event) => onTwist(event.target.checked)} className="mt-0.5 size-4 accent-sky-400" />
          <span>
            <span className="font-medium text-white">Make it go wrong.</span> {twist}
          </span>
        </label>
      )}
      <div className="border-zinc-800 max-lg:fixed max-lg:inset-x-0 max-lg:bottom-0 max-lg:z-10 max-lg:border-t max-lg:bg-ink max-lg:px-5 max-lg:py-4 lg:mt-7">
        {notice && <p role="status" className="mb-3 text-sm text-amber-300">{notice}</p>}
        <p className="mb-3 font-medium text-white lg:hidden">{plan.summary}</p>
        <div className="grid grid-cols-2 gap-3">
          <button
            ref={approveRef}
            type="button"
            disabled={acting}
            onClick={() => onDecide(true)}
            className="rounded-lg bg-white px-4 py-3 font-medium text-black hover:bg-zinc-200 disabled:opacity-50"
          >
            {acting ? "Working" : "Approve"}
          </button>
          <button
            type="button"
            disabled={acting}
            onClick={() => onDecide(false)}
            className="rounded-lg border border-zinc-600 px-4 py-3 font-medium text-white hover:bg-zinc-900 disabled:opacity-50"
          >
            Reject
          </button>
        </div>
        <p className="mt-3 text-sm text-zinc-400">Recorded as a decision by {operator}.</p>
      </div>
    </section>
  );
}

/** `done` is false when the change was planned but is not in place. */
function Changes({ plan, done }: { plan: Plan; done: boolean }) {
  const changes = plan.expected_state?.changes ?? [];
  if (changes.length === 0) return null;
  return (
    <table className="mt-6 w-full border-y border-zinc-800 text-left text-sm">
      <thead className="text-zinc-400">
        <tr>
          <th className="py-2 pr-3 font-normal"><span className="sr-only">What</span></th>
          <th className="py-2 pr-3 font-normal">{done ? "Before" : "Now"}</th>
          <th className="py-2 font-normal">{done ? "After" : "Planned"}</th>
        </tr>
      </thead>
      <tbody className="divide-y divide-zinc-800/80 border-t border-zinc-800/80">
        {changes.map((change) => (
          <tr key={change.label} className="align-top">
            <th scope="row" className="py-2.5 pr-3 font-normal text-zinc-400">{change.label}</th>
            <td className="py-2.5 pr-3 text-zinc-300 tabular-nums">{change.before}</td>
            <td className={`py-2.5 tabular-nums ${done ? "font-medium text-white" : "text-zinc-400"}`}>{change.after}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
