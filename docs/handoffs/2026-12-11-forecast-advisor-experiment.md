---
branch: main
lane: forecast
next: Sienna and Alvin decide whether extra checks ship, and as rules or model-chosen; a held-out or planted Forecast set before any of these results is trusted
---

# Forecast: the advisor experiment, extra checks after the rules (2026-12-11)

## Question

Should the model help with analysis, or only read questions and write? It earned no role as investigator (it rejected Metacora for 2026-08-24). This tests a narrower role: after the rules investigate, an advisor picks extra checks from a fixed menu; code runs them; no check can accept a driver or overturn a verdict.

## Built

- `agents/forecast-explanation/forecast_agent/advisor.py`: four checks, written by code with no digit but ISO dates.
  - `competitor_local`: for a territory with its own miss, its competitor share over the final weeks before the asked weeks against its clean peers; in line or below rules the competitor out on that territory's card.
  - `holiday_nearby`: a holiday within two weeks either side of the asked weeks is named as outside the miss.
  - `data_elsewhere`: feed flags within thirteen weeks, with whether that actual is provisional or final.
  - `owners_ruled_out`: an owner for each driver ruled out on the asked territory's card.
- `answer(..., advisor=None|"all"|"model", advisor_model=spec)`; an "Extra checks" section; `Case.advice`, `Case.advised_out` (merged into `cards()`). Off by default: the app is unchanged.
- Eval systems `forecast_advised_all` (arm B) and `forecast_advised_model` (arm C); arm A is `forecast_rules`. All three read by rules and write by code, so they differ only in the checks.
- Tests: `agents/forecast-explanation/tests/test_advisor.py`.

## Results (one run each, 18 dev cases)

| Arm | Run | finding_recall_pooled | must_say_recall | Extra words (all cases) | Answer words | Seconds a question |
| :- | :- | :- | :- | :- | :- | :- |
| A rules only | `2ac214ac` | 0.984 | 0.944 | 0 | 11,347 | under 1 |
| B every check | `72773e07` | 1.000 | 1.000 | 1,786 | 13,167 | 0.8 |
| C Haiku chooses | `56b7026f` | 1.000 | 1.000 | 1,244 | 12,625 | 8.1 |

Every gated check stays at 1.000 in all three; B and C pass `eval gate` against A. false_drivers 0 throughout. B and C close all four gaps every engine shared (CA-Q4 competitor for Pacific, CA-Q3 Labor Day, CA-Q1 Great Lakes duplicates, BM-Q5 market access owner).

C ties B on every score. It adds about 30% fewer words, at one model call (about seven seconds) per question; it ran two to four of the four checks on most questions, so it was not very selective. By the rule set before the run (the model earns a role only if C beats B), it does not.

## Limits

- The checks were designed knowing the four gaps, on the same 18 cases they are scored on. The result says the checks can close those gaps, not that they generalise. A held-out or planted Forecast set is needed first.
- Haiku cost is not tracked for this system (no token capture on the advisor call); 18 short calls, estimated at a few cents.

## Next

- Lane owners: ship B's checks as code (perhaps with a rule that trims them by intent, e.g. nearby feed flags only for reliability and data questions), keep C as the comparison arm, or neither.
- Commit and push only when asked.
