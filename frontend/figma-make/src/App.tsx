import { createContext, useContext, useEffect, useId, useLayoutEffect, useRef, useState, useSyncExternalStore, type KeyboardEvent as ReactKeyboardEvent, type ReactNode } from "react"
import { createPortal } from "react-dom"
import { Toaster, toast } from "sonner"
import { Avatar, BrandMark, DocIcon, Icon, InView, Notice, RollIn, longDates, modelName, plainModels, plainValue, useModalFocus, type IconName } from "./agent/primitives"
import { TelemetryWorkspace } from "./Telemetry"
import { BRIEF_TITLE, RUN_TITLE, openInTransition, pageChange } from "./motion"
import { SettingsWorkspace } from "./Settings"
import { fmtDate, fmtIsoDate, fmtTime, getSettings, motionReduced, useResolvedTheme, useSettings } from "./userSettings"
import { getUsage } from "./agent/telemetryApi"
import { ForecastChart, type ChartSpec } from "./ForecastCharts"
import { Overview } from "./Overview"
import { Memo } from "./Memo"
import { Timeline, producers, KIND_NAME } from "./Timeline"
import { HowItWorks } from "./HowItWorks"
import { ComparisonPicker, comparisonsError } from "./ComparisonPicker"
import { PeriodPicker, periodError, periodWeeks, readByLabel, useQuestionReader } from "./BriefingScope"
import { DEFAULT_CHOICES, DefinitionPicker, choicesError, type DefinitionChoices, type DefinitionField } from "./BriefDefinition"
import { MessageBar, type Chip } from "./MessageBar"
import { sharedFromLocation } from "./agent/threadApi"
import { AnswerFeedback, FeedbackDock, FeedbackProvider, ShareFeedbackLink, useFeedbackActions } from "./Feedback"
import { ActiveWorkspace, ApprovedNewsProvider, NewDot, useApprovedList, useApprovedNews } from "./ApprovedNews"
import {
  DropdownMenu, DropdownMenuContent, DropdownMenuItem, DropdownMenuLabel, DropdownMenuRadioGroup, DropdownMenuRadioItem,
  DropdownMenuSeparator, DropdownMenuTrigger,
} from "./components/ui/dropdown-menu"
import {
  getContext, getBriefing, getMe, getTriage, listMine, listPublished, listQueue, openBrief, reviewBrief, signoffBrief, NotSignedIn,
  getAgentStatus, submitAgentJob, waitAgentJob, agentPlan, agentBrief, getClassification, setViewAs,
  type AgentStatus, type AgentJob, type Classification,
  type BriefDefinition, type BriefingResult, type Claim, type ClaimFlag, type Comparison, type Evidence, type LeadershipBrief, type Me, type MineRow, type PublishedBrief, type QueueRow, type ReleaseContext, type ReviewStatus, type RunEvent,
  type Stage, type TrailEntry, type TriageDecision, type TriagePlan, type TriageRecord, type ViewAs,
} from "./agent/briefingApi"
import {
  addReportRun, askFollowup, askForecast, forecastContext, createReport, draftReport, listReports, openReport, pinFollowup,
  removeReportRun, restoreReportVersion, reviewReport, submitReport, unpinFollowup, type ReportSummary, type ReportView, type Recipient, type Reviewer, forecastScope, listForecasts, openForecast, reviewForecast, submitForecast,
  type Cite, type NumberFlag, type PlacedNumber, type ForecastContext, type ForecastEngine, type ForecastRun, type ForecastScope, type ForecastSummary,
} from "./agent/forecastApi"

// The backend implements a scripted WEEKLY BRIEF with role-based views (core-007). The server
// decides what each role receives; this UI only renders it. No mock data, no fake approvals.
function labelTerritory(id: string): string {
  return id.toLowerCase().split("_").map(s => s[0].toUpperCase() + s.slice(1)).join(" ").replace("Mid Atlantic", "Mid-Atlantic")
}
const labelWeek = fmtIsoDate  // "Oct 5, 2026", or the ISO date when the reader chose that style (Settings)
function periodLabel(start: string, end?: string | null): string {
  return end && end > start ? `weeks ${labelWeek(start)} to ${labelWeek(end)}` : `week of ${labelWeek(start)}`
}
function labelTime(iso: string | null): string {
  return iso ? fmtTime(iso) : "—"
}
// The server's one-line process summary ends "; reviewed by the analyst." (or "...and signed off by the Insights Manager.") with
// no date (a UTC date reads a day late in the evening); the date is added here from reviewed_at, in the viewer's own time zone.
function processLine(line: string, reviewedAt: string | null): string {
  const d = reviewedAt ? new Date(reviewedAt) : null
  if (!d || Number.isNaN(d.getTime())) return line
  return line.replace(/(; reviewed by the analyst)( and signed off by the Insights Manager)?\.$/, (_m, a: string, b?: string) => `${a}${b ?? ""} on ${fmtDate(reviewedAt!)}.`)
}
function dataText(input: unknown): string {
  return input === null || input === undefined ? "—" : typeof input === "string" ? input : JSON.stringify(input, null, 2)
}
const message = (e: unknown) => e instanceof Error ? e.message : String(e)
// Status and actor tags: an outlined word, never a filled pill.
const chip = "rounded-md border px-2 py-0.5 text-xs font-medium"
// One vocabulary for every screen: the primary action, a secondary action, a field, its label, a panel.
const BTN = "inline-flex items-center justify-center gap-2 rounded-lg bg-primary px-5 py-2.5 text-sm font-semibold text-onprimary shadow-[0_4px_0_var(--color-primarydeep)] transition-[background-color,transform,box-shadow] duration-150 hover:bg-primaryhover active:translate-y-[3px] active:shadow-[0_1px_0_var(--color-primarydeep)] disabled:cursor-not-allowed disabled:bg-rule disabled:text-muted disabled:shadow-none"
const BTN2 = "inline-flex items-center justify-center gap-2 rounded-lg border border-edge px-5 py-2.5 text-sm font-medium text-ink shadow-[0_3px_0_var(--color-slab)] transition-[background-color,transform,box-shadow] duration-150 hover:bg-paper active:translate-y-[2px] active:shadow-[0_1px_0_var(--color-slab)] disabled:cursor-not-allowed disabled:text-muted disabled:shadow-none"
const FIELD = "w-full min-w-0 rounded-lg border border-edge bg-paper px-3.5 py-2.5 text-sm text-ink placeholder:text-muted disabled:opacity-60"
const LABEL = "flex flex-col gap-1.5 text-xs font-medium text-muted"
const PANEL = "pa-panel rounded-xl border border-rule bg-sheet"
// brief-005: the two-step sign-off. P1 sends a brief; P2 signs it off or returns it; only then do P3 and P4 see it.
const REVIEW_CHIP: Record<ReviewStatus, readonly [string, string]> = {
  draft: [`${chip} border-edge text-ink`, "Draft · Not yet sent for sign-off"],
  sent: [`${chip} border-edge text-ink`, "Sent · Waiting for the Insights Manager"],
  signed_off: [`${chip} border-ok text-ok`, "Signed off · Visible to the Brand Director and the Marketer"],
  returned: [`${chip} border-edge text-warn`, "Returned · The Insights Manager asked for changes"],
  rejected: [`${chip} border-edge text-warn`, "Rejected · Hidden from the Insights Manager and the leaders"],
}
const PERSONA_NAME: Record<string, string> = {P1: "Commercial Analyst", P2: "Insights Manager"}
const TRAIL_WORD: Record<string, string> = {sent: "sent it for sign-off", returned: "returned it", signed_off: "signed it off", rejected: "rejected it", rerun: "reran it with changes",
  approved: "approved it (before sign-off existed)"}

// `flagged`: claims the Insights Manager marked as wrong (the analyst reads them on a returned brief). `marking`: the Insights
// Manager's own marks while a brief waits for sign-off, by claim index; they leave with the return.
type Marking = {flags: Record<number, string>, onToggle: (claim: number) => void, onNote: (claim: number, note: string) => void}
// The evidence a drawer lists: a brief's, or a Forecast answer's (no event log: it has no producers line).
type EvidenceSource = Pick<BriefingResult, "claims" | "evidence" | "data_version"> & {events?: BriefingResult["events"]}

