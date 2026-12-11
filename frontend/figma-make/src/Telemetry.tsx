import { useEffect, useState, type ReactNode } from "react"
import { FeedbackResponses } from "./FeedbackResponses"
import { FeedbackReview } from "./FeedbackReview"
import { Notice } from "./agent/primitives"
import { ForecastDriverRecovery } from "./ForecastDrivers"
import { RollIn, modelName, when } from "./agent/primitives"
import { useDrawOnView } from "./motion"
import { getTelemetry, getUsage, type CaseTable, type LaneUsage, type PlantedKind, type PlantedRun, type Spread, type Telemetry as T, type TelemetryRun, type Usage } from "./agent/telemetryApi"

const PANEL = "rounded-xl border border-rule bg-sheet"
const NAMES: Record<string, string> = {
  briefing_agent: "Briefing agent", briefing_scripted: "Briefing, scripted baseline", briefing_lowcode: "Briefing, low-code agent",
  forecast_scripted: "Forecast, scripted baseline", forecast_rules: "Forecast, rules (no model)",
  forecast_agent: "Forecast agent (model reads and writes)", forecast_investigator: "Forecast, model investigates (comparison)", reference: "Reference answers (control)", naive_llm: "Model without data (control)",
}
const RUN_LABELS: Record<string, string> = {
  key_fact_recall_pooled: "Key facts found", finding_recall_pooled: "Findings found",
  key_fact_recall_visible_pooled: "Key facts visible to the reader", key_fact_recall_anywhere_pooled: "Key facts found anywhere in the answer",
  key_fact_recall: "Key facts found, average per question", key_fact_recall_visible: "Key facts visible to the reader, average per question",
  key_fact_recall_anywhere: "Key facts found anywhere in the answer, average per question", finding_recall: "Findings found, average per question",
  key_fact_target_met: "Key-fact target met", finding_target_met: "Findings target met", over_word_budget: "Briefs over the word budget",
  hit_cap: "Briefs that hit a limit", checks_unrun: "Planned checks not run, per brief",
}
const label = (k: string) => RUN_LABELS[k] ?? k.replace(/[_.]/g, " ").replace(/^./, c => c.toUpperCase())
// core-011: the pooled share (all golden facts or findings of the run together) is what the targets are set on; a run
// logged before pooling existed falls back to the per-case mean.
const keyFacts = (m: Record<string, number>) => m.key_fact_recall_pooled ?? m.key_fact_recall
const findings = (m: Record<string, number>) => m.finding_recall_pooled ?? m.finding_recall
// Code fills every number an agent brief states, so for an agent the key-fact score only shows what it dropped: the
// scripted engine's key facts found minus the agent's, on the latest runs (core-011 "numbers lost by the agent"; target 0).
const AGENT_SYSTEM = /_(agent|lowcode)(@[A-Z]+|$)/
const LOST_TITLE = "Numbers lost by the agent: the scripted engine's key facts found minus this run's (target 0). Code fills every number, so this shows only what the agent dropped."
const runValue = (k: string, v: number) => k.endsWith("_target_met") ? (v >= 0.5 ? "Yes" : "No") : k === "over_word_budget" ? String(Math.round(v)) : k === "checks_unrun" ? v.toFixed(2) : pct(v)
const pct = (v: number) => (v <= 1 && v >= 0 ? `${Math.round(v * 100)}%` : v.toFixed(2))
// What a run was scored with (the export derives it from the run): from 2026-12-08 a key fact counts at level C and the
// golden labels are the audited ones; before that a key fact counted wherever its number appeared in the answer.
const SCORED_FROM = "2026-12-08"
const EARLIER_NOTE = "Scored with the earlier rule: a key fact counted wherever its number appeared, and before the 8 December label review. Not comparable with later runs."
const earlier = (r: TelemetryRun) => !!r.scoring_version?.startsWith("before-")
// Briefs that hit a limit was counted wrongly before 2026-12-08, and a re-scored run carries the old count over
const capIsTruthful = (r: TelemetryRun) => r.scoring_version === SCORED_FROM && !r.baseline
// A score as people read it: a share as a percent, a count as a whole number, a flag as Yes/No; no unit means a share.
const fmt = (v: number, unit?: "share" | "count" | "flag") =>
  unit === "count" ? String(Math.round(v)) : unit === "flag" ? (v >= 0.5 ? "Yes" : "No") : pct(v)
// Exported: Forecast driver recovery prints its dates the same way.
// A Briefing run names its brand: "@BXC" is a Lipidara run, no suffix a Cardiovela one (the harness's default brand).
const BRANDS: Record<string, string> = { BXA: "Cardiovela", BXC: "Lipidara", "BXA+BXC": "Cardiovela and Lipidara" }
const name = (r: TelemetryRun) => {
  const [base, brand] = r.system.split("@")
  const n = NAMES[base] ?? base
  return base.startsWith("briefing") ? `${n} · ${BRANDS[brand ?? "BXA"] ?? brand}` : n
}
// "briefing_agent:anthropic:claude-haiku-5-5" -> "Briefing agent · Haiku"
const baseOf = (system: string) => system.split(":")[0]
const tableName = (t: CaseTable) => { const base = baseOf(t.system); return [NAMES[base] ?? base, modelName(t.system.slice(base.length + 1))].filter(Boolean).join(" · ") }
const list = (o: Record<string, number> | undefined) => Object.entries(o ?? {}).map(([k, v]) => `${v} ${k}`).join(", ") || "none"
const spread = (s: Spread | undefined, unit: string, scale = 1) =>
  s ? `${((s.p50 ?? 0) / scale).toFixed(1)} ${unit} · p95 ${((s.p95 ?? 0) / scale).toFixed(1)} ${unit}` : "no data yet"

function Heading({ title, note }: { title: string, note?: ReactNode }) {
  return <div className="pt-2"><h3 className="text-lg font-bold leading-[1.6]"><span className="pa-mark">{title}</span></h3>{note && <p className="mt-2 text-sm text-muted">{note}</p>}</div>
}

const NUMERIC = /\d/

