// Placeholder — replaced by OpenAPI codegen from apps/api schema (D17).
export type AgentStatus = "PAPER" | "ELIGIBLE" | "LIVE" | "DEMOTED";

export type EquitySnapshot = {
  ts: string;
  equity: number;
  phase: "paper" | "live";
  dd_from_peak: number;
};