function EvidenceDrawer({result, selectedId, onClose, flagged = [], marking}: {result: EvidenceSource, selectedId: string, onClose: () => void, flagged?: ClaimFlag[], marking?: Marking}) {
  const made = (id: string) => producers(result.events, result.claims, id)
  const [id, setId] = useState(selectedId)
  useEffect(() => setId(selectedId), [selectedId])
  const drawer = useRef<HTMLElement>(null)
  useModalFocus(drawer, onClose)
  const claims = result.claims.filter(c=>c.evidence_id===id)
  const here = result.claims.flatMap((c, i) => c.evidence_id===id ? [{c, i}] : [])
  const selected = result.evidence.find(e=>e.id===id)
  return <div className="fixed inset-0 z-40 flex justify-end">
    <button className="pa-scrim pa-fade absolute inset-0" aria-label="Close evidence" onClick={onClose}/>
    <aside ref={drawer} tabIndex={-1} role="dialog" aria-modal="true" aria-label="Source evidence" className="relative z-10 flex h-full w-full max-w-xl flex-col border-l border-rule bg-sheet pa-slide">
      <div className="flex items-start justify-between border-b border-rule p-5">
        <div><div className="text-xs uppercase tracking-widest text-muted">Governed evidence</div><h2 className="mt-1 text-lg font-semibold">Source records</h2><p className="mt-1 text-xs text-muted">{result.evidence.length} evidence records · pinned version {result.data_version ?? "unavailable"}</p></div>
        <button onClick={onClose} aria-label="Close evidence panel" className="grid h-9 w-9 shrink-0 place-items-center rounded-lg text-muted transition-colors hover:bg-paper hover:text-ink"><Icon name="close" className="h-5 w-5"/></button>
      </div>
      <div className="min-h-0 flex-1 overflow-y-auto">
        <div className="border-b border-rule p-3">
          {result.evidence.map(ev=><button key={ev.id} onClick={()=>setId(ev.id)} aria-current={id===ev.id} className={`flex w-full items-start gap-3 rounded-xl p-3 text-left text-sm ${id===ev.id?"bg-primarybg font-medium":"hover:bg-paper"}`}>
            <span className="font-mono text-xs text-primaryink">{ev.id}</span><span className="min-w-0 flex-1">{ev.tool}<span className="block text-xs text-muted">{result.claims.filter(c=>c.evidence_id===ev.id).map(c=>c.value).join(", ") || "Context evidence"}</span></span>
          </button>)}
        </div>
        {selected && <div className="space-y-4 p-5">
          <div className="rounded-xl bg-paper p-4"><p className="text-xs text-muted">Claim values linked to this record</p><p className="mt-1 font-mono text-sm">{claims.length?claims.map(c=>c.value).join(" · "):"Context only"}</p>
            {made(id).map(e=><p key={e.seq} className="mt-2 text-xs text-muted">Produced by <span className="font-medium text-ink">{e.actor}</span> ({KIND_NAME[e.kind]}) · {e.step}{e.tool ? ` · ${e.tool}` : ""}</p>)}</div>
          {here.map(({c, i}) => { const flag = flagged.find(f=>f.claim===i); const mine = marking?.flags[i]
            return flag || marking ? <div key={i} className="space-y-2 rounded-xl border border-rule p-4 text-sm">
              <p className="font-mono text-xs">{c.value}</p>
              {flag && <Flag>Flagged by the Insights Manager{flag.note ? `: ${flag.note}` : ""}</Flag>}
              {marking && <><button type="button" aria-pressed={mine !== undefined} onClick={()=>marking.onToggle(i)} className={BTN2}>{mine !== undefined ? "Remove the flag" : "Flag this number as wrong"}</button>
                {mine !== undefined && <label className={LABEL}>Note (optional)<input value={mine} maxLength={300} onChange={e=>marking.onNote(i, e.target.value)} className={FIELD}/></label>}</>}
            </div> : null })}
          <div className="space-y-3 text-sm">
            <dl className="grid grid-cols-[90px_1fr] gap-3"><dt className="text-muted">Tool</dt><dd className="break-all font-mono text-xs">{selected.tool}</dd>
            <dt className="text-muted">Version</dt><dd className="break-all font-mono text-xs">{selected.data_version ?? "Not supplied"}</dd>
            <dt className="text-muted">Value</dt><dd className="break-all font-mono text-xs" title={typeof selected.result==="number" ? String(selected.result) : undefined}>{typeof selected.result==="number" ? plainValue(selected.result) : dataText(selected.result)}</dd></dl>
            {selected.query && <div><div className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted">Source SQL</div><pre className="overflow-x-auto whitespace-pre-wrap break-all rounded-xl bg-paper p-3 font-mono text-xs leading-relaxed">{selected.query}</pre></div>}
            <div><div className="mb-2 text-xs font-semibold uppercase tracking-wider text-muted">Tool arguments</div><pre className="overflow-x-auto whitespace-pre-wrap rounded-xl bg-paper p-3 font-mono text-xs">{JSON.stringify(selected.params ?? {}, null, 2)}</pre></div>
          </div>
        </div>}
      </div>
    </aside>
  </div>
}

// The test login can switch between Analyst (P1, CA), Insights Manager (P2, FV), Leadership (P3, BM),
// Marketer (P4, FV) and Forecasting Manager (FM). Insights Manager and Marketer see approved Forecast reports.
// The page reloads after a switch: which app and which Forecast view to show are decided once, from /api/me.
const VIEW_CHOICES: readonly (readonly [ViewAs, string])[] = [["analyst", "Analyst"], ["insights", "Insights Manager"], ["leadership", "Leadership"], ["marketer", "Marketer"], ["forecasting", "Forecasting Manager"]]
function ViewAsSwitch({me}: {me: Me}) {
  const [busy,setBusy] = useState(false)
  const change = async (view: string) => {
    const next = VIEW_CHOICES.find(([v]) => v === view)
    if (busy || !next || next[0] === me.view_as) return
    setBusy(true)
    try { await setViewAs(next[0]); window.location.reload() }
    catch (e) { toast.error(message(e), {duration: Infinity}); setBusy(false) }  // an error stays until it is dismissed
  }
  return <>
    <DropdownMenuSeparator/>
    <DropdownMenuLabel className="text-[11px] font-semibold uppercase tracking-[0.05em] text-muted">Test view</DropdownMenuLabel>
    <DropdownMenuRadioGroup value={me.view_as ?? "analyst"} onValueChange={v=>void change(v)}>
      {VIEW_CHOICES.map(([v, text]) => <DropdownMenuRadioItem key={v} value={v} disabled={busy}>{text}</DropdownMenuRadioItem>)}
    </DropdownMenuRadioGroup>
  </>
}

// The avatar's colour, down the rainbow by seniority (Michael, 2026-11-27): 1 Brand Director, 2 Brand Manager, 3 Insights
// Manager, 4 Marketer, 5 Commercial Analyst (either lane), 6 the test login; 0 no role. Someone in two lanes takes the
// more senior. The roles are the API's (roles.json).
const SENIORITY = [["briefing-director"], ["forecast-manager", "forecast-forecasting"], ["briefing-insights"], ["briefing-marketer"], ["briefing-analyst", "forecast-analyst"]]
function seniority(me: Me): number {
  if (me.tester) return 6
  const held = (["briefing", "forecast"] as const).flatMap(l => me.lanes[l] ? [me.lanes[l]!.role] : [])
  const at = SENIORITY.findIndex(roles => roles.some(r => held.includes(r)))
  return at < 0 ? 0 : at + 1
}

function AccountMenu({me}: {me: Me}) {
  const {openSurvey, openSuggest, signOut, surveyDone} = useFeedbackActions()
  const name = me.name.trim() || "Account"  // the button shows the name only (at phone width too, truncated); the open menu adds the username and each lane's role
  // Each lane's role, named by its lane so two analysts never read the same ("Briefing · Commercial Analyst"). The labels are the API's.
  const roles = (["briefing","forecast"] as const).flatMap(l=>me.lanes[l] ? [`${l==="briefing" ? "Briefing" : "Forecast"} · ${me.lanes[l]!.label}`] : [])
  return <DropdownMenu>
    <DropdownMenuTrigger aria-label={`Account: ${name}`} className="flex items-center gap-2 rounded-lg py-1 pl-1 pr-2 text-sm text-ink transition hover:bg-paper">
      <Avatar name={name} rank={seniority(me)}/><span className="max-w-[7rem] truncate sm:max-w-[240px]">{name}</span>
      <svg viewBox="0 0 24 24" className="h-4 w-4 shrink-0 text-muted" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>
    </DropdownMenuTrigger>
    <DropdownMenuContent align="end" className="w-72">
      <DropdownMenuLabel className="flex items-start gap-3"><Avatar name={name} rank={seniority(me)} size="md"/><span className="min-w-0 flex-1"><span className="block truncate text-sm font-medium">{name}{me.username && <span className="font-normal text-muted"> · {me.username}</span>}</span>
        {roles.map(r=><span key={r} className="block truncate text-xs font-normal text-muted">{r}</span>)}
        <span className="block text-xs font-normal text-muted">{me.auth_mode==="dev" ? "Development sign-in" : "Signed in"}</span></span></DropdownMenuLabel>
      {me.tester && <ViewAsSwitch me={me}/>}
      <DropdownMenuSeparator/>
      <DropdownMenuItem onSelect={openSuggest}>Suggest an improvement</DropdownMenuItem>
      <DropdownMenuItem onSelect={openSurvey}><span className="flex-1">Platform questionnaire</span><span className="text-[11px] text-muted">{surveyDone ? "Update" : "1 min"}</span></DropdownMenuItem>
      <DropdownMenuItem onSelect={signOut}>Sign out</DropdownMenuItem>
    </DropdownMenuContent>
  </DropdownMenu>
}

// Data classification of a tab or view (core-009), from classification.json. A quiet marking, not a warning (Michael,
// 2026-11-27: the bare upper-case word read as shouting): the level in sentence case in a hairline chip, no icon or
// meter (2026-12-02: they were overbearing); hover gives the level, its rank and its meaning. Only Sensitive, the
// highest level, takes a colour. No enforcement here.
let classificationCache: Promise<Classification | null> | null = null
function useClassification(): Classification | null {
  const [c,setC] = useState<Classification | null>(null)
  useEffect(()=>{
    classificationCache ??= getClassification().catch(()=>null)
    let live = true
    void classificationCache.then(v=>{ if (live) setC(v) })
    return ()=>{ live = false }
  },[])
  return c
}
// One label per screen: a page's own label (the header row of a tab) steps aside while an artifact on the page (a brief,
// a leadership preview, a Forecast result, the How it works panel) shows its own. Artifact labels count themselves here.
let artifactLabels = 0
const artifactListeners = new Set<()=>void>()
const subscribeArtifacts = (fn: ()=>void) => { artifactListeners.add(fn); return ()=>{ artifactListeners.delete(fn) } }
const artifactCount = () => artifactLabels
function ClassLabel({tab, header=false}: {tab: string, header?: boolean}) {
  const c = useClassification()
  const others = useSyncExternalStore(subscribeArtifacts, artifactCount, artifactCount)
  const id = c?.tabs[tab]
  const level = c?.levels.find(l=>l.id===id)
  const shown = !!level && !header
  useEffect(()=>{
    if (!shown) return
    artifactLabels++; artifactListeners.forEach(fn=>fn())
    return ()=>{ artifactLabels--; artifactListeners.forEach(fn=>fn()) }
  },[shown])
  if (!level || (header && others > 0)) return null
  const rank = c!.levels.indexOf(level), steps = c!.levels.length
  return <span data-tip={`Data classification: ${level.label}, level ${rank + 1} of ${steps}. ${level.description}`}
    className={`inline-flex shrink-0 items-center whitespace-nowrap rounded-full border px-2 py-[3px] font-sans text-[11px] leading-none ${level.id === "sensitive" ? "border-neg/40 text-neg" : "border-rule text-muted"}`}>
    <span className="sr-only">Data classification: </span>{level.label}<span className="sr-only">, level {rank + 1} of {steps}</span>
  </span>
}

function formatNumber(value: number | null | undefined): string {
  return value === null || value === undefined ? "—" : value.toLocaleString("en-US", { maximumFractionDigits: 1 })
}

function forecastReviewLabel(status: string): string {
  if (status === "not_submitted") return "Draft — not submitted"
  if (status === "pending_review") return "Awaiting Brand Manager approval"
  if (status === "approved") return "Approved"
  if (status === "returned") return "Returned — revise and resubmit"
  if (status === "rejected") return "Not approved"
  return status.replace(/_/g, " ")
}

// A Forecast report goes to the Brand Manager, the Forecasting Manager, or both, and each decides on their own (fcst-002
// FR-024): the status line names who it waits for and who has approved.
const REVIEWER_LABEL: Record<Reviewer, string> = { BM: "Brand Manager", FM: "Forecasting Manager" }
const REVIEWER_ROLE: Record<Reviewer, string> = { BM: "Acts on the commercial side: the drivers, the response, who checks what.",
  FM: "Owns the forecast: the miss against the locked version, the assumptions, Finance." }
const REVIEWERS: Reviewer[] = ["BM", "FM"]
const theReviewers = (ps: Reviewer[]) => ps.map(p => `the ${REVIEWER_LABEL[p]}`).join(" and ")
function reportReviewLabel(status: string, recipients?: Recipient[]): string {
  const rs = recipients ?? [], who = (f: (r: Recipient) => boolean) => rs.filter(f).map(r => r.persona)
  if (status === "pending_review" && rs.length) {
    const approved = who(r => r.decision === "approved")
    return `Awaiting ${theReviewers(who(r => !r.decision))}${approved.length ? ` · approved by ${theReviewers(approved)}` : ""}`
  }
  if (status === "approved" && rs.length) return `Approved by ${theReviewers(rs.map(r => r.persona))}`
  if (status === "returned" || status === "rejected") {
    const by = who(r => r.decision === status)
    if (by.length) return `${status === "returned" ? "Returned" : "Not approved"} by ${theReviewers(by)}${status === "returned" ? " — revise and resubmit" : ""}`
  }
  return forecastReviewLabel(status)
}

// A status tag: a word in an outline (with a check mark when it means approved), never a filled coloured pill.
const TAG = "inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-xs font-medium"
// A note that something was withheld or unresolved: plain words with a small warning icon, no pill and no fill
const Flag = ({children, className = ""}: {children: ReactNode, className?: string}) => <p className={`flex items-center gap-1.5 text-xs font-medium text-ink ${className}`}><Icon name="warning" className="h-3.5 w-3.5 shrink-0 text-amber"/>{children}</p>

// A brief with a Low-confidence story (`abstained`: code confirmed no driver for it) names that story and jumps to it,
// instead of a bare "Unresolved findings" the reader cannot place (Michael, 2026-12-02).
type StorySection = {number: string, title: string, card?: {confidence: string} | null}
function LowConfidence({briefId, sections}: {briefId: string, sections?: StorySection[] | null}) {
  const low = (sections ?? []).filter(s => s.card?.confidence === "Low")
  if (!low.length) return <Flag>A story has low confidence</Flag>
  const jump = (n: string) => { const h = document.getElementById(`memo-${briefId}-${n}`); if (!h) return
    h.scrollIntoView({behavior: motionReduced() ? "auto" : "smooth", block: "start"}); h.setAttribute("tabindex", "-1"); h.focus({preventScroll: true}) }
  return <Flag>Low confidence:{low.map((s, i) => <span key={s.number}>{i ? "," : ""}{" "}<button type="button" onClick={() => jump(s.number)}
    className="font-medium text-primaryink underline decoration-dotted underline-offset-2 hover:decoration-solid">{s.title}</button></span>)}</Flag>
}

function ForecastReport({run}: {run: ForecastRun}) {
  const report = run.report
  return <div className="space-y-4 pa-sequence">
    <article className="pa-panel rounded-xl border border-rule bg-sheet p-6">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 text-xs text-muted">
        <span>{forecastReviewLabel(run.review_status)}{report.investigator_mode ? ` · ${report.investigator_mode === "ollama" ? "Agent (local model)" : "Scripted"}` : ""} · written report coming soon</span>
        <ClassLabel tab={`forecast.view.${run.view}`}/>
      </div>
      {report.abstained && <Flag className="mt-3">Attribution paused</Flag>}
      <h2 className="mt-3 text-2xl">{report.headline}</h2>
      <p className="mt-1.5 text-sm text-muted">{labelTerritory(report.territory_id)} · week ending {labelWeek(report.week_ending)} · {report.window_weeks}-week window</p>
      <dl className="mt-5 grid grid-cols-3 divide-x divide-rule border-y border-rule">{[["Forecast",report.forecast_trx],["Actual",report.actual_trx],["Variance",report.variance_trx]].map(([label,value],i)=><div key={String(label)} className="px-4 py-3 first:pl-0"><dt className="text-xs text-muted">{label} TRx</dt><dd className="mt-0.5 font-display text-2xl font-bold tabular-nums"><RollIn key={formatNumber(value as number | null)} text={formatNumber(value as number | null)}/></dd></div>)}</dl>
      {report.variance_pct !== null && report.variance_pct !== undefined && <p className="mt-3 text-sm text-muted tabular-nums">Variance {(report.variance_pct * 100).toFixed(1)}% · residual {formatNumber(report.residual_trx)} TRx · verification {report.verification?.verdict ?? "—"}</p>}
    </article>
    <InView as="section" className="pa-panel rounded-xl border border-rule bg-sheet p-6"><h3 className="text-lg font-bold leading-[1.6]"><span className="pa-mark">Drivers</span></h3>{report.drivers.length ? <ul className="mt-2 divide-y divide-rule">{report.drivers.map(d=><li key={d.driver} className="flex flex-wrap items-baseline justify-between gap-2 py-2.5 text-sm"><span className="capitalize">{d.driver}</span><span className="tabular-nums text-muted"><span className="text-ink"><RollIn key={formatNumber(d.impact_trx)} text={formatNumber(d.impact_trx)}/> TRx</span> · {d.confidence}</span></li>)}</ul> : <p className="mt-2 text-sm text-muted">No driver attribution is shown because the data-quality gate paused this run.</p>}</InView>
    {!!report.caveats.length && <Notice tone="warn" title="Caveats" className="p-6"><ul className="mt-2 list-disc space-y-1 pl-5">{report.caveats.map(c=><li key={c}>{c}</li>)}</ul></Notice>}
    {!!report.what_to_check.length && <section className="pa-panel rounded-xl border border-rule bg-sheet p-6"><h3 className="text-lg font-bold leading-[1.6]"><span className="pa-mark">What to check next</span></h3><ul className="mt-2 divide-y divide-rule">{report.what_to_check.map(c=><li key={c.question} className="py-3 text-sm"><p className="font-medium">{c.question}</p><p className="mt-1 text-muted">{c.why}</p><p className="mt-1 text-xs text-muted">Owner: <span className="text-ink">{c.owner}</span></p></li>)}</ul></section>}
    {run.view === "analyst" && run.stages && <section className="pa-panel rounded-xl border border-rule bg-sheet p-6"><h3 className="text-lg font-bold leading-[1.6]"><span className="pa-mark">How this explanation was made</span></h3><ol className="mt-2 divide-y divide-rule">{run.stages.map(s=><li key={s.stage} className="flex items-baseline justify-between gap-3 py-2 text-sm"><span><span className="mr-2 tabular-nums text-muted">{s.stage}</span>{s.name}</span><span className="text-xs text-muted">{s.status}</span></li>)}</ol></section>}
  </div>
}


// A question run (fcst-001): the answer is code-written sections; the analyst also sees how the agent decided.
// Seconds since `since` (an ISO time or a mount time), ticking every second while `on`.
function useElapsed(on: boolean, since?: string | null): number {
  const [start] = useState(() => Date.now())
  const [, tick] = useState(0)
  useEffect(()=>{ if (!on) return; const t = setInterval(()=>tick(x=>x + 1), 1000); return ()=>clearInterval(t) }, [on])
  const from = since ? Date.parse(since) : start
  return Math.max(0, Math.round((Date.now() - (Number.isNaN(from) ? start : from)) / 1000))
}

// The investigation's steps, as a checklist: each step once, running or done with its time.
function StepList({progress}: {progress: { tool: string; args: Record<string, unknown>; result: string }[]}) {
  const steps: { name: string; how: string; done?: string }[] = []
  for (const p of progress) {
    if (p.tool !== "step") continue
    const name = String(p.args.step ?? "")
    const cur = steps.find(x=>x.name === name)
    if (p.result.startsWith("done")) { if (cur) cur.done = p.result.replace("done in ", "") } else if (!cur) steps.push({name, how: p.result})
  }
  const tools = progress.filter(p=>p.tool !== "step")
  return <ol className="space-y-1.5 text-sm">{steps.map(x=><li key={x.name} className="flex items-baseline justify-between gap-3"><span className={x.done ? "text-muted" : "text-ink"}>{x.done ? "✓ " : "… "}{x.name}<span className="ml-2 text-xs text-muted">{x.how}</span></span><span className="text-xs tabular-nums text-muted">{x.done ?? "running"}</span></li>)}
    {!!tools.length && <li className="text-xs text-muted">{tools.length} investigator tool call{tools.length === 1 ? "" : "s"}</li>}</ol>
}

type Kpis = { forecast: number; actual: number; miss: number; miss_pct?: number; scope: string; evidence?: Partial<Record<"forecast" | "actual" | "miss", string>> }
function KpiBoxes({k, open}: {k: Kpis, open?: (evidenceId: string) => void}) {
  return <InView className="my-2"><dl className="grid grid-cols-3 divide-x divide-rule border-y border-rule">{([["Forecast", k.forecast, "forecast"], ["Actual", k.actual, "actual"], ["Miss", k.miss, "miss"]] as const).map(([label, value, box])=>{ const eid = open && k.evidence?.[box]; return <div key={label} className="px-4 py-3 first:pl-0"><dt className="text-xs text-muted">{label} TRx</dt><dd className="mt-0.5 font-display text-2xl font-bold tabular-nums">{eid ? <ClaimLink value={formatNumber(value)} evidenceId={eid} onOpen={open!}/> : <RollIn key={formatNumber(value)} text={formatNumber(value)}/>}</dd></div> })}</dl>
    <p className="mt-1.5 text-xs text-muted">{k.scope}{k.miss_pct !== undefined ? ` · ${Math.abs(k.miss_pct).toFixed(1)}% ${k.miss < 0 ? "below" : "above"} forecast` : ""}</p></InView>
}

function SectionText({text, charts, kpis, passages, marks}: {text: string, charts?: Record<string, ChartSpec>, kpis?: Record<string, Kpis>, passages?: Record<string, { title: string; text: string; numbers?: PlacedNumber[] }>, marks?: NumberMarks}) {
  const out: ReactNode[] = []
  let items: [number, number][] = []  // list items as [start, end) in `text`, so their numbers keep their citations
  const flush = () => { if (items.length) { out.push(<ul key={`u${out.length}`} className="list-disc space-y-1 pl-5">{items.map(([a,b],i)=><li key={i}>{citedSlice(text, marks, a, b)}</li>)}</ul>); items = [] } }
  let at = 0
  text.split("\n").forEach((line, i) => {
    const start = at
    at += line.length + 1
    // The investigation's own verified passage, inserted by code: shown as a quoted block with its heading.
    const passage = /^\s*\[\[block (F\d+) ([a-z_]+)\]\]\s*$/.exec(line)
    if (passage) { flush(); const p = passages?.[`${passage[1]} ${passage[2]}`]; if (p) out.push(<div key={`b${i}`} className="border-l-2 border-rule pl-4"><p className="text-xs font-medium uppercase tracking-[0.06em] text-muted">{p.title}</p><SectionText text={p.text} marks={marks && {...marks, numbers: p.numbers}}/></div>); return }
    const boxes = /^\s*\[\[kpis (F\d+)\]\]\s*$/.exec(line)
    if (boxes) { flush(); const k = kpis?.[boxes[1]]; if (k) out.push(<KpiBoxes key={`k${i}`} k={k} open={marks?.open && (id=>marks.open!(id, boxes[1]))}/>); return }
    const marker = /^\s*\[\[chart (F\d+) ([a-z]+)\]\]\s*$/.exec(line)
    if (marker) { flush(); const spec = charts?.[`${marker[1]} ${marker[2]}`]; if (spec) out.push(<ForecastChart key={`c${i}`} spec={spec}/>); return }
    if (line.startsWith("- ")) items.push([start + 2, start + line.length]); else { flush(); if (line.trim()) out.push(<p key={`p${i}`}>{citedSlice(text, marks, start, start + line.length)}</p>) } })
  flush()
  return <div className="mt-2 space-y-3 text-sm leading-relaxed">{out}</div>
}

// No model or vendor name on screen (UAT review 2026-11-27, C-12): the analyst sees who investigated, not which model
const ENGINE_LABEL = (mode?: string) => !mode ? "" : mode === "rules" ? "Rules investigation" : mode === "code" ? "Code only" : mode.startsWith("agent") ? (/rules fallback/.test(mode) ? "Model investigation · rules fallback" : "Model investigation") : mode
const CONF_TONE: Record<string, string> = { high: "text-ink", medium: "text-ink", low: "text-amber", inconclusive: "text-amber" }


// ---- Reports (fcst-002): the report on the left, the findings to pin on the right ---------------------------------
let pendingReport: string | null = null  // a report just created or opened from a run, shown when the Reports tab mounts
let pendingRun: string | null = null     // a run to open when the workbench mounts (from a report's "back to the question")

const KIND_LABEL: Record<string, string> = { run: "investigation", rerun: "rerun", weekly: "week by week", explain: "explanation", chart: "chart", drill: "where the gap sits" }

function ReportEditor({id, analyst, canPreview, onBack, onOpenRun}: {id: string, analyst: boolean, canPreview: boolean, onBack: () => void, onOpenRun: (runId: string) => void}) {
  const news = useApprovedNews()
  const [r,setR] = useState<ReportView | null>(null)
  const [runs,setRuns] = useState<ForecastSummary[]>([])
  const [addRun,setAddRun] = useState("")
  const [instruction,setInstruction] = useState("")
  const [note,setNote] = useState("")
  const [sendTo,setSendTo] = useState<Reviewer[] | null>(null)  // null: the suggestion (or, on a resubmission, the same reviewers)
  const [preview,setPreview] = useState(false)
  const [flags,setFlags] = useState<Record<string, {value: string, note: string}>>({})  // a reviewer's flagged numbers
  const [source,setSource] = useState<{from: EvidenceSource, id: string} | null>(null)  // the analyst's open evidence
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState<string | null>(null)
  const autoDrafted = useRef<string | null>(null)
  const act = async (f: () => Promise<ReportView | void>) => { setBusy(true); setError(null); try { const v = await f(); if (v) setR(v) } catch(e) { setError(message(e)) } finally { setBusy(false) } }
  const editable = analyst && !preview && !!r && (r.review_status === "not_submitted" || r.review_status === "returned")
  const drafting = r?.job?.status === "drafting"
  const draftSecs = useElapsed(drafting, r?.job?.started_at)
  useEffect(()=>{ void act(()=>openReport(id, preview)) }, [id, preview])
  useEffect(()=>{ if (!editable) return; listForecasts().then(rs=>setRuns(rs.filter(x=>x.job_status === "done" && x.question))).catch(()=>{}) }, [editable])
  useEffect(()=>{ if (!drafting) return; const t = setInterval(()=>{ openReport(id).then(setR).catch(()=>{}) }, 2000); return ()=>clearInterval(t) }, [drafting, id])
  // The report follows its pins: when they changed, it redrafts by itself (once per change).
  useEffect(()=>{ if (!r || !editable || drafting || !r.stale) return; const key = `${r.version}:${(r.findings ?? []).map(f=>f.id).join(",")}`; if (autoDrafted.current === key) return; autoDrafted.current = key; void act(()=>draftReport(id)) }, [r?.stale, r?.version, drafting, editable])
  if (!r) return <div className="space-y-3"><button className="flex items-center gap-1.5 text-sm text-primaryink hover:underline" onClick={onBack}><Icon name="back" className="h-4 w-4"/>All reports</button>{error ? <Notice tone="error" role="alert">{error}</Notice> : <ListSkeleton/>}</div>
  const sendTo_: Reviewer[] = sendTo ?? (r.review_status === "returned" && r.recipients?.length ? r.recipients.map(x=>x.persona) : r.suggested?.recipients ?? ["BM"])
  // Numbers (fcst-002 FR-027): the analyst opens each one's evidence and sees the numbers a reviewer flagged on this
  // version; a reviewer deciding on it picks numbers to flag. A leader's view carries positions only, no evidence.
  const placed = [...r.sections.flatMap(x=>x.numbers ?? []), ...Object.values(r.blocks ?? {}).flatMap(b=>b.numbers ?? [])]
  const reviewFlags = (r.recipients ?? []).flatMap(x=>(x.flags ?? []).map(f=>({...f, by: x.label, current: x.flagged_version === r.version})))
  const openSource = (id: string, fid?: string) => { const t = fid ? r.traces?.[fid] : undefined; if (t) setSource({id, from: {evidence: t.evidence, data_version: t.data_version ?? null,
    claims: placed.filter(n=>n.finding === fid && n.evidence_id).map(n=>({value: n.value, evidence_id: n.evidence_id!}))}}) }
  const marks: NumberMarks | undefined = analyst && !preview
    ? {open: openSource, flagged: Object.fromEntries(reviewFlags.filter(f=>f.current).map(f=>[f.key, `${f.by}${f.note ? `: ${f.note}` : ""}`]))}
    : !analyst && r.awaits_you ? {pick: {chosen: flags, toggle: n=>setFlags(cur=>{ const next = {...cur}; if (n.key! in next) delete next[n.key!]; else next[n.key!] = {value: n.value, note: ""}; return next })}} : undefined
  const flagList: NumberFlag[] = Object.entries(flags).map(([key, f])=>({key, value: f.value, note: f.note.trim() || null}))
  const unpin = async (runId: string, fid?: string) => { if (!fid) return; setBusy(true); setError(null); try { await unpinFollowup(runId, fid); setR(await openReport(id)) } catch(e) { setError(message(e)) } finally { setBusy(false) } }
  const reportPane = <div className="min-w-0 space-y-4">
    <article className="pa-panel rounded-xl border border-rule bg-sheet p-6">
      <div className="flex flex-wrap items-baseline justify-between gap-2 text-xs text-muted"><span>{reportReviewLabel(r.review_status, r.recipients)}{r.version ? ` · version ${r.version}` : ""}{r.author ? ` · ${r.author === "model" ? "drafted by the model" : r.author === "code" ? "assembled by code" : "edited"}` : ""}</span><ClassLabel tab={analyst && !preview ? "forecast.view.analyst" : "forecast.view.leadership"}/></div>
      <h2 className="mt-2 text-2xl">{r.title}</h2>
      {!!r.sources.length && <p className="mt-1 text-xs text-muted">From: {r.sources.map(s=>s.scope).join(" · ")}</p>}
      {r.review_note && <Notice tone="warn" title="Review note" className="mt-3">{r.review_note}</Notice>}
      {analyst && !preview && !!reviewFlags.length && <Notice tone="warn" title="Numbers flagged as wrong" className="mt-3"><ul className="mt-1 space-y-1">{reviewFlags.map(f=><li key={f.by + f.key}><span className="font-mono">{f.value}</span> · {f.by}{f.note ? `: ${f.note}` : ""}{f.current ? "" : " (on an earlier version)"}</li>)}</ul>{reviewFlags.some(f=>f.current) && <p className="mt-1 text-xs">Each flagged number is marked in the report; open it to see the query behind it.</p>}</Notice>}
    </article>
    {drafting && <div role="status" className="rounded-xl border border-rule bg-paper px-5 py-4 text-sm text-ink">{r.job?.step ?? "Drafting"}<span aria-hidden="true"> · {draftSecs} s</span>. Code places every figure, table and chart and checks each paragraph before it appears.{r.model?.startsWith("ollama:") ? " A local model takes a minute or two." : ""}</div>}
    {r.job?.status === "failed" && r.job.message && <Notice tone="error" role="alert">{r.job.message} The last good version is kept.</Notice>}
    {!r.sections.length && !drafting && <p className="text-sm text-muted">No draft yet.</p>}
    {r.sections.map((sec,i)=><section key={i} className="pa-panel rounded-xl border border-rule bg-sheet p-6">{sec.title && <h3 className="text-lg font-bold leading-[1.6]"><span className="pa-mark">{sec.title}</span></h3>}<SectionText text={sec.text} charts={r.charts} kpis={r.kpis} passages={r.blocks} marks={marks && {...marks, numbers: sec.numbers}}/></section>)}
    {editable && <section className={`${PANEL} space-y-3 p-5`}>
      {/* Without a language model (the hosted site, by choice until the design is set) the report is code's draft: say
          how to change it instead of showing a revision box that cannot be used */}
      {r.model ? <form onSubmit={e=>{ e.preventDefault(); const t = instruction.trim(); if (t) void act(async()=>{ const v = await draftReport(id, t); setInstruction(""); return v }) }} className="flex flex-col gap-2 sm:flex-row">
        <input value={instruction} onChange={e=>setInstruction(e.target.value)} maxLength={500} disabled={busy || drafting} placeholder="Ask for a revision, e.g. shorter, lead with the Southeast, put the chart first" className={`${FIELD} flex-1`}/>
        <button type="submit" disabled={busy || drafting || !instruction.trim()} className={BTN2}>Revise</button>
      </form> : <p className="text-sm text-muted">Code drafts this report from what is pinned. To change what it covers, pin or unpin findings on the question; the report redrafts itself.</p>}
      {!!r.versions?.length && <details><summary className="cursor-pointer text-xs text-muted">Versions ({r.versions.length})</summary><ol className="mt-2 space-y-1 text-xs">{[...r.versions].reverse().map(v=><li key={v.n} className="flex flex-wrap items-baseline justify-between gap-2"><span><span className="tabular-nums">{v.n}</span> · {v.author} · {v.instruction ?? "first draft"}</span>{v.n !== r.version && <button type="button" disabled={busy || drafting} onClick={()=>void act(()=>restoreReportVersion(id, v.n))} className="text-primaryink hover:underline">Restore</button>}</li>)}</ol></details>}
      <fieldset disabled={busy || drafting} className="border-t border-rule pt-4">
        <legend className="text-sm font-semibold">Send for review</legend>
        <p className="mt-0.5 text-xs text-muted">Each reviewer approves, returns or rejects on their own; the report is approved once every one of them approves.</p>
        <div className="mt-2 grid gap-2 sm:grid-cols-2">{REVIEWERS.map(p=><label key={p} className="flex cursor-pointer items-start gap-2.5 rounded-lg border border-rule p-3 text-sm"><input type="checkbox" checked={sendTo_.includes(p)} onChange={e=>setSendTo(REVIEWERS.filter(x=>x === p ? e.target.checked : sendTo_.includes(x)))} className="mt-1 h-4 w-4"/><span><span className="block font-medium">{REVIEWER_LABEL[p]}</span><span className="block text-xs text-muted">{r.suggested?.reasons[p] ? `Suggested: ${r.suggested.reasons[p]}.` : REVIEWER_ROLE[p]}</span></span></label>)}</div>
        <div className="mt-3 flex justify-end"><button type="button" disabled={busy || drafting || !r.version || !!r.stale || !sendTo_.length} onClick={()=>void act(()=>submitReport(id, sendTo_))} className={BTN}>{sendTo_.length ? `Submit to ${theReviewers(sendTo_)}` : "Choose who reviews it"}</button></div>
      </fieldset>
    </section>}
    {!analyst && r.review_status === "pending_review" && !r.awaits_you && <p className="text-sm text-muted">You have decided on this version. {reportReviewLabel(r.review_status, r.recipients)}.</p>}
    {!analyst && r.awaits_you && <section className={`${PANEL} p-5`}>
      <p className="text-xs text-muted">{placed.length ? "To flag a number as wrong, click it in the report. The analyst sees each flag on that number, with its source." : ""}</p>
      {!!flagList.length && <div className="mt-2 space-y-2"><p className="text-sm font-semibold">Flagged numbers ({flagList.length})</p>
        {Object.entries(flags).map(([key, f])=><div key={key} className="flex flex-col gap-2 rounded-lg border border-rule p-3 sm:flex-row sm:items-center">
          <span className="w-24 shrink-0 font-mono text-sm">{f.value}</span>
          <input value={f.note} maxLength={300} onChange={e=>setFlags(cur=>({...cur, [key]: {...cur[key], note: e.target.value}}))} placeholder="Why it looks wrong (optional)" aria-label={`Note on ${f.value}`} className={`${FIELD} flex-1`}/>
          <button type="button" onClick={()=>setFlags(cur=>{ const next = {...cur}; delete next[key]; return next })} className="text-xs text-muted hover:text-ink">Remove</button>
        </div>)}</div>}
      <label className={`${LABEL} mt-3`}>Review note (needed to return or reject)<textarea value={note} onChange={e=>setNote(e.target.value)} className={`${FIELD} mt-0.5`} rows={3}/></label>
      <div className="mt-4 flex flex-wrap items-center justify-end gap-2">
        {!!flagList.length && <span className="text-xs text-muted">Flagged numbers go with a return or a rejection.</span>}
        <button disabled={busy || !note.trim()} onClick={()=>void act(async()=>{ const v = await reviewReport(id, "rejected", note, flagList); setFlags({}); return v })} className={BTN2}>Reject</button>
        <button disabled={busy || !note.trim()} onClick={()=>void act(async()=>{ const v = await reviewReport(id, "returned", note, flagList); setFlags({}); return v })} className={BTN2}>Return</button>
        <button disabled={busy || !!flagList.length} onClick={()=>void act(async()=>{ const v = await reviewReport(id, "approved", note); news.markOwn("forecast", v.reviewed_at); return v })} className={BTN}>Approve</button>
      </div>
    </section>}
    {source && createPortal(<EvidenceDrawer result={source.from} selectedId={source.id} onClose={()=>setSource(null)}/>, document.body)}
  </div>
  const sourceIds = (r.runs ?? []).map(x=>x.run_id)
  const contentsPane = <aside className="min-w-0 space-y-4 lg:sticky lg:top-4 lg:self-start">
    <section className={`${PANEL} p-5`}>
      <h3 className="text-sm font-semibold">Report contents</h3>
      <p className="mt-1 text-xs text-muted">Everything pinned on the question pages. The report is drafted from all of it and updates when the pins change.</p>
      {(r.runs ?? []).map(run=><div key={run.run_id} className="mt-4">
        <div className="flex items-baseline justify-between gap-2"><p className="min-w-0 text-xs font-medium text-muted">{run.question}</p>
          <span className="flex shrink-0 gap-3 text-xs"><button type="button" onClick={()=>onOpenRun(run.run_id)} className="text-primaryink hover:underline">Pin more</button>{run.run_id !== sourceIds[0] && <button type="button" disabled={busy || drafting} onClick={()=>void act(()=>removeReportRun(id, run.run_id))} className="text-muted hover:text-ink">Remove</button>}</span></div>
        <ul className="mt-1 divide-y divide-rule text-sm">{(r.findings ?? []).filter(f=>f.source.run_id === run.run_id).map(f=><li key={f.id} className="flex items-baseline justify-between gap-3 py-2"><span className="min-w-0"><span className="mr-2 text-xs text-muted">{f.id}</span>{f.kind === "run" ? "The investigation" : f.question ?? f.title}<span className="block text-xs text-muted">{KIND_LABEL[f.kind] ?? f.kind} · {f.scope}</span></span>{f.kind !== "run" && editable && <button type="button" disabled={busy || drafting} onClick={()=>void unpin(f.source.run_id, f.source.followup_id)} className="shrink-0 text-xs text-muted hover:text-ink">Unpin</button>}</li>)}</ul>
      </div>)}
      {editable && runs.filter(x=>!sourceIds.includes(x.forecast_run_id)).length > 0 && <div className="mt-5 flex flex-col gap-2 border-t border-rule pt-4 sm:flex-row">
        <select value={addRun} onChange={e=>setAddRun(e.target.value)} disabled={busy} className={`${FIELD} flex-1`}><option value="">Add another question's pinned content…</option>{runs.filter(x=>!sourceIds.includes(x.forecast_run_id)).map(x=><option key={x.forecast_run_id} value={x.forecast_run_id}>{x.question}</option>)}</select>
        <button type="button" disabled={busy || !addRun} onClick={()=>void act(async()=>{ const v = await addReportRun(id, addRun); setAddRun(""); return v })} className={BTN2}>Add</button>
      </div>}
    </section>
  </aside>
  return <div className="space-y-4">
    <div className="flex flex-wrap items-center justify-between gap-3"><button disabled={busy} className="flex items-center gap-1.5 text-sm text-primaryink hover:underline" onClick={onBack}><Icon name="back" className="h-4 w-4"/>All reports</button>{canPreview && <ViewToggle value={preview ? "leadership" : "analyst"} busy={busy} onChange={v=>setPreview(v === "leadership")}/>}</div>
    {error && <Notice tone="error" role="alert">{error}</Notice>}
    {/* Contents left, report right (like source and preview); on a phone the report comes first. */}
    {editable ? <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.6fr)]"><div className="order-2 min-w-0 lg:order-1">{contentsPane}</div><div className="order-1 min-w-0 lg:order-2">{reportPane}</div></div> : reportPane}
  </div>
}

