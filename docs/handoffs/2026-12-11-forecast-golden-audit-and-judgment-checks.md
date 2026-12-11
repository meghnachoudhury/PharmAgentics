---
branch: main
lane: forecast
next: Sienna and Alvin review the Forecast findings and must-say drafts; then decide where the model plans or reviews the investigation (see "Next")
---

# Forecast: audited golden set, clean comparisons, and checks that can see judgment (2026-12-11)

## Done

- **Golden set** (pushed in `5d0aa56`): facts for all 18 Forecast cases, audited claim by claim against the data and the lane's rules. Record: `eval/golden/changes/2026-12-11-forecast-facts.md`.
- **Engine rules** (`agents/forecast-explanation/forecast_agent/`): a control or peer territory has no episode of its own anywhere in the window, whatever territory the question names (`Case.with_own_episode`, `Case.peers`; the writer names any territory left out); national trends use final weeks only and name the provisional weeks set aside (`sql.monthly_national_pct`, `sql.provisional_national_weeks`). FM-Q3 now gives −325 (was −249), FM-Q5 14.3% (was 13.7%).
- **Verdict cards**: `Case.cards()` puts each territory's direction and accepted and ruled-out drivers in `trajectory.cards`; `eval/harness/scorers._cards` reads them when an answer has no sections.
- **Findings and must-say** on the Forecast cases, and a BM-Q2 correction (supply was not ruled out: Pacific, June). Record: `eval/golden/changes/2026-12-11-forecast-findings.md`.
- Tests: `agents/forecast-explanation/tests/test_clean_controls_and_cards.py`, one in `eval/tests/test_definition.py`. Full suite 1,865 passed.

## Results (one run each)

| System | key facts | findings | false drivers | must-say |
| :- | :- | :- | :- | :- |
| `forecast_rules` | 1.000 | 0.986 | 0 | 0.944 |
| `forecast_agent` (Haiku writes) | 1.000 | 0.986 | 0 | 0.889 |
| `forecast_investigator` (Haiku investigates) | 0.981 | 0.944 | 0 | 0.870 |

The model adds nothing measurable yet. Where it chooses (the investigator), it rejected Metacora for the week of 2026-08-24.

## Also: a question with no period is asked back (later the same day)

- `Scope.needs_period` (rules: no period read; model: `period_given` false). The scope card warns and Investigate waits for the analyst's weeks; `answer()` with no confirmed weeks returns a question, not a guessed answer (`trajectory.clarify = "period"`).
- `claims_reconcile` and `links_resolve` leave out an answer that asks back and states no numbers (it used to score 0). Briefing never sets `clarify`, so it is unaffected.
- FM-Q4 on the Agent: must-say 0.889 to 0.944. Gates pass: scripted `860a9f5c` against `de582954`, agent `be50730a` (rescored from `11849175`) against `6577dcc6`.
- Question reading (40 paraphrases) is unchanged on rules and Haiku. Two older Haiku misses read "July 6 to August 31, 2026" as one week (the first date has no year); worth its own fix.
- `eval gate` prints `key_fact_recall_pooled` and `finding_recall_pooled` as "missing on one run" for Forecast runs (also before this change): the headline is not compared for this lane yet.

## Also: dates and the gate (later the same day)

- `written_dates_to_iso` reads a range whose year is written once ("July 6 to August 31, 2026"); shared with Briefing. Question reading: Haiku periods 0.95 to 1.0, rules 0.60 to 0.65.
- `pooled_metrics` pools the Forecast cases when a run has no Briefing cases, so `eval gate` compares Forecast's `key_fact_recall_pooled` and `finding_recall_pooled`. Pooled baselines: scripted `f525349f` (rescored from `860a9f5c`), agent `a7b4e05b` (rescored from `be50730a`). Forecast findings are drafts but now gated: after changing one, rescore the baseline before gating.

## Also: CI fix for be50f3e

- `be50f3e` failed CI (`integration`, pytest): `tests/test_forecast_measured.py` asks "Q2 2026", which the rules could not read. They used to fall back to the latest week (the wrong period); after the no-period change they asked back. The Forecast rules now read "Q1" to "Q4 YYYY" (`scope._quarter`), and the ask-back report carries `usable_weeks`, `sections` and `abstained` like any abstained report. Lesson: run the whole suite (`uv run pytest -q`, as CI does) before a push, not only the related files.

## Next

- Review the drafts (`reviewed: false`): findings and must-say on the 18 cases.
- Gaps every engine shares, the place for a model to plan or review: Pacific's competitor test (CA-Q4), Labor Day just outside a window (CA-Q3), the second data case (CA-Q1), the Market access owner (BM-Q5).
- The fcst-002 spec has not caught up with the clean-peer rule, the final-week trends or the cards; Sienna and Alvin own it.
- The README's follow-up example ("drop South Central" gives −204 and −145) still holds: that is the analyst's override.
- Drive master: carry both change records' corrections (Michael).
