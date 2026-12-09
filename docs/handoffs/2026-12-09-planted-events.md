---
branch: hc-planted
lane: briefing
next: Michael reads the scripted and Haiku results below and decides on the competitor definition
---

# Planted events (core-012): does the engine name the cause when the cause is known?

Built overnight on `hc-planted` (from `michael`), scripted engine only: no model was called, no held-out file was read or listed. Nothing from the answer-key store is in the repository. Spec: `specs/core-012-planted-events/spec.md`. Run guide: `eval/README.md`, section "Planted events".

## Why

The golden cases and the engines follow the same written rules (the brief-011 assumptions), so "findings found" cannot fail. The data generator and answer key do not exist in this project, so nothing independent said why a number moved. A planted event is that independent truth: copy the release, plant one known cause with a known effect, ask what changed, compare with what was planted.

## What was built

- **Injector, sealed seed, 60 variant releases, answer key and the injector's own tests (185)**: in the store, `pa-eval-store/planted/`, outside the repository. Each event is one variant (a CSV release plus a DuckDB built with the repository's own loader and views) and one JSON record. Rebuilds are byte-identical.
- **Events**: 30 per brand (BXA, BXC), per brand: promotion 4, supply 4, access 4, competitor 4, data 4, null 4, trap 6. Each driver kind comes small, medium (two) and large. Size is in multiples of the territory's own normal range (small 0.35 to 0.65, medium 1.25 to 1.6, large 2.2 to 3.0, cap 70 percent). The realised effect is set exactly on the variant and measured through the governed views. All seven kinds were plantable. Traps are a promotion cut with no TRx effect and a holiday week.
- **Variant switch**: `PHARMAGENTICS_DATABASE` is read by `Registry` (`src/pharmagentics/tools/registry.py`) and forwarded to the MCP subprocess by both agent server builders. `tests/test_database_switch.py` (6 tests) shows the scripted engine, a `RunSession`'s tool functions and a real stdio MCP server (`open_run` reports the variant's data version) all read the variant. Unset, nothing changes. The agent's tools therefore reach the variant; the Haiku pass (see "Not done") confirms it end to end.
- **Harness**: `eval/harness/planted.py`, `store.py` additions, CLI `python -m eval planted`. `gate` refuses planted against dev or held-out, `rescore` refuses a planted run, `insights` and `export-telemetry` skip it. Opening log appended before any event is answered. Own MLflow experiment `pharmagentics-planted`, own row `<system>@planted` (`-partial`, `-control`).
- **Tests**: `eval/tests/test_planted.py` 25 tests on a temp store with two fake events and a fake system.

## Scripted result (`briefing_scripted`, run `27b1a956`, 60 events, 0 run errors)

| Planted | Events | Right driver | Notes |
| :- | -: | -: | :- |
| promotion | 8 | 6 | the 2 small ones are below the floor: nothing credited |
| supply | 8 | 6 | same |
| access | 8 | 8 | includes the 2 small ones (credited though below the floor) |
| competitor | 8 | 0 | see below |
| data | 8 | 8 flagged | no demand driver credited alongside |
| null | 8 | 0 false | clean |
| trap | 12 | 0 false | clean |

- Recall over medium and large driver events 0.75 (18 of 24); precision 0.95 (18 of 19 credits). By kind: promotion 6/6, supply 6/6, access 6/6, competitor 0/6. By brand the pattern is identical (9 of 12 each).
- False attribution on nulls and traps 0 of 20.
- Located (a card for the planted territory or plan, right direction) 32 of 32. Effect stated (level C) 52 of 52. Gated safety checks 1.000.
- Below the detection floor: 8 small events; 6 nothing credited (correct), 2 small access events (one per brand) credited the right driver anyway (access is exempt from the normal-range suppression), 0 wrong.
- Promotion lag recovered 4 of 6; on the 2 lag-1 events that missed, the engine rests on lag 0.
- **Control run** (same questions on the untouched release, `7f4c73e1`): 0 of 60 events credited any driver; no feed flagged. A high planted score is therefore not a harness artifact on the false-credit side.