// Your reports (Michael, 2026-11-27), laid out as the Weekly briefing's Your briefings: approved (what leadership
// sees) on top, then what needs you, then what is with the other side of the review; rejected items fold away. Both
// things a reviewer sees are here: reports, and older form runs (each row says which). The analyst's "needs you" is
// what came back and drafts; a reviewer's (Brand Manager or Forecasting Manager) is what waits for their own decision.
function ForecastReports({me, onOpenRun, onEditing, onShowing}: {me: Me, onOpenRun: (runId: string) => void, onEditing?: (open: boolean) => void, onShowing?: (key: string | null) => void}) {
  const r = me.lanes.forecast
  const analyst = !!r?.actions.includes("run")
  const reviewer = !!r?.actions.includes("review")
  const viewer = !analyst && !reviewer
  const canPreview = analyst && !!r?.views.includes("leadership")
  const [open,setOpen] = useState<string | null>(()=>{ const p = pendingReport; pendingReport = null; return p })
  // Every report, loaded whenever the list is in view; approved ones carry their "New" mark (ApprovedNews).
  const all = useApprovedList<ReportSummary>("forecast", !open, listReports, x=>x.review_status === "approved" ? x.reviewed_at : null)
  const [runs,setRuns] = useState<ForecastSummary[] | null>(null)
  useEffect(()=>{
    if (open) return
    let live = true
    listForecasts().then(xs=>{ if (live) setRuns(xs.filter(x=>x.job_status !== "failed")) }).catch(()=>{ if (live) setRuns([]) })
    return ()=>{ live = false }
  }, [open, all.items])
  useEffect(()=>{ onEditing?.(!!open); onShowing?.(open ? `r${open}` : null) }, [open])  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(()=>()=>{ onEditing?.(false); onShowing?.(null) }, [])  // eslint-disable-line react-hooks/exhaustive-deps
  if (open) return <ReportEditor id={open} analyst={analyst} canPreview={canPreview} onBack={()=>pageChange(()=>setOpen(null))} onOpenRun={onOpenRun}/>
  const rows = all.items
  type Entry = {key: string, title: string, line: ReactNode, open: () => void}
  const report = (x: ReportSummary): Entry => ({key: `r${x.id}`, title: x.title, open: ()=>pageChange(()=>setOpen(x.id)),
    line: <>{x.review_status === "approved" && all.isNew(x) && <><span className="font-semibold text-primaryink">New</span> · </>}Report · {x.findings} pinned item{x.findings === 1 ? "" : "s"}{x.version ? ` · version ${x.version}` : ""} · {reportReviewLabel(x.review_status, x.recipients)}</>})
  const run = (x: ForecastSummary): Entry => ({key: `q${x.forecast_run_id}`, title: x.question ?? x.headline, open: ()=>onOpenRun(x.forecast_run_id),
    line: x.job_status === "running" ? "Question · investigating…" : <>Question · {labelTerritory(x.territory_id)} · miss {formatNumber(x.variance_trx)} TRx · {forecastReviewLabel(x.review_status)}</>})
  const of = (...states: string[]) => [...(rows ?? []).filter(x=>states.includes(x.review_status)).map(report), ...(runs ?? []).filter(x=>states.includes(x.review_status)).map(run)]
  // A leader's "needs you" is what waits for their own decision; a report they decided that still waits for the other
  // reviewer, or that went back to the analyst, is with others.
  const pending = (rows ?? []).filter(x=>x.review_status === "pending_review")
  const pendingRuns = (runs ?? []).filter(x=>x.review_status === "pending_review").map(run)
  const needs = analyst ? [...of("returned"), ...of("not_submitted")] : [...pending.filter(x=>x.awaits_you).map(report), ...pendingRuns]
  const other = analyst ? of("pending_review") : [...pending.filter(x=>!x.awaits_you).map(report), ...of("returned")]
  const rejected = of("rejected")
  const list = (xs: Entry[]) => <ul className={`${PANEL} pa-stagger mt-2 divide-y divide-rule`}>{xs.map(x=><li key={x.key}><button onClick={x.open} className="group flex w-full items-center justify-between gap-4 px-5 py-3.5 text-left transition-colors hover:bg-paper/60"><span className="min-w-0"><span className="block text-sm">{x.title}</span><span className="mt-0.5 block text-xs text-muted tabular-nums">{x.line}</span></span><Icon name="chevronRight" className="h-4 w-4 shrink-0 text-muted transition-transform duration-200 group-hover:translate-x-0.5 group-hover:text-primaryink"/></button></li>)}</ul>
  const part = (title: string, xs: Entry[], empty: string, note?: string) => <section><h3 className="text-sm font-semibold">{title}</h3>{note && <p className="mt-0.5 text-xs text-muted">{note}</p>}{rows === null || runs === null ? <div className="mt-2"><ListSkeleton/></div> : xs.length ? list(xs) : <p className="mt-2 text-sm text-muted">{empty}</p>}</section>
  return <div className="space-y-8">
    {all.error && <Notice tone="error" role="alert">{all.error}</Notice>}
    {analyst && <p className="text-sm text-muted">A report starts from a question: investigate it under New explanation, pin the follow-ups you want, then choose Create report. It is drafted from everything pinned and redrafts when the pins change; code checks every number before a reviewer sees it. You send it to the Brand Manager, the Forecasting Manager, or both.</p>}
    {part("Approved", of("approved"), "Nothing approved yet. Reports and questions appear here once every reviewer approves them.", "What leadership sees: reports and questions their reviewers approved.")}
    {!viewer && <>
      {part("Needs you", needs, analyst ? "Nothing needs you. A question you investigate or a report you create stays here until you submit it." : "Nothing is waiting for your review.")}
      {part(analyst ? "With the reviewers" : "With others", other, analyst ? "Nothing is waiting for approval." : "Nothing is waiting on the analyst or the other reviewer.")}
      {!!rejected.length && <details className={`${PANEL} p-5`}><summary className="cursor-pointer text-sm font-semibold">Rejected ({rejected.length})</summary>{list(rejected)}</details>}
    </>}
  </div>
}

// Suggestions fit the answer: no driver or control-territory chips when nothing was attributed (UAT review 2026-11-27, C-7)
function followupExamples(report: ForecastRun["report"]): string[] {
  const elsewhere = report.territory_id === "PACIFIC" ? "Same question for Southeast" : "Same question for Pacific"
  if (report.abstained) return ["Show it week by week", report.territory_id === "NATIONAL" ? elsewhere : "Same question nationally"]
  return [...(report.drivers.length ? ["Why was this driver accepted?"] : []), "Show it week by week", "Plot it by territory",
    "Split the gap by plan and specialty", ...(report.comparisons?.length ? ["Drop South Central from the controls and rerun"] : []), elsewhere]
}

const PINNABLE_OPS = new Set(["rerun", "weekly", "explain", "chart", "drill"])

function ForecastFollowups({run, onAsk, onOpen, onPin, onSource}: {run: ForecastRun, onAsk: (q: string) => Promise<void>, onOpen: (id: string) => void, onPin?: (followupId: string, pin: boolean) => Promise<void>, onSource?: (source: EvidenceSource, evidenceId: string) => void}) {
  const [text,setText] = useState("")
  const [sending,setSending] = useState(false)
  const send = async (q: string) => { if (q.trim().length < 3) return; setSending(true); try { await onAsk(q.trim()); setText("") } finally { setSending(false) } }
  const items = run.followups ?? []
  return <section className="pa-panel rounded-xl border border-rule bg-sheet p-6">
    <h3 className="text-sm font-semibold">Follow-up questions</h3>
    <p className="mt-1 text-xs text-muted">Ask about this answer: rerun it elsewhere, drop control territories, explain a decision, show it by week, plot it, or split an unexplained gap. Code computes every number. {run.report.abstained ? "This answer attributes nothing, so it has no report; a rerun on settled weeks can have one." : "The investigation above always goes into this question's report; pin the follow-ups you want in it too."}</p>
    {!!items.length && <ol className="mt-4 space-y-4">{items.map(f=><li key={f.id} className="text-sm">
      <p className="font-medium">{f.question}</p>
      {f.status === "running" ? <p className="mt-1 text-muted">Working…</p> : <div className="mt-1 rounded-lg bg-paper px-3 py-2">{f.chart && f.op === "chart" ? <ForecastChart spec={f.chart}/> : <><SectionText text={f.answer ?? ""} marks={onSource && f.evidence?.length ? {numbers: placedFromCites(f.cites, f.claims), open: id=>onSource({claims: f.claims ?? [], evidence: f.evidence ?? [], data_version: run.report.data_version ?? null}, id)} : undefined}/>{f.chart && <div className="mt-2"><ForecastChart spec={f.chart}/></div>}</>}<div className="mt-2 flex flex-wrap gap-4 text-xs">{f.child_run_id && <button type="button" onClick={()=>onOpen(f.child_run_id!)} className="text-primaryink hover:underline">Open the full rerun</button>}
        {onPin && f.status === "done" && f.op && PINNABLE_OPS.has(f.op) && (run.pins?.includes(f.id)
          ? <button type="button" onClick={()=>void onPin(f.id, false)} className="text-primaryink">Pinned to the report · unpin</button>
          : <button type="button" onClick={()=>void onPin(f.id, true)} className="text-muted hover:text-ink">Pin to the report</button>)}</div></div>}
    </li>)}</ol>}
    <form onSubmit={e=>{ e.preventDefault(); void send(text) }} className="mt-4 flex flex-col gap-2 sm:flex-row">
      <input value={text} onChange={e=>setText(e.target.value)} maxLength={300} disabled={sending} placeholder={run.report.abstained ? "e.g. Show it week by week" : "e.g. Drop South Central from the controls and rerun"} className={`${FIELD} flex-1`}/>
      <button type="submit" disabled={sending || text.trim().length < 3} className={BTN}>{sending ? "Asking…" : "Ask"}</button>
    </form>
    <div className="mt-2 flex flex-wrap gap-2">{followupExamples(run.report).map(q=><button key={q} type="button" disabled={sending} onClick={()=>void send(q)} className="rounded-lg border border-edge px-3 py-1.5 text-xs text-muted transition-colors hover:bg-paper hover:text-ink disabled:opacity-60">{q}</button>)}</div>
  </section>
}

function ForecastQuestionReport({run, onFollowup, onOpen, onPin}: {run: ForecastRun, onFollowup?: (q: string) => Promise<void>, onOpen?: (id: string) => void, onPin?: (followupId: string, pin: boolean) => Promise<void>}) {
  const report = run.report
  const running = run.job_status === "running"
  const elapsed = useElapsed(running)
  const analystView = run.view === "analyst"
  // Analyst view: each number opens the query behind it (as in the brief). A leader's run carries no evidence.
  const [source, setSource] = useState<{from: EvidenceSource, id: string} | null>(null)
  const own: EvidenceSource | null = analystView && run.evidence?.length ? {claims: run.claims ?? [], evidence: run.evidence, data_version: report.data_version ?? null} : null
  const citing = (cites?: Cite[]): NumberMarks | undefined => own ? {numbers: placedFromCites(cites, own.claims), open: id=>setSource({from: own, id})} : undefined
  const sourceOf = (ids?: string[]) => own && ids?.[0] && own.evidence.some(e=>e.id === ids[0]) ? ids[0] : null
  const summaryShown = report.summary ? (report.summary.startsWith(report.headline) ? report.summary.slice(report.headline.length).trim() : report.summary) : ""
  const summaryFrom = report.summary ? report.summary.indexOf(summaryShown) : 0
  if (run.job_status === "failed") return <Notice tone="error" role="alert">The investigation failed: {run.job_error ?? "unknown error"}. Ask again, or rephrase the question.</Notice>
  return <div className="space-y-4 pa-sequence">
    <article className="pa-panel rounded-xl border border-rule bg-sheet p-6">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 text-xs text-muted">
        <span>{run.brand_name ? `${run.brand_name} · ` : ""}{forecastReviewLabel(run.review_status)}{analystView && (run.engine_choice || report.investigator_mode) ? ` · ${run.engine_choice ? (run.engine_choice === "agent" ? "Agent" : "Scripted") + (report.investigator_mode?.startsWith("agent") ? " · model investigation" : "") : ENGINE_LABEL(report.investigator_mode)}` : ""}{analystView && report.summary_by === "model" ? " · summary worded by the model" : ""}</span>
        <ClassLabel tab={`forecast.view.${run.view}`}/>
      </div>
      {report.question && <p className="mt-3 text-sm text-muted" style={{viewTransitionName: RUN_TITLE}}>“{report.question}”</p>}
      {report.abstained && !running && <Flag className="mt-3">{report.out_of_scope ? "Out of scope" : "Attribution paused"}</Flag>}
      <h2 className="mt-2 text-2xl">{running ? "Investigating…" : report.headline}</h2>
      {!running && report.week_start && <p className="mt-1.5 text-sm text-muted">{labelTerritory(report.territory_id)} · {report.window_weeks === 1 ? `week of ${labelWeek(report.week_start)}` : `${report.window_weeks} weeks from ${labelWeek(report.week_start)}`}{report.set_aside_weeks?.length ? ` · ${report.set_aside_weeks.length} provisional week${report.set_aside_weeks.length > 1 ? "s" : ""} set aside` : ""}</p>}
      {!running && report.forecast_trx !== null && report.forecast_trx !== undefined && <dl className="mt-5 grid grid-cols-3 divide-x divide-rule border-y border-rule">{([["Forecast",report.forecast_trx,"forecast"],["Actual",report.actual_trx,"actual"],["Miss",report.variance_trx,"variance"]] as const).map(([label,value,key])=>{ const eid = sourceOf(report.kpi_evidence?.[key]); return <div key={label} className="px-4 py-3 first:pl-0"><dt className="text-xs text-muted">{label} TRx</dt><dd className="mt-0.5 font-display text-2xl font-bold tabular-nums">{eid ? <ClaimLink value={formatNumber(value)} evidenceId={eid} onOpen={id=>setSource({from: own!, id})}/> : <RollIn key={formatNumber(value)} text={formatNumber(value)}/>}</dd></div> })}</dl>}
      {!running && report.summary && report.summary.trim() !== report.headline.trim() && <p className="mt-4 text-sm leading-relaxed">{citedSlice(report.summary, citing(report.summary_cites), summaryFrom, summaryFrom + summaryShown.length)}</p>}
      {running && <div className="mt-4 space-y-3">
        <p className="text-sm text-muted">Working for {elapsed} s. Steps appear as they finish; every number is computed by code.{run.progress?.some(s=>s.result === "with the model") ? ' The steps marked "with the model" take the longest.' : ""}</p>
        {analystView && !!run.progress?.length && <StepList progress={run.progress}/>}
      </div>}
    </article>
    {!running && !!report.charts_shown?.length && <section className="space-y-3">{report.charts_shown.map(k=>report.charts?.[k] && <ForecastChart key={k} spec={report.charts[k]} standalone/>)}{analystView && <p className="text-xs text-muted">{report.charts_by === "model" ? "Chart chosen by the model for this question; drawn from the answer's own numbers." : "Default chart for this kind of question; drawn from the answer's own numbers."}</p>}</section>}
    {!running && !!report.drivers.length && <InView as="section" className="pa-panel rounded-xl border border-rule bg-sheet p-6"><h3 className="text-lg font-bold leading-[1.6]"><span className="pa-mark">Drivers</span></h3><ul className="mt-2 divide-y divide-rule">{report.drivers.map(d=>{ const eid = sourceOf(d.evidence_ids); return <li key={(d.label ?? d.driver) + d.impact_trx} className="py-2.5 text-sm"><div className="flex flex-wrap items-baseline justify-between gap-2"><span>{d.label ?? d.driver}</span><span className="tabular-nums text-muted"><span className="text-ink">{eid ? <ClaimLink value={formatNumber(d.impact_trx)} evidenceId={eid} onOpen={id=>setSource({from: own!, id})}/> : <RollIn key={formatNumber(d.impact_trx)} text={formatNumber(d.impact_trx)}/>} TRx</span> · <span className={CONF_TONE[d.confidence] ?? ""}>{d.confidence}</span></span></div>{analystView && !!d.confidence_reasons?.length && <p className="mt-1 text-xs text-muted">{d.confidence_reasons.join("; ")}</p>}</li> })}
      {report.bias_trx !== null && report.bias_trx !== undefined && <li className="flex flex-wrap items-baseline justify-between gap-2 py-2.5 text-sm text-muted"><span>Usual forecast bias</span><span className="tabular-nums"><RollIn key={formatNumber(report.bias_trx)} text={formatNumber(report.bias_trx)}/> TRx</span></li>}
      {report.residual_trx !== null && report.residual_trx !== undefined && <li className="flex flex-wrap items-baseline justify-between gap-2 py-2.5 text-sm"><span>Unexplained residual</span><span className="tabular-nums"><RollIn key={formatNumber(report.residual_trx)} text={formatNumber(report.residual_trx)}/> TRx</span></li>}</ul></InView>}
    {!running && report.sections?.map(sec=><section key={sec.id} className="pa-panel rounded-xl border border-rule bg-sheet p-6"><h3 className="text-lg font-bold leading-[1.6]"><span className="pa-mark">{sec.title}</span></h3><SectionText text={sec.text} marks={citing(sec.cites)}/></section>)}
    {!running && analystView && !!report.decisions?.length && <section className="pa-panel rounded-xl border border-rule bg-sheet p-6"><h3 className="text-lg font-bold leading-[1.6]"><span className="pa-mark">How the investigation decided</span></h3><p className="mt-1 text-xs text-muted">Each decision, who made it and why. Reasons are words only: the agent cannot write a number.</p><ol className="mt-3 space-y-2">{report.decisions.map((d,i)=><li key={i} className="text-sm"><span className={`${TAG} mr-2 ${d.by.startsWith("agent") ? "border-edge text-ink" : "border-rule text-muted"}`}>{d.by}</span><span className="font-medium">{d.action.replace(/_/g, " ")}</span> <span className="text-muted">{d.target}</span><p className="mt-0.5 text-muted">{d.reason}</p></li>)}</ol></section>}
    {!running && analystView && !!report.comparisons?.length && <details className="pa-panel rounded-xl border border-rule bg-sheet p-6"><summary className="cursor-pointer text-sm font-semibold">Comparisons run ({report.comparisons.length})</summary><ul className="mt-3 space-y-3 text-xs">{report.comparisons.map(c=><li key={c.id}><p className="font-medium">{c.id} · {c.episode} · {c.method.replace(/_/g, " ")}{c.flags.length ? ` · flags: ${c.flags.join(", ")}` : ""}</p>{!!c.controls.length && <p className="text-muted">Controls: {c.controls.map(labelTerritory).join(", ")}</p>}<p className="text-muted tabular-nums">{Object.entries(c.stats).flatMap(([k,v])=>v && typeof v === "object" && !Array.isArray(v) ? Object.entries(v as Record<string, unknown>) : [[k,v] as [string, unknown]]).filter(([,v])=>v !== null && v !== undefined && typeof v !== "object").map(([k,v])=>`${k.replace(/_/g, " ")} ${String(v)}`).join(" · ")}</p></li>)}</ul></details>}
    {!running && analystView && !report.abstained && report.verification?.checks && <p className="text-xs text-muted">Verification {report.verification.verdict}: {report.verification.checks.map(c=>`${c.detail} (${c.status})`).join("; ")}.</p>}
    {!running && analystView && run.job_status === "done" && onFollowup && onOpen && <ForecastFollowups run={run} onAsk={onFollowup} onOpen={onOpen} onPin={onPin} onSource={own ? (from, id)=>setSource({from, id}) : undefined}/>}
    {/* On the body: the answer's column animates (a transform), which would pin a fixed drawer to the column */}
    {source && createPortal(<EvidenceDrawer result={source.from} selectedId={source.id} onClose={()=>setSource(null)}/>, document.body)}
  </div>
}

// Each workspace keeps its sub-pages (a new run, the approved list) as tabs inside the page, not in the sidebar.
// The third item of an option is its classification key (core-009); the current tab's label sits at the row's end.
// Tabs by the APG pattern: one tab stop (the selected tab), Left/Right/Home/End move focus along the row, Enter or
// Space selects. `panelId` (optional) names the tabpanel the page renders under the row; the selected tab labels it
// (id `${panelId}-tab-${key}`). The sliding pill is decoration.
function SubTabs<T extends string>({label, value, options, onChange, panelId, aside, dots}: {label: string, value: T, options: readonly (readonly [T, string, string?, string?])[], onChange: (v: T) => void, panelId?: string, aside?: ReactNode, dots?: Partial<Record<T, boolean>>}) {
  const current = options.find(o => o[0] === value)
  const list = useRef<HTMLDivElement>(null)
  const [bar,setBar] = useState<{left: number, top: number, width: number, height: number} | null>(null)
  const measure = () => {  // the pill sits behind the selected tab, wherever the row has wrapped to
    const el = list.current?.querySelector<HTMLElement>('[aria-selected="true"]')
    if (el) setBar({left: el.offsetLeft, top: el.offsetTop, width: el.offsetWidth, height: el.offsetHeight})
  }
  useLayoutEffect(measure,[value, options.length])
  useEffect(()=>{ const row = list.current; if (!row || typeof ResizeObserver === "undefined") return; const ro = new ResizeObserver(measure); ro.observe(row); return ()=>ro.disconnect() },[])
  const onKey = (e: ReactKeyboardEvent<HTMLDivElement>) => {
    const tabs = Array.from(list.current?.querySelectorAll<HTMLElement>('[role="tab"]') ?? [])
    const at = tabs.indexOf(document.activeElement as HTMLElement)
    if (at < 0) return
    const to = e.key === "ArrowRight" ? (at + 1) % tabs.length : e.key === "ArrowLeft" ? (at + tabs.length - 1) % tabs.length : e.key === "Home" ? 0 : e.key === "End" ? tabs.length - 1 : -1
    if (to < 0) return
    e.preventDefault(); tabs[to].focus()
  }
  return <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
    {/* The row wraps rather than scrolls, so at 320 px or 200% zoom no tab sits past an edge */}
    <div ref={list} role="tablist" aria-label={label} onKeyDown={onKey} className="pa-noprint relative flex min-w-0 flex-wrap gap-0.5 sm:gap-1">
      {options.map(([key, text,, short]) => <button key={key} type="button" role="tab" aria-selected={value === key} tabIndex={value === key ? 0 : -1}
        id={panelId ? `${panelId}-tab-${key}` : undefined} aria-controls={panelId && value === key ? panelId : undefined} onClick={() => onChange(key)}
        className={`relative z-10 whitespace-nowrap rounded-lg px-3 py-2 text-sm sm:px-4 font-medium transition-colors duration-200 ${value === key ? "font-semibold text-primaryink" : "text-muted hover:text-ink"}`}><span className="inline-flex items-center gap-1.5">{short ? <><span className="sm:hidden">{short}</span><span className="max-sm:hidden">{text}</span></> : text}{dots?.[key] && <NewDot/>}</span></button>)}
      {bar && <span aria-hidden="true" className="pa-tabbar absolute rounded-lg border border-edge bg-paper shadow-[0_3px_0_var(--color-slab)]" style={{left: bar.left, top: bar.top, width: bar.width, height: bar.height}}/>}
    </div>
    {/* `aside` (the Briefing brand picker) sits left of the classification label */}
    {(aside || current?.[2]) && (
      <div className="flex shrink-0 items-center gap-4">
        {aside}
        {current?.[2] && <ClassLabel tab={current[2]} header/>}
      </div>
    )}
  </div>
}

// Analyst view / Leadership preview: a small neutral switch; the open view's classification is on the report itself.
function ViewToggle({value, busy=false, onChange}: {value: "analyst" | "leadership", busy?: boolean, onChange: (v: "analyst" | "leadership") => void}) {
  // Two toggle buttons in a labelled group (aria-pressed), not tabs: nothing here is a panel. The open view stays
  // focusable; pressing it again does nothing. While busy, aria-disabled keeps the focused button where it is.
  return <div role="group" aria-label="View" aria-busy={busy} className="inline-flex gap-0.5 rounded-lg border border-edge p-0.5">
    {(["analyst", "leadership"] as const).map(v => <button key={v} type="button" aria-pressed={value === v} aria-disabled={busy || undefined} onClick={() => { if (!busy && value !== v) onChange(v) }}
      className={`rounded-[10px] px-3 py-1.5 text-xs font-medium transition-colors ${value === v ? "bg-primary font-semibold text-onprimary" : "text-muted hover:text-ink"} ${busy ? "cursor-not-allowed opacity-70" : ""}`}>
      {v === "analyst" ? "Analyst view" : "Leadership preview"}</button>)}
  </div>
}

const FORECAST_INTENTS: [string, string][] = [
  ["reliability", "Is the miss real, or a data issue?"], ["screen", "Rank the largest gaps"], ["where", "Where is the miss concentrated?"],
  ["drivers", "Which drivers plausibly contributed?"], ["attribution", "How much does each driver explain?"],
  ["unknowns", "How confident are we, and what is unexplained?"], ["next_checks", "What should be checked next, and by whom?"],
  ["assumptions", "Should forecast assumptions be reviewed?"], ["audit", "Can every finding be verified?"], ["communicate", "A summary for leadership"],
]

// Dates as the reader's setting prints them ("Aug 24, 2026" by default); the question reader takes either form (C-2, C-6)
const forecastExamples = () => [
  `Week of ${labelWeek("2026-08-24")}: How much of the miss does each driver explain?`,
  "Top 5 largest gaps in the last 3 months",
  "Mar to Sep 2026: What are the most plausible commercial drivers?",
  `Weeks of ${labelWeek("2026-06-01")} to ${labelWeek("2026-06-29")}, Pacific: What supports or contradicts each hypothesis?`,
  `Week of ${labelWeek("2026-05-04")}, New England: Is the deviation reliable, or a data issue?`,
  "Mar to Oct 2026: Should any forecast assumptions be reviewed?",
]

