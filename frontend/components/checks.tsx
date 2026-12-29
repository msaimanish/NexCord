import type { Check } from "@/lib/types";

export function Checks({ checks }: { checks: Check[] }) {
  return (
    <ul className="space-y-2 text-sm">
      {checks.map((check) => (
        <li key={check.name} className="flex gap-2.5">
          <svg viewBox="0 0 16 16" aria-hidden className={`mt-0.5 size-4 shrink-0 ${check.passed ? "text-emerald-400" : "text-red-400"}`}>
            <path
              d={check.passed ? "M3.5 8.5l3 3 6-7" : "M4 4l8 8M12 4l-8 8"}
              fill="none"
              stroke="currentColor"
              strokeWidth="1.75"
              strokeLinecap="round"
              strokeLinejoin="round"
            />
          </svg>
          <span className={check.passed ? "text-zinc-300" : "text-red-300"}>
            <span className="sr-only">{check.passed ? "Passed: " : "Failed: "}</span>
            {check.details}
          </span>
        </li>
      ))}
    </ul>
  );
}