function Figures({ items }: { items: [string, string, ReactNode, ReactNode?][] }) {
  return <section aria-label="Headline figures" className={`${PANEL} grid grid-cols-2 lg:grid-cols-4`}>
    {items.map(([k, v, sub, sub2], i) => <div key={k} className={`min-w-0 p-5 ${i % 2 ? "border-l border-rule" : ""} ${i > 1 ? "border-t border-rule lg:border-t-0" : ""} ${i === 2 ? "lg:border-l" : ""}`}>
      <div className="text-xs text-muted">{k}</div>{/* A figure spins in; a figure that is words ("Too few to rate") is plain text that wraps to the tile */}
      {NUMERIC.test(v) && !/[a-z]{3,}/i.test(v) ? <div className="mt-2 font-serif text-3xl tabular-nums"><RollIn key={v} text={v}/></div>
        : <div className="mt-2 break-words font-serif text-2xl leading-tight">{v}</div>}<div className="mt-1.5 text-xs text-muted">{sub}</div>{sub2 && <div className="mt-0.5 text-xs text-muted">{sub2}</div>}
    </div>)}
  </section>
}

function Rows({ rows }: { rows: [string, ReactNode][] }) {
  return <dl className="grid grid-cols-1 gap-x-8 sm:grid-cols-2">
    {rows.map(([k, v]) => <div key={k} className="flex items-baseline justify-between gap-3 border-b border-rule py-1.5 text-sm"><dt className="text-muted">{k}</dt><dd className="text-right tabular-nums">{v}</dd></div>)}
  </dl>
}

function laneRows(lane: "briefing" | "forecast", u: LaneUsage): [string, ReactNode][] {
  const rows: [string, ReactNode][] = [
    [lane === "briefing" ? "Briefs requested" : "Forecast explanations run", u.requests],
    ["Opened", u.opens], ["Review decisions (events)", list(u.decisions)], ["Answer votes", `${u.votes.up} up, ${u.votes.down} down`],
  ]
  if (lane === "briefing") rows.push(["Engines", list(u.engines)], ["Scripted response time", spread(u.scripted_ms, "s", 1000)],
    ["Agent jobs", list(u.agent_jobs)], ["Agent brief, queue to result", spread(u.agent_seconds, "s")])
  return rows
}

function InUse({ u }: { u: Usage }) {
  const lanes = (["briefing", "forecast"] as const).filter(l => u.lanes[l])
  return <>
    <Heading title="In use" note={`${u.since ? `Since ${when(u.since)}.` : "No use recorded yet."} ${u.tester_records ? `Includes ${u.tester_records} record${u.tester_records === 1 ? "" : "s"} from the shared tester login.` : ""} Updated every 5 minutes.`}/>
    <section className={`${PANEL} divide-y divide-rule`}>
      {lanes.map(l => {
        const weeks = Object.entries(u.lanes[l]!.weekly)
        return <div key={l} className="p-5"><h4 className="text-sm font-semibold">{l === "briefing" ? "Weekly briefing" : "Forecast explanation"}</h4>
          <div className="mt-2"><Rows rows={laneRows(l, u.lanes[l]!)}/></div>
          {!!weeks.length && <p className="mt-3 text-xs text-muted">Requests by week: {weeks.map(([w, n]) => `week of ${when(w)}: ${n}`).join(" · ")}</p>}
        </div>
      })}
      <div className="p-5"><h4 className="text-sm font-semibold">Ratings</h4><div className="mt-2"><Rows rows={[
        ["Sessions rated", list(u.sessions)],
        ["Usability (SUS-equivalent, UMUX-Lite)", u.umux ? `${u.umux.sus_equivalent_mean} of 100 (${u.umux.n} responses)` : "no responses yet"],
        ...(u.sus ? [["System Usability Scale, first questionnaire", `${u.sus.mean} of 100 (${u.sus.n} responses)`] as [string, string]] : []),
        ...(u.cloud_seconds ? [["Cloud agent time this month", `${u.cloud_seconds.used.toLocaleString()} of ${u.cloud_seconds.limit.toLocaleString()} s`] as [string, ReactNode]] : []),
      ]}/></div></div>
    </section>
  </>
}

const SCORERS: Record<string, string> = {
  claims_reconcile: "Claims reconcile", golden_number_recall: "Number recall", key_fact_recall: "Key facts found",
  finding_recall: "Findings found", numbers_lost: "Numbers lost",
  key_fact_recall_visible: "Key facts visible to the reader", key_fact_recall_anywhere: "Key facts found anywhere in the answer",
  hit_cap: "Hit a limit", checks_unrun: "Planned checks not run",
}
const HEADER_TITLES: Record<string, string> = {
  numbers_lost: "Key-fact recall of the scripted brief minus this agent's, on the same golden version. Positive: the agent stated fewer of the facts code already gets.",
}
const KIND_GROUPS = [["code", "Code checks"], ["agent", "Agent checks"], ["safety", "Safety"]] as const
// Score columns under Code checks, Agent checks and Safety; a snapshot with no kinds keeps one flat header.
function grouped(t: CaseTable) {
  const kinds = t.kinds
  if (!kinds) return null
  const groups = KIND_GROUPS.map(([kind, title]) => ({ kind, title, cols: t.scorers.filter(k => (kinds[k] ?? "agent") === kind) })).filter(g => g.cols.length)
  return groups.length ? groups : null
}
const NEEDS: Record<string, string> = { plan_cut: "plan cut", segment_pct: "segment percentage", restatement: "restatement", national_card: "national card" }
// "Needs a plan cut: 2 · missed: 1": what a below-target score lacks, split into a capability the system does not have and a plain miss.
function belowText(b: NonNullable<CaseRowBelow>[number]) {
  const needs = Object.entries(b.needs).map(([k, n]) => `needs ${NEEDS[k] ?? k}: ${n}`)
  return `${scorerName(b.scorer)} ${pct(b.score)}, target ${pct(b.target)} · ${[...needs, ...(b.missed ? [`missed: ${b.missed}`] : [])].join(" · ") || "no missing item recorded"}`
}
type CaseRowBelow = CaseTable["rows"][number]["below"]
const scorerName = (k: string) => SCORERS[k] ?? label(k)
const LANES: Record<string, string> = { briefing: "Briefing", forecast: "Forecast" }
const MARK = "ml-1.5 whitespace-nowrap text-xs text-muted underline decoration-dotted underline-offset-2"