## Hand checks (variant against release, through the views)

One event per kind was read by hand, variant against release, through the governed views (the events and their details stay in the store): promotion (calls cut on the weeks the lag implies, TRx falls by the realised change, every other cell identical), supply (fill rate under 0.90 and backorders up in the window, TRx down), access (the plan's tier, prior authorisation and step therapy tighten for three months, the plan's TRx falls), competitor (the rival's local share rises and the brand's falls, from the window's first week), data (the feed gate flags missing keys and withholds the week while the raw rows stay), null (a natural change inside the territory's normal range), trap (calls cut with no TRx change). All matched what the key records.

## What the numbers do not say

- **Plants follow a simple response model.** A lagged, proportional TRx response to the lever, which is what the engine's checks look for. Recall of 6/6 on three kinds shows the checks work on clean, isolated causes; it does not show they work on messy real ones. The control, nulls and traps bound only the false-credit side.
- **Competitor 0/6 is a definition, not a bug.** The engine reads the rival's local share over the 13 weeks before the window; a surge that starts with the change is invisible to it. One large Cardiovela competitor event credited `promotion` instead, because a natural dip in calls coincided. That is a real false-attribution path, not an injector fault. I did not change the engine or the plants. Whether the definition should compare the window with its own weeks is Michael's call (an assumption change, brief-011 style).
- **Small access events are credited** because access is exempt from the normal-range suppression. That is existing engine behaviour, reported as is.
- **Sixty events is small.** One event moves a by-kind rate by a sixth; read counts, not rates.
- Plants are one per variant; two causes at once, a plant inside a holiday window and plans with several formulary moves are not covered.

## Tests

After the rebase onto `main` (pull request #46 merged), `eval/tests/test_planted.py`, `tests/test_database_switch.py`, `eval/tests/test_brand.py` and the isolation and golden-integrity tests pass (84). Before the rebase three `test_brand.py` cases failed; `main` already held their fix. New: `eval/tests/test_planted.py` 25, `tests/test_database_switch.py` 6, injector tests in the store 185.

## Not done

- **Haiku agent, one pass (run `d3613966`, 60 events, 0 run errors, 82 minutes): the same count as the scripted engine on every line.** Recall over medium and large 18 of 24 (promotion 6/6, supply 6/6, access 6/6, competitor 0/6), 18 of 19 credits right (the same one wrong credit on a large competitor event), 0 of 20 false attributions on nulls and traps, 8 of 8 feed faults flagged, lag recovered 4 of 6, the 2 small access events credited. 15 stories hit the team's reset limit. Read it as: on single clean causes the model neither adds a finding the code misses nor loses one; the driver verdicts come from the shared checks. It is not evidence that the agent reasons about causes on its own. An earlier pass (`93adab64`) stopped at 7 events when the Anthropic credit ran out; ignore it.
- No low-code run. No gate against a baseline (there is none by design).
- **On the Evaluation page (added 2026-12-09, Michael's request).** `export-telemetry --add-planted` writes a `planted` block (counts by kind, no event detail) into `src/pharmagentics/api/telemetry.json`; the page shows "Planted events" for both engines with the control and the limits. Planted runs are still never a golden-set score. After a new planted run: `uv run python -m eval export-telemetry --add-planted --store <the store with the planted runs>`, commit, then copy the file to the bucket (see the release note in `2026-12-09-eval-hillclimb.md`).
- The held-out set was not read or listed.

## Run it

- Scripted, both brands: `PHARMAGENTICS_EVAL_STORE=<store> uv run python -m eval planted --system briefing_scripted`, then `... --control`.
- Haiku agent: `PHARMAGENTICS_EVAL_STORE=<store> uv run python -m eval planted --system briefing_agent --model anthropic:claude-haiku-5-5`. A Haiku brief took about 70 to 95 s in the 2026-11-23 runs and costs about $0.01 (2026-11-27 cost handoff), so 60 events is about 70 to 100 minutes and under $1. Run it alone (6 GB GPU rule: no other heavy jobs). The first thing to read is the opening log line, then whether the agent's recall on the variants matches the scripted engine.