type ForecastSection = "workbench" | "approved" | "reports"
// A request from the sidebar's Recents: open this run or report, or show the whole list ("list").
type ForecastOpen = {kind: "run" | "report" | "list", id: string, n: number}
function ForecastWorkspace({me, section, onSection, onBusy, ask, openItem, onShowing}: {me: Me, section: ForecastSection, onSection: (s: ForecastSection) => void, onBusy?: (busy: boolean) => void, ask?: {question: string, brand?: string, n: number} | null,
  openItem?: ForecastOpen | null, onShowing?: (key: string | null) => void}) {
  const r = me.lanes.forecast
  const analyst = !!r?.actions.includes("run")
  const reviewer = !!r?.actions.includes("review")
  const canPreview = analyst && !!r?.views.includes("leadership")
  const news = useApprovedNews()
  const [runs,setRuns] = useState<ForecastSummary[]>([])
  const [selected,setSelected] = useState<ForecastRun | null>(null)
  const [context,setContext] = useState<ForecastContext | null>(null)
  const [question,setQuestion] = useState("")
  // Scripted (code only) or Agent (a language model reads, words, routes follow-ups and drafts the report; code computes
  // every number), as the Briefing lane's engines. Scripted is the default, as there; Agent only when the server has a model.
  const [engine,setEngine] = useState<ForecastEngine>("scripted")
  const agentOffered = !!context?.engines?.includes("agent")
  const chosen: ForecastEngine = engine === "agent" && agentOffered ? "agent" : "scripted"
  const [scope,setScope] = useState<ForecastScope | null>(null)
  const [territory,setTerritory] = useState<string>("")
  const [weekFrom,setWeekFrom] = useState("")
  const [periodChosen,setPeriodChosen] = useState(false)  // a question with no period waits for the analyst's weeks
  const [weekTo,setWeekTo] = useState("")
  const [intent,setIntent] = useState("")
  const [loading,setLoading] = useState(true)
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState<string | null>(null)
  const [note,setNote] = useState("")
  // The workspace stays mounted across sub-tabs and lanes, so the open run, the scope card and the typed question
  // survive; only "All forecast questions" clears the run. The ref lets a late poll refresh the tab now showing.
  const sectionRef = useRef(section)
  sectionRef.current = section
  const [editing,setEditing] = useState(false)  // a report is open in the editor (two columns): the page widens for it
  const [bgRunning,setBgRunning] = useState(false)  // some run of this analyst is still investigating (reported to the sidebar)
  const isRunning = (rs: ForecastSummary[]) => rs.some(x=>x.job_status === "running")
  // Match the Briefing workspace: the analyst can always return to the list of
  // their own runs, while the approved view is a strictly filtered list.
  // The workspace stays mounted, so a slow list from a section the analyst has left must not land: each refresh takes
  // a token and only the latest one may write.
  const refreshToken = useRef(0)
  const refresh = async () => { const token = ++refreshToken.current, live = () => token === refreshToken.current; setLoading(true); setError(null); try { const status = sectionRef.current === "approved" ? "approved" : analyst ? undefined : "pending_review"; const values = await Promise.all([listForecasts(status), analyst && sectionRef.current === "workbench" ? forecastContext() : Promise.resolve(null)]); if (!live()) return; setRuns(values[0]); if (values[1]) setContext(values[1]); if (analyst && !status) setBgRunning(isRunning(values[0])) } catch(e) { if (live()) setError(message(e)) } finally { if (live()) setLoading(false) } }
  useEffect(()=>{ void refresh() }, [analyst, section])
  // With no run open, a list that still shows one investigating is polled quietly until it finishes.
  useEffect(()=>{ if (!analyst || selected || !bgRunning) return; const t = setInterval(()=>{ listForecasts().then(rs=>{ setBgRunning(isRunning(rs)); if (sectionRef.current === "workbench") setRuns(rs) }).catch(()=>{}) }, 3000); return ()=>clearInterval(t) }, [analyst, selected, bgRunning])
  // Step one reads the question into a scope card; step two runs the investigation on the (possibly edited) scope.
  // The brand: chosen on the form from the brands with a forecast this account holds (Cardiovela first), or set by
  // the Overview's "Explain the forecast miss". Every question, example and follow-up is about it.
  const [brand,setBrand] = useState<string | null>(null)
  const brands = context?.brands ?? []
  const brandNow = brands.find(b=>b.id === brand) ?? brands[0]
  const readScope = async (q: string, b = brand) => { setBusy(true); setError(null); try { const sc = await forecastScope({question: q, brand_id: b ?? brandNow?.id ?? null, engine: chosen}); setScope(sc); setPeriodChosen(!sc.needs_period); setIntent(sc.intent); setTerritory(sc.territory); setWeekFrom(sc.weeks[0] ?? ""); setWeekTo(sc.weeks[sc.weeks.length - 1] ?? "") } catch(e) { setError(message(e)) } finally { setBusy(false) } }
  const onAsk = async (event: React.FormEvent) => { event.preventDefault(); if (question.trim().length >= 3) await readScope(question.trim()) }
  // The confirmed scope always travels with the question, so the run uses exactly what the analyst saw.
  const investigate = async () => { if (!scope) return; setBusy(true); setError(null); try { setSelected(await askForecast({question: scope.question, territory_id: territory, week_from: weekFrom || null, week_to: weekTo || null, intent: intent || null, brand_id: scope.brand_id ?? null, engine: chosen})); setScope(null); await refresh() } catch(e) { setError(message(e)) } finally { setBusy(false) } }
  const pin = async (followupId: string, on: boolean) => { if (!selected) return; setError(null); try { setSelected(await (on ? pinFollowup : unpinFollowup)(selected.forecast_run_id, followupId)) } catch(e) { setError(message(e)) } }
  const toReport = async () => { if (!selected) return; setBusy(true); setError(null); try { const v = await createReport({run_id: selected.forecast_run_id}); pendingReport = v.id; onSection("reports") } catch(e) { setError(message(e)) } finally { setBusy(false) } }
  useEffect(()=>{ if (pendingRun && section === "workbench") { const id = pendingRun; pendingRun = null; void open(id) } }, [section])
  // A question from the Overview's "Explain the forecast miss": read into the scope card for the analyst to check, as if typed.
  useEffect(()=>{ if (!ask || !analyst) return; setSelected(null); setQuestion(ask.question); setBrand(ask.brand ?? null); void readScope(ask.question, ask.brand ?? null) }, [ask?.n])  // eslint-disable-line react-hooks/exhaustive-deps
  // From Recents: a run opens here; a report (or the whole list) remounts the reports list, which reads pendingReport.
  const [reportsKey,setReportsKey] = useState(0)
  const [reportShowing,setReportShowing] = useState<string | null>(null)
  useEffect(()=>{
    if (!openItem) return
    if (openItem.kind === "run") void open(openItem.id)
    else { pendingReport = openItem.kind === "report" ? openItem.id : null; setReportsKey(k=>k+1) }
  }, [openItem?.n])  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(()=>{ onShowing?.(section === "workbench" ? (selected ? `q${selected.forecast_run_id}` : null) : reportShowing) }, [section, selected?.forecast_run_id, reportShowing])  // eslint-disable-line react-hooks/exhaustive-deps
  const followup = async (q: string) => { if (!selected) return; setError(null); try { setSelected(await askFollowup(selected.forecast_run_id, q)) } catch(e) { setError(message(e)) } }
  const followupsRunning = !!selected?.followups?.some(f=>f.status === "running")
  const working = selected?.job_status === "running" || followupsRunning || bgRunning
  useEffect(()=>{ onBusy?.(working) }, [working])  // eslint-disable-line react-hooks/exhaustive-deps
  // A running investigation, or one with a follow-up in flight, is polled until it finishes.
  useEffect(()=>{ if (!selected || (selected.job_status !== "running" && !followupsRunning)) return; const id = selected.forecast_run_id, view = selected.view; const t = setInterval(()=>{ void openForecast(id, view).then(r=>{ setSelected(cur => cur && cur.forecast_run_id === id ? r : cur); if (r.job_status !== "running" && !r.followups?.some(f=>f.status === "running")) { void refresh(); if (analyst) listForecasts().then(rs=>setBgRunning(isRunning(rs))).catch(()=>{}) } }).catch(()=>{}) }, 2000); return ()=>clearInterval(t) }, [selected?.forecast_run_id, selected?.job_status, selected?.view, followupsRunning])
  // A page transition (motion.ts): a quick load goes straight from the list to the run, its question moving into place.
  const open = async (id: string, view?: ForecastRun["view"], from?: Element | null) => {
    setError(null)
    await openInTransition(openForecast(id, view), () => setBusy(true),
      r => { if (r.ok) setSelected(r.value); else setError(message(r.error)); setBusy(false) }, from, 350, RUN_TITLE)
  }
  const submit = async () => { if (!selected) return; setBusy(true); setError(null); try { setSelected(await submitForecast(selected.forecast_run_id)); await refresh() } catch(e) { setError(message(e)) } finally { setBusy(false) } }
  const decide = async (decision: "approved" | "rejected" | "returned") => { if (!selected) return; setBusy(true); setError(null); try { setSelected(await reviewForecast(selected.forecast_run_id, decision, note)); setNote(""); await refresh() } catch(e) { setError(message(e)) } finally { setBusy(false) } }
  return <div className={`${section === "reports" && editing ? "workspace-wide" : "workspace-content"} space-y-6 pb-8 pt-5 sm:pb-10 sm:pt-6 pa-rise`}>
    <SubTabs label="Forecast explanation" value={section} onChange={s=>pageChange(()=>onSection(s))} dots={{reports: news.has("forecast") && section !== "reports"}} options={(analyst
      ? [["workbench", "New explanation", "forecast.new"], ["reports", "Your reports", "forecast.reports"]]
      : [["reports", "Reports", "forecast.review"]]) as readonly (readonly [ForecastSection, string, string])[]}/>
    {section !== "workbench" ? <ForecastReports key={`${section}-${reportsKey}`} me={me} onEditing={setEditing} onShowing={setReportShowing} onOpenRun={id=>{ pendingRun = id; pageChange(()=>onSection("workbench")) }}/> : <>
    {error && <Notice tone="error" role="alert">{error}</Notice>}
    {selected ? <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button disabled={busy} className="flex items-center gap-1.5 text-sm text-primaryink hover:underline" onClick={()=>pageChange(()=>{ setSelected(null); if (!analyst) onSection("reports") })}><Icon name="back" className="h-4 w-4"/>{analyst ? "All forecast questions" : "Back to reports"}</button>
      </div>
      {selected.parent_run_id && <button type="button" disabled={busy} onClick={()=>void open(selected.parent_run_id!)} className="text-xs text-primaryink hover:underline">Follow-up rerun · back to the original report</button>}
      {selected.kind === "question" ? <ForecastQuestionReport run={selected} onFollowup={analyst ? followup : undefined} onOpen={id=>void open(id)} onPin={analyst && selected.view === "analyst" ? pin : undefined}/> : <ForecastReport run={selected}/>}
      {analyst && selected.view === "analyst" && selected.kind === "question" && selected.job_status === "done" && !selected.report.out_of_scope && !selected.report.abstained && <div className="flex flex-wrap items-center justify-end gap-3"><span className="text-xs text-muted">{(selected.pins?.length ?? 0) + 1} item{(selected.pins?.length ?? 0) ? "s" : ""} pinned for the report</span><button type="button" disabled={busy} onClick={()=>void toReport()} className={BTN2}>{selected.report_id ? "Open report" : "Create report"}</button></div>}
      <AnswerFeedback lane="forecast" refId={selected.forecast_run_id} view={selected.view} agent={!!selected.report.investigator_mode && !/scripted/i.test(selected.report.investigator_mode)}/>
      {analyst && selected.view === "analyst" && selected.review_status === "pending_review" && <p className="text-sm text-muted"><span className="text-ink">Submitted for Brand Manager approval.</span> It can no longer be edited; the Brand Manager can approve, return or reject it.</p>}
      {analyst && selected.view === "analyst" && section === "workbench" && selected.kind !== "question" && selected.job_status !== "running" && selected.job_status !== "failed" && (selected.review_status === "not_submitted" || selected.review_status === "returned") && <div className="flex justify-end"><button disabled={busy} onClick={()=>void submit()} className={BTN}>Submit to Brand Manager</button></div>}
      {reviewer && selected.review_status === "pending_review" && <section className={`${PANEL} p-5`}>
        <label className={LABEL}>Review note (needed to return or reject)<textarea value={note} onChange={e=>setNote(e.target.value)} className={`${FIELD} mt-0.5`} rows={3}/></label>
        <div className="mt-4 flex flex-wrap justify-end gap-2">
          <button disabled={busy || !note.trim()} onClick={()=>void decide("rejected")} className={BTN2}>Reject</button>
          <button disabled={busy || !note.trim()} onClick={()=>void decide("returned")} className={BTN2}>Return</button>
          <button disabled={busy} onClick={()=>void decide("approved")} className={BTN}>Approve</button>
        </div>
      </section>}
    </> : <>{analyst && section === "workbench" && <>
      <p className="text-sm text-muted">Ask about forecast versus actual TRx for {brandNow ? `${brandNow.name} (${brandNow.id})` : context?.brand ?? "BXA Cardiovela"}{context ? `, with data through ${labelWeek(context.latest_week)}` : ""}: how big a miss is, where it sits, what drove it, and what to check.</p>
      <form onSubmit={onAsk} className={`${PANEL} space-y-4 p-6`}>
        {brands.length > 1 && <label className={LABEL}>Brand<select value={brandNow?.id ?? ""} onChange={e=>{ setBrand(e.target.value); setScope(null) }} disabled={busy} className={`${FIELD} mt-0.5`}>{brands.map(b=><option key={b.id} value={b.id}>{b.name} ({b.id})</option>)}</select></label>}
        <label className={LABEL}>Your question<textarea value={question} onChange={e=>{ setQuestion(e.target.value); setScope(null) }} disabled={busy} rows={2} maxLength={400} placeholder={`e.g. Why did we miss forecast in the week of ${labelWeek("2026-08-24")}?`} className={`${FIELD} mt-0.5`}/></label>
        <div className="flex flex-wrap gap-2">{forecastExamples().map(q=><button key={q} type="button" disabled={busy} onClick={()=>{ setQuestion(q); void readScope(q, brandNow?.id ?? null) }} className="rounded-lg border border-edge px-3 py-1.5 text-xs text-muted transition-colors hover:bg-paper hover:text-ink disabled:opacity-60">{q}</button>)}</div>
        <fieldset disabled={busy}><legend className="mb-1.5 text-xs font-medium text-muted">Engine</legend>
          <div className="divide-y divide-rule rounded-lg border border-rule">
            {([["scripted", "Scripted", "A few seconds. Code reads the question, investigates and writes the answer and the report."],
               ["agent", "Agent", "Under a minute. A language model reads the question, words the answer, picks charts, handles follow-ups and drafts and revises the report. Code computes every number and checks every sentence."]] as const).map(([key, label, note]) => {
              const off = key === "agent" && !agentOffered
              return <label key={key} className={`flex items-start gap-3 px-4 py-3 transition-colors ${off ? "cursor-not-allowed opacity-50" : "cursor-pointer hover:bg-paper/50"}`}>
                <input type="radio" name="forecast-engine" checked={chosen === key} disabled={off} onChange={()=>{ setEngine(key); setScope(null) }} className="mt-1"/>
                <span><span className={`block text-sm ${chosen === key ? "text-ink" : "text-muted"}`}>{label}</span><span className="block text-xs text-muted">{off ? "Not available right now: no language model is connected." : note}</span></span>
              </label> })}
          </div>
        </fieldset>
        {!scope && <div className="flex justify-end border-t border-rule pt-4"><button type="submit" disabled={busy || question.trim().length < 3} className={BTN}>{busy ? "Reading…" : "Read my question"}</button></div>}
      </form>
      {scope && <section className={`${PANEL} space-y-4 p-6 pa-rise`}>
        <div><h3 className="text-sm font-semibold">Check what will be investigated</h3><p className="mt-1 text-xs text-muted">Check the scope before anything runs. Change what the question asks, the territory or the weeks if this is not what you meant.</p></div>
        {scope.out_of_scope ? <Notice tone="warn">{scope.out_of_scope}</Notice> : <>
          <dl className="grid gap-x-4 gap-y-2 text-sm sm:grid-cols-[120px_1fr]">
            <dt className="text-muted">Engine</dt><dd>{scope.engine === "agent" ? "Agent" : "Scripted"}</dd>
            <dt className="text-muted">Read by</dt><dd>{scope.read_by === "model" ? "the language model, with every field checked by code" : "code, from the wording of the question"}</dd>
            <dt className="text-muted">Period</dt><dd>{longDates(scope.period)} · {scope.n_weeks} week{scope.n_weeks === 1 ? "" : "s"}</dd>
            {scope.brand_name && <><dt className="text-muted">Brand</dt><dd>{scope.brand_name}</dd></>}
            <dt className="text-muted">Where</dt><dd>{scope.territory_name}</dd>
            <dt className="text-muted">Investigation</dt><dd>{scope.investigator === "model" ? "the model investigates (comparison arm)" : "the rules investigate; code computes every number"}</dd>
          </dl>
          {scope.needs_period && !periodChosen ? <Notice tone="warn">Your question names no period. Choose the first and last week below before investigating; nothing is guessed.</Notice>
            : !!scope.notes.length && <ul className="list-disc space-y-0.5 pl-5 text-xs text-muted">{scope.notes.map(n=><li key={n}>{longDates(n)}</li>)}</ul>}
          <label className={LABEL}>The question asks<select value={intent} onChange={e=>setIntent(e.target.value)} disabled={busy} className={FIELD}>{FORECAST_INTENTS.map(([k,v])=><option key={k} value={k}>{v}</option>)}</select></label>
          <div className="grid gap-4 sm:grid-cols-3">
            <label className={LABEL}>Territory<select value={territory} onChange={e=>setTerritory(e.target.value)} disabled={!context || busy} className={FIELD}>{(context?.territory_ids ?? [scope.territory]).map(id=><option key={id} value={id}>{labelTerritory(id)}</option>)}</select></label>
            <label className={LABEL}>First week<select value={weekFrom} onChange={e=>{ setWeekFrom(e.target.value); setPeriodChosen(true) }} disabled={!context || busy} className={FIELD}>{(context?.available_weeks ?? [weekFrom]).map(w=><option key={w} value={w}>{labelWeek(w)}</option>)}</select></label>
            <label className={LABEL}>Last week<select value={weekTo} onChange={e=>{ setWeekTo(e.target.value); setPeriodChosen(true) }} disabled={!context || busy} className={FIELD}>{(context?.available_weeks ?? [weekTo]).filter(w=>w >= weekFrom).map(w=><option key={w} value={w}>{labelWeek(w)}</option>)}</select></label>
          </div>
        </>}
        <div className="flex flex-wrap justify-end gap-2 border-t border-rule pt-4"><button type="button" disabled={busy} onClick={()=>setScope(null)} className={BTN2}>Edit question</button>{!scope.out_of_scope && <button type="button" disabled={busy || !periodChosen} title={periodChosen ? undefined : "Choose the weeks first"} onClick={()=>void investigate()} className={BTN}>{busy ? "Starting…" : "Investigate"}</button>}</div>
      </section>}
    </>}
    {!analyst && section === "workbench" && <p className="text-sm text-muted">Forecast reports waiting for your review are under the Reports tab.</p>}
    <section><h3 className="text-sm font-semibold">{analyst ? "Your forecast questions" : "Waiting for your review"}</h3>{loading ? <div className="mt-2"><ListSkeleton/></div> : runs.length ? <ul className={`${PANEL} pa-stagger mt-2 divide-y divide-rule`}>{runs.map(run=><li key={run.forecast_run_id}><button disabled={busy} onClick={e=>void open(run.forecast_run_id, undefined, e.currentTarget.querySelector("[data-title]"))} className="group flex w-full items-center justify-between gap-4 px-5 py-3.5 text-left transition-colors hover:bg-paper/60"><span className="min-w-0"><span data-title className="block text-sm">{run.question ?? run.headline}</span><span className="mt-0.5 block text-xs text-muted tabular-nums">{run.job_status === "running" ? "Investigating…" : run.job_status === "failed" ? "Failed" : <>{run.brand_name ? `${run.brand_name} · ` : ""}{labelTerritory(run.territory_id)} · miss {formatNumber(run.variance_trx)} TRx · {forecastReviewLabel(run.review_status)}</>}</span></span><Icon name="chevronRight" className="h-4 w-4 shrink-0 text-muted transition-transform duration-200 group-hover:translate-x-0.5 group-hover:text-primaryink"/></button></li>)}</ul> : <p className="mt-2 text-sm text-muted">{analyst ? "No forecast questions yet. Ask one above, or start from an example." : "Nothing is waiting for your review."}</p>}</section></>}
    </>}
  </div>
}

// The Overview workspace (Michael, 2026-11-27): the data to inspect before choosing a use case. It is where the app
// greets. From a territory it offers a brief (Weekly briefing) or an explanation of the forecast miss (Forecast
// explanation), each only to a role that can start one, for every brand (a brand with no forecast loaded says so in
// the Forecast scope card). The Director and the Marketer have the item too, with a note on who can grant viewing access.
function OverviewWorkspace({me, onBrief, onForecast}: {me: Me, onBrief?: (brand: string, territory: string, week: string) => void, onForecast?: (brand: string, name: string, territory: string, week: string) => void}) {
  const openable = !!me.lanes.briefing?.actions.includes("overview")
  const [context,setContext] = useState<ReleaseContext | null>(null)
  const [error,setError] = useState<string | null>(null)
  const [brand,setBrand] = useState("")
  const [week,setWeek] = useState("")
  useEffect(()=>{
    if (!openable) return
    let live = true
    getContext().then(c=>{ if (!live) return; setContext(c); setBrand(b=>c.product_ids.includes(b) ? b : (c.product_ids[0] ?? "")); setWeek(w=>c.available_weeks.includes(w) ? w : c.latest_week) })
      .catch(e=>{ if (live) setError(message(e)) })
    return ()=>{ live = false }
  },[openable])
  const canBrief = !!me.lanes.briefing?.actions.includes("run") && !!onBrief
  const canExplain = !!me.lanes.forecast?.actions.includes("run") && !!onForecast
  return <div className="workspace-wide space-y-5 pb-10 pt-5 sm:pt-6 pa-rise">
    <div className="flex flex-wrap items-start justify-between gap-3"><Greeting/>{openable && <ClassLabel tab="briefing.overview"/>}</div>
    {!openable ? <Notice tone="warn" title="Viewing access needed">The Overview is open to the Commercial Analyst and the Insights Manager. Ask one of them for viewing access.</Notice>
      : error ? <Notice tone="error" role="alert">{error}</Notice>
      : context && !context.product_ids.length ? <p className="text-sm text-muted">Your account has no authorized brands. Ask the project owner to assign brand access, then sign out and sign in again.</p>
      : brand ? <><h2 className="sr-only">Overview</h2><Overview key={brand} brand={brand} brands={context?.brands ?? []} onBrand={setBrand} week={week} onWeek={setWeek} weeks={context?.available_weeks ?? []}
          onBrief={canBrief ? (t,w)=>onBrief!(brand,t,w) : undefined} onForecast={canExplain ? (t,w)=>onForecast!(brand, context?.brands.find(b=>b.id===brand)?.name ?? brand, t, w) : undefined}/></>
      : <ListSkeleton/>}
  </div>
}

// The question the Overview's "Explain the forecast miss" puts in the Forecast form, in the form the reader takes.
// Cardiovela's wording is unchanged; another brand is named in it, so its run reads right in lists and Recents.
const forecastQuestion = (brand: string, name: string, territory: string, week: string) => `Week of ${labelWeek(week)}, ${labelTerritory(territory)}: How much of the ${brand === "BXA" ? "" : `${name} `}miss does each driver explain?`

// The sidebar is a narrow rail of icons; a toggle in the header (or Ctrl+B) opens it to full width, and the page
// re-centres beside it. The choice is remembered in this browser. On phones the same toggle opens a slide-out menu.
// Every icon has an explicit size: a className without one lets the SVG grow to fill its row.
const OPEN_KEY = "pa_sidebar_open"
const readOpen = () => { try { return window.localStorage.getItem(OPEN_KEY) === "1" } catch { return false } }

// Recents in the open sidebar (Michael, 2026-11-27, as in Claude's web app): the last few things this role works on,
// newest change first, from the lists it can already open (no new endpoint, no change to who sees what). The analyst:
// their own briefs; the Insights Manager: briefs sent for sign-off; the Director and the Marketer: signed-off briefs;
// the Forecast analyst: their questions and reports; the Brand Manager and the Forecasting Manager: what was sent to them. A dot marks what waits
// on this person; the status is in the hover text. Each opens in its workspace; View all opens the whole list.
const RECENTS = 6
type RecentKind = "brief" | "run" | "report"
type RecentRow = {key: string, kind: RecentKind, id: string, title: string, tip: string, at: string, dot: boolean}
const shortWeek = (iso: string) => labelWeek(iso).replace(/, \d{4}$/, "")
const briefTitle = (r: {brand_id: string, territory_id: string, week_start: string, week_end?: string | null}, promotion = false) =>
  `${r.brand_id} · ${labelTerritory(r.territory_id)}, ${promotion ? "Promotion review" : r.week_end && r.week_end > r.week_start ? `${shortWeek(r.week_start)} to ${shortWeek(r.week_end)}` : shortWeek(r.week_start)}`
