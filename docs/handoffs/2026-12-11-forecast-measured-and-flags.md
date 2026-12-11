---
branch: main
lane: forecast
next: Alvin reviews fcst-002 FR-026 and FR-027; planted events for Forecast (core-012) once the FE golden drafts are confirmed, with Michael
---

# Forecast: "How this was measured", traced report numbers, and reviewers flag numbers (2026-12-11)

Two ideas taken from the Briefing lane, after a review of what fits (Sienna, 2026-12-11). Spec: fcst-002 FR-026, FR-027.

## 1. Assumptions first: "How this was measured" (FR-026)

Briefing's brief-011 I1 says no number reads a week the brief does not state. A check of Forecast answers found it did not hold: the share-loss figures read the four weeks before the Metacora launch (2026-02-02 to 2026-02-23) and a share window widened to four weeks, the bias read every final week before the launch, local estimates checked eight weeks before each episode and the week after, and the driver checks with no episode read the thirteen weeks before the period. None of these was printed.

- `forecast_agent/write.py` `Writer.measured`: a new section after Data checks (after Largest gaps for a screen), in every intent. It lists the period and weeks set aside, the bias window, each credited driver's weeks and controls with the before and after checks, the share-loss weeks, the driver checks' comparison weeks, and the rule the scripted engine credits by. Leaders read it (`views.FORECAST_LEADERSHIP_SECTIONS`), and a report chapter leads with it (`report.BLOCK_ORDER`).
- Two lines fixed in place: an episode outside the asked weeks now names its weeks, and "a usual 50" says it is the median week of the release.
- `tests/test_forecast_measured.py`: every date in every evidence item's SQL is printed or inside a printed range, for 11 questions on both brands (22 answers).

## 2. Report numbers: traced for the analyst, flagged by the reviewers (FR-027)

- A pinned finding now keeps its run's evidence (`finding["trace"]`: evidence, which item each fact was read with, and each passage's number places). `compose` records the evidence behind the miss percent, the bias and the residual too (`kpi_evidence`).
- `report.cited_sections` renders a version and places each token's value; `forecast_reports.numbered` gives every number a `key` (its place in the version). The analyst's numbers also carry the finding and evidence item, and the view carries `traces` per finding; a leader's view carries positions only.
- Review: `POST /reports/{id}/review` takes `flags` (key, value, note). Refused with an approval, for a number the version does not hold, or twice. Stored on the reviewer's decision with the version (`forecast_review.decide`), shown in `recipients[].flags`.
- UI: the analyst's report numbers open the evidence drawer (also the figure boxes); a reviewer deciding clicks numbers to flag them, adds a note each, and returns or rejects (Approve is disabled while numbers are flagged). The analyst sees "Numbers flagged as wrong" and each flagged number highlighted in place. Numbers inside tables are not placed yet.
- `tests/test_forecast_report_numbers.py`: text unchanged by numbering, analyst traces, leader sees no evidence, the flag round-trip and its refusals.

## Not taken (from the same review)

- Planted events for Forecast: the strongest evaluation idea (a planted effect of known size scores "how much"), but it needs Michael's store and Alvin's agreement on events, after the FE golden drafts are confirmed.
- Held-out Forecast cases: after the golden set is confirmed.

## Checks

- Full suite: 1858 passed, 1 skipped (`test_forecast_api` now allows the "measured" section for leaders).
- Eval: `forecast_rules` run 0d78112c gated against a8b1f5e9: passed, every gated check unchanged.
- Browser (local, Scripted): report with 21 traced numbers; the Brand Manager flagged "0.6%" with a note and returned it; the analyst saw the flag in the list and on the number.
