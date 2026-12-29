export type Incident = {
  id: number;
  event_id: number;
  room_id: number | null;
  type: string;
  severity: string;
  status: string;
  source: string;
  title: string;
  description: string | null;
  detected_at: string;
  resolved_at: string | null;
};

export type EventInfo = {
  id: number;
  name: string;
  start_time: string;
  end_time: string;
  expected_attendees: number;
};

export type Check = { name: string; passed: boolean; details: string };
export type Change = { label: string; before: string | number; after: string | number };

export type Plan = {
  plan_id: number;
  incident_id: number;
  summary: string;
  rationale: string;
  risk_level: string;
  estimated_cost: number | null;
  estimated_delay_minutes: number | null;
  expected_state: { changes?: Change[] } | null;
  actions: { sequence: number; action_type: string; description: string }[];
  simulation_success: boolean;
  simulation_result: { checks: Check[] };
};

export type NodeName =
  | "observe"
  | "detect"
  | "predict"
  | "retrieve"
  | "analyze_impact"
  | "generate_plans"
  | "simulate"
  | "select_plan"
  | "reason"
  | "approval"
  | "execute"
  | "verify"
  | "recover";

/** One finished step, as the agent reported it. */
export type Step = { node: NodeName; ok: boolean; summary: string; ms: number };

export type ToolResult = {
  success: boolean;
  /** Set when contact was lost: true if the plan had already begun. */
  started?: boolean;
  error?: string | null;
  execution?: {
    id: number;
    error_message?: string | null;
    result?: { verification?: { checks: Check[] } } | null;
  } | null;
};

export type RunResult = {
  thread_id: string;
  status: "AWAITING_APPROVAL" | "APPROVED" | "REJECTED" | "NO_VALID_PLAN" | "APPROVAL_FAILED" | string;
  response: string | null;
  response_source: "gemini" | "nexcord" | null;
  selected_plan: Plan | null;
  simulated_plans: Plan[];
  no_plan_reason: string | null;
  detected_problems: { incident_id: number; title: string }[];
  predictions: { incident_probability?: number; is_high_risk?: boolean } | null;
  retrieved_context: { document_name: string; content: string; similarity?: number }[];
  execution_result: ToolResult | null;
  verification_result: ToolResult | null;
  recovery_result: ToolResult | null;
};

export type AuditEntry = {
  id: number;
  action: string;
  actor_type: "SYSTEM" | "AGENT" | "HUMAN";
  actor_name: string | null;
  incident_id: number;
  incident_title: string | null;
  summary: string;
  created_at: string;
};

export type RunRequest = { text: string; eventId: number; incidentId: number | null };
export type Decision = { threadId: string; approved: boolean; planId: number; twist?: boolean };

/** Where the workspace gets its data: the live API, or a recording. */
export interface Source {
  live: boolean;
  incidents(): Promise<Incident[]>;
  events(): Promise<EventInfo[]>;
  facts(incidentId: number): Promise<string[]>;
  history(): Promise<AuditEntry[]>;
  /** The person decisions are recorded under. */
  operator(): Promise<string>;
  run(request: RunRequest, onStep: (step: Step) => void): Promise<RunResult>;
  decide(decision: Decision, onStep: (step: Step) => void): Promise<RunResult>;
  /** Replay only: what could go wrong after approving this plan, if that was recorded. */
  twist?(incidentId: number, planId: number): string | null;
}