const newest = (...xs: (string | null | undefined)[]) => xs.filter((x): x is string => !!x).sort().pop() ?? ""
async function loadRecents(me: Me): Promise<RecentRow[]> {
  const b = me.lanes.briefing, f = me.lanes.forecast
  const jobs: Promise<RecentRow[]>[] = []
  if (b?.actions.includes("run")) jobs.push(listMine().then(rows => rows.map(r => ({key: `b${r.brief_id}`, kind: "brief" as const, id: r.brief_id,
    title: asked(r.question) ? r.question : briefTitle(r, r.promotion_review), tip: `${mineScope(r)} · ${mineLine(r)}`,
    at: newest(r.created_at, r.sent_at, r.signed_off_at, r.returned_at, r.rejected_at), dot: r.review_status === "returned"}))))
  else if (b?.actions.includes("signoff")) jobs.push(listQueue().then(rows => rows.map(r => ({key: `b${r.brief_id}`, kind: "brief" as const, id: r.brief_id,
    title: briefTitle(r), tip: r.review_status === "sent" ? `Waiting for your sign-off, sent ${labelTime(r.sent_at)}` : r.review_status === "returned" ? `Returned to the analyst ${labelTime(r.returned_at)}` : `Signed off ${labelTime(r.signed_off_at)}`,
    at: newest(r.sent_at, r.returned_at, r.signed_off_at), dot: r.review_status === "sent"}))))
  else if (b) jobs.push(listPublished().then(rows => rows.map(r => ({key: `b${r.brief_id}`, kind: "brief" as const, id: r.brief_id,
    title: briefTitle(r), tip: `Signed off ${labelTime(r.reviewed_at)}`, at: r.reviewed_at ?? "", dot: false}))))
  if (f?.available) {
    const analyst = f.actions.includes("run")
    jobs.push(Promise.all([listForecasts(), listReports()]).then(([runs, reports]) => [
      ...runs.filter(x => x.job_status !== "failed").map(x => ({key: `q${x.forecast_run_id}`, kind: "run" as const, id: x.forecast_run_id, title: x.question ?? x.headline,
        tip: `Question · ${labelTerritory(x.territory_id)} · ${x.job_status === "running" ? "investigating" : forecastReviewLabel(x.review_status)}`,
        at: newest(x.created_at, x.reviewed_at), dot: analyst ? x.review_status === "returned" : x.review_status === "pending_review"})),
      ...reports.map(x => ({key: `r${x.id}`, kind: "report" as const, id: x.id, title: x.title, tip: `Report · ${reportReviewLabel(x.review_status, x.recipients)}`,
        at: newest(x.created_at, x.reviewed_at), dot: analyst ? x.review_status === "returned" : !!x.awaits_you}))]))
  }
  const all = (await Promise.allSettled(jobs)).flatMap(r => r.status === "fulfilled" ? r.value : [])
  return all.sort((x, y) => y.at.localeCompare(x.at)).slice(0, RECENTS)
}
type RecentsProps = {rows: RecentRow[], active: string | null, onOpen: (r: RecentRow) => void, viewAll: {label: string, mark: string, go: () => void}[]}
// It sits at the foot of the sidebar, above Share feedback and Settings, and folds (Michael, 2026-11-27); this browser
// keeps the choice. All briefings and All reports sit under the fold, always shown, as muted sidebar rows.
const RECENTS_OPEN_KEY = "pa-recents-open"
const readRecentsOpen = () => { try { return window.localStorage.getItem(RECENTS_OPEN_KEY) !== "0" } catch { return true } }
// The clock in the narrow rail opens the sidebar with Recents unfolded, and the fold's header takes the focus.
let focusRecentsNext = false
const recentsWaiting = (r?: RecentsProps) => !!r?.rows.some(x => x.dot)
function Recents({rows, active, onOpen, viewAll, onAnyClick}: RecentsProps & {onAnyClick?: () => void}) {
  const list = useId()
  const head = useRef<HTMLButtonElement>(null)
  const [open,setOpen] = useState(readRecentsOpen)
  useEffect(()=>{ if (focusRecentsNext) { focusRecentsNext = false; head.current?.focus() } }, [])
  const toggle = () => setOpen(o => { try { window.localStorage.setItem(RECENTS_OPEN_KEY, o ? "0" : "1") } catch { /* a convenience only */ } return !o })
  const quiet = "flex w-full items-center gap-2 rounded-lg px-[10px] py-1.5 text-left text-[13px] transition-colors duration-150"
  // All briefings and All reports: an icon each, like the Recents clock and Share feedback, so the three line up
  const links = viewAll.map(v => <button key={v.label} type="button" onClick={() => { v.go(); onAnyClick?.() }} className="group flex w-full items-center gap-3 rounded-lg px-[10px] py-2 text-left text-xs text-muted transition-colors duration-150 hover:bg-paper hover:text-ink">
    <DocIcon label={v.mark} className="h-5 w-5 shrink-0 group-hover:text-primaryink"/><span className="flex-1">{v.label}</span><Icon name="chevronRight" className="h-3.5 w-3.5 shrink-0"/></button>)
  // folded, the clock carries the dot of a row that waits on this person, as it does in the rail
  const waiting = !open && rows.some(r => r.dot)
  return <>{!!rows.length && <section aria-label="Recents" className="pa-fade">
    <h2><button ref={head} type="button" aria-expanded={open} aria-controls={list} onClick={toggle} className="group flex w-full items-center gap-3 rounded-lg px-[10px] py-2 text-xs font-medium text-muted transition-colors duration-150 hover:bg-paper hover:text-ink">
      <span className="relative shrink-0"><Icon name="clock" className="h-5 w-5 group-hover:text-primaryink"/>{waiting && <span aria-hidden="true" className="absolute -right-1 -top-1 h-2 w-2 rounded-full bg-primary"/>}</span>
      <span className="flex-1 text-left">Recents{waiting && <span className="sr-only">, something waits on you</span>}</span>
      <Icon name="chevronRight" className={`h-3.5 w-3.5 shrink-0 transition-transform duration-200 ${open ? "rotate-90" : ""}`}/></button></h2>
    <div id={list} className="pa-expand" data-open={open || undefined} inert={!open}><div>
    <ul className="max-h-[38vh] space-y-0.5 overflow-y-auto">{rows.map(r => <li key={r.key}><button type="button" aria-current={active === r.key ? "page" : undefined} data-tip={r.tip}
      onClick={() => { onOpen(r); onAnyClick?.() }}
      className={`${quiet} ${active === r.key ? "bg-primarybg text-ink" : "text-muted hover:bg-paper hover:text-ink"}`}>
      <span className="min-w-0 flex-1 truncate">{r.title}</span>
      {r.dot && <span aria-hidden="true" className="h-1.5 w-1.5 shrink-0 rounded-full bg-primary"/>}
      <span className="sr-only">{`. ${r.tip}${r.dot ? ". Waiting on you" : ""}`}</span>
    </button></li>)}</ul>
    </div></div>
  </section>}
  {!!links.length && <div className="pa-fade">{links}</div>}</>
}

function SideNav({me, expanded, overview, forecast, telemetry, settings, briefingBusy, forecastBusy, onOverview, onBriefing, onForecast, onTelemetry, onSettings, onAnyClick, recents, onRecents}: {me: Me, expanded: boolean, overview: boolean, forecast: boolean, telemetry: boolean, settings: boolean, briefingBusy: boolean, forecastBusy: boolean, onOverview?: () => void, onBriefing?: () => void, onForecast: () => void, onTelemetry: () => void, onSettings: () => void, onAnyClick?: () => void, recents?: RecentsProps, onRecents?: () => void}) {
  const row = (active: boolean) => `group flex w-full items-center gap-3 rounded-lg px-[10px] py-2.5 text-left text-sm transition-colors duration-150 ${active ? "bg-primarybg font-semibold text-ink" : "text-muted hover:bg-paper hover:text-ink"}`
  const label = (text: string) => <span className={expanded ? "truncate whitespace-nowrap pa-fade" : "sr-only"}>{text}</span>
  // A run still going shows a small dot (on the icon in the rail, at the row's end when open); the words are for screen readers.
  // Newly approved items show a still dot when that workspace is not open; busy wins when both apply.
  const dot = (cls: string, pulse = true) => <span aria-hidden="true" className={`h-2 w-2 shrink-0 rounded-full bg-primary ${pulse ? "motion-safe:animate-pulse" : ""} ${cls}`}/>
  const news = useApprovedNews()
  const item = (icon: IconName, text: string, active: boolean, go: () => void, busy = false, fresh = false) => {
    const mark = busy || (fresh && !active)
    return <button aria-current={active ? "page" : undefined} title={expanded ? undefined : busy ? `${text} · in progress` : mark ? `${text} · newly approved` : text} className={row(active)} onClick={()=>{go();onAnyClick?.()}}><span className="relative shrink-0"><Icon name={icon} className={`h-5 w-5 shrink-0 transition-colors ${active ? "text-primaryink" : "group-hover:text-primaryink"}`}/>{mark && !expanded && dot("absolute -right-1 -top-1", busy)}</span>{label(text)}{busy ? <span className="sr-only">, in progress</span> : mark && <span className="sr-only">, newly approved</span>}{mark && expanded && dot("ml-auto", busy)}</button>
  }
  return <div className="flex h-full flex-col">
    <div className="flex h-16 items-center gap-3 px-[14px]">
      <BrandMark/>
      {/* The mark is decorative; the product's name is spoken once, by the text beside it or, in the narrow rail, here */}
      {expanded ? <span className="pa-fade flex min-w-0 flex-1 items-baseline gap-1.5 whitespace-nowrap"><span className="truncate font-display text-[18px] font-bold tracking-tight">PharmAgentics</span><span className="text-xs font-medium text-muted">v2</span></span> : <span className="sr-only">PharmAgentics v2</span>}
    </div>
    <nav className="mt-2 space-y-1 px-3" aria-label="Workspaces">
      {onOverview && item("grid", "Overview", overview && !telemetry && !settings, onOverview)}
      {onBriefing && item("briefcase", "Weekly briefing", !overview && !forecast && !telemetry && !settings, onBriefing, briefingBusy, news.has("briefing"))}
      {me.lanes.forecast?.available && item("trend", "Forecast explanation", !overview && forecast && !telemetry && !settings, onForecast, forecastBusy, news.has("forecast"))}
      {me.evaluation && item("clipboard", "Evaluation", telemetry, onTelemetry)}
    </nav>
    {/* The foot has two groups, each under a hairline (Michael, 2026-12-02): the person's own work (Recents, All
        briefings, All reports), then the platform (Share feedback, Settings, at the bottom in every form of the sidebar). */}
    <div className="mt-auto shrink-0 space-y-2 px-3 pb-4 pt-4">
      {recents && (recents.rows.length > 0 || recents.viewAll.length > 0) && <div className="border-t border-rule pt-2">{expanded
        ? <Recents {...recents} onAnyClick={onAnyClick}/>
        : <div className="space-y-1">
          {onRecents && recents.rows.length > 0 && <button className={row(false)} title={recentsWaiting(recents) ? "Recents · something waits on you" : "Recents"} onClick={()=>{ focusRecentsNext = true; onRecents() }}>
            <span className="relative shrink-0"><Icon name="clock" className="h-5 w-5 shrink-0 transition-colors group-hover:text-primaryink"/>{recentsWaiting(recents) && dot("absolute -right-1 -top-1", false)}</span>
            <span className="sr-only">Recents{recentsWaiting(recents) ? ", something waits on you" : ""}: open the sidebar</span></button>}
          {/* in the rail, All briefings and All reports go straight to their lists, like the workspace icons */}
          {recents.viewAll.map(v => <button key={v.label} className={row(false)} title={v.label} onClick={()=>{ v.go(); onAnyClick?.() }}>
            <DocIcon label={v.mark} className="h-5 w-5 shrink-0 transition-colors group-hover:text-primaryink"/><span className="sr-only">{v.label}</span></button>)}
        </div>}</div>}
      <div className="space-y-1 border-t border-rule pt-2">
        <ShareFeedbackLink expanded={expanded} onOpen={onAnyClick}/>
        {item("gear", "Settings", settings, onSettings)}
      </div>
    </div>
  </div>
}

// The phone menu is a modal drawer: focus moves into it, Tab stays in it, Escape or the backdrop closes it, and focus
// goes back to the button that opened it.
function MobileNav({onClose, children}: {onClose: () => void, children: ReactNode}) {
  const drawer = useRef<HTMLDivElement>(null)
  useModalFocus(drawer, onClose)
  return <div className="fixed inset-0 z-40 flex md:hidden"><button tabIndex={-1} aria-label="Close navigation" className="pa-scrim pa-fade absolute inset-0" onClick={onClose}/>
    <div ref={drawer} role="dialog" aria-modal="true" aria-label="Navigation" tabIndex={-1} className="glass relative w-[280px] max-w-[85vw] overscroll-contain border-r border-rule pa-slide">{children}</div></div>
}

function Shell({me, onBriefingHome, onBriefFromOverview, children, startInForecast=false, briefingBusy=false, showing=null, onOpenBrief, onBriefingList}: {me: Me, onBriefingHome?: () => void, onBriefFromOverview?: (brand: string, territory: string, week: string) => void, children: ReactNode, startInForecast?: boolean, briefingBusy?: boolean,
  showing?: string | null, onOpenBrief?: (id: string) => void, onBriefingList?: () => void}) {
  const [mobileNav,setMobileNav] = useState(false)
  // The Overview workspace: every Briefing role has the item; a role that can open it starts there (it greets).
  const hasOverview = !!me.lanes.briefing
  const startInOverview = !!me.lanes.briefing?.actions.includes("overview") && !startInForecast
  const [overview,setOverview] = useState(startInOverview)
  const [overviewVisited,setOverviewVisited] = useState(startInOverview)
  const [forecastAsk,setForecastAsk] = useState<{question: string, brand?: string, n: number} | null>(null)
  const [forecast,setForecast] = useState(startInForecast)
  const [forecastVisited,setForecastVisited] = useState(startInForecast)  // once opened, the workspace stays mounted so a running investigation survives lane switches
  const [forecastBusy,setForecastBusy] = useState(false)
  const [telemetry,setTelemetry] = useState(false)
  const [settings,setSettings] = useState(false)  // the Settings workspace (per-browser display choices); like Evaluation it sits over the lanes, which stay mounted
  const forecastHome: ForecastSection = me.lanes.forecast?.actions.includes("run") ? "workbench" : "reports"
  const [forecastSection,setForecastSection] = useState<ForecastSection>(forecastHome)
  const [open,setOpen] = useState(readOpen)
  const toggle = () => setOpen(o => { try { window.localStorage.setItem(OPEN_KEY, o ? "0" : "1") } catch { /* a convenience only */ } return !o })
  const toggleNav = () => { if (window.matchMedia("(min-width: 768px)").matches) toggle(); else setMobileNav(true) }
  // The rail's clock: the sidebar opens (and stays open) with Recents unfolded
  const openRecents = () => { try { window.localStorage.setItem(OPEN_KEY, "1"); window.localStorage.setItem(RECENTS_OPEN_KEY, "1") } catch { /* a convenience only */ } setOpen(true) }
  useEffect(()=>{
    const key = (e: KeyboardEvent) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "b") { e.preventDefault(); toggleNav() } }
    window.addEventListener("keydown", key)
    return () => window.removeEventListener("keydown", key)
  },[])
  // Moving between workspaces is a page transition (motion.ts), as a tab change is.
  const goBriefing = onBriefingHome ? () => pageChange(() => { setTelemetry(false); setSettings(false); setOverview(false); setForecast(false); onBriefingHome() }) : undefined
  const goForecast = () => pageChange(() => { setTelemetry(false); setSettings(false); setOverview(false); setForecast(true); setForecastVisited(true); setForecastSection(forecastHome) })
  const goOverview = hasOverview ? () => pageChange(() => { setTelemetry(false); setSettings(false); setOverview(true); setOverviewVisited(true) }) : undefined
  // From a territory on the Overview: the New briefing form filled in, or the Forecast form with its question read.
  const briefFromOverview = onBriefFromOverview ? (brand: string, territory: string, week: string) => pageChange(() => {
    setOverview(false); setForecast(false); onBriefFromOverview(brand, territory, week) }) : undefined
  const forecastFromOverview = (brand: string, name: string, territory: string, week: string) => pageChange(() => {
    setOverview(false); setForecast(true); setForecastVisited(true); setForecastSection("workbench")
    setForecastAsk(a => ({question: forecastQuestion(brand, name, territory, week), brand, n: (a?.n ?? 0) + 1})) })
  // Recents (see loadRecents): reloaded when a run starts or ends, when what is open changes, on a move between
  // workspaces and when the window regains focus, so a brief sent or signed off moves up the list.
  const [recentRows,setRecentRows] = useState<RecentRow[]>([])
  const [forecastShowing,setForecastShowing] = useState<string | null>(null)
  const [forecastOpen,setForecastOpen] = useState<ForecastOpen | null>(null)
  const recentsKey = `${briefingBusy}|${forecastBusy}|${showing}|${forecastShowing}|${overview}|${forecast}|${telemetry}|${settings}`
  useEffect(()=>{
    let live = true
    const load = () => { void loadRecents(me).then(r=>{ if (live) setRecentRows(r) }) }
    load()
    window.addEventListener("focus", load)
    return ()=>{ live = false; window.removeEventListener("focus", load) }
  },[recentsKey])  // eslint-disable-line react-hooks/exhaustive-deps
  const toForecast = (o: Omit<ForecastOpen, "n">, section: ForecastSection) => pageChange(() => {
    setTelemetry(false); setSettings(false); setOverview(false); setForecast(true); setForecastVisited(true); setForecastSection(section)
    setForecastOpen(cur => ({...o, n: (cur?.n ?? 0) + 1})) })
  const openRecent = (r: RecentRow) => {
    if (r.kind === "brief") { setTelemetry(false); setSettings(false); setOverview(false); setForecast(false); onOpenBrief?.(r.id) }
    else toForecast({kind: r.kind, id: r.id}, r.kind === "run" ? "workbench" : "reports")
  }
  const viewAll = [
    ...(onBriefingList && me.lanes.briefing ? [{label: "All briefings", mark: "WB", go: () => pageChange(() => { setTelemetry(false); setSettings(false); setOverview(false); setForecast(false); onBriefingList() })}] : []),
    ...(me.lanes.forecast?.available ? [{label: "All reports", mark: "FE", go: () => toForecast({kind: "list", id: ""}, "reports")}] : []),
  ]
  const recentsActive = telemetry || settings || overview ? null : forecast ? forecastShowing : showing
  const recents: RecentsProps = {rows: recentRows, active: recentsActive, onOpen: openRecent, viewAll}
  const goTelemetry = () => pageChange(() => { setSettings(false); setTelemetry(true) })
  const goSettings = () => pageChange(() => { setTelemetry(false); setSettings(true) })
  const leader = !me.lanes.briefing?.views.includes("analyst") && !me.lanes.forecast?.views.includes("analyst")
  const title = settings ? "Settings" : telemetry ? "Evaluation" : overview ? "Overview" : forecast ? "Forecast explanation" : "Weekly briefing"
  useEffect(()=>{ document.title = `${title} · PharmAgentics` },[title])  // 2.4.2: the tab names the workspace that is open
  const content = useRef<HTMLElement>(null)
  const theme = useResolvedTheme()  // the toasts follow the app's theme
  // --rail is the width the sidebar occupies; .workspace-content uses it to centre on the whole page (0 on phones).
  return <ActiveWorkspace.Provider value={telemetry || settings || overview ? "evaluation" : forecast ? "forecast" : "briefing"}><SignedInName.Provider value={me.name}><FeedbackProvider where={forecast ? "forecast" : "briefing"}><div className={`flex h-dvh overflow-hidden text-ink max-md:[--shift:0px] ${open ? "[--shift:0px]" : "[--shift:64px]"}`}>
    <a href="#main-content" onClick={e=>{ e.preventDefault(); content.current?.focus() }} className="sr-only rounded-lg bg-primary text-sm font-semibold text-onprimary focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-50 focus:px-4 focus:py-2">Skip to content</a>
    <aside aria-label="Sidebar" className={`hidden shrink-0 overflow-hidden border-r border-rule bg-rail transition-[width] duration-300 ease-[cubic-bezier(0.16,1,0.3,1)] md:block ${open ? "w-[248px]" : "w-16"}`}>
      <SideNav me={me} expanded={open} overview={overview} forecast={forecast} telemetry={telemetry} settings={settings} briefingBusy={briefingBusy} forecastBusy={forecastBusy} onOverview={goOverview} onBriefing={goBriefing} onForecast={goForecast} onTelemetry={goTelemetry} onSettings={goSettings} recents={recents} onRecents={openRecents}/>
    </aside>
    {mobileNav && <MobileNav onClose={()=>setMobileNav(false)}><SideNav me={me} expanded overview={overview} forecast={forecast} telemetry={telemetry} settings={settings} briefingBusy={briefingBusy} forecastBusy={forecastBusy} onOverview={goOverview} onBriefing={goBriefing} onForecast={goForecast} onTelemetry={goTelemetry} onSettings={goSettings} onAnyClick={()=>setMobileNav(false)} recents={recents}/></MobileNav>}
    <main className="relative flex min-w-0 flex-1 flex-col">
      {/* The workspace band floats over the content, frosted: the page scrolls under it and shows through, blurred (2026-11-27) */}
      <header className="pa-frost absolute inset-x-0 top-0 z-30 flex h-16 items-center justify-between gap-3 border-b border-rule px-4 sm:px-5">
        <div className="flex min-w-0 items-center gap-2">
          <button type="button" onClick={toggleNav} aria-expanded={open} aria-label={open ? "Collapse the sidebar" : "Expand the sidebar"} title={`${open ? "Collapse" : "Expand"} the sidebar (Ctrl+B)`}
            className="grid h-9 w-9 place-items-center rounded-lg text-muted transition-colors hover:bg-paper hover:text-ink"><Icon name="panel" className="h-5 w-5"/></button>
          <h1 key={settings ? "s" : telemetry ? "t" : overview ? "o" : forecast ? "f" : "b"} className="pa-fade truncate text-lg font-bold sm:text-xl">{title}</h1>
        </div>
        <AccountMenu me={me}/>
      </header>
      <section ref={content} id="main-content" tabIndex={-1} aria-label={title} className="min-h-0 flex-1 scroll-pb-44 scroll-pt-20 overflow-y-auto pt-16 print:pt-0"><div hidden={overview || forecast || telemetry || settings}>{children}</div>{overviewVisited && <div hidden={!overview || telemetry || settings}><OverviewWorkspace me={me} onBrief={briefFromOverview} onForecast={forecastFromOverview}/></div>}{settings && <SettingsWorkspace me={me}/>}{telemetry && !settings && <TelemetryWorkspace label={<ClassLabel tab="evaluation.overview"/>} tester={me.tester}/>}{forecastVisited && <div hidden={overview || !forecast || telemetry || settings}><ForecastWorkspace me={me} section={forecastSection} onSection={setForecastSection} onBusy={setForecastBusy} ask={forecastAsk} openItem={forecastOpen} onShowing={setForecastShowing}/></div>}</section>
      <footer className="shrink-0 border-t border-rule px-5 py-2 text-center text-[11px] text-muted">PharmAgentics can make mistakes. Check important figures {leader ? "with the Commercial Analyst" : "against the evidence"}.</footer>
    </main>
    <Toaster theme={theme} position="bottom-right" closeButton toastOptions={{className: "glass !bg-transparent !text-ink !border !border-rule !font-sans !rounded-xl"}}/>
  </div></FeedbackProvider></SignedInName.Provider></ActiveWorkspace.Provider>
}

function Centered({children}: {children: ReactNode}) {
  return <div className="grid h-dvh place-items-center px-5 text-ink"><div className="pa-panel max-w-md rounded-xl border border-rule bg-sheet p-7 text-center"><div className="flex justify-center"><BrandMark size="lg"/></div>{children}</div></div>
}

// The intro line of a landing page, with a "How it works" disclosure at its right end: the button toggles an inline
// panel below it (aria-expanded/aria-controls); Escape inside the panel closes it and puts focus back on the button.
// `introId` lets the page send focus to the intro (tabIndex -1) after "Start a new briefing".
function IntroWithHow({introId, children}: {introId?: string, children: ReactNode}) {
  const [open,setOpen] = useState(false)
  const [shown,setShown] = useState(false)  // in the page: from the first open until a close has finished shrinking it
  const panel = useId()
  const button = useRef<HTMLButtonElement>(null)
  const close = () => { setOpen(false); if (motionReduced()) setShown(false); button.current?.focus() }
  const show = () => { setShown(true); requestAnimationFrame(()=>requestAnimationFrame(()=>setOpen(true))) }  // in the page first, then grown
  // Escape closes the panel from the button as well as from inside it.
  return <div onKeyDown={e=>{ if (e.key==="Escape" && open) { e.stopPropagation(); close() } }}>
    <div className="flex items-start justify-between gap-3">
      <p id={introId} tabIndex={introId ? -1 : undefined} className="min-w-0 text-sm text-muted outline-none">{children}</p>
      <button ref={button} type="button" aria-expanded={open} aria-controls={open ? panel : undefined} onClick={()=>open ? close() : show()} className="flex min-h-6 min-w-6 shrink-0 items-center justify-center gap-1.5 rounded-lg text-sm text-primaryink hover:underline"><Icon name="help" className="h-4 w-4"/><span className="max-sm:sr-only">How it works</span><Icon name="chevronRight" className={`h-3.5 w-3.5 transition-transform duration-200 ${open ? "rotate-90" : ""}`}/></button>
    </div>
    {shown && <div className="pa-expand" data-open={open || undefined} inert={!open} onTransitionEnd={e=>{ if (e.target===e.currentTarget && e.propertyName==="grid-template-rows" && !open) setShown(false) }}><div>
    <section id={panel} aria-label="How it works" className="mt-3 space-y-3 border-y border-rule py-4">
      <div className="flex items-center justify-between gap-3"><ClassLabel tab="briefing.how"/><button type="button" onClick={close} aria-label="Close How it works" className="grid h-8 w-8 place-items-center rounded-lg text-muted transition-colors hover:bg-paper hover:text-ink"><Icon name="close" className="h-4 w-4"/></button></div>
      <HowItWorks/>
    </section></div></div>}
  </div>
}

function SummaryCard({brief, preview=false}: {brief: LeadershipBrief, preview?: boolean}) {
  const approved = brief.review_status === "signed_off"  // the footer and the vote speak only for a signed-off brief
  return <><article className={`${PANEL} overflow-hidden pa-rise`}>
    <div className="border-b border-rule px-6 py-5">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 text-xs text-muted">
        <span>{preview ? "Leadership preview" : "Executive summary"}</span>
        <ClassLabel tab="briefing.view.leadership"/>
      </div>
      <h2 className="mt-2 text-2xl">{labelTerritory(brief.territory_id)}, {periodLabel(brief.week_start, brief.week_end)}</h2>
      <p className="mt-1.5 text-sm text-muted">{brief.brand_id} · data version {brief.data_version ?? "unavailable"}</p>
      <div className="mt-3 flex flex-wrap items-center gap-2">
        {brief.review_status==="signed_off" ? <span className={`${TAG} border-ok text-ok`}><Icon name="check" className="h-3.5 w-3.5"/>Signed off · {labelTime(brief.reviewed_at)}</span> : <span className={`${TAG} border-edge text-ink`}>{REVIEW_CHIP[brief.review_status][1]}</span>}
        {brief.abstained && <LowConfidence briefId={brief.brief_id} sections={brief.sections}/>}
        {!brief.sections?.length && <span className={`${TAG} border-edge text-muted`} title="Saved before the memo layout, so it appears as plain text.">Earlier format</span>}
      </div>
      {brief.process_summary && <p className="mt-3 text-xs text-muted">{processLine(brief.process_summary, brief.reviewed_at)}</p>}
    </div>
    <div className="px-6 py-6">{brief.sections?.length ? <Memo sections={brief.sections} briefId={brief.brief_id} definition={brief.definition} labelWeek={labelWeek} budgetNote={brief.budget_note}/> : <pre className="max-w-[68ch] whitespace-pre-wrap break-words font-sans text-[16px] leading-[1.65] text-ink">{longDates(brief.summary)}</pre>}</div>
    <div className="border-t border-rule px-6 py-4 text-xs text-muted">{approved
      ? "Every figure comes from the signed-off brief. Evidence and source queries stay with the analytics team."
      : "This brief has not been signed off by the Insights Manager yet. Its figures can change before it is. Evidence and source queries stay with the analytics team."}</div>
  </article>
  {approved && <AnswerFeedback lane="briefing" refId={brief.brief_id} view="leadership" agent={brief.engine==="agent"}/>}</>
}

