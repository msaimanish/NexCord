import type { Plan } from "./types.ts";

const TYPES: Record<string, { label: string; ask: string }> = {
  ROOM_DOUBLE_BOOKED: { label: "Double booking", ask: "This room is double booked. Find somewhere else for this event." },
  CROWDING: { label: "Crowding", ask: "This room is overcrowded. Find one with enough space." },
  EQUIPMENT_FAILURE: { label: "Equipment", ask: "This equipment has failed. Get the event running again." },
  PERSON_UNAVAILABLE: { label: "Staffing", ask: "This person cannot make it. Find a replacement." },
  VENDOR_CANCELLED: { label: "Vendor", ask: "This vendor has cancelled. Find another one." },
};

export function typeLabel(type: string): string {
  return TYPES[type]?.label ?? sentence(type);
}

/** The question the main button asks on the operator's behalf. */
export function askFor(type: string): string {
  return TYPES[type]?.ask ?? "What should we do about this?";
}

export function sentence(value: string): string {
  const words = value.replaceAll("_", " ").toLowerCase();
  return words.charAt(0).toUpperCase() + words.slice(1);
}

export function cost(plan: Plan): string {
  if (plan.estimated_cost === null) return "Cost to be agreed";
  return plan.estimated_cost === 0 ? "No cost" : `Costs ₹${plan.estimated_cost.toLocaleString("en-IN")}`;
}

export function delay(plan: Plan): string {
  return plan.estimated_delay_minutes ? `${plan.estimated_delay_minutes} min delay` : "No delay";
}

export function duration(ms: number): string {
  return ms < 1000 ? `${ms} ms` : `${(ms / 1000).toFixed(1)} s`;
}

export function clock(iso: string): string {
  return new Date(iso).toLocaleTimeString("en-IN", { hour: "numeric", minute: "2-digit" });
}

export function day(iso: string): string {
  return new Date(iso).toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long" });
}

export function documentName(file: string): string {
  return sentence(file.replace(/\.md$/, "")).replace(/\bsop\b/, "SOP");
}

const ACTIONS: Record<string, string> = {
  "plan.proposed": "Plan proposed",
  "plan.approved": "Approved",
  "plan.rejected": "Rejected",
  "plan.withdrawn": "Approval withdrawn",
  "plan.executed": "Carried out",
  "plan.failed": "A step failed",
  "plan.verified": "Checked and confirmed",
  "plan.verification_failed": "Check failed",
  "plan.recovered": "Undone",
  "plan.recovery_failed": "Could not be undone",
  "incident.resolved": "Incident closed",
};

export function auditLabel(action: string): string {
  return ACTIONS[action] ?? sentence(action.replace(".", " "));
}

export function auditTone(action: string): "good" | "bad" | "undone" | "neutral" {
  if (action === "plan.verified" || action === "incident.resolved") return "good";
  if (action === "plan.recovered") return "undone";
  if (/failed$/.test(action)) return "bad";
  return "neutral";
}
