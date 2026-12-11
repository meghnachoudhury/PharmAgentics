---
branch: main
lane: forecast
next: Decide whether report pages (fcst-002 reports) should link their numbers too; Alvin reviews fcst-002 FR-025
---

# Forecast: every number in an answer opens its evidence, analyst view only (2026-12-10)

Like the Weekly brief's inline citations: in the Commercial Analyst's view of a Forecast question, a number with a dotted underline and a small superscript opens a drawer with the evidence item that computed it (tool, pinned data version, value, source SQL, tool arguments) and the other records of the answer. Spec: fcst-002 FR-025.

## What is linked

- The summary paragraph and every section of the answer (`report.summary_cites`, `sections[].cites`).
- The Forecast, Actual and Miss figures at the top (`report.kpi_evidence`: the evidence item read with the same query).
- Each driver's impact in Drivers (the existing `drivers[].evidence_ids`).
- The week-by-week and gap-split follow-ups: each stores its own `cites`, `claims` and `evidence`, and its drawer lists only those. (The weekly follow-up used to store `evidence` as a count; it is now the list.)

## How

- `forecast_agent/write.py` `compose` fills sections with `registry.cite` instead of `render` (same text, plus spans). A model-written summary keeps its spans unless the "% percent" tidy changed the text.
- `forecast_agent/followup.py` `drill` and `weekly` return `cites`; `api/forecast.py` `_trace` stores them on the follow-up.
- Leaders get none of it: `views.forecast_leadership` is an allow-list (sections keep id, title and text; drivers lose `evidence_ids`; follow-ups never reach a leader).
- Frontend: `EvidenceDrawer` takes any `{claims, evidence, data_version}`; `ClaimLink` is the shared citation button (the brief's `CitedText` uses it too); `SectionText` takes `citing`. The drawer is rendered on `document.body`, because the answer's column animates with a transform and would otherwise pin the "fixed" drawer to the column.
- Runs saved before this change have no spans: their text shows as before, without links.

## Not linked yet

- Report pages (Your reports): their numbers come from pinned findings, and findings do not carry claims yet.
- Chart values and the older form-run page.

## Checks

- `tests/test_forecast_citations.py` (new): spans match their claim values, headline figures and drivers point at real evidence, the leadership view carries none of it, and the follow-ups carry their own.
- Full suite: 1831 passed, 1 skipped. Eval: `forecast_rules` run a8b1f5e9 gated against 8dec8d1f: passed, every gated check unchanged.
- Browser (local, Scripted): 33 links on the drivers question, each drawer opens on the right with its SQL; leadership preview carries no evidence.
