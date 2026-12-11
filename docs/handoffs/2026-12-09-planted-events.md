---
branch: hc-planted
lane: briefing
next: Michael runs the Haiku agent on the second set (`--set set2`), then decides whether promotion beside a second cause is an assumption to change (brief-011 style) and adds the second set to the Evaluation page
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

## Second set (2026-12-10)

Branch `michael`, engine frozen at `12235c8`; nothing under `src/` or `agents/` was changed. Scripted engine only: no model was called and the held-out set was not read or listed. Spec: core-012 FR-013 to FR-015.

**Why a second set.** The first set showed competitor 0 of 6, and the competitor volume reading (brief-011 I11, `537797c`, `12235c8`) was built on it. For the competitor check the first set is now a regression check. The second set was built after the engine was frozen, from a new sealed seed, and is the one to report.

**What it is.** `set2`, in `<store>/planted/sets/set2/`, beside the first set (whose events, key, variants and openings log were not touched). 72 events, 36 per brand: the first set's design (promotion 4, supply 4, access 4, competitor 4, data 4, null 4, trap 6; each driver kind small, medium twice, large) plus 6 `overlap` events per brand, one for every pair of the four demand drivers, each cause medium or large, all running down. Differences from the first set:

- New seed, other territories and weeks: 63 of the 68 events that pick a window share no week with a first-set event of the same brand in the same territory; the 4 holiday traps read other holiday weeks than the first set's.
- 5 events, all with a competitor cause, could not be kept fully apart. Clean windows after the rival launch are few, so competitor events of both sets fall in the same short span of weeks: 4 share a week with a first-set event in the same territory (another start week), and 1 overlap shares its territory and start week with another event of the second set. Each record says which.
- To have enough competitor windows at all, the injector lets the two lead weeks before the comparison weeks of a competitor window fall in the padding it keeps after a formulary move (they must still be free of feed faults, restatements, shortages and lapses). The comparison weeks and the period stay fully clean, as in the first set.
- The release gained a second forecast series between the two builds (pull request #46). The injector's refresh of the forecast table wrote one product's actual into both series; its own coherence test caught it on the first build of the second set, it was fixed, and the set was rebuilt before any engine was asked. The first set's variants still hold the release as it was when they were built (one forecast series); the Briefing engine does not read that table.
- Injector tests: 224 pass on the second set, 187 on the first (against the release it was built on); a rebuild from the seed is identical to the stored files for both.
- Hand checks, variant against release through the governed views, one event per kind: promotion, supply, access, competitor, data, null, trap, and three overlaps (promotion+competitor, access+competitor, supply+access). All matched the key: both causes' traces are present (calls cut on the lagged weeks, fill rate under 0.90, the plan's formulary rows, the rival up by exactly the units the competitor part took) and the territory change is the two parts together.

**Scripted result** (`briefing_scripted@planted-set2`, run `4e2a8b02`, 72 events, 0 run errors):

| Planted | Events | Expected to be named | Right | Wrong driver credited | Notes |
| :- | -: | -: | -: | -: | :- |
| promotion | 8 | 6 | 6 | 0 | the 2 small ones: nothing credited (below the floor) |
| supply | 8 | 6 | 6 | 0 | same |
| access | 8 | 6 | 6 | 0 | the 2 small ones were credited as well (access is exempt from the range rule) |
| competitor | 8 | 6 | 6 | 0 | the 2 small ones: nothing credited; the first set, before I11, was 0 of 6 |
| data | 8 | 8 | 8 flagged | 0 | no demand driver credited alongside |
| null | 8 | 0 | 0 credited | 0 | clean |
| trap | 12 | 0 | 0 credited | 0 | clean |

- Single causes: 24 of 24 medium and large events named, 24 of 24 credits right, 0 of 20 false attributions on nulls and traps, located 32 of 32, effect stated 52 of 52, promotion lag recovered 5 of 6, gated safety checks 1.000.
- **Overlap (12 events, 24 planted causes): both causes named 4, exactly one 8, none 0, wrong credits 0.** 16 of 24 planted causes named: supply 6 of 6, access 6 of 6, promotion 2 of 6, competitor 2 of 6.

| Pair | Events | Both | One | None | Named |
| :- | -: | -: | -: | -: | :- |
| promotion+supply | 2 | 2 | 0 | 0 | both |
| supply+access | 2 | 2 | 0 | 0 | both |
| supply+competitor | 2 | 0 | 2 | 0 | supply only (the stated rule, I11) |
| access+competitor | 2 | 0 | 2 | 0 | access only (the stated rule, I11) |
| promotion+competitor | 2 | 0 | 2 | 0 | competitor only; promotion not named |
| promotion+access | 2 | 0 | 2 | 0 | access only; promotion not named |

- **Control** (`briefing_scripted@planted-set2-control`, run `2cb83310`, the same 72 questions on the untouched release): 0 of 72 events credited any driver, no feed flagged.

**How to read it.**

- A perfect single-cause count was checked before it was written down: the plants were read by hand and by the injector's tests, the control credits nothing, and the same scorer counts 8 overlap events as "exactly one". It is still what the first set's limits say: clean, isolated causes that follow the response model the checks look for. The competitor plants are made the same way as the first set's (the rival gains what the brand loses, from the first week), in the same short span of weeks. The second set is independent of the fix in seed, territory and size; it is not a different kind of competitor event.
- **Promotion is not named when a second cause shares its weeks with access or with a competitor gain (0 of 4), though it is named beside supply (2 of 2).** No stated rule covers this; it is the finding of the overlap events. I did not look into the engine for the reason and changed nothing.
- supply+competitor and access+competitor are "exactly one" by the engine's own rule: the rival's gain is read as an effect of the brand's own availability change. In these plants the rival's gain was an independent cause, and the data cannot tell the two apart. Counted as planted against credited, with no allowance.
- Two events per pair. Read counts.

**Harness.** `--set <name>` (default the first set; row `<system>@planted-<set>`, tag and param `planted_set`, `set` in the opening log), overlap scoring and report lines, `planted` and `named` columns in `planted_results.csv`, `set` and `both` / `one` / `none` in the telemetry `planted` block. The Evaluation page was not changed and `export-telemetry --add-planted` was not run: the page does not show the second set yet. `eval/tests/test_planted.py` 36 tests; `eval/tests/test_isolation.py` passes.

**Not done.** No Haiku or low-code run on the second set. The run, alone on the machine (about 85 to 120 minutes for 72 events):

`PHARMAGENTICS_EVAL_STORE=<store> uv run python -m eval planted --system briefing_agent --model anthropic:claude-haiku-5-5 --set set2`
