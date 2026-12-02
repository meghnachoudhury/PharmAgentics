// Forecast driver recovery on the Evaluation page (fcst-002): does each system name the drivers that act in a
// window, and no others? Rules against the model investigator (the comparison arm). Exported by `eval drivers`.
// Shown only to Forecast roles: anyone else gets 403 from the route and this renders nothing.
import { useEffect, useState } from "react"
import { forecastDrivers, type DriverBoard } from "./agent/forecastApi"
import { Icon, RollIn, modelName, when } from "./agent/primitives"

// Mirrors PANEL in App.tsx (not exported from there).
const PANEL = "pa-panel rounded-xl border border-rule bg-sheet"
const SYSTEM: Record<string, string> = { forecast_rules: "Rules investigate (the default)", forecast_investigator: "Model investigates (for comparison)" }

export function ForecastDriverRecovery() {
  const [board, setBoard] = useState<DriverBoard | null>(null)
  useEffect(() => { forecastDrivers().then(setBoard, () => setBoard(null)) }, [])
  const systems = Object.entries(board?.systems ?? {}).sort(([a], [b]) => (a === "forecast_rules" ? -1 : b === "forecast_rules" ? 1 : 0))
  if (!systems.length) return null
  return <div className="space-y-4">
    <div className="pt-2"><h3 className="text-lg font-bold leading-[1.6]"><span className="pa-mark">Forecast driver recovery</span></h3>
      <p className="mt-1 text-sm text-muted">Each question asks what explains a forecast miss in a window where the user stories say which drivers act, or that none does. A hit names exactly those drivers. This compares the rules with a model as investigator; the product uses the rules. The expected drivers are a {board?.labels} until the Forecast team confirms them.</p></div>
    {systems.map(([key, sys]) => <section key={key} className={`${PANEL} p-6`}>
      <div className="flex flex-wrap items-baseline justify-between gap-2"><h4 className="text-sm font-semibold">{SYSTEM[key] ?? key}{sys.model ? ` · ${modelName(sys.model)}` : ""}</h4><span className="text-xs text-muted">run {sys.run_id} · {when(sys.exported)}</span></div>
      <dl className="mt-4 grid grid-cols-3 divide-x divide-rule border-y border-rule">{[["Drivers recovered", `${Math.round(sys.metrics.driver_recall * 100)}%`], ["Drivers named wrongly", String(sys.metrics.false_drivers)], ["Exactly right", `${Math.round(sys.metrics.exact_set_share * sys.metrics.probes)} of ${sys.metrics.probes} questions`]].map(([k, v], i) => <div key={k} className="px-4 py-3 first:pl-0"><dt className="text-xs text-muted">{k}</dt><dd className="mt-0.5 font-display text-2xl font-bold tabular-nums"><RollIn key={v} text={v}/></dd></div>)}</dl>
      <div className="relative mt-4 overflow-x-auto"><table className="text-xs tabular-nums"><thead><tr><th scope="col" className="pr-4 text-left font-medium text-muted">Actual driver / Driver named</th>{sys.drivers.map(d => <th key={d} scope="col" className="px-3 text-right font-medium text-muted">{d}</th>)}</tr></thead>
        <tbody>{sys.drivers.map(t => <tr key={t}><th scope="row" className="py-1 pr-4 text-left font-normal text-muted">{t}</th>{sys.drivers.map(d => { const n = sys.confusion[t]?.[d] ?? 0; return <td key={d} className={`px-3 py-1 text-right ${n ? (t === d ? "font-medium text-ink" : "font-medium text-amber") : "text-muted"}`}><RollIn text={String(n)}/></td> })}</tr>)}</tbody></table></div>
      <details className="mt-4"><summary className="cursor-pointer text-sm">Every question</summary>
        <ul className="mt-2 divide-y divide-rule text-sm">{sys.probes.map(p => { const ok = [...p.expect].sort().join() === [...p.got].sort().join(); return <li key={p.id} className="flex flex-wrap items-baseline justify-between gap-2 py-2"><span className="min-w-0"><span className={`mr-2 inline-flex items-center gap-1 text-xs font-semibold ${ok ? "text-muted" : "text-amber"}`}>{ok && <Icon name="check" className="h-3.5 w-3.5"/>}{ok ? "hit" : "miss"}</span>{p.question}</span><span className="text-xs text-muted">expected {p.expect.join(", ") || "none"} · named {p.got.join(", ") || "none"}</span></li> })}</ul></details>
    </section>)}
  </div>
}