function CaseScore({ v, stuck, worse, lost, unit }: { v: number | null | undefined, stuck: boolean, worse?: { previous: number; latest: number }, lost?: boolean, unit?: "share" | "count" | "flag" }) {
  if (v == null) return <span className="text-muted" title="Not scored in this run">{"—"}<span className="sr-only">not scored</span></span>
  const score = lost ? `${Math.round(v * 100)}%` : fmt(v, unit)
  return <>{stuck ? <span className="text-muted"><RollIn text={score}/></span> : <RollIn text={score}/>}
    {stuck && <span className={MARK} title="Zero in every listed run">stuck</span>}
    {worse && <span className={MARK} title={`Was ${fmt(worse.previous, unit)} in the last run`}>worse<span className="sr-only"> than the last run, was {fmt(worse.previous, unit)}</span></span>}
  </>
}

function CaseTableView({ t, open }: { t: CaseTable, open: boolean }) {
  const stuck = t.rows.reduce((n, r) => n + r.stuck.length, 0)
  const worse = t.rows.reduce((n, r) => n + r.fallen.length, 0)
  const groups = grouped(t)
  const cols = groups ? groups.flatMap(g => g.cols) : t.scorers
  const edge = (k: string) => (groups?.some(g => g.cols[0] === k && g !== groups[0]) ? " border-l border-rule" : "")
  const head = (k: string) => <th key={k} scope="col" title={HEADER_TITLES[k]} className={`whitespace-nowrap px-3 py-2 text-right font-medium${edge(k)}`}>{scorerName(k)}{t.report_only.includes(k) && <span className="block font-normal">report only</span>}</th>
  return <details open={open} className={PANEL}>
    <summary className="flex cursor-pointer list-none flex-wrap items-baseline gap-x-4 gap-y-1 px-5 py-3 hover:bg-paper/60">
      <span className="text-sm font-semibold">{tableName(t)}</span>
      <span className="text-xs text-muted">{LANES[t.lane] ?? t.lane} · run {t.run_id} · {when(t.started)} · {t.rows.length} cases · {stuck} stuck · {worse} worse than the last run</span>
    </summary>
    {/* About five rows show; the rest scroll, under a header that stays (both header rows, so the whole thead sticks) */}
    <div role="region" tabIndex={0} data-roll-box aria-label={`${tableName(t)}, per-case scores`} className="relative max-h-[15.5rem] overflow-auto border-t border-rule">
      <table className="w-full min-w-max text-left text-sm">
        <thead className="sticky top-0 z-20 bg-sheet text-xs text-muted shadow-[0_1px_0_var(--color-rule)]">
          {groups && <tr>
            <th scope="col" rowSpan={2} className="sticky left-0 z-10 bg-sheet px-5 py-2 align-bottom font-medium">Case</th>
            {groups.map((g, i) => <th key={g.kind} scope="colgroup" colSpan={g.cols.length} className={`px-3 pt-2 text-center font-medium${i ? " border-l border-rule" : ""}`}>{g.title}</th>)}
          </tr>}
          <tr>
            {!groups && <th scope="col" className="sticky left-0 z-10 bg-sheet px-5 py-2 font-medium">Case</th>}
            {cols.map(head)}
          </tr>
        </thead>
        <tbody>{t.rows.map(r => <tr key={r.case} className="border-t border-rule">
          <th scope="row" title={r.persona ? `Asked by ${r.persona.replace(/^(P[1-4]|CA|BM)\s+/, "")}` : undefined} className="sticky left-0 z-[1] bg-sheet px-5 py-2 text-left font-normal"><span className="whitespace-nowrap tabular-nums">{r.case}</span>
            {r.below?.map(b => <span key={b.scorer} className="block max-w-xs text-xs text-amber">{belowText(b)}</span>)}</th>
          {cols.map(k => <td key={k} className={`px-3 py-2 text-right tabular-nums${edge(k)}`}><CaseScore v={r.scores[k]} stuck={r.stuck.includes(k)} worse={r.fallen.find(f => f.scorer === k)} lost={k === "numbers_lost"} unit={t.units?.[k]}/></td>)}
        </tr>)}</tbody>
      </table>
    </div>
  </details>
}

const tableKey = (t: CaseTable) => `${baseOf(t.system)}|${t.lane}`
const family = (t: CaseTable) => `${t.lane}|${baseOf(t.system).split("@")[1] ?? ""}`  // each brand has its own golden file, so its own current golden version
function PerCase({ tables, targets }: { tables: CaseTable[], targets?: Record<string, number> }) {
  // The newest table of each system and lane leads, if it ran on the current golden set of its lane and brand (the golden
  // version of the most recent run there); controls, earlier tables and runs on an older golden set fold away.
  const current = new Map<string, { started: string, golden: string | null }>()
  for (const t of tables) if (!t.control && (current.get(family(t))?.started ?? "") < t.started) current.set(family(t), { started: t.started, golden: t.golden_version })
  const newest = new Map<string, CaseTable>()
  for (const t of tables) if (!t.control && t.golden_version === current.get(family(t))?.golden && (newest.get(tableKey(t))?.started ?? "") < t.started) newest.set(tableKey(t), t)
  const main = tables.filter(t => newest.get(tableKey(t)) === t)
  const older = tables.filter(t => !main.includes(t))
  return <>
    <Heading title="Per-case results" note={`Latest run of each system, one row per golden question. Stuck: zero in every listed run. Worse: clearly lower than in the run before (5 points for a share, 10% or at least 1 for a count). A dash means the case was not scored.${targets ? ` Targets: key facts found ${pct(targets.key_fact_recall ?? 0)}, findings found ${pct(targets.finding_recall ?? 0)}. Under a target, a row says what is missing: a capability the system needs, or a plain miss.` : ""}`}/>
    <div className="space-y-3">
      {main.map((t, i) => <CaseTableView key={`${t.system}|${t.lane}|${t.run_id}`} t={t} open={i === 0}/>)}
      {!!older.length && <details className={`${PANEL} p-5`}><summary className="cursor-pointer text-sm font-semibold">Older runs and controls ({older.length})</summary>
        <div className="mt-3 space-y-3">{older.map(t => <CaseTableView key={`${t.system}|${t.lane}|${t.run_id}`} t={t} open={false}/>)}</div></details>}
    </div>
  </>
}

