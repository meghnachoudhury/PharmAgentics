// Evaluation telemetry: golden-set scores (GET /api/telemetry) and live use (GET /api/telemetry/usage), aggregates only.
const BASE = (import.meta.env.VITE_PHARMAGENTICS_API_BASE_URL || "").trim().replace(/\/+$/, "")

export type TelemetryRun = {
  run_id: string; started: string; minutes: number | null; system: string; model: string | null; lane: string
  control: boolean; cases: number; reruns: number; judge: string; code_version: string; data_version: string
  metrics: Record<string, number>; judge_metrics: Record<string, number>
  // A re-scored copy of an older run (never the latest run of a system): the run it copies, and the baseline marker
  rescored_from?: string; baseline?: boolean
  // "holdout": questions an independent author wrote and the system never saw; run-level scores only, no per-case rows
  split?: "holdout"
  // "2026-12-08": scored with the key-fact levels and the audited labels; "before-2026-12-08": the earlier rule; absent: no key facts
  scoring_version?: string
}
// Per-case table (core-011 FR-009): ids, labels, scores and marks only. The server sends it to analysts and the test login.
export type CaseRow = {
  case: string; story: string; persona: string
  scores: Record<string, number | null>; stuck: string[]
  fallen: { scorer: string; previous: number; latest: number }[]
  // core-011 FR-018: set when a recall score is under its target; counts only, split by the capability the golden file tags
  below?: { scorer: string; score: number; target: number; needs: Record<string, number>; missed: number }[]
}
export type CaseTable = {
  system: string; lane: string; control: boolean; run_id: string; started: string; golden_version: string | null
  scorers: string[]; report_only: string[]; rows: CaseRow[]
  kinds?: Record<string, "code" | "agent" | "safety" | "ops">  // scorer -> kind; absent in older snapshots
  units?: Record<string, "share" | "count" | "flag">  // scorer -> how to read it; absent: percent
}
// A planted-events run (core-012): one known cause planted in a copy of the data per event; counts by planted kind only.
// `expected` are the events the engine should name (medium and large; every feed fault), `small` sit inside the normal range.
export type PlantedKind = {
  kind: string; events: number; expected: number; right: number; wrong: number; small: number; small_credited: number; credited: number
  // kind "overlap" only (two causes planted per event): events that named both, one or neither, and the same by pair of causes
  both?: number; one?: number; none?: number
  pairs?: { pair: string; events: number; both: number; one: number; none: number; named: Record<string, number> }[]
}
export type PlantedRun = {
  run_id: string; started: string; system: string; model: string | null; lane: string; control: boolean; set?: string
  events: number; right: number; expected: number; credited: number; kinds: PlantedKind[]
}
export type Telemetry = {
  exported: string | null; note: string; targets?: Record<string, number>; latest: TelemetryRun[]; runs: TelemetryRun[]
  planted?: PlantedRun[]  // present only when the export carries the planted-events runs
  holdout?: TelemetryRun[]  // the newest held-out run of each system; present only when the export was made with them
  cases?: { generated: string | null; targets?: Record<string, number>; systems: CaseTable[] }
}

export type Spread = { n: number; p50: number | null; p95: number | null } | null
export type LaneUsage = {
  requests: number; opens: number; reviews: number; insights?: number; submissions?: number
  weekly: Record<string, number>; decisions: Record<string, number>; votes: { up: number; down: number }
  // Briefing only: the latest decision per brief, with a sample guard (UAT review 6.2)
  review?: { briefs: number; approved: number; rejected: number; min_briefs: number; enough: boolean; approved_pct: number | null; label: string | null }
  engines?: Record<string, number>; scripted_ms?: Spread; agent_jobs?: Record<string, number>; agent_seconds?: Spread
}
export type Usage = {
  since: string | null; tester_records: number; computed: string
  lanes: Partial<Record<"briefing" | "forecast", LaneUsage>>
  sessions: Record<string, number>
  sus: { n: number; mean: number; median: number; min: number; max: number } | null
  umux?: { n: number; raw_mean: number; sus_equivalent_mean: number } | null  // questionnaire v2 (UMUX-Lite)
  cloud_seconds?: { used: number; limit: number }
}

function isObject(v: unknown): v is Record<string, unknown> {
  return v !== null && typeof v === "object" && !Array.isArray(v)
}

async function api(path: string): Promise<unknown> {
  if (!BASE) throw new Error("API URL is not configured. Set VITE_PHARMAGENTICS_API_BASE_URL.")
  let response: Response
  try { response = await fetch(`${BASE}${path}`, { cache: "no-store", credentials: "same-origin" }) }
  catch { throw new Error("Cannot reach PharmAgentics. Check your connection and try again.") }
  if (!response.ok) {
    let detail = `Telemetry request failed (HTTP ${response.status})`
    try {
      const body: unknown = await response.json()
      if (isObject(body) && typeof body.detail === "string") detail = body.detail
    } catch { /* keep the status text */ }
    throw new Error(detail)
  }
  return await response.json()
}

export async function getTelemetry(): Promise<Telemetry> {
  const v = await api("/api/telemetry")
  if (!isObject(v) || !Array.isArray(v.latest) || !Array.isArray(v.runs)) throw new Error("The telemetry service answered in an unexpected way.")
  return v as unknown as Telemetry
}

export async function getUsage(): Promise<Usage> {
  const v = await api("/api/telemetry/usage")
  if (!isObject(v) || !isObject(v.lanes) || !isObject(v.sessions)) throw new Error("The telemetry service answered in an unexpected way.")
  return v as unknown as Usage
}
