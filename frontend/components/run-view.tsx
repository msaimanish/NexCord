import { cost, delay, documentName, duration, sentence } from "@/lib/format";
import type { Plan, RunResult, Step } from "@/lib/types";
import { Checks } from "./checks";

type Props = {
  steps: Step[];
  result: RunResult | null;
  choice: number | null;
  choosable: boolean;
  speaking: boolean;
  onChoose: (planId: number) => void;
  onSpeak: () => void;
};

export function RunView({ steps, result, choice, choosable, speaking, onChoose, onSpeak }: Props) {
  const plans = result?.simulated_plans ?? [];
  const chosen = plans.find((plan) => plan.plan_id === choice) ?? null;
  return (
    <div className="space-y-9">
      {result?.response && (
        <section aria-label="NexCord's answer">
          <p className="max-w-prose text-lg leading-relaxed text-zinc-100">{result.response}</p>
          <p className="mt-2 flex gap-4 text-sm text-zinc-400">
            {result.response_source === "gemini" ? "Written by Gemini" : "Written by NexCord from the plan"}
            <button type="button" onClick={onSpeak} className="text-zinc-200 underline underline-offset-4 hover:text-white">
              {speaking ? "Stop reading" : "Read aloud"}
            </button>
          </p>
        </section>
      )}
      {plans.length > 0 && <Plans plans={plans} recommended={result?.selected_plan?.plan_id} {...{ choice, choosable, onChoose }} />}
      {chosen && (
        <section>
          <h3 className="mb-3 font-medium text-white">What NexCord checked before asking you</h3>
          <Checks checks={chosen.simulation_result.checks} />
        </section>
      )}
      {result && <Why result={result} />}
      {steps.length > 0 && <Steps steps={steps} />}
    </div>
  );
}

function Plans({ plans, recommended, choice, choosable, onChoose }: Pick<Props, "choice" | "choosable" | "onChoose"> & { plans: Plan[]; recommended?: number }) {
  return (
    <fieldset disabled={!choosable}>
      <legend className="mb-3 font-medium text-white">{plans.length === 1 ? "One plan" : `${plans.length} plans, best first`}</legend>
      <div className="divide-y divide-zinc-800 border-y border-zinc-800">
        {[...plans]
          .sort((a, b) => Number(b.plan_id === recommended) - Number(a.plan_id === recommended))
          .map((plan) => (
            <label key={plan.plan_id} className={`flex gap-4 py-4 ${plan.simulation_success && choosable ? "cursor-pointer" : ""}`}>
              <input
                type="radio"
                name="plan"
                checked={choice === plan.plan_id}
                disabled={!plan.simulation_success}
                onChange={() => onChoose(plan.plan_id)}
                className="mt-1 size-4 shrink-0 accent-white"
              />
              <span className="min-w-0">
                <span className={`block font-medium ${choice === plan.plan_id ? "text-white" : "text-zinc-300"}`}>{plan.summary}</span>
                <span className="mt-1 block max-w-prose text-sm text-zinc-400">{plan.rationale}</span>
                <span className="mt-1.5 block text-sm text-zinc-300">
                  {plan.simulation_success ? `${sentence(plan.risk_level)} risk, ${delay(plan).toLowerCase()}, ${cost(plan).toLowerCase()}` : "Ruled out: a check failed"}
                </span>
              </span>
            </label>
          ))}
      </div>
    </fieldset>
  );
}

function Why({ result }: { result: RunResult }) {
  const guidance = result.retrieved_context;
  const risk = result.predictions?.incident_probability;
  if (guidance.length === 0 && risk === undefined) return null;
  return (
    <details className="group border-t border-zinc-800 pt-4">
      <summary className="cursor-pointer font-medium text-white">What it was based on</summary>
      <div className="mt-4 space-y-5 text-sm text-zinc-300">
        {risk !== undefined && (
          <p>
            Risk model: {Math.round(risk * 100)}% chance of another incident at this event. It is trained on made-up data, so read it as a hint.
          </p>
        )}
        {guidance.map((item, index) => (
          <blockquote key={index} className="max-w-prose">
            <p className="font-medium text-zinc-100">{documentName(item.document_name)}</p>
            <p className="mt-1 whitespace-pre-line text-zinc-400">{item.content.replace(/^#+\s*/gm, "").trim()}</p>
          </blockquote>
        ))}
      </div>
    </details>
  );
}

function Steps({ steps }: { steps: Step[] }) {
  const total = steps.reduce((sum, step) => sum + step.ms, 0);
  return (
    <details className="border-t border-zinc-800 pt-4">
      <summary className="cursor-pointer font-medium text-white">
        {steps.length} steps in {duration(total)}
      </summary>
      <table className="mt-3 w-full text-left text-sm">
        <thead className="sr-only">
          <tr><th>Step</th><th>Result</th><th>Time</th></tr>
        </thead>
        <tbody>
          {steps.map((step) => (
            <tr key={step.node} className="align-top">
              <td className="w-36 py-1.5 pr-4 text-zinc-400">{sentence(step.node)}</td>
              <td className={`py-1.5 pr-4 ${step.ok ? "text-zinc-200" : "text-red-300"}`}>{step.summary}</td>
              <td className="py-1.5 text-right whitespace-nowrap text-zinc-400 tabular-nums">{duration(step.ms)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}