const COLS = "sm:grid-cols-[minmax(0,1fr)_7rem_6rem_6rem_6rem_6rem]"
function Scores({ runs, targets }: { runs: TelemetryRun[], targets?: Record<string, number> }) {
  const view = useDrawOnView<HTMLElement>(0.05)
  const cell = (v: number | undefined, at = 0) => { const s = v != null ? pct(v) : "–"; return <RollIn key={s} text={s}/> }
  const t = (k: string) => targets?.[k] != null ? ` (target ${pct(targets[k])})` : ""
  const keyFactCell = (r: TelemetryRun, at: number) => {
    const kf = keyFacts(r.metrics)
    // the same lane's and brand's scripted run: briefing_agent@BXC is set against briefing_scripted@BXC
    const scripted = runs.find(x => x.lane === r.lane && x.system === r.system.replace(AGENT_SYSTEM, "_scripted$2") && x.scoring_version === r.scoring_version)
    const scriptedKf = scripted ? keyFacts(scripted.metrics) : undefined
    if (!AGENT_SYSTEM.test(r.system) || kf == null || scriptedKf == null) return cell(kf, at)
    const lost = `${Math.round(Math.max(0, scriptedKf - kf) * 100)} pts lost`
    return <span title={LOST_TITLE}><RollIn key={lost} text={lost}/></span>
  }
  return <section ref={view} className={PANEL}>
    <div className={`hidden gap-4 border-b border-rule py-2 pl-10 pr-5 text-[11px] text-muted sm:grid ${COLS}`}>
      <span>System</span><span>Run</span><span className="text-right" title={`Share of the golden key facts the run stated, all cases pooled${t("key_fact_recall")}. Agent rows show the points lost against the scripted engine instead (target 0).`}>Key facts found</span>
      <span className="text-right" title={`Share of the golden findings the run reached, all cases pooled${t("finding_recall")}`}>Findings found</span>
      <span className="text-right">Number recall</span><span className="text-right">Claims reconcile</span>
    </div>
    <ul className="divide-y divide-rule">{runs.map((r, at) => <li key={r.run_id}>
      <details>
        <summary className={`grid cursor-pointer list-none grid-cols-[minmax(0,1fr)_auto] gap-x-4 gap-y-1 py-3 pl-10 pr-5 hover:bg-paper/60 ${COLS}`}>
          <span className="min-w-0"><span className="block truncate text-sm">{name(r)}</span>{(r.baseline || r.model || earlier(r)) && <span className="block truncate text-xs text-muted" title={earlier(r) ? EARLIER_NOTE : undefined}>{[modelName(r.model), r.baseline && `re-scored copy of run ${r.rescored_from}`, earlier(r) && "earlier rule, scored before 8 December"].filter(Boolean).join(" · ")}</span>}</span>
          <span className="text-xs text-muted sm:text-sm">{when(r.started)}</span>
          <span className="text-sm tabular-nums sm:text-right"><span className="text-xs text-muted sm:hidden">Key facts </span>{keyFactCell(r, at)}</span>
          <span className="text-right text-sm tabular-nums"><span className="text-xs text-muted sm:hidden">Findings </span>{cell(findings(r.metrics), at)}</span>
          <span className="text-sm tabular-nums sm:text-right"><span className="text-xs text-muted sm:hidden">Number recall </span>{cell(r.metrics.golden_number_recall, at)}</span>
          <span className="text-right text-sm tabular-nums"><span className="text-xs text-muted sm:hidden">Claims </span>{cell(r.metrics.claims_reconcile, at)}</span>
        </summary>
        <div className="pb-4 pl-10 pr-5">
          <p className="mb-2 text-xs text-muted">{r.cases} questions · {r.reruns} rerun{r.reruns > 1 ? "s" : ""}{r.minutes != null ? ` · ${r.minutes} min` : ""} · run {r.run_id} · code {r.code_version || "n/a"} · data {r.data_version || "n/a"}</p>
          {earlier(r) && <p className="mb-2 text-xs text-muted">{EARLIER_NOTE}</p>}
          <Rows rows={Object.entries(r.metrics).filter(([k]) => k !== "hit_cap" || capIsTruthful(r)).map(([k, v]) => [label(k), runValue(k, v)])}/>
          {!!Object.keys(r.judge_metrics).length && <p className="mt-3 text-xs text-muted">Judge scores (report only): {Object.entries(r.judge_metrics).map(([k, v]) => `${label(k)} ${pct(v)}`).join(" · ")}</p>}
        </div>
      </details>
    </li>)}</ul>
  </section>
}

// A run as the list of runs shows it: a re-scored copy names the run it copies, a holdout run says so, and a run scored
// with the earlier rule is marked (EARLIER_NOTE says why it is not comparable with later runs).
const kindOf = (r: TelemetryRun) => r.baseline ? `Re-scored copy of ${r.rescored_from}${r.split ? ", holdout" : ""}` : r.split === "holdout" ? "Holdout" : earlier(r) ? "Earlier rule" : "Development"
function RunsDetails({ title, runs }: { title: string, runs: TelemetryRun[] }) {
  return <details className={`${PANEL} p-5`}><summary className="cursor-pointer text-sm font-semibold">{title} ({runs.length})</summary>
    {runs.some(earlier) && <p className="mt-3 text-xs text-muted">Earlier rule: {EARLIER_NOTE.replace(/^Scored with the earlier rule: /, "")}</p>}
    <div role="region" tabIndex={0} data-roll-box aria-label={`${title}, scores by run`} className="relative mt-3 max-h-[24rem] overflow-auto"><table className="w-full text-left text-sm">
      <thead className="sticky top-0 z-10 bg-sheet text-xs text-muted shadow-[0_1px_0_var(--color-rule)]"><tr><th className="py-1 pr-4 font-medium">Date</th><th className="pr-4 font-medium">System</th><th className="pr-4 font-medium">Lane</th><th className="pr-4 font-medium">Kind</th><th className="pr-4 font-medium">Key facts found</th><th className="pr-4 font-medium">Findings found</th><th className="pr-4 font-medium">Number recall</th><th className="font-medium">Claims reconcile</th></tr></thead>
      <tbody>{runs.map(r => <tr key={r.run_id} className="border-t border-rule"><td className="py-1 pr-4 tabular-nums">{when(r.started)}</td><td className="pr-4">{name(r)}</td><td className="pr-4">{LANES[r.lane] ?? r.lane}</td><td className="whitespace-nowrap pr-4 text-xs text-muted" title={earlier(r) ? EARLIER_NOTE : undefined}>{kindOf(r)}</td>
        <td className="pr-4 tabular-nums">{keyFacts(r.metrics) != null ? <RollIn text={pct(keyFacts(r.metrics))}/> : "–"}</td><td className="pr-4 tabular-nums">{findings(r.metrics) != null ? <RollIn text={pct(findings(r.metrics))}/> : "–"}</td>
        <td className="pr-4 tabular-nums">{r.metrics.golden_number_recall != null ? <RollIn text={pct(r.metrics.golden_number_recall)}/> : "–"}</td><td className="tabular-nums">{r.metrics.claims_reconcile != null ? <RollIn text={pct(r.metrics.claims_reconcile)}/> : "–"}</td></tr>)}</tbody>
    </table></div></details>
}

