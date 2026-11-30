---
branch: main
lane: forecast
next: Alvin and Sienna answer H-3 with the Briefing pair (one usual rep-call level), and the mentor's items 2.4, 3.8 to 3.10 and 3.13 once that review is in SoT/
---

# Forecast: fixes from the v1 UAT review (2026-11-29)

These are the Forecast-lane items of `docs/reviews/2026-11-27-uat-review-v1.md` that needed no cross-lane decision. The model stays local Qwen 3 4B.

## Done

- **C-6, written dates.** The Forecast question reader (`forecast_agent/scope.py`, `confident()`, and the follow-up router in `followup.py`) now rewrites "Aug 24, 2026", "24 Aug 2026" and "8/24/2026" as ISO days, using the Briefing fix `tools/window.written_dates_to_iso`. Such a question counts as clear, so it needs no model call. The scripted baseline (`forecast_baseline`) is unchanged.
- **C-7, an answer that attributes nothing.** When attribution is paused or out of scope, the answer screen no longer shows the "Verification PASS" line or the Create report bar. Its follow-up suggestions are only the ones that make sense ("Show it week by week", the same question nationally or elsewhere). `POST /api/forecast/reports` refuses such a run with a 409. The driver and control-territory chips also appear only when the answer has drivers or comparisons.
- **C-11, C-12, copy and model names.** No model or vendor name appears on the Forecast screens: the engine label reads "Model investigation" and the drafting status no longer names the model. The engine label and "summary worded by the model" show in the analyst view only. The scope card is headed "Check what will be investigated" and says "Read by code, from the wording of the question" or "the language model, with every field checked by code".
- **C-2, dates in copy.** The sample questions, the placeholder and the Overview's ready-made Forecast question print weeks with the reader's date setting ("Aug 24, 2026" by default).
- **U-10.** The attribution chart wraps a long driver name onto two lines instead of cutting it, with the full name as a tooltip.
- **U-11.** A report section without a title (the "Covers: …" opening) no longer renders an empty heading.

Tests: `tests/test_forecast_api.py` gains two tests (a written-date scope card; no report from an answer that attributes nothing). The full suite passes (1448). `eval run --system forecast_rules` is unchanged against the 2026-11-22 run, and `eval gate` passes.

## Still open (Forecast lane)

- H-3: Forecast says calls usually run at 50 a week in Southeast and Briefing says 44 for the same weeks. This needs one shared definition, agreed with Michael and Meghna.
- The mentor's review items 2.4 (first half), 3.8 to 3.10 and 3.13: the review is not in the repository, so drop it into `SoT/<date>/` first.
- The draft labels in `eval/labels/forecast_*.yaml` need Alvin's confirmation; retiring the old form engine; and Haiku against Qwen, which waits until the design is settled.