// A short, warm start to each workspace, from the viewer's own clock.
// The signed-in person's name, from /api/me (the persona's first name in the realm: Ace, Diana, Miranda, Tester).
const SignedInName = createContext("")

function Greeting({detail}: {detail?: string}) {
  const h = new Date().getHours()
  const first = useContext(SignedInName).trim().split(/\s+/)[0]
  const part = (h < 5 ? "Working late" : h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening") + (first ? `, ${first}` : "")
  // A greeting is not a section heading, so it is a paragraph; the h1 in the header names the page. No full stop (Michael, 2026-11-27).
  return <div className="pa-fade"><p className="font-display text-[2rem] font-bold leading-[1.25] tracking-[-0.02em]"><span className="pa-mark">{part}</span></p>{detail && <p className="mt-3 text-sm text-muted">{detail}</p>}</div>
}

// An agent job's real progress: the server reports queued, then running; the result arrives when it is done and
// has passed the traceability check. The clock is the real elapsed time; nothing here is simulated.
function JobProgress({kind, status, note}: {kind: "triage" | "brief", status: "queued" | "running", note: string | null}) {
  const [start] = useState(() => Date.now())
  const [now,setNow] = useState(() => Date.now())
  useEffect(()=>{ const t = setInterval(()=>setNow(Date.now()), 1000); return ()=>clearInterval(t) },[])
  const secs = Math.floor((now - start) / 1000)
  const steps = [
    ["queued", "Queued"],
    ["running", kind === "triage" ? "The manager is reviewing the plan" : "The agent team is investigating"],
    ["check", "Every number checked against its source, then shown to you"],
  ] as const
  const at = status === "queued" ? 0 : 1
  return <section role="status" aria-live="polite" className={`${PANEL} pa-fade p-6`}>
    <div className="flex items-baseline justify-between gap-3"><h3 className="text-sm font-semibold">{kind === "triage" ? "Preparing the plan" : "Writing the briefing"}</h3><span className="text-xs tabular-nums text-muted">{Math.floor(secs / 60)}:{String(secs % 60).padStart(2, "0")}</span></div>
    <ol className="mt-4 space-y-3">{steps.map(([id, text], i) => <li key={id} className={`flex items-center gap-3 text-sm transition-colors duration-300 ${i < at ? "text-muted" : i === at ? "font-medium text-ink" : "text-muted"}`}>
      <span aria-hidden="true" className="grid h-5 w-5 shrink-0 place-items-center">
        {i < at ? <svg viewBox="0 0 24 24" className="pa-draw h-4 w-4 text-primaryink" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>
          : i === at ? <span className="h-2 w-2 rounded-full bg-primary pa-pulse"/> : <span className="h-2 w-2 rounded-full border border-edge"/>}
      </span>{text}</li>)}</ol>
    {note && <p className="mt-4 text-xs text-muted">{note}</p>}
  </section>
}

function ListSkeleton({rows=3}: {rows?: number}) {
  return <div role="status" className={`${PANEL} divide-y divide-rule`}><span className="sr-only">Loading…</span>{Array.from({length: rows}, (_, i) => <div key={i} className="space-y-2 px-5 py-4"><div className="pa-skeleton h-3.5 w-1/2"/><div className="pa-skeleton h-3 w-1/3"/></div>)}</div>
}

function PublishedList({onOpen}: {onOpen: (id: string, from?: Element | null) => void}) {
  const {items, error, isNew} = useApprovedList<PublishedBrief>("briefing", true, listPublished, b=>b.reviewed_at)
  if (error) return <Notice tone="error" role="alert">{error}</Notice>
  if (!items) return <ListSkeleton/>
  if (!items.length) return <p className="text-sm text-muted">No signed-off briefings yet. A briefing appears here once the Insights Manager signs it off.</p>
  return <ul className={`${PANEL} pa-stagger divide-y divide-rule`}>{items.map(b=><li key={b.brief_id}><button onClick={e=>onOpen(b.brief_id, e.currentTarget.querySelector("[data-title]"))} className="group flex w-full items-center justify-between gap-4 px-5 py-3.5 text-left transition-colors hover:bg-paper/60">
    <span className="min-w-0"><span data-title className="block w-fit text-sm">{b.brand_id} · {labelTerritory(b.territory_id)}, {periodLabel(b.week_start, b.week_end)}</span><span className="mt-0.5 block text-xs text-muted">{isNew(b) && <><span className="font-semibold text-primaryink">New</span> · </>}Signed off {labelTime(b.reviewed_at)}{b.abstained ? " · unresolved findings" : ""}</span></span>
    <Icon name="chevronRight" className="h-4 w-4 shrink-0 text-muted transition-transform duration-200 group-hover:translate-x-0.5 group-hover:text-primaryink"/></button></li>)}</ul>
}

// The audit trail of a brief: every send, return and sign-off, with the comment and the flags kept (brief-005).
function ReviewHistory({trail}: {trail: TrailEntry[] | undefined}) {
  if (!trail?.length) return null
  return <details className="mt-4 text-xs">
    <summary className="cursor-pointer font-medium text-muted">Review history ({trail.length})</summary>
    <ol className="mt-2 space-y-2">{trail.map((e, i) => <li key={i} className="border-l border-rule pl-3">
      <p><span className="font-medium text-ink">{PERSONA_NAME[e.persona] ?? e.persona}</span> {TRAIL_WORD[e.action] ?? e.action} · <span className="text-muted">{labelTime(e.at)}</span></p>
      {e.comment && <p className="mt-0.5 text-ink">“{e.comment}”</p>}
      {!!e.flags?.length && <ul className="mt-0.5 list-disc pl-4 text-muted">{e.flags.map(f=><li key={f.claim}><span className="font-mono text-ink">{f.value}</span>{f.note ? ` · ${f.note}` : " · flagged as wrong"}</li>)}</ul>}
    </li>)}</ol>
  </details>
}

// While a reason or comment box is open on the brief, the bars that float over its foot (the feedback card, the open
// follow-up thread and the question bar) stop floating: they sit at the end of the page, as plain content, so they never
// cover the box or its buttons. Nothing above them moves, so a click in progress still lands. See `html[data-bars-parked]` in index.css.
function useParkedBars(active: boolean) {
  useEffect(() => {
    if (!active) return
    const root = document.documentElement
    root.setAttribute("data-bars-parked", "")
    return () => root.removeAttribute("data-bars-parked")
  }, [active])
}

// P1: send the brief for sign-off, or reject it. Once the Insights Manager has signed it off it is frozen.
function ReviewPanel({result, onChange, onOpen}: {result: BriefingResult, onChange: (r: BriefingResult) => void, onOpen: (evidenceId: string) => void}) {
  const [reason,setReason] = useState("")
  const [rejecting,setRejecting] = useState(false)
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState<string | null>(null)
  const state = result.review_status
  const reasonBox = useRef<HTMLDivElement>(null)
  useParkedBars(rejecting)
  useEffect(()=>{ if (rejecting) reasonBox.current?.scrollIntoView({block: "nearest"}) },[rejecting])  // after the bars are parked: the box and its buttons are on screen
  const decide = async (decision: "sent" | "rejected") => {
    setBusy(true); setError(null)
    try { const r = await reviewBrief(result.brief_id, decision, reason); onChange(r); setRejecting(false); setReason(""); toast.success(decision==="sent" ? "Sent for sign-off. The Insights Manager can now open it." : "Rejected. It stays hidden from everyone but you.") }
    catch(e) { setError(message(e)) } finally { setBusy(false) }
  }
  const status: Record<ReviewStatus, string> = {
    draft: "The Insights Manager sees this briefing only after you send it for sign-off; the Brand Director and the Marketer only after they have signed it off.",
    sent: `Sent for sign-off ${labelTime(result.reviewed_at)}. Waiting for the Insights Manager.`,
    returned: `Returned by the Insights Manager ${labelTime(result.returned?.at ?? null)}. Read their comment, rerun the briefing if you change it, then send it again.`,
    signed_off: `Signed off ${labelTime(result.signed_off_at ?? result.reviewed_at)}. It is frozen: the Brand Director and the Marketer read it as it is.`,
    rejected: `Rejected ${labelTime(result.reviewed_at)}${result.review_reason ? ` · “${result.review_reason}”` : ""}. You can still send it for sign-off.`,
  }
  const note = result.returned
  return <section className="border-t border-rule px-6 py-5">
    <h3 className="text-sm font-semibold">Your review</h3>
    <p className="mt-1 text-xs text-muted">{status[state]}</p>
    {note && <Notice tone="warn" title="Returned by the Insights Manager" className="mt-3">
      {note.comment && <p className="mt-1">{note.comment}</p>}
      {!!note.flags?.length && <ul className="mt-2 space-y-1.5">{note.flags.map(f=><li key={f.claim} className="text-xs"><button type="button" onClick={()=>onOpen(f.evidence_id)} className="font-mono font-medium text-primaryink underline underline-offset-4">{f.value}</button>{f.note ? ` · ${f.note}` : " · flagged as wrong"}</li>)}</ul>}
    </Notice>}
    {state !== "signed_off" && (rejecting ? <div ref={reasonBox} className="mt-3 space-y-2">
      <label className="block text-xs font-medium text-muted" htmlFor="reject-reason">Reason for rejecting (required)</label>
      <textarea id="reject-reason" value={reason} onChange={e=>setReason(e.target.value)} maxLength={500} rows={2} className={FIELD}/>
      <div className="flex justify-end gap-2"><button onClick={()=>setRejecting(false)} className={BTN2}>Cancel</button><button disabled={busy || !reason.trim()} onClick={()=>void decide("rejected")} className={`${BTN2} border-neg text-neg! hover:bg-paper`}>Reject briefing</button></div>
    </div> : <div className="mt-3 flex flex-wrap justify-end gap-2">
      <button disabled={busy || state==="rejected"} onClick={()=>setRejecting(true)} className={`${BTN2} text-neg!`}>Reject…</button>
      <button disabled={busy || state==="sent"} onClick={()=>void decide("sent")} className={BTN}>{state==="returned" ? "Send for sign-off again" : "Send for sign-off"}</button>
    </div>)}
    {error && <p role="alert" className="mt-2 text-xs text-neg">{error}</p>}
    <ReviewHistory trail={result.review_trail}/>
  </section>
}

// P2: sign a brief off, or return it to the analyst with a comment and, if wanted, flags on single numbers. The flags are
// picked in the evidence drawer (click a number); they are sent with the return and stay in the brief's trail.
function SignoffPanel({result, flags, onChange}: {result: BriefingResult, flags: Record<number, string>, onChange: (r: BriefingResult) => void}) {
  const [comment,setComment] = useState("")
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState<string | null>(null)
  const [inside,setInside] = useState(false)  // focus is in the comment box or on its buttons
  const state = result.review_status
  useParkedBars(state === "sent" && (inside || !!comment.trim()))
  const marked = Object.keys(flags).map(Number).sort((a, b) => a - b)
  const decide = async (decision: "signed_off" | "returned") => {
    setBusy(true); setError(null)
    try {
      const r = await signoffBrief(result.brief_id, decision, comment, decision === "returned" ? marked.map(i => ({claim: i, note: flags[i].trim() || null})) : [])
      onChange(r); setComment("")
      toast.success(decision === "signed_off" ? "Signed off. The Brand Director and the Marketer can now open it." : "Returned to the Commercial Analyst with your comment.")
    } catch(e) { setError(message(e)) } finally { setBusy(false) }
  }
  const done: Partial<Record<ReviewStatus, string>> = {
    signed_off: `Signed off ${labelTime(result.signed_off_at ?? result.reviewed_at)}. It is frozen: the Brand Director and the Marketer read it as it is.`,
    returned: `Returned ${labelTime(result.returned?.at ?? null)}. The Commercial Analyst reruns it and sends it again.`,
  }
  return <section className="border-t border-rule px-6 py-5">
    <h3 className="text-sm font-semibold">Your sign-off</h3>
    {state !== "sent" ? <p className="mt-1 text-xs text-muted">{done[state] ?? "This briefing is not waiting for sign-off."}</p> : <>
      <p className="mt-1 text-xs text-muted">The Brand Director and the Marketer see this briefing only after you sign it off. To mark a number as wrong, click it and choose “Flag this number as wrong”.</p>
      {!!marked.length && <ul className="mt-3 space-y-1 text-sm" aria-label="Numbers you flagged">{marked.map(i => <li key={i}><Flag><span className="font-mono">{result.claims[i]?.value}</span>{flags[i].trim() ? ` · ${flags[i].trim()}` : " · flagged as wrong"}</Flag></li>)}</ul>}
      <div onFocus={()=>setInside(true)} onBlur={e=>{ if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setInside(false) }}>
      <label className={`${LABEL} mt-3`}>Comment (needed to return it)<textarea value={comment} onChange={e=>setComment(e.target.value)} onFocus={e=>e.currentTarget.scrollIntoView({block: "nearest"})} maxLength={1000} rows={3} className={`${FIELD} mt-0.5`}/></label>
      <div className="mt-3 flex flex-wrap justify-end gap-2">
        <button disabled={busy || !comment.trim()} onClick={()=>void decide("returned")} className={BTN2}>Return to the analyst</button>
        <button disabled={busy} onClick={()=>void decide("signed_off")} className={BTN}>Sign off</button>
      </div></div>
    </>}
    {error && <p role="alert" className="mt-2 text-xs text-neg">{error}</p>}
    <ReviewHistory trail={result.review_trail}/>
  </section>
}

// The sign-off queue: for the Insights Manager the briefs waiting for them, returned and signed off; for the analyst the
// ones out for sign-off and the ones returned to them (nothing is shown when there are none).
function QueueList({mode, onOpen}: {mode: "analyst" | "insights", onOpen: (id: string, from?: Element | null) => void}) {
  const [rows,setRows] = useState<QueueRow[] | null>(null)
  const [error,setError] = useState<string | null>(null)
  useEffect(()=>{
    let live = true
    listQueue().then(r=>{ if (live) setRows(r) }).catch(e=>{ if (live) setError(message(e)) })
    return ()=>{ live = false }
  },[])
  if (error) return <Notice tone="error" role="alert">{error}</Notice>
  if (!rows) return <ListSkeleton/>
  const groups: [QueueRow["review_status"], string, string][] = mode === "insights"
    ? [["sent", "Waiting for your sign-off", "Nothing is waiting for your sign-off."], ["returned", "Returned to the analyst", "Nothing you returned is waiting for a rerun."], ["signed_off", "Signed off", "Nothing signed off yet on this data release."]]
    : [["returned", "Returned to you", ""], ["sent", "Out for sign-off", ""]]
  const when = (r: QueueRow) => r.review_status === "signed_off" ? `Signed off ${labelTime(r.signed_off_at)}` : r.review_status === "returned" ? `Returned ${labelTime(r.returned_at)}${mode === "analyst" ? " · open it to read the comment" : ""}` : `Sent ${labelTime(r.sent_at)}`
  const shown = groups.filter(([k,, empty]) => rows.some(r=>r.review_status===k) || empty)
  if (!shown.length) return null
  return <div className="space-y-6">{shown.map(([k, title, empty]) => { const list = rows.filter(r=>r.review_status===k)
    return <section key={k}><h3 className="text-sm font-semibold">{title}</h3>
      {list.length ? <ul className={`${PANEL} pa-stagger mt-2 divide-y divide-rule`}>{list.map(r=><li key={r.brief_id}><button onClick={e=>onOpen(r.brief_id, e.currentTarget.querySelector("[data-title]"))} className="group flex w-full items-center justify-between gap-4 px-5 py-3.5 text-left transition-colors hover:bg-paper/60">
        <span className="min-w-0"><span data-title className="block w-fit text-sm">{r.brand_id} · {labelTerritory(r.territory_id)}, {periodLabel(r.week_start, r.week_end)}</span><span className="mt-0.5 block text-xs text-muted">{when(r)}{r.abstained ? " · unresolved findings" : ""}</span></span>
        <Icon name="chevronRight" className="h-4 w-4 shrink-0 text-muted transition-transform duration-200 group-hover:translate-x-0.5 group-hover:text-primaryink"/></button></li>)}</ul>
        : <p className="mt-2 text-sm text-muted">{empty}</p>}
    </section> })}</div>
}

// Your briefings (Michael, 2026-11-27), laid out as Forecast's Your reports: what leadership sees on top, then what
// needs you (returned with a comment, drafts, and a run still going), then what is with the reviewer; rejected briefs
// fold away. A brief made and left stays here to open, so nothing is run twice.
type RunningRow = {title: string, note: string, go: () => void}
const mineLine = (r: MineRow) => r.review_status === "returned" ? `Returned ${labelTime(r.returned_at)} · open it to read the comment`
  : r.review_status === "draft" ? `Draft · made ${labelTime(r.created_at)}` : r.review_status === "sent" ? `Sent for sign-off ${labelTime(r.sent_at)}`
  : r.review_status === "rejected" ? `Rejected ${labelTime(r.rejected_at)}` : `Signed off ${labelTime(r.signed_off_at)}`
// A release-wide Promotion review covers every week of the release, so its row names that, not its latest week.
const mineScope = (r: MineRow) => `${r.brand_id} · ${labelTerritory(r.territory_id)}, ${r.promotion_review ? "release-wide Promotion review" : periodLabel(r.week_start, r.week_end)}`
function MineList({rows, live, onOpen, byQuestion=false}: {rows: MineRow[], live?: RunningRow | null, onOpen: (id: string, from?: Element | null) => void, byQuestion?: boolean}) {
  const chevron = <Icon name="chevronRight" className="h-4 w-4 shrink-0 text-muted transition-transform duration-200 group-hover:translate-x-0.5 group-hover:text-primaryink"/>
  const rowClass = "group flex w-full items-center justify-between gap-4 px-5 py-3.5 text-left transition-colors hover:bg-paper/60"
  return <ul className={`${PANEL} pa-stagger mt-2 divide-y divide-rule`}>
    {live && <li><button type="button" onClick={live.go} className={rowClass}><span className="min-w-0"><span className="block text-sm">{live.title}</span><span className="mt-0.5 block text-xs text-muted">{live.note}</span></span>{chevron}</button></li>}
    {rows.map(r=><li key={r.brief_id}><button onClick={e=>onOpen(r.brief_id, e.currentTarget.querySelector("[data-title]"))} className={rowClass}>
      <span className="min-w-0"><span data-title className="block w-fit text-sm">{byQuestion ? r.question : `${mineScope(r)}`}</span><span className="mt-0.5 block text-xs text-muted">{byQuestion && `${mineScope(r)} · `}{mineLine(r)}{r.abstained ? " · unresolved findings" : ""}</span></span>{chevron}</button></li>)}</ul>
}

// Under the New briefing form, as Forecast lists its questions under New explanation (Michael, 2026-11-27): each brief
// this login started from a question (typed in the bar, or an example), newest first, the question as its title. A
// brief made from the form alone carries the form's own wording and is listed only under Your briefings.
const FORM_QUESTION = "Generate the weekly brand-performance briefing.", PROMOTION_QUESTION = "Review promotion across the release."
const asked = (q?: string | null): q is string => !!q && ![FORM_QUESTION, PROMOTION_QUESTION, "What changed this week?"].includes(q)
function BriefingQuestions({onOpen, running}: {onOpen: (id: string, from?: Element | null) => void, running?: RunningRow | null}) {
  const [rows,setRows] = useState<MineRow[] | null>(null)
  const [error,setError] = useState<string | null>(null)
  useEffect(()=>{
    let live = true
    listMine().then(r=>{ if (live) setRows(r.filter(x=>asked(x.question))) }).catch(e=>{ if (live) setError(message(e)) })
    return ()=>{ live = false }
  },[])
  return <section><h3 className="text-sm font-semibold">Your briefing questions</h3>
    {error ? <div className="mt-2"><Notice tone="error" role="alert">{error}</Notice></div> : rows === null ? <div className="mt-2"><ListSkeleton/></div>
      : rows.length || running ? <MineList rows={rows} live={running} onOpen={onOpen} byQuestion/>
      : <p className="mt-2 text-sm text-muted">No briefing questions yet. Ask one in the bar at the bottom, or start from an example above.</p>}
  </section>
}

// Example questions for the New briefing form, as Forecast has under its question box. Each reads into the form like a
// typed question (the brand stays the form's); nothing runs until Generate.
const BRIEF_EXAMPLES = [
  "Latest week: How did the brand do, and what drove it?",
  "Week of Aug 24, 2026, Southeast: What drove the change?",
  "Jun to Aug 2026, Pacific: How did new patients (NBRx) trend?",
  "Sep 2026, New England: Compare with the same weeks last year",
  "Latest week, Mountain: Compare with the previous 8 weeks",
  "Did the promotion lift TRx across the release?",
]

function YourBriefings({onOpen, running}: {onOpen: (id: string, from?: Element | null) => void, running?: RunningRow | null}) {
  const [rows,setRows] = useState<MineRow[] | null>(null)
  const [error,setError] = useState<string | null>(null)
  useEffect(()=>{
    let live = true
    listMine().then(r=>{ if (live) setRows(r) }).catch(e=>{ if (live) setError(message(e)) })
    return ()=>{ live = false }
  },[])
  const of = (...states: MineRow["review_status"][]) => (rows ?? []).filter(r=>states.includes(r.review_status))
  const needs = [...of("returned"), ...of("draft")], waiting = of("sent"), rejected = of("rejected")
  const list = (xs: MineRow[], live?: typeof running) => <MineList rows={xs} live={live} onOpen={onOpen}/>
  return <div className="space-y-8">
    <section><h3 className="text-sm font-semibold">Approved</h3><p className="mt-0.5 text-xs text-muted">What the Brand Director and the Marketer can open: briefings the Insights Manager signed off, on the current data release.</p><div className="mt-2"><PublishedList onOpen={onOpen}/></div></section>
    {error ? <Notice tone="error" role="alert">{error}</Notice> : rows === null ? <ListSkeleton/> : <>
      <section><h3 className="text-sm font-semibold">Needs you</h3>{needs.length || running ? list(needs, running) : <p className="mt-2 text-sm text-muted">Nothing needs you. A briefing you generate stays here until you send it for sign-off.</p>}</section>
      <section><h3 className="text-sm font-semibold">With the reviewer</h3>{waiting.length ? list(waiting) : <p className="mt-2 text-sm text-muted">Nothing is out for sign-off.</p>}</section>
      {!!rejected.length && <details className={`${PANEL} p-5`}><summary className="cursor-pointer text-sm font-semibold">Rejected ({rejected.length})</summary>{list(rejected)}</details>}
    </>}
  </div>
}

// brief-002 US8: the code triage plan, reviewed by the analyst before stage 4 runs.
const QUESTIONS = [["decision","Decision"],["population","Population"],["granularity","Granularity"],["time","Time"]] as const
const LOW_CONFIDENCE_FLAG = "The manager marked its plan low-confidence."  // plan.py's flag line; the Confidence line says it better

function TriageReview({plan, busy, onApprove}: {plan: TriagePlan, busy: boolean, onApprove: (d: TriageDecision) => void}) {
  const proposed = plan.stories.filter(c=>c.proposed==="investigate").map(c=>c.id)
  // Agent plans start from the manager's plan (A1); P1 can still restore what the manager dropped.
  const start = plan.engine==="agent" && plan.manager_order ? plan.manager_order : proposed
  const startOrder = [...start, ...proposed.filter(id=>!start.includes(id))]
  const [order,setOrder] = useState<string[]>(startOrder)
  const [kept,setKept] = useState<Set<string>>(new Set(start))
  useEffect(()=>{setOrder(startOrder);setKept(new Set(start))},[plan.plan_id, plan.manager_order?.join()])  // eslint-disable-line react-hooks/exhaustive-deps
  const byId = new Map(plan.stories.map(c=>[c.id,c]))
  const move = (id: string, by: -1 | 1) => setOrder(o => { const i=o.indexOf(id), j=i+by; if(j<0||j>=o.length) return o; const n=[...o]; [n[i],n[j]]=[n[j],n[i]]; return n })
  const toggle = (id: string) => setKept(k => { const n=new Set(k); if(n.has(id)) n.delete(id); else n.add(id); return n })
  const decision: TriageDecision = {plan_id: plan.plan_id, stories: order.filter(id=>kept.has(id))}
  const changed = decision.stories.join() !== start.join()
  const over = plan.stories.filter(c=>c.proposed==="over_cap")
  return <div className="space-y-5 pa-rise">
    <div className="pa-panel rounded-xl bg-sheet px-6 py-5 border border-rule">
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs"><span className="font-semibold uppercase tracking-[0.06em] text-human">Triage review · your decision</span><span className="text-muted">Proposed by code</span></div>
      <h2 className="mt-3 text-lg font-semibold">What should this brief investigate?</h2>
      <p className="mt-1 text-sm text-muted">Code screened every territory and proposes the stories below, ranked by impact. Keep, drop or reorder them; investigation runs only on what you approve, in your order.</p>
      <details className="mt-4 rounded-xl bg-paper p-4 text-sm"><summary className="cursor-pointer font-medium">What stages 1 to 3 found (data health, restatements, KPIs)</summary><pre className="mt-3 whitespace-pre-wrap break-words font-sans text-[13px] leading-relaxed text-ink">{plan.context}</pre></details>
      {plan.engine==="agent" && plan.state==="TRIAGE_REVIEW" && (() => {
        // Confidence is the manager's own rating of its triage plan (manager_triage.md); explain it rather than echo
        // plan.py's bare flag line (Michael, 2026-11-29). It is not a story's confidence, which code sets later.
        const low = plan.manager_confidence === "low"
        const detail = <>
        {plan.manager_confidence && <p className="mt-1"><span className="font-medium">Confidence: {low ? "low" : "high"}.</span> {low
          ? "The manager's own rating of this plan (which stories to keep, their order, which drivers to test first), not of any figure. Low means it is unsure the plan is right, for example when two stories may share one cause or the question asks about a story it would drop. Nothing runs until you approve, and code checks every call either way."
          : "The manager's own rating of this plan (which stories to keep, their order, which drivers to test first), not of any figure."}</p>}
        {plan.flags?.filter(f=>f!==LOW_CONFIDENCE_FLAG).map((f,i)=><p key={i} className="mt-1">{f}</p>)}
        {plan.corrections?.map((f,i)=><p key={`c${i}`} className="mt-1"><span className="font-medium">Rule applied by code:</span> {f}</p>)}
        {plan.manager_note && <p className="mt-1">Manager's note: {plan.manager_note}</p>}
        {low && <p className="mt-1 text-muted">Each story's own confidence (High, Medium or Low) comes later, from code's driver checks.</p>}
      </>
        return plan.flagged
          ? <Notice tone="warn" className="mt-4" title={<>Check the manager's plan before you approve<span className="font-normal text-ink"> · agent ({modelName(plan.model)})</span></>}>{detail}</Notice>
          : <div className="mt-4 rounded-xl border border-rule bg-paper p-4 text-sm text-ink"><p className="font-medium">The manager kept code's plan<span className="font-normal"> · agent ({modelName(plan.model)})</span></p>{detail}</div> })()}
    </div>
    {plan.state==="OUT_OF_SCOPE" ? <Notice tone="warn" title="The data cannot answer this question as asked." className="px-6 py-5"><p className="mt-1">{plan.scope}</p><p className="mt-2">The brief will state this and give the scripted brief for the week. No investigation runs.</p></Notice> :
    plan.state!=="TRIAGE_REVIEW" ? <div className="pa-panel rounded-xl bg-sheet px-6 py-5 text-sm border border-rule">{plan.promotion_review ? "The review will compare coverage lapses and recoveries across the release." : plan.state==="CALENDAR" ? "Calendar week: lower volume is expected, so code opens no story." : "Routine week: code found no material change, so there is no story to triage."}</div> :
    <ol className="space-y-3">{order.map((id, i)=>{ const c=byId.get(id)!; const on=kept.has(id); return <li key={id} className={`${on ? PANEL : "rounded-xl border border-dashed border-edge bg-sheet"} p-5`}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0"><div className="text-xs uppercase tracking-widest text-muted">{on ? `Story ${decision.stories.indexOf(id)+1}` : "Left out"} · code rank {c.rank}</div><h3 className={`mt-1 text-base font-semibold ${on ? "" : "text-muted"}`}>{c.title}</h3></div>
        <div className="flex shrink-0 items-center gap-1">
          <button aria-label={`Move ${c.title} up`} disabled={i===0} onClick={()=>move(id,-1)} className="grid h-9 w-9 place-items-center rounded-lg border border-edge text-sm transition-colors hover:bg-paper disabled:border-rule disabled:text-muted">↑</button>
          <button aria-label={`Move ${c.title} down`} disabled={i===order.length-1} onClick={()=>move(id,1)} className="grid h-9 w-9 place-items-center rounded-lg border border-edge text-sm transition-colors hover:bg-paper disabled:border-rule disabled:text-muted">↓</button>
          <label className="ml-2 flex min-h-9 cursor-pointer items-center gap-2 text-sm"><input type="checkbox" checked={on} onChange={()=>toggle(id)} className="h-4 w-4 max-sm:h-6 max-sm:w-6"/>Investigate</label>
        </div>
      </div>
      <p className="mt-3 text-sm leading-relaxed">{longDates(c.what_moved)}</p>
      {c.manager && <p className="mt-2 rounded-lg bg-paper px-3 py-2 text-[13px] text-ink"><span className="font-medium">Manager (agent):</span> {c.manager.keep ? `keeps it as story ${c.manager.position}` : `drops it${c.manager.why ? `: ${c.manager.why}` : ""}`}{c.manager.hypotheses.length ? ` · tests in this order: ${c.manager.hypotheses.join(", ")}` : ""}</p>}
      <dl className="mt-3 grid gap-x-4 gap-y-2 text-[13px] sm:grid-cols-[110px_1fr]">{QUESTIONS.map(([k,label])=><div key={k} className="contents"><dt className="font-medium text-muted">{label}</dt><dd className="leading-relaxed">{longDates(c[k])}</dd></div>)}</dl>
    </li>})}</ol>}
    {(over.length>0 || plan.dropped.length>0) && <div className={`${PANEL} px-6 py-5 text-sm`}>
      <h3 className="font-semibold">Dropped by code</h3><p className="mt-1 text-xs text-muted">These follow the rules; they cannot be added back to this brief.</p>
      <ul className="mt-3 space-y-1.5">{over.map(c=><li key={c.id}><span className="font-medium">{c.title}</span> <span className="text-muted">· over the story cap of this brief</span></li>)}{plan.dropped.map(d=><li key={d.territory}><span className="font-medium">{d.territory}</span> <span className="text-muted">· {d.reason}</span></li>)}</ul>
    </div>}
    <div className="flex flex-wrap items-center gap-3">
      <button disabled={busy} onClick={()=>onApprove(decision)} className={BTN}>{plan.state!=="TRIAGE_REVIEW" ? "Write the brief" : changed ? "Approve my changes and investigate" : "Approve plan and investigate"}</button>
      {changed && <span className="text-xs text-muted">Your changes are recorded as your calls in the brief's triage record.</span>}
    </div>
  </div>
}

// brief-002 US7: who did each of the seven stages (Briefing Architecture §6 states, §9 modes).
const ACTOR = {code:["Code","border-edge text-ink"], agent:["Agent","border-edge text-ink"], llm:["LLM step","border-edge text-ink"], human:["Person","border-human/60 text-human"]} as const

function FlowPanel({flow, triage}: {flow: Stage[], triage?: TriageRecord | null}) {
  return <details className="pa-panel rounded-xl bg-sheet px-6 py-5 border border-rule">
    <summary className="cursor-pointer text-sm font-semibold">How this brief was made</summary>
    <ol className="mt-4 space-y-3">{flow.map(s=><li key={s.stage} className="grid gap-1 sm:grid-cols-[28px_1fr]">
      <span className="font-mono text-xs text-muted">{s.stage}</span>
      <div><div className="flex flex-wrap items-center gap-2"><span className="text-sm font-medium">{s.name}</span>{s.states.map(st=><span key={st} className="rounded bg-paper px-1.5 py-0.5 font-mono text-[10px] text-muted border border-rule">{st}</span>)}</div>
        <div className="mt-1 flex flex-wrap gap-1.5">{s.actors.length ? s.actors.map((a,i)=><span key={i} className={`${chip} ${ACTOR[a.kind][1]}`}>{ACTOR[a.kind][0]}: {plainModels(a.name)}</span>) : <span className="text-xs text-muted">Skipped</span>}</div>
        <p className="mt-1 text-xs text-muted">{s.note}</p></div>
    </li>)}</ol>
    {triage && <div className="mt-5 border-t border-rule pt-4"><h4 className="text-xs font-semibold uppercase tracking-wider text-muted">Triage record</h4>
      <ul className="mt-2 space-y-1 text-xs">{triage.calls.map((c,i)=><li key={i} className="flex flex-wrap items-center gap-2"><span className={`${chip} ${ACTOR[c.layer][1]}`}>{({human:"You",agent:"Manager",code:"Code"} as const)[c.layer]}</span><span className="font-medium">{c.title}</span><span className="text-muted">{({investigated:"investigated as proposed",moved:c.layer==="agent"?"moved by the manager":"moved by you",dropped:c.layer==="agent"?`left out by the manager${c.why?`: ${c.why}`:""}`:"left out by you",restored:"put back by you after the manager dropped it",over_cap:"over the story cap",quiet:"within its normal range",withheld:"withheld at the feed gate"} as Record<string,string>)[c.outcome] ?? c.outcome}{c.position?` · story ${c.position}`:""}</span></li>)}</ul></div>}
  </details>
}

// One number as a link to its source: the same look as the brief's inline citations. `flag` (a reviewer's note, or
// "" for a flag without one) marks a number a reviewer called wrong.
function ClaimLink({value, evidenceId, onOpen, flag}: {value: string, evidenceId: string, onOpen: (evidenceId: string) => void, flag?: string}) {
  const flagged = flag !== undefined
  return <button type="button" onClick={()=>onOpen(evidenceId)} title={`${flagged ? `Flagged${flag ? `: ${flag}` : ""}. ` : ""}Source ${evidenceId}: open the query behind ${value}`} aria-label={`${value}, evidence ${evidenceId.replace(/^e/, "")}${flagged ? ", flagged by a reviewer" : ""}`}
    className={`rounded-sm font-medium underline decoration-dotted underline-offset-4 hover:bg-primarybg focus:bg-primarybg ${flagged ? FLAGGED : "decoration-primaryink/40"}`}>{value}<span className="sr-only"> </span><sup aria-hidden="true" className="pa-fn ml-px select-none font-mono text-[9px] font-normal text-primaryink">{evidenceId.replace(/^e/, "")}</sup></button>
}
const FLAGGED = "bg-amber/15 decoration-amber ring-1 ring-amber/60"

// What a Forecast text does with its numbers. `numbers` place each one in the text. The analyst opens a number's
// evidence (`open`, with the pinned finding it came from on a report); `flagged` marks the numbers a reviewer called
// wrong (key to note); a reviewer picks numbers to flag (`pick`). No behaviour: plain text.
type NumberMarks = {
  numbers?: PlacedNumber[]
  open?: (evidenceId: string, finding?: string) => void
  flagged?: Record<string, string>
  pick?: {chosen: Record<string, unknown>, toggle: (n: PlacedNumber) => void}
}
// A run's citations as placed numbers.
const placedFromCites = (cites?: Cite[], claims?: Claim[]): PlacedNumber[] =>
  (cites ?? []).flatMap(c => claims?.[c.claim] ? [{start: c.start, end: c.end, value: claims[c.claim].value, evidence_id: claims[c.claim].evidence_id}] : [])

function NumberMark({n, marks}: {n: PlacedNumber, marks: NumberMarks}) {
  const flag = n.key ? marks.flagged?.[n.key] : undefined
  if (marks.pick && n.key) {
    const on = n.key in marks.pick.chosen
    return <button type="button" aria-pressed={on} onClick={()=>marks.pick!.toggle(n)} title={on ? "Flagged: press to remove the flag" : "Flag this number as wrong"}
      className={`rounded-sm font-medium underline decoration-dotted underline-offset-4 hover:bg-amber/10 ${on ? FLAGGED : "decoration-muted"}`}>{n.value}</button>
  }
  if (marks.open && n.evidence_id) return <ClaimLink value={n.value} evidenceId={n.evidence_id} flag={flag} onOpen={id=>marks.open!(id, n.finding)}/>
  return flag !== undefined ? <mark title={`Flagged${flag ? `: ${flag}` : ""}`} className={`rounded-sm bg-transparent text-inherit ${FLAGGED}`}>{n.value}</mark> : <>{n.value}</>
}

// One slice of a text (a line or a list item) with its numbers marked. A number whose place does not hold its value
// stays plain text.
function citedSlice(text: string, marks: NumberMarks | undefined, from = 0, to = text.length): ReactNode[] {
  const numbers = marks && (marks.open || marks.flagged || marks.pick) ? marks.numbers ?? [] : []
  if (!numbers.length) return [text.slice(from, to)]
  const parts: ReactNode[] = []
  let pos = from
  ;[...numbers].sort((a,b)=>a.start-b.start).forEach((n, i) => {
    if (n.start < pos || n.end > to || text.slice(n.start, n.end) !== n.value) return
    parts.push(text.slice(pos, n.start), <NumberMark key={`${n.start}-${i}`} n={n} marks={marks!}/>)
    pos = n.end
  })
  parts.push(text.slice(pos, to))
  return parts
}

// Inline citations: every number in the brief is a claim; the server says where each one sits.
function CitedText({result, onOpen}: {result: BriefingResult, onOpen: (evidenceId: string) => void}) {
  const spans = [...(result.citations ?? [])].sort((a,b)=>a.start-b.start)
  if (!spans.length) return <>{longDates(result.answer)}</>
  const parts: ReactNode[] = []
  let pos = 0
  spans.forEach((sp, i) => {
    const claim: Claim | undefined = result.claims[sp.claim]
    if (!claim || sp.start < pos || result.answer.slice(sp.start, sp.end) !== claim.value) return
    parts.push(longDates(result.answer.slice(pos, sp.start)))
    parts.push(<ClaimLink key={i} value={claim.value} evidenceId={claim.evidence_id} onOpen={onOpen}/>)
    pos = sp.end
  })
  parts.push(longDates(result.answer.slice(pos)))
  return <>{parts}</>
}

// brief-009: story id to its card title, from the triage record, so the timeline names a story the way the memo does.
const storyTitles = (r: BriefingResult): Record<string, string> => Object.fromEntries((r.triage?.calls ?? []).map(c=>[c.story, c.title]))

// `reviewer`: who is reading. "analyst" (P1) reviews and sends; "insights" (P2) reads the same view read-only and signs off or returns.
function AnalystBrief({result, onChange, onAsk, openEvidence, stepsFolded = true, onStartNew, reviewer = "analyst"}: {result: BriefingResult, onChange: (r: BriefingResult) => void, onAsk?: (c: Chip) => void, openEvidence?: {id: string} | null, stepsFolded?: boolean, onStartNew?: () => void, reviewer?: "analyst" | "insights"}) {
  const [evidenceId,setEvidenceId] = useState<string | null>(null)
  const seenStatus = useRef({id: result.brief_id, status: result.review_status})
  if (seenStatus.current.id !== result.brief_id) seenStatus.current = {id: result.brief_id, status: result.review_status}
  const statusMoment = seenStatus.current.status !== result.review_status  // sent, signed off or returned while open
  const [flags,setFlags] = useState<Record<number, string>>({})  // P2's marks on single numbers, by claim index; sent with a return
  useEffect(()=>setFlags({}),[result.brief_id, result.review_status])
  const marking: Marking | undefined = reviewer === "insights" && result.review_status === "sent"
    ? {flags, onToggle: i=>setFlags(f=>{ const n = {...f}; if (i in n) delete n[i]; else n[i] = ""; return n }), onNote: (i,note)=>setFlags(f=>({...f, [i]: note}))} : undefined
  useEffect(()=>{ if(openEvidence) setEvidenceId(openEvidence.id) },[openEvidence])
  const [mode,setMode] = useState<"analyst" | "leadership">("analyst")
  const [preview,setPreview] = useState<LeadershipBrief | null>(null)
  const [previewError,setPreviewError] = useState<string | null>(null)
  useEffect(()=>{setMode("analyst");setPreview(null)},[result.brief_id])
  const showPreview = async () => {
    setMode("leadership"); setPreviewError(null)
    try { setPreview(await openBrief(result.brief_id, "leadership")) } catch(e) { setPreviewError(message(e)) }
  }
  return <>
    {/* "Start a new briefing" at the left of the view toggles' row */}
    <div className="flex flex-wrap items-center justify-between gap-3">{onStartNew ? <button type="button" onClick={onStartNew} className={BTN2}>Start a new briefing</button> : <span/>}<ViewToggle value={mode} onChange={v=>{ if (v==="analyst") setMode("analyst"); else void showPreview() }}/></div>
    {mode==="leadership" ? (previewError ? <Notice tone="error" role="alert">{previewError}</Notice> : preview ? <SummaryCard brief={preview} preview/> : <p className="text-sm text-muted">Loading the leadership view…</p>) :
    <article className={`${PANEL} overflow-hidden`}>
      <div className="border-b border-rule px-6 py-5">
        <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1 text-xs text-muted"><span>{result.engine==="agent" ? "Agent team · experimental" : "Scripted"}</span><ClassLabel tab="briefing.view.analyst"/></div>
        <h2 className="mt-2 w-fit text-2xl" style={{viewTransitionName: BRIEF_TITLE}}>{labelTerritory(result.territory_id)} · {result.question.startsWith("Promotion review in ") ? "Promotion review" : result.week_end && result.week_end > result.week_start ? `weeks ${labelWeek(result.week_start)} to ${labelWeek(result.week_end)}` : `week of ${labelWeek(result.week_start)}`}</h2>
        <p className="mt-1.5 text-sm text-muted">{result.brand_id}</p>
        <div className="mt-3 flex flex-wrap items-center gap-2"><span key={result.review_status} className={`${REVIEW_CHIP[result.review_status][0]} inline-flex items-center gap-1 ${statusMoment ? "pa-pop" : ""}`}>{result.review_status==="signed_off" && <svg viewBox="0 0 24 24" className={`${statusMoment ? "pa-draw" : ""} h-3.5 w-3.5`} fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>}{REVIEW_CHIP[result.review_status][1]}</span>{result.abstained && <LowConfidence briefId={result.brief_id} sections={result.sections}/>}</div>
      </div>
      <div className="px-6 py-6">{result.sections?.length ? <Memo sections={result.sections} briefId={result.brief_id} claims={result.claims} evidence={result.evidence} onOpen={setEvidenceId} onAsk={onAsk} definition={result.definition} labelWeek={labelWeek}/> : <div className="max-w-[68ch] whitespace-pre-wrap break-words font-sans text-[16px] leading-[1.65] text-ink"><CitedText result={result} onOpen={setEvidenceId}/></div>}
        <p className="mt-4 text-[11px] text-muted">Each underlined number is a claim: click it, or its source number, to open the query and record behind it.</p></div>
      <section className="flex flex-wrap items-center justify-between gap-2 border-t border-rule bg-paper/60 px-6 py-3">
        {result.evidence.length>0 ? <button className="flex items-center gap-2 text-xs font-medium text-primaryink underline-offset-4 hover:underline" onClick={()=>setEvidenceId(result.evidence[0].id)}><Icon name="evidence"/>All {result.evidence.length} sources ({result.claims.length} numbers)</button> : <span className="text-xs text-muted">No numeric claims in this brief.</span>}
        <span className="rounded bg-sheet px-2 py-1 font-mono text-[11px] text-muted border border-rule" title="Pinned data version">{result.data_version??"Version unavailable"}</span>
      </section>
      {reviewer === "insights" ? <SignoffPanel result={result} flags={flags} onChange={onChange}/> : <ReviewPanel result={result} onChange={onChange} onOpen={setEvidenceId}/>}
    </article>}
    {mode==="analyst" && <AnswerFeedback lane="briefing" refId={result.brief_id} view="analyst" agent={result.engine==="agent"}/>}
    {mode==="analyst" && (result.events?.length ? <Timeline key={result.brief_id} events={result.events} claims={result.claims} titles={storyTitles(result)} onOpenSource={setEvidenceId} collapsed={stepsFolded}/> : result.flow && <FlowPanel flow={result.flow} triage={result.triage}/>)}
    {evidenceId && <EvidenceDrawer result={result} selectedId={evidenceId} onClose={()=>setEvidenceId(null)} flagged={result.returned?.flags ?? []} marking={marking}/>}
  </>
}

function AnalystApp({me}: {me: Me}) {
  const news = useApprovedNews()
  const [context,setContext] = useState<ReleaseContext | null>(null)
  const [contextError,setContextError] = useState<string | null>(null)
  const [loadingContext,setLoadingContext] = useState(true)
  const [brand,setBrand] = useState("")  // the New briefing's brand: one of the brief's own choices, set on the form
  const [territory,setTerritory] = useState("")
  const [week,setWeek] = useState("")
  const [weekEnd,setWeekEnd] = useState("")  // brief-008: the last week of the period; equal to `week` for one week
  const [pending,setPending] = useState(false)
  const [result,setResult] = useState<BriefingResult | null>(null)
  const [runError,setRunError] = useState<string | null>(null)
  const [view,setView] = useState<"home" | "triage" | "result" | "approved">("home")
  // The current run's own view: the New briefing tab returns to it, so a run keeps going while the analyst looks elsewhere.
  const [runView,setRunView] = useState<"triage" | "result" | null>(null)
  const [looked,setLooked] = useState(true)  // false from the moment a run starts until its finished plan or brief has been on screen
  // An approved brief opened from the list has its own state, so opening one never touches a run in progress.
  const [dock,setDock] = useState<HTMLElement | null>(null)  // the slot above the question bar where answer feedback sits
  const [opened,setOpened] = useState<BriefingResult | null>(null)
  const [openedLoading,setOpenedLoading] = useState(false)
  const [openedError,setOpenedError] = useState<string | null>(null)
  const openedToken = useRef(0)
  const [requestScope,setRequestScope] = useState<{brand:string,territory:string,week:string,weekEnd:string,promotion:boolean,question:string,
    comparison:Comparison | null,definition:BriefDefinition} | null>(null)
  const [promotion,setPromotion] = useState(false)
  const [comparisons,setComparisons] = useState<Comparison[]>([])  // brief-010: the first is the primary; empty: the server's default comparison, the one the eval scores
  // brief-010 FR-000b: territories counted, measure, grain and relative to, pre-selected and always editable. The
  // question reader only proposes values (marked until the analyst touches the field).
  const [choices,setChoices] = useState<DefinitionChoices>(DEFAULT_CHOICES)
  const [proposed,setProposed] = useState<DefinitionField[]>([])
  const reviewPromotion = promotion
  const releaseWeeks = context?.available_weeks ?? []
  const invalidPeriod = reviewPromotion ? null : periodError(week, weekEnd, releaseWeeks)
  const period = reviewPromotion ? [] : periodWeeks(week, weekEnd, releaseWeeks)
  const invalidComparison = reviewPromotion ? null : invalidPeriod ?? comparisonsError(comparisons, period, releaseWeeks)
  const invalidChoices = choicesError(choices)
  const [plan,setPlan] = useState<TriagePlan | null>(null)
  // Agent engine (core-007 FR-028/FR-031): jobs run on teammate or cloud CPU hosts; the app only queues them.
  const [engine,setEngine] = useState<"scripted" | "agent">("scripted")
  const engineSeeded = useRef(false)  // the saved default engine is applied once, on the first load of the release context
  const [ask,setAsk] = useState("")
  const [agent,setAgent] = useState<AgentStatus | null>(null)
  const [triageJob,setTriageJob] = useState<string | null>(null)
  const [jobNote,setJobNote] = useState<string | null>(null)
  const [liveEvents,setLiveEvents] = useState<RunEvent[]>([])  // brief-009: the running job's progress, shown as the live timeline
  const [chip,setChip] = useState<Chip | null>(null)  // brief-006: the message bar
  const [barEvidence,setBarEvidence] = useState<{id: string} | null>(null)
  // brief-010: the bar on the form reads the question into it; the question then rides with Generate as the brief's question.
  const reader = useQuestionReader({brand,context,onApply:(v,q)=>{ if(v.territory) setTerritory(v.territory); setWeek(v.week); setWeekEnd(v.weekEnd); setPromotion(v.promotion); setComparisons(v.comparison)
    setChoices(c=>({...c,...v.choices})); setProposed(v.proposed); setAsk(q) }, onStart:()=>setAsk("")})
  const clearQuestion = () => { setAsk(""); reader.clear() }
  const generation = useRef(0)
  const capabilities = context?.brands.find(b=>b.id===brand)
  const agentSupported = !!capabilities?.engines.includes("agent")
  // The scripted engine's measured median, from the Evaluation telemetry (live requests, else the golden set); none: no number is claimed.
  const [scriptedSeconds,setScriptedSeconds] = useState<number | null>(null)
  useEffect(()=>{
    let live = true
    getUsage().then(u=>{ const p = u.lanes.briefing?.scripted_ms; if (live && p?.p50 != null && p.n > 0) setScriptedSeconds(p.p50/1000) }).catch(()=>{})
    return ()=>{ live = false }
  },[])
  const changeBrand = (id: string) => {
    if (!context?.product_ids.includes(id)) return
    generation.current += 1 // ignore every late result or job callback from the previous selection
    setBrand(id)
    const supported = context.brands.find(b=>b.id===id)?.engines ?? []
    setEngine(e=>supported.includes(e) ? e : "scripted")
    setPlan(null); setResult(null); setRunError(null); setRequestScope(null)
    setTriageJob(null); setJobNote(null); setJobState(null); setLiveEvents([]); setPending(false)
    setChip(null); setBarEvidence(null); clearQuestion(); setPromotion(false); setComparisons([]); setChoices(DEFAULT_CHOICES); setProposed([])
    setView(v=>v==="triage" || v==="result" ? "home" : v); setRunView(null)
  }
  // The form's Brand field: only the brand (and an engine it supports) changes; the period and choices stay as set.
  const chooseBrand = (id: string) => {
    if (!context?.product_ids.includes(id) || id === brand) return
    setBrand(id)
    const supported = context.brands.find(b=>b.id===id)?.engines ?? []
    setEngine(e=>supported.includes(e) ? e : "scripted")
  }

  useEffect(()=>{
    let live = true
    const poll = () => getAgentStatus().then(s=>{ if(live) setAgent(s) }).catch(()=>{ if(live) setAgent(null) })
    poll(); const t = setInterval(poll, 15000)
    return ()=>{ live=false; clearInterval(t) }
  },[])
  // The job's real state, from the server: queued, then running, then done (shown by JobProgress).
  const [jobState,setJobState] = useState<{kind: "triage" | "brief", status: "queued" | "running"} | null>(null)
  const describeJob = (job: AgentJob) => {
    if (job.progress) setLiveEvents(job.progress)
    if (job.status === "queued" || job.status === "running") {
      setJobState({kind: job.kind === "triage" ? "triage" : "brief", status: job.status})
      setJobNote(job.status === "queued" && !agent?.online && !(agent?.cloud?.enabled && agent.cloud.seconds_left > 0)
        ? "Waiting for the agent team to become available…"
        : job.status === "running" && job.host_kind === "cloud_cpu" ? `On the cloud CPU host: allow about ${agent?.cloud?.eta_minutes ?? 15} minutes.` : null)
      return
    }
    setJobState(null)
    setJobNote(null)
  }

  const refresh = async () => {
    setLoadingContext(true); setContextError(null)
    try {
      const c=await getContext()
      setContext(c)
      // The New briefing form starts on the brand and engine chosen in Settings (this browser's), when the API still offers them.
      const wanted = getSettings(), firstBrand = c.product_ids.includes(wanted.defaultBrand) ? wanted.defaultBrand : (c.product_ids[0] ?? "")
      setBrand(b=>c.product_ids.includes(b)?b:firstBrand)
      if (!engineSeeded.current) { engineSeeded.current = true; if (wanted.defaultEngine === "agent" && c.brands.find(b=>b.id===firstBrand)?.engines.includes("agent")) setEngine("agent") }
      setTerritory(t=>c.territory_ids.includes(t)?t:c.territory_ids[0])
      setWeek(w=>c.available_weeks.includes(w)?w:c.latest_week)
      setWeekEnd(w=>c.available_weeks.includes(w)?w:c.latest_week)
    } catch(e) {setContext(null);setContextError(message(e))}
    finally {setLoadingContext(false)}
  }
  useEffect(()=>{void refresh()},[])
  useEffect(()=>{ setWeekEnd(e=>e < week ? week : e) },[week])  // the Overview and the message bar also set the first week
  useEffect(()=>{ const s=sharedFromLocation(); if(s) void openApproved(s.briefId) },[])  // eslint-disable-line react-hooks/exhaustive-deps

  const submit = async (event?: React.FormEvent) => {
    event?.preventDefault()
    if(pending || invalidComparison || invalidChoices || !context || !context.product_ids.includes(brand) || !context.territory_ids.includes(territory) || !context.available_weeks.includes(week)) return
    const selected={brand,territory,week:reviewPromotion ? context.latest_week : week,weekEnd:reviewPromotion ? context.latest_week : weekEnd,promotion:reviewPromotion,comparison:reviewPromotion ? null : comparisons[0] ?? null,
      definition:{...choices,first_week:reviewPromotion ? null : week,last_week:reviewPromotion ? null : weekEnd,comparison:reviewPromotion || !comparisons.length ? null : comparisons},
      question:ask.trim().length>=3 ? ask.trim().slice(0,300) : reviewPromotion ? PROMOTION_QUESTION : FORM_QUESTION}
    // Plan review is always on in UAT (brief-002 FR-019): stages 1 to 3 and the code triage first.
    const token=++generation.current
    const active=()=>token===generation.current
    setPending(true);setRunError(null);setResult(null);setPlan(null);setRequestScope(selected);setView("triage");setRunView("triage");setJobNote(null);setLiveEvents([])
    try {
      if (engine==="agent") {
        const job = await submitAgentJob({kind:"triage", query: query(selected)})
        if (!active()) return
        setTriageJob(job.id)
        const done = await waitAgentJob(job.id, j=>{if(active()) describeJob(j)})
        if (!active()) return
        if (done.status==="failed") throw new Error(done.error ?? "The agent's triage failed.")
        setPlan(agentPlan(done))
      } else {
        const next=await getTriage(query(selected))
        if (active()) setPlan(next)
      }
    } catch(e) {if(active()) setRunError(message(e))}
    finally {if(active()){setPending(false);setJobNote(null);setJobState(null);setLiveEvents([])}}
  }
  const query = (s: NonNullable<typeof requestScope>) => ({intent:s.promotion ? "promotion_review" as const : "weekly_brief" as const,
    brand_id:s.brand,territory_id:s.territory,week_start:s.week,week_end:s.weekEnd > s.week ? s.weekEnd : null,question:s.question,comparison:s.comparison,definition:s.definition})
  const approvePlan = async (decision: TriageDecision) => {
    if(!requestScope) return
    const token=++generation.current, active=()=>token===generation.current
    setPending(true);setRunError(null);setResult(null);setView("result");setRunView("result");setJobNote(null);setLiveEvents([])
    try {
      if (plan?.engine==="agent" && triageJob) {
        const job = await submitAgentJob({kind:"brief", query: query(requestScope), triage_job: triageJob, decision})
        if (!active()) return
        const done = await waitAgentJob(job.id, j=>{if(active()) describeJob(j)})
        if (!active()) return
        if (done.status==="failed") throw new Error(done.error ?? "The agent's run failed.")
        setResult(agentBrief(done))
      } else {
        const response=await getBriefing({...query(requestScope)}, decision)
        if (active()) setResult(response)
      }
    } catch(e) {if(active()) setRunError(message(e))}
    finally {if(active()){setPending(false);setJobNote(null);setJobState(null);setLiveEvents([])}}
  }
  // A brief that loads fast opens in one page transition, its list title moving into the heading (motion.ts).
  // A brief opened from the New briefing list returns there; one opened from Your briefings returns to that list.
  const [openedFrom,setOpenedFrom] = useState<"home" | "approved">("approved")
  const openApproved = async (id: string, from?: Element | null, origin: "home" | "approved" = "approved") => {
    const token=++openedToken.current, active=()=>token===openedToken.current
    await openInTransition(openBrief(id, "analyst"),
      ()=>{ setOpened(null);setOpenedError(null);setOpenedLoading(true);setOpenedFrom(origin);setView("approved");setChip(null);setBarEvidence(null) },
      r=>{ if (!active()) return; if (r.ok) setOpened(r.value); else setOpenedError(message(r.error)); setOpenedLoading(false) }, from)
  }
  const letGoOpened = () => { openedToken.current++; setOpened(null);setOpenedError(null);setOpenedLoading(false);setChip(null);setBarEvidence(null) }
  const closeOpened = () => pageChange(letGoOpened)
  const backFromOpened = () => pageChange(() => { letGoOpened(); if (openedFrom==="home") setView("home") })
  const selectable = !!context && context.product_ids.includes(brand) && !loadingContext && !pending
  const tab = view==="approved" ? "approved" : "new"
  const scopeText = (s: NonNullable<typeof requestScope>) => `${s.brand} · ${labelTerritory(s.territory)} · ${s.promotion ? "release-wide Promotion review" : s.weekEnd > s.week ? `weeks ${labelWeek(s.week)} to ${labelWeek(s.weekEnd)}` : `week of ${labelWeek(s.week)}`}`
  // Back on the form with nothing running, the last run is let go; while one runs, the New briefing tab still leads back to it.
  // A run "holds" the New briefing tab while it is going, while its plan waits for review, or while its finished brief or error has not been looked at.
  const held = pending || (runView==="triage" && !!plan) || !looked
  useEffect(()=>{ if (view==="home" && !held) setRunView(null) },[view])  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(()=>{ if (pending) setLooked(false); else if (view==="triage" || view==="result") setLooked(true) },[pending,view])
  // One quiet line on the other tabs while a run is going, or has finished and not been looked at yet.
  const awayFromRun = view==="home" || view==="approved"
  const runLine = !awayFromRun || !runView ? null
    : pending ? {text: `A briefing is being prepared${requestScope ? ` · ${scopeText(requestScope)}` : ""}`, go: "View progress"}
    : runView==="triage" && plan ? {text: "The plan for your briefing is ready for review", go: "Review it"}
    : runView==="result" && result && !looked ? {text: `Your briefing is ready${requestScope ? ` · ${scopeText(requestScope)}` : ""}`, go: "Open it"}
    : runError && !looked ? {text: "Your briefing could not be generated", go: "See why"}
    : null
  const running: RunningRow | null = runView && runLine ? {title: requestScope ? scopeText(requestScope) : "Your briefing", go: ()=>setView(runView),
    note: pending ? "Generating…" : runView==="triage" && plan ? "Its plan is ready for review" : runError ? "It could not be generated" : "Ready to open"} : null
  const openedShown = !!(opened || openedLoading || openedError)
  // "Start a new briefing": the form again, from a brief just read. The analyst's choices stay; the read question and
  // the message bar's chip go. A run that is still held (see above) stays in the status line.
  const introFocus = useRef(false)
  const startNew = () => {
    clearQuestion(); closeOpened(); introFocus.current = true
    if (!held) setRunView(null)
    setView("home")
  }
  useEffect(()=>{ if (view==="home" && introFocus.current) { introFocus.current = false; document.getElementById("new-briefing-intro")?.focus() } },[view])
  const openedBack = useRef<HTMLButtonElement>(null)
  useEffect(()=>{ if (view==="approved" && openedShown) openedBack.current?.focus() },[view, openedShown])
  // When the scope form gives way to the plan or the brief, the button that was pressed is gone: put focus on the
  // first control of the new view, so a keyboard user does not start again from the top of the page.
  const scopeBack = useRef<HTMLButtonElement>(null)
  useEffect(()=>{ if (view==="triage" || view==="result") scopeBack.current?.focus() },[view])
  // The Overview (its own workspace) fills the New briefing form with its brand, territory and week; nothing runs yet.
  const briefFromOverview = (b: string, t: string, w: string) => { clearQuestion(); chooseBrand(b); setTerritory(t); setWeek(w); setWeekEnd(w); setView("home") }
  const showingBrief = view==="approved" && opened ? `b${opened.brief_id}` : view==="result" && result ? `b${result.brief_id}` : null
  return <Shell me={me} onBriefingHome={()=>{}} onBriefFromOverview={briefFromOverview} briefingBusy={pending} showing={showingBrief}
    onOpenBrief={id=>void openApproved(id)} onBriefingList={()=>{ letGoOpened(); setView("approved") }}><FeedbackDock slot={dock}>
    <div className="workspace-content pt-5 sm:pt-6"><SubTabs label="Weekly briefing" panelId="briefing-panel" dots={{approved: news.has("briefing") && tab !== "approved"}} value={tab} onChange={t=>pageChange(()=>{ if (t==="approved") setView(t); else if (tab!=="new") setView(runView && held ? runView : "home") })} options={[["new","New briefing","briefing.new"],["approved","Your briefings","briefing.approved","Yours"]] as const}/></div>
    {contextError && <div className="workspace-content py-4"><Notice tone="error" role="alert">{contextError}<button className="ml-2 underline" onClick={()=>void refresh()}>Retry connection</button></Notice></div>}
    {runLine && <div role="status" className="workspace-content pa-noprint pb-1 text-sm text-muted">{runLine.text} · <button type="button" className="text-primaryink hover:underline" onClick={()=>setView(runView!)}>{runLine.go}</button></div>}
    <div role="tabpanel" id="briefing-panel" aria-labelledby={`briefing-panel-tab-${tab}`}>{context && !context.product_ids.length ? <div className="workspace-content py-8"><h2 className="text-xl">No brand access</h2><p className="mt-2 text-sm text-muted">Your account has no authorized Briefing brands. Ask the project owner to assign brand access, then sign out and sign in again.</p></div> : view==="home" ? <div key="home" className="workspace-content pa-stagger space-y-5 py-8">
      <IntroWithHow introId="new-briefing-intro">Generate the week's brand-performance briefing, check its evidence, and send it to the Insights Manager for sign-off. The brief states the choices below in its Assumptions, and its numbers follow them.</IntroWithHow>

      <form onSubmit={submit} className={`${PANEL} space-y-6 p-6`} aria-busy={loadingContext}>
        <h2 className="sr-only">New briefing</h2>
        <div><p className="text-xs font-medium text-muted">Start from an example question, or type your own in the bar at the bottom</p>
          <div className="mt-1.5 flex flex-wrap gap-2">{BRIEF_EXAMPLES.map(q=><button key={q} type="button" disabled={!selectable || reader.busy} onClick={()=>void reader.run(q)} className="rounded-lg border border-edge px-3 py-1.5 text-xs text-muted transition-colors hover:bg-paper hover:text-ink disabled:opacity-60">{q}</button>)}</div></div>
        {/* The always-present region is announced when the question has been read. */}
        <div role="status" className="empty:hidden">{reader.read && ask && <div className="space-y-1.5 rounded-lg border border-rule px-4 py-3">
          <p className="text-sm text-ink">“{ask}”</p>
          <p className="text-xs text-muted"><span className="font-medium text-ink">{readByLabel(reader.read)}.</span> Check the choices below, then generate.</p>
          {!!reader.read.notes.length && <ul className="list-disc space-y-0.5 pl-5 text-xs text-muted">{reader.read.notes.map(n=><li key={n}>{n}</li>)}</ul>}
          <button type="button" onClick={clearQuestion} className="text-xs text-primaryink hover:underline">Clear</button>
        </div>}</div>
        <label className={LABEL}>Brand
          <select className={FIELD} value={brand} onChange={e=>chooseBrand(e.target.value)} disabled={!selectable}>{context?.brands.map(b=><option key={b.id} value={b.id}>{b.name} ({b.id})</option>)}</select>
        </label>
        <fieldset className="space-y-4" aria-label="Brief definition">
          <PeriodPicker first={week} last={weekEnd} weeks={releaseWeeks} disabled={!selectable || reviewPromotion} onFirst={w=>{ if(weekEnd===week) setWeekEnd(w); setWeek(w) }} onLast={setWeekEnd} labelWeek={labelWeek}/>
          {!reviewPromotion && <ComparisonPicker value={comparisons} onChange={setComparisons} period={period} weeks={releaseWeeks} disabled={!selectable} labelWeek={labelWeek}/>}
          <DefinitionPicker value={choices} proposed={proposed} disabled={!selectable} onChange={(next,field)=>{ setChoices(next); setProposed(p=>p.filter(f=>f!==field)) }}/>
        </fieldset>
        <label className={LABEL}>Territory
          <select className={FIELD} value={territory} onChange={e=>setTerritory(e.target.value)} disabled={!selectable}>{context?.territory_ids.map(id=><option key={id} value={id}>{labelTerritory(id)}</option>)}</select>
        </label>
        <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={promotion} onChange={e=>setPromotion(e.target.checked)} /> Promotion review across the release</label>
        <fieldset><legend className="mb-1.5 text-xs font-medium text-muted">Engine</legend>
          <div className="divide-y divide-rule rounded-lg border border-rule">
            <label className="flex cursor-pointer items-start gap-3 px-4 py-3 transition-colors hover:bg-paper/50"><input type="radio" name="engine" checked={engine==="scripted"} onChange={()=>setEngine("scripted")} className="mt-1"/><span><span className={`block text-sm ${engine==="scripted" ? "text-ink" : "text-muted"}`}>Scripted</span><span className="block text-xs text-muted">{scriptedSeconds!=null ? `About ${Math.max(1,Math.round(scriptedSeconds))} s.` : "A few seconds."} Runs the standard checks in a fixed order.</span></span></label>
            {agentSupported && <label className={`flex items-start gap-3 px-4 py-3 transition-colors ${!agentSupported || agent?.configured===false ? "cursor-not-allowed opacity-50" : "cursor-pointer hover:bg-paper/50"}`}><input type="radio" name="engine" checked={engine==="agent"} disabled={!agentSupported || agent?.configured===false} onChange={()=>setEngine("agent")} className="mt-1"/><span title={agent?.model ? `Model: ${modelName(agent.model)}` : undefined}><span className={`block text-sm ${engine==="agent" ? "text-ink" : "text-muted"}`}>Agent team <span className="text-xs text-muted">· experimental</span></span><span className="block text-xs text-muted">A manager and two specialist agents investigate the week. {agent?.builtin ? "Usually a minute or two." : agent?.online ? "A few minutes per step." : agent?.cloud?.enabled && agent.cloud.seconds_left>0 ? `About ${agent.cloud.eta_minutes ?? 15} minutes for a brief.` : "Waits until an agent host is available."}</span></span></label>}
          </div>
        </fieldset>
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-rule pt-4">
          <span className="text-xs text-muted">{loadingContext ? "Loading the data release…" : engine==="agent" ? "You review the agents' plan before they investigate." : "You review the plan before the checks run."}</span>
          <button type="submit" disabled={!selectable || !!invalidComparison || !!invalidPeriod || !!invalidChoices} className={BTN}>Generate briefing</button>
        </div>
      </form>
      <BriefingQuestions running={running && requestScope && asked(requestScope.question) ? {...running, title: requestScope.question} : null} onOpen={(id, from)=>void openApproved(id, from, "home")}/>
    </div> : view==="approved" ? <div key="approved" className="workspace-content pa-fade space-y-4 py-8">{openedShown ? <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button ref={openedBack} className="flex items-center gap-1.5 text-sm text-primaryink hover:underline" onClick={backFromOpened}><Icon name="back" className="h-4 w-4"/>{openedFrom==="home" ? "Back to New briefing" : "All your briefings"}</button>
      </div>
      {openedLoading && <p role="status" className="text-sm text-muted">Opening the briefing…</p>}
      {openedError && <Notice tone="error" role="alert">{openedError}</Notice>}
      {opened && <AnalystBrief stepsFolded onStartNew={startNew} result={opened} onChange={r=>setOpened(cur=>cur?.brief_id===r.brief_id?r:cur)} onAsk={setChip} openEvidence={barEvidence}/>}
    </> : <YourBriefings onOpen={(id, from)=>void openApproved(id, from)} running={running}/>}</div>
    : <div className="workspace-content space-y-6 py-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <button ref={scopeBack} className="flex items-center gap-1.5 text-sm text-primaryink hover:underline" onClick={()=>{ setView("home"); if (!pending) setRunView(null) }}><Icon name="back"/>Change scope</button>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          {requestScope && <span className="text-xs text-muted">{scopeText(requestScope)}</span>}
        </div>
      </div>
      {pending && (jobState
        ? <JobProgress kind={jobState.kind} status={jobState.status} note={jobNote}/>
        : <div role="status" className="space-y-3"><span className="sr-only">{view === "triage" ? "Preparing the triage plan…" : "Preparing the briefing…"}</span>
            <div className="pa-skeleton h-5 w-2/5"/><div className={`${PANEL} space-y-3 p-6`}><div className="pa-skeleton h-6 w-3/5"/><div className="pa-skeleton h-3 w-full"/><div className="pa-skeleton h-3 w-11/12"/><div className="pa-skeleton h-3 w-4/5"/></div></div>)}
      {pending && engine==="agent" && jobState && <Timeline events={liveEvents} live/>}
      {runError && <Notice tone="error" role="alert" title={view==="triage" ? "The triage plan could not be built." : "Briefing could not be generated."}><p className="mt-2">{runError}</p><p className="mt-2">No mock result was substituted.</p>{view==="result" && plan && <button className="mt-2 underline" onClick={()=>{setRunError(null);setView("triage");setRunView("triage")}}>Back to the triage plan</button>}</Notice>}
      {view==="triage" && plan && !pending && <TriageReview plan={plan} busy={pending} onApprove={d=>void approvePlan(d)}/>}
      {view==="result" && result && <AnalystBrief onStartNew={pending ? undefined : startNew} result={result} onChange={r=>setResult(cur=>cur?.brief_id===r.brief_id?r:cur)} onAsk={setChip} openEvidence={barEvidence}/>}
    </div>}</div>
    {brand && (view==="home" || (view==="result" && (!!result || agentSupported)) || (view==="triage" && agentSupported) || (view==="approved" && !!opened)) && <div className="pa-bars pa-frostbar sticky bottom-0 z-20"><div className="workspace-content"><div ref={setDock} className="pa-dock"/>{/* the feedback card on the open answer sits here, on top of the bar */}<MessageBar key={brand} briefId={view==="result" && result ? result.brief_id : view==="approved" && opened ? opened.brief_id : null} pending={view==="approved" ? false : pending} chip={chip} onClearChip={()=>setChip(null)}
      onRead={view==="home" ? reader.run : undefined} readBusy={reader.busy} readError={view==="home" ? reader.error : null}
      onOfferScope={o=>{ clearQuestion(); if(o.brand && o.brand!==brand){if(!context?.product_ids.includes(o.brand)){setRunError("Your account has no access to that brand.");return}changeBrand(o.brand)} if(o.territory) setTerritory(o.territory); if(o.week){ setWeek(o.week); setWeekEnd(o.week) } setPromotion(false); setComparisons(o.comparison ? [o.comparison] : []); setView("home") }} onOpenEvidence={id=>setBarEvidence({id})}/></div></div>}
  </FeedbackDock></Shell>
}

function LeaderApp({me}: {me: Me}) {
  const [brief,setBrief] = useState<LeadershipBrief | null>(null)
  const [error,setError] = useState<string | null>(null)
  const [loading,setLoading] = useState(false)
  const open = async (id: string) => {
    setLoading(true); setError(null)
    try { setBrief(await openBrief(id, "leadership")) } catch(e) { setError(message(e)) } finally { setLoading(false) }
  }
  return <Shell me={me} onBriefingHome={()=>{setBrief(null);setError(null)}} showing={brief ? `b${brief.brief_id}` : null}
    onOpenBrief={id=>void open(id)} onBriefingList={()=>{setBrief(null);setError(null)}}>
    <div className="workspace-content space-y-6 pb-8 pt-5 sm:pb-10 sm:pt-6">
      {!me.brand_ids.length ? <><h2 className="text-xl">No brand access</h2><p className="text-sm text-muted">Ask the project owner to assign brand access, then sign out and sign in again.</p></> : brief || loading || error ? <>
        <button className="flex items-center gap-2 text-sm text-primaryink hover:underline" onClick={()=>{setBrief(null);setError(null)}}><Icon name="back"/>All signed-off briefings</button>
        {loading && <p role="status" className="text-sm text-muted">Opening the briefing…</p>}
        {error && <Notice tone="error" role="alert">{error}</Notice>}
        {brief && <SummaryCard brief={brief}/>}
      </> : <><IntroWithHow>{me.lanes.briefing?.persona === "P4" ? "Signed-off briefings, with how promotion moved new patients and TRx in each story territory." : "Executive summaries the Commercial Analyst has reviewed and the Insights Manager has signed off."}</IntroWithHow><PublishedList onOpen={id=>void open(id)}/></>}
    </div>
  </Shell>
}

// P2 (Insights Manager): the briefs sent for sign-off. Each opens in the analyst's full view, read-only, with a sign-off panel.
function InsightsApp({me}: {me: Me}) {
  const [opened,setOpened] = useState<BriefingResult | null>(null)
  const [loading,setLoading] = useState(false)
  const [error,setError] = useState<string | null>(null)
  const token = useRef(0)
  const open = async (id: string, from?: Element | null) => {
    const t = ++token.current
    await openInTransition(openBrief(id, "analyst"), () => { setOpened(null); setError(null); setLoading(true) },
      r => { if (t !== token.current) return; if (r.ok) setOpened(r.value); else setError(message(r.error)); setLoading(false) }, from)
  }
  const close = () => { token.current++; setOpened(null); setError(null); setLoading(false); setChip(null) }
  // Follow-ups (Michael, 2026-11-27): P2 asks about the brief being signed off, in P2's own thread, as the analyst does.
  // The bar's offer to start a new brief is left out: P2 does not run briefs.
  const [dock,setDock] = useState<HTMLElement | null>(null)
  const [chip,setChip] = useState<Chip | null>(null)
  const [barEvidence,setBarEvidence] = useState<{id: string} | null>(null)
  return <Shell me={me} onBriefingHome={close} showing={opened ? `b${opened.brief_id}` : null} onOpenBrief={id=>void open(id)} onBriefingList={close}><FeedbackDock slot={dock}>
    <div className="workspace-content space-y-6 pb-8 pt-5 sm:pb-10 sm:pt-6">
      {!me.brand_ids.length ? <><h2 className="text-xl">No brand access</h2><p className="text-sm text-muted">Ask the project owner to assign brand access, then sign out and sign in again.</p></> : opened || loading || error ? <>
        <button className="flex items-center gap-2 text-sm text-primaryink hover:underline" onClick={close}><Icon name="back"/>All briefings</button>
        {loading && <p role="status" className="text-sm text-muted">Opening the briefing…</p>}
        {error && <Notice tone="error" role="alert">{error}</Notice>}
        {opened && <AnalystBrief reviewer="insights" stepsFolded result={opened} onChange={setOpened} onAsk={setChip} openEvidence={barEvidence}/>}
      </> : <><IntroWithHow>Briefings the Commercial Analyst has sent you. Read the evidence, then sign a briefing off for the Brand Director and the Marketer, or return it with a comment.</IntroWithHow>
        <div className="flex justify-end"><ClassLabel tab="briefing.signoff"/></div>
        <QueueList mode="insights" onOpen={(id, from)=>void open(id, from)}/></>}
    </div>
    {opened && <div className="pa-bars pa-frostbar sticky bottom-0 z-20"><div className="workspace-content"><div ref={setDock} className="pa-dock"/>
      <MessageBar key={opened.brief_id} briefId={opened.brief_id} pending={false} chip={chip} onClearChip={()=>setChip(null)} onOpenEvidence={id=>setBarEvidence({id})}/></div></div>}
  </FeedbackDock></Shell>
}

export default function App() {
  useSettings()  // a change in Settings re-renders everything below, so dates and labels follow it at once
  const [me,setMe] = useState<Me | null>(null)
  const [error,setError] = useState<string | null>(null)
  useEffect(()=>{
    getMe().then(setMe).catch(e=>{ if (e instanceof NotSignedIn) window.location.assign("/auth/login"); else setError(message(e)) })
  },[])
  if (error) return <Centered><h1 className="mt-5 text-lg font-semibold">Cannot reach PharmAgentics</h1><p className="mt-2 text-sm text-muted">{error}</p></Centered>
  if (!me) return <Centered><p className="mt-5 text-sm text-muted">Checking your sign-in…</p></Centered>
  const briefing = me.lanes.briefing
  if (!briefing) {
    if (me.lanes.forecast?.available) return <ApprovedNewsProvider me={me}><Shell me={me} startInForecast>{null}</Shell></ApprovedNewsProvider>
    return <Centered>
      <h1 className="mt-5 text-lg font-semibold">No access</h1>
      <p className="mt-2 text-sm text-muted">Your account has no authorized workspace. Ask the project owner to assign a workspace role and brand access.</p>
      <a className="mt-5 inline-block text-sm font-medium text-primaryink hover:underline" href="/auth/logout">Sign out</a>
    </Centered>
  }
  return <ApprovedNewsProvider me={me}>{briefing.actions.includes("run") ? <AnalystApp me={me}/> : briefing.actions.includes("signoff") ? <InsightsApp me={me}/> : <LeaderApp me={me}/>}</ApprovedNewsProvider>
}