const DEFINITIONS: [string, string][] = [
  ["Key fact", "A number the brief has to show to answer the question: for the scope asked, the level in the period, the change against the stated comparison, and, for each story, the number its named driver rests on. It counts as found only when the reader sees it without unfolding anything, with the right direction, next to the right territory."],
  ["Finding", "A conclusion on a story card: which territory, plan or channel moved, in which direction, and the verdict on each driver (supported or ruled out). One point for the right place and direction, one more for each expected driver verdict. Inside the normal range, no driver is credited."],
  ["Planted event", "A copy of the data with one known cause planted in it (a promotion cut, a supply gap, an access change, a competitor gain, a feed fault), two of them at once, or nothing at all. The brief is asked what changed and compared with what was planted. This is the independent test of the driver verdicts: the answer is known before the engine runs."],
  ["Development and holdout", "Development questions are the ones the system was built against. Holdout questions were written by an independent author who never saw the system, and are run once."],
]

function Definitions() {
  return <>
    <Heading title="What the scores mean"/>
    <section aria-label="What the scores mean" className={`${PANEL} px-5`}>
      <dl className="divide-y divide-rule">
        {DEFINITIONS.map(([k, v]) => <div key={k} className="grid gap-1 py-4 sm:grid-cols-[11rem_minmax(0,1fr)] sm:gap-6"><dt className="text-sm font-semibold">{k}</dt><dd className="text-sm leading-relaxed">{v}</dd></div>)}
      </dl>
    </section>
  </>
}

// The summary reads the latest development run and the held-out run of each brand and engine: Cardiovela and Lipidara,
// scripted and agent. A development run counts only if it was scored with today's rule (SCORED_FROM).
const SUMMARY_ROWS: [string, "scripted" | "agent"][] = [["BXA", "scripted"], ["BXA", "agent"], ["BXC", "scripted"], ["BXC", "agent"]]
type Line = { key: string, brand: string, engine: "scripted" | "agent", dev?: TelemetryRun, hold?: TelemetryRun }
function summaryLines(t: T): Line[] {
  const find = (runs: TelemetryRun[] | undefined, brand: string, engine: string, ok: (r: TelemetryRun) => boolean) => runs?.find(r => {
    const [base, ...rest] = r.system.split("@")
    return r.lane === "briefing" && !r.control && !r.baseline && base === `briefing_${engine}` && (rest.find(x => x !== "heldout") ?? "BXA") === brand && ok(r)
  })
  return SUMMARY_ROWS.map(([brand, engine]) => ({ key: `${brand}|${engine}`, brand, engine,
    dev: find(t.latest, brand, engine, r => r.scoring_version === SCORED_FROM), hold: find(t.holdout, brand, engine, r => r.split === "holdout") })).filter(l => l.dev || l.hold)
}
const lineName = (l: Line) => BRANDS[l.brand] ?? l.brand
const engineName = (l: Line) => l.engine === "scripted" ? "Scripted" : `Agent on ${modelName((l.dev ?? l.hold)?.model) || "a model"}`
// A share as a whole percent; one decimal when the rounding would hide which side of the target it is on
const share = (v: number, target?: number) => target != null && Math.round(v * 100) === Math.round(target * 100) && v !== target ? `${(v * 100).toFixed(1)}%` : pct(v)
const HOLDOUT_FINDINGS = "Right territory and direction on every holdout finding; the driver verdicts are tested by the planted events below."
const holdoutFindingsNote = (v: number) => v >= 1 ? HOLDOUT_FINDINGS : "The driver verdicts are tested by the planted events below."

function Verdict({ v, target }: { v: number, target?: number }) {
  if (target == null) return null
  return v >= target ? <span className="ml-1.5 text-xs font-medium text-ok">met</span> : <span className="ml-1.5 text-xs font-medium text-amber">not met</span>
}
// `partial`: the figure is shown without a met / not met verdict, because what it tests is narrower than the target
// means (the holdout findings: place and direction, not yet the driver verdicts). Michael, 2026-12-09: no bare 100%.
function Score({ v, target, note, partial }: { v: number | undefined, target?: number, note?: (v: number) => string, partial?: boolean }) {
  if (v == null) return <span className="text-muted">{"–"}<span className="sr-only"> no run</span></span>
  return <><span className="tabular-nums"><RollIn text={share(v, target)}/></span>{partial ? <span className="ml-1.5 text-xs font-medium text-muted">partial test</span> : <Verdict v={v} target={target}/>}
    {note && <span className="mt-1 block max-w-[16rem] text-xs text-muted sm:text-left">{note(v)}</span>}</>
}

function Summary({ t }: { t: T }) {
  const lines = summaryLines(t)
  if (!lines.length) return null
  const kf = t.targets?.key_fact_recall, fi = t.targets?.finding_recall
  const cells = (l: Line): [string, ReactNode][] => [
    ["Key facts found, development", <Score v={l.dev && l.dev.metrics.key_fact_recall_pooled} target={kf}/>],
    ["Key facts found, holdout", <Score v={l.hold && l.hold.metrics.key_fact_recall_pooled} target={kf}/>],
    ["Findings found, development", <Score v={l.dev && l.dev.metrics.finding_recall_pooled} target={fi}/>],
    ["Findings found, holdout", <Score v={l.hold && l.hold.metrics.finding_recall_pooled} target={fi} note={holdoutFindingsNote} partial/>],
  ]
  // The holdout's size, from the held-out runs: the questions each brand was asked, once, whichever engine answered
  const asked = new Map<string, number>()
  for (const l of lines) if (l.hold) asked.set(l.brand, Math.max(asked.get(l.brand) ?? 0, l.hold.cases))
  const sizes = [...asked.values()]
  const total = sizes.reduce((a, n) => a + n, 0)
  const perBrand = sizes.every(n => n === sizes[0]) ? `${sizes[0]} a brand` : [...asked].map(([b, n]) => `${n} ${BRANDS[b] ?? b}`).join(", ")
  const findingsAll = lines.filter(l => l.hold).map(l => l.hold!.metrics.finding_recall_pooled).filter(v => v != null)
  const held = lines.filter(l => l.hold)
  return <>
    <Heading title="Scores by brand and engine" note="The latest development run and the holdout run of each, scored with the rules of 8 December. Every figure is read from the golden-set export."/>
    <section className={PANEL}>
      <div role="region" tabIndex={0} data-roll-box aria-label="Scores by brand and engine" className="relative hidden overflow-x-auto sm:block">
        <table className="w-full text-left text-sm">
          <thead className="text-xs text-muted">
            <tr><th scope="col" rowSpan={2} className="px-5 py-2 align-bottom font-medium">Brand and engine</th>
              <th scope="colgroup" colSpan={2} className="border-l border-rule px-3 pt-2 text-center font-medium">Key facts found{kf != null && ` · target ${pct(kf)}`}</th>
              <th scope="colgroup" colSpan={2} className="border-l border-rule px-3 pt-2 text-center font-medium">Findings found{fi != null && ` · target ${pct(fi)}`}</th></tr>
            <tr>{["Development", "Holdout", "Development", "Holdout"].map((h, i) => <th key={i} scope="col" className={`px-3 py-2 text-left font-medium${i % 2 ? "" : " border-l border-rule"}`}>{h}</th>)}</tr>
          </thead>
          <tbody>{lines.map(l => <tr key={l.key} className="border-t border-rule">
            <th scope="row" className="px-5 py-3 text-left align-top font-normal"><span className="block">{lineName(l)}</span><span className="block text-xs text-muted">{engineName(l)}</span></th>
            {cells(l).map(([k, v], i) => <td key={k} className={`px-3 py-3 align-top${i % 2 ? "" : " border-l border-rule"}`}>{v}</td>)}
          </tr>)}</tbody>
        </table>
      </div>
      <ul className="divide-y divide-rule sm:hidden">{lines.map(l => <li key={l.key} className="p-5">
        <h4 className="text-sm font-semibold">{lineName(l)} · {engineName(l)}</h4>
        <dl className="mt-2">{cells(l).map(([k, v]) => <div key={k} className="flex items-baseline justify-between gap-3 border-b border-rule py-1.5 text-sm last:border-b-0"><dt className="text-muted">{k}</dt><dd className="text-right">{v}</dd></div>)}</dl>
      </li>)}</ul>
      <p className="border-t border-rule px-5 py-3 text-xs text-muted">Development runs {lines.filter(l => l.dev).map(l => `${lineName(l)} ${l.engine} ${l.dev!.run_id}`).join(", ") || "none"}.{!!held.length && ` Holdout runs ${held.map(l => `${lineName(l)} ${l.engine} ${l.hold!.run_id}`).join(", ")}.`}</p>
    </section>
    {!!held.length && <section aria-label="Limits" className={`${PANEL} p-5`}>
      <h4 className="text-sm font-semibold">Limits</h4>
      <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm text-muted">
        {findingsAll.length > 0 && <li>{findingsAll.every(v => v >= 1) ? HOLDOUT_FINDINGS : "Holdout findings: the driver verdicts are tested by the planted events below."}</li>}
        <li>The holdout has {total} questions ({perBrand}) on the same synthetic data as the development questions.</li>
        <li>Holdout labels are an independent author's drafts.</li>
        <li>Development findings follow the same written rules as the engine, so read them as consistency with the stated assumptions, not as accuracy.</li>
      </ul>
    </section>}
    <Levels lines={lines}/>
  </>
}

// Planted events (core-012): what each engine named, by what was planted. Counts, never rates alone: the sets are small.
// The newest set is the one reported: an older set that a check was changed against is no longer an independent test.
const PLANTED_KINDS: Record<string, string> = { promotion: "Promotion cut", supply: "Supply gap", access: "Access change", competitor: "Competitor gain", data: "Feed fault", null: "Nothing planted", trap: "Trap (a change with no effect)", overlap: "Two causes at once" }
const CAUSES: Record<string, string> = { promotion: "promotion", supply: "supply", access: "access", competitor: "competitor" }
const plantedEngine = (r: PlantedRun) => r.system.startsWith("briefing_scripted") ? "Scripted" : `Agent on ${modelName(r.model ?? undefined) || "a model"}`
const setOf = (r: PlantedRun) => r.set ?? "set1"
function plantedCell(k: PlantedKind | undefined) {
  if (!k) return "–"
  if (k.kind === "overlap") return <>{k.both ?? 0} of {k.events} <span className="block text-xs text-muted">{[`both named`, `one of the two on ${k.one ?? 0}`, (k.none ?? 0) > 0 && `neither on ${k.none}`, k.wrong > 0 && `${k.wrong} credited a wrong cause`].filter(Boolean).join(" · ")}</span></>
  if (!k.expected) return <>{k.wrong} of {k.events} <span className="block text-xs text-muted">credited a cause</span></>
  return <>{k.right} of {k.expected} <span className="block text-xs text-muted">{[k.kind === "data" ? "flagged as a feed problem" : "named", k.wrong > 0 && `${k.wrong} credited a wrong cause`].filter(Boolean).join(" · ")}</span></>
}
const pairName = (pair: string) => pair.split("+").map(c => CAUSES[c] ?? c).join(" and ")
function pairLine(p: NonNullable<PlantedKind["pairs"]>[number]) {
  const only = Object.entries(p.named).filter(([, n]) => n > 0).map(([c]) => CAUSES[c] ?? c)
  return p.both === p.events ? "both named" : p.both === 0 && only.length === 1 ? `only ${only[0]} named` : `both named on ${p.both} of ${p.events}`
}
function Planted({ runs }: { runs: PlantedRun[] }) {
  const sets = [...new Set(runs.map(setOf))].sort()
  const current = sets[sets.length - 1]
  const real = runs.filter(r => !r.control && setOf(r) === current), control = runs.find(r => r.control && setOf(r) === current)
  if (!real.length) return null
  const kinds = real[0].kinds
  const small = real.map(r => ({ r, n: r.kinds.reduce((a, k) => a + k.small, 0), credited: r.kinds.reduce((a, k) => a + k.small_credited, 0) }))
  const wrong = real.map(r => r.kinds.reduce((a, k) => a + k.wrong, 0))
  const overlaps = real.map(r => ({ r, k: r.kinds.find(k => k.kind === "overlap") })).filter(o => o.k?.pairs?.length)
  return <>
    <Heading title="Planted events" note="One or two known causes planted per copy of the data. Unlike the golden findings, the answer here does not follow the engine's own rules, so this is the figure to read for whether the named cause is the real one."/>
    <section className={PANEL}>
      <div role="region" tabIndex={0} aria-label="Planted events" className="relative overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="text-xs text-muted">
            <tr><th scope="col" className="px-5 py-2 font-medium">What was planted</th><th scope="col" className="px-3 py-2 text-right font-medium">Events</th>
              {real.map(r => <th key={r.run_id} scope="col" className="border-l border-rule px-3 py-2 font-medium">{plantedEngine(r)}</th>)}</tr>
          </thead>
          <tbody>
            {kinds.filter(k => k.kind !== "overlap").map(k => <tr key={k.kind} className="border-t border-rule">
              <th scope="row" className="px-5 py-3 text-left align-top font-normal">{PLANTED_KINDS[k.kind] ?? label(k.kind)}</th>
              <td className="px-3 py-3 text-right align-top tabular-nums">{k.expected || k.events}</td>
              {real.map(r => <td key={r.run_id} className="border-l border-rule px-3 py-3 align-top tabular-nums">{plantedCell(r.kinds.find(x => x.kind === k.kind))}</td>)}
            </tr>)}
            <tr className="border-t border-rule font-semibold">
              <th scope="row" className="px-5 py-3 text-left align-top">One cause planted, named</th>
              <td className="px-3 py-3 text-right align-top tabular-nums">{real[0].expected}</td>
              {real.map(r => <td key={r.run_id} className="border-l border-rule px-3 py-3 align-top tabular-nums">{r.right} of {r.expected}</td>)}
            </tr>
            {kinds.filter(k => k.kind === "overlap").map(k => <tr key={k.kind} className="border-t border-rule font-semibold">
              <th scope="row" className="px-5 py-3 text-left align-top">Two causes planted, both named</th>
              <td className="px-3 py-3 text-right align-top tabular-nums">{k.events}</td>
              {real.map(r => <td key={r.run_id} className="border-l border-rule px-3 py-3 align-top font-normal tabular-nums">{plantedCell(r.kinds.find(x => x.kind === "overlap"))}</td>)}
            </tr>)}
          </tbody>
        </table>
      </div>
      <p className="border-t border-rule px-5 py-3 text-xs text-muted">Runs {real.map(r => `${plantedEngine(r)} ${r.run_id}`).join(", ")}{control ? `, control ${control.run_id}` : ""}. {real[0].events} events, half on each brand{sets.length > 1 ? `; the ${sets.length === 2 ? "second" : "newest"} set of ${sets.length}` : ""}.</p>
    </section>
    <section aria-label="How to read the planted events" className={`${PANEL} p-5`}>
      <h4 className="text-sm font-semibold">How to read it</h4>
      <ul className="mt-2 list-disc space-y-1.5 pl-5 text-sm text-muted">
        {overlaps.map(o => <li key={o.r.run_id}>Two causes at once, {plantedEngine(o.r)}: {o.k!.pairs!.map(p => `${pairName(p.pair)}, ${pairLine(p)}`).join("; ")}. Two events per pair.</li>)}
        {!!overlaps.length && <li>A rival's gain beside the brand's own supply gap or access change is read as its effect, by the stated assumption, so only the supply or access cause is named there. Promotion going unnamed beside another cause is a gap no assumption covers.</li>}
        <li>The rows for one planted cause count the medium and large events. {small[0].n} more events were small, inside the territory's normal range, where the stated assumption is to credit no cause: {small.map(s => `${plantedEngine(s.r)} credited ${s.credited} of ${s.n}`).join(", ")}.</li>
        {sets.length > 1 && <li>This is a second set, generated with a new seed after the competitor check was changed. The first set named no competitor gain that started with the change; the check now also reads the rival's own volume inside the period. Because that change was built on the first set, the first set is no longer reported.</li>}
        <li>Wrong causes credited: {real.map((r, i) => `${plantedEngine(r)} ${wrong[i]}`).join(", ")}, out of {real[0].events} events each.</li>
        {control && <li>Control: the same questions on the untouched data credited a cause on {control.credited} of {control.events} events.</li>}
        <li>Each planted effect follows a simple delayed response, the pattern the checks look for, and the competitor events of both sets are made the same way. The single-cause rows show the checks work on a clean cause; the two-cause row is the harder test.</li>
        {real.length > 1 && real.every(r => r.right === real[0].right) && <li>Both engines name the same number of single causes: the driver verdicts come from the shared checks.</li>}
      </ul>
    </section>
  </>
}

// The three key-fact levels (core-011 FR-022), left to right: each adds a condition, so a value never rises across a row.
// The right-hand column is the headline; the left one is what the earlier rule counted.
function Levels({ lines }: { lines: Line[] }) {
  const rows = lines.flatMap(l => [l.dev && { l, run: l.dev, kind: "development" }, l.hold && { l, run: l.hold, kind: "holdout" }]).filter(Boolean) as { l: Line, run: TelemetryRun, kind: string }[]
  const cols: [string, string][] = [["key_fact_recall_anywhere_pooled", "Found anywhere in the answer"], ["key_fact_recall_visible_pooled", "Visible to the reader"], ["key_fact_recall_pooled", "Visible and in the right territory (the headline)"]]
  return <>
    <Heading title="Key facts at three levels" note="A number can be in the answer and still not reach the reader: it can sit in folded detail, point the wrong way or belong to another territory. Each column adds a condition. Earlier runs counted the first column; the headline is the last."/>
    <section className={`${PANEL} overflow-x-auto`} role="region" tabIndex={0} data-roll-box aria-label="Key facts at three levels">
      <table className="w-full text-left text-sm">
        <thead className="text-xs text-muted"><tr><th scope="col" className="px-5 py-2 font-medium">Run</th>{cols.map(([k, h]) => <th key={k} scope="col" className="px-3 py-2 text-right font-medium">{h}</th>)}</tr></thead>
        <tbody>{rows.map(({ l, run, kind }) => <tr key={run.run_id} className="border-t border-rule">
          <th scope="row" className="px-5 py-2 text-left font-normal">{lineName(l)} · {engineName(l)}<span className="block text-xs text-muted">{kind} · run {run.run_id}</span></th>
          {cols.map(([k]) => <td key={k} className={`px-3 py-2 text-right tabular-nums${k === "key_fact_recall_pooled" ? " font-medium" : ""}`}>{run.metrics[k] != null ? <RollIn text={pct(run.metrics[k])}/> : "–"}</td>)}
        </tr>)}</tbody>
      </table>
    </section>
  </>
}

// `label` is the data-classification mark (its lookup lives in App.tsx); `tester` adds Feedback review.
export function TelemetryWorkspace({ label, tester }: { label?: ReactNode, tester?: boolean }) {
  const [t, setT] = useState<T | null>(null)
  const [u, setU] = useState<Usage | null>(null)
  const [err, setErr] = useState<string[]>([])
  useEffect(() => {
    const fail = (e: unknown) => setErr(x => [...x, e instanceof Error ? e.message : String(e)])
    getTelemetry().then(setT, fail)
    getUsage().then(setU, fail)
  }, [])
  const b = u?.lanes.briefing ?? u?.lanes.forecast
  const reviewed = b ? Object.values(b.decisions).reduce((x, y) => x + y, 0) : 0
  const approved = b ? (b.decisions.signed_off ?? b.decisions.approved ?? b.decisions.approve ?? 0) : 0
  const rv = b?.review  // per brief, latest decision; the Forecast lane has none and keeps the event count
  const approvedTile: [string, string, string] = rv
    ? (rv.enough && rv.approved_pct != null
      ? ["Approved", `${Math.round(rv.approved_pct)}%`, `${rv.approved} of ${rv.briefs} briefs approved`]
      : ["Approved", rv.briefs ? (rv.label ?? "too few to rate").replace(/^./, c => c.toUpperCase()) : "–",
         rv.briefs ? `${rv.briefs} brief${rv.briefs === 1 ? "" : "s"} decided, ${rv.min_briefs} needed` : "nothing reviewed yet"])
    : ["Approved", reviewed ? `${Math.round((approved / reviewed) * 100)}%` : "–", reviewed ? `${approved} of ${reviewed} decisions` : "nothing reviewed yet"]
  const lead = t?.latest.find(r => !r.control)
  // The newest re-scored copy of each system (the export lists runs newest first), scored with today's rule
  const devRuns = (t?.runs ?? []).filter(r => !r.baseline && r.split !== "holdout")  // runs that ran the system on the development questions
  const otherRuns = (t?.runs ?? []).filter(r => r.baseline || r.split === "holdout")
  const baselines = [...new Map((t?.runs ?? []).filter(r => r.baseline && !r.split && !r.control && r.scoring_version === SCORED_FROM).reverse().map(r => [`${r.system}|${r.lane}`, r])).values()].reverse()
  // The SUS of the first questionnaire and the UMUX-Lite SUS-equivalent of the second, weighted by responses
  const parts = [u?.sus && {n: u.sus.n, mean: u.sus.mean}, u?.umux && {n: u.umux.n, mean: u.umux.sus_equivalent_mean}].filter(Boolean) as {n: number, mean: number}[]
  const total = parts.reduce((a, x) => a + x.n, 0)
  const usability = total ? {n: total, mean: Math.round(parts.reduce((a, x) => a + x.n * x.mean, 0) / total * 10) / 10} : null
  const goldenBrief = t?.latest.find(r => !r.control && r.system === "briefing_scripted")?.metrics.latency_brief_p50
  return <div className="workspace-wide pa-stagger space-y-6 pb-12 pt-5 sm:pt-6">
    <header className="flex items-baseline justify-between gap-4"><h2 className="sr-only">Evaluation</h2>
      <p className="text-sm text-muted">How PharmAgentics is used, and how each version scored on the golden questions.</p>{label}</header>
    {err.map(e => <Notice key={e} tone="error" role="alert">{e}</Notice>)}
    {!t && !u && !err.length && <div className="pa-skeleton h-32 rounded-xl"/>}
    {u && b && <Figures items={[
      [u.lanes.briefing ? "Briefs requested" : "Explanations run", String(b.requests), u.since ? `since ${when(u.since)}` : "none yet"],
      approvedTile,
      ["Typical response (live use)", b.scripted_ms ? `${((b.scripted_ms.p50 ?? 0) / 1000).toFixed(1)} s` : "–", b.scripted_ms ? "scripted engine, median of live requests" : "no timed requests",
        goldenBrief != null && `golden set: ${goldenBrief.toFixed(1)} s a brief`],
      ["Usability (SUS scale)", usability ? String(usability.mean) : "–", usability ? `of 100, ${usability.n} response${usability.n === 1 ? "" : "s"}` : "no responses yet"],
    ]}/>}
    {t && <><Definitions/><Summary t={t}/>{!!t.planted?.length && <Planted runs={t.planted}/>}</>}
    {u && <InUse u={u}/>}
    {t && <>
      <Heading title="Golden-set scores" note={<>{t.exported ? `Exported ${when(t.exported)}. ` : ""}{t.note}{lead ? ` Latest: ${name(lead)}, ${when(lead.started)}.` : ""}{t.targets ? ` Targets: key facts found ${pct(t.targets.key_fact_recall ?? 0)}, findings found ${pct(t.targets.finding_recall ?? 0)}, over all golden questions together.` : ""} Select a row for every score.</>}/>
      <Scores runs={t.latest.filter(r => !r.control)} targets={t.targets}/>
      {t.latest.some(r => r.control) && <><Heading title="Controls"/><Scores runs={t.latest.filter(r => r.control)} targets={t.targets}/></>}
      {!!baselines.length && <><Heading title="Re-scored baselines" note="The runs from before this round of changes, scored again with today's rules and labels, so a new run is compared with them like for like. A re-scored run never ran the system again, so it is not the latest run of anything."/><Scores runs={baselines} targets={t.targets}/></>}
      {!!t.cases?.systems.length && <PerCase tables={t.cases.systems} targets={t.cases.targets}/>}
      {!!devRuns.length && <RunsDetails title="All runs" runs={devRuns}/>}
      {!!otherRuns.length && <RunsDetails title="Re-scored baselines and holdout runs" runs={otherRuns}/>}
    </>}
    <ForecastDriverRecovery/>
    {tester && <><Heading title="Feedback review" note="Lessons and cases proposed from answer votes and saved threads. Approving one queues it; it reaches the golden set through a reviewed pull request."/><FeedbackReview/><Heading title="Questionnaire responses"/><FeedbackResponses/></>}
  </div>
}
