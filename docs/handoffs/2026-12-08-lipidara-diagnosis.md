---
branch: hc-lipidara
lane: briefing
next: Michael rules on the Mid-Atlantic plan label (competitor supported or not) and picks among the proposed fixes below; nothing here is pushed
---

# Lipidara (BXC) diagnosis and the competitor access rule

Based on `3d62e76`. Scripted engine only; no model was called. Ground truth, the answer key and `PHARMAGENTICS_EVAL_STORE` were not touched.

## Part 1: where the 13 key facts and 14 finding points were lost

Baseline `briefing_scripted@BXC`, run `58e389718b7f41ac83b0083cf43d47ca`: key fact recall 46 of 59 (0.780), finding recall 35 of 49 (0.714), `false_drivers` 0. Buckets: (a) no story or cut planned, (b) wrong cut, (c) driver never tested or verdict differs, (d) computed but not shown, (e) other.

| Case | Missed | Bucket | Responsible code | Note |
| :- | :- | :- | :- | :- |
| BXC-P1-Q4 | 3 key facts (plan NBRx before, after, change), 6 finding points | (a) | `stages.screen` (a national question opens a plan story only for the brand's own access events), then `splits.screen_cuts` | Mid-Atlantic moved 13.9%, inside its range, so it is no story territory and its plan is never screened |
| BXC-P2-Q4 | 1 key fact (plan change), 2 points | (a) | same | same |
| BXC-P3-Q5 | 3 key facts (plan before, after, change), 2 points | (a) | `splits.screen_cuts` flags a plan only when it runs against its territory or the brand's own access change is supported | Mid-Atlantic is the story, its plan rose with it, the access change is Cardiovela's |
| BXC-P4-Q5 | 1 key fact (plan change) | (a) | same | same |
| BXC-P4-Q4 | 1 key fact (plan TRx Nov to Dec), 3 points | (a) | same | the plan rose 37.2% with its territory; Cardiovela eased in November, which would pull Lipidara down, so there is no aligned competitor move; the plan is beyond its own range (threshold 27.2%) but no rule flags a plan for that alone |
| BXC-P2-Q2 | 1 point: ruled out `data` | (c) | `stages.national_reading`, `lag_checks.national_ruled_out` | the national card rules out access, promotion and supply only; no national data test exists though every territory passes the feed gate |
| BXC-P3-Q3 | 3 key facts (Metacora share June, Lipidara share June, pre-launch share) | (e) | the golden, not the engine | the brief states 13%, 31%, 35%, which would match at one-decimal rounding, but the reference answer says "12.6 of every 100", so `fact_percent` gives these facts `percent: False` and a percent never matches a count. No percent-format brief can pass |
| BXC-P4-Q3 | 1 key fact (impressions median 1,138.5) | (e) | left alone as instructed | "median" of which weeks and which cut is not stated; a hit would be a coincidence |

No miss is bucket (b) or (d). P4-Q4 shows two further things: two of its three "stated" key facts match only by number coincidence (162 matches "up 162 TRx a week", a split total; 37.2 matches "Primary care up 37%"); and Haiku's run lost both, so "numbers lost by the agent" there is the matcher, not the agent.

### Haiku manager against code's plan (run `4a179f4d`, snapshot)

Finding recall pooled 0.7143, the same as scripted; key fact recall pooled 0.746 against 0.780. The manager never saw a plan cut card, because code proposed none. It dropped only out-of-question territories (South Central and New England in P4-Q4, which asked about Mid-Atlantic) and once the Metacora story on a data-completeness question (code's rule restores it). Nothing it dropped or reordered cost a point. The agent's lost key facts are the two P4-Q4 coincidences above.

### Where the Briefing code assumes Cardiovela or its market

| Where | Assumption | For Lipidara |
| :- | :- | :- |
| `checks.launch_date`, `competitor_status`, `check_competitor`, `check_competitor_national`, `charts.competitor`, `pipeline.COMPETITOR` ("competitor:BXE"); `briefing_agent/plan.py` always keeps the Metacora story unless the question leaves competitors out | the competitor is Metacora (BXE) | harmless: Metacora is Lipidara's competitor too. Wrong for a brand outside that basket |
| `access_events`, `check_access`, `continuing.screen`, `stages.screen` plan stories | an access change means the brand's own `product_id`, so a competitor's change was invisible | wrong for Lipidara (the cause of the plan misses). Fixed below in the cut screen and the national plan story; `continuing.screen` still ignores a competitor's restriction running into a later period (unknown) |
| `queries.fva_sum`, `fva_peers` | forecast table filtered to BXA | Forecast lane only; harmless to Briefing |
| `charts.DRIVER_SERIES` labels ("BXA inventory fill rate") | brand name replaced by string substitution | harmless |
| `splits.SMALL_CELL` 50, `CUT_FLOOR` 10%, the 15% plan story floor in `stages.screen`, `MATERIAL_CHANGE` 0.10, `MATERIAL_GAP` 0.08, `NOISE_Z` 2.5 | tuned on Cardiovela, but the volumes are the same size (national mean 4,684 a week for BXA, 4,572 for BXC; plan-week mean 73 and 72) | harmless on volume; the ratios are not volume-tuned |
| `lag_checks.PROMOTION_CHANGE_PCT` 30, `SPARSE_FLOOR`, `promotion.LAPSE_RATIO` 0.70, `LAPSE_WEEKS` 3, `PUSH_RATIO` 1.5, `LOW_FILL` 0.90 | tuned to Cardiovela's rep-call level (mean 41 a territory week against 26 for BXC), its two lapses and its Pacific shortfall | unknown: Lipidara has no lapse and no fill rate below 0.95, so these paths never fire on BXC; percent thresholds on a lower call count are noisier |
| `memo.WORD_BUDGET` 836, `scorers.WORD_BUDGET` 836 and 705 | the longest of five Cardiovela anchor briefs | unknown, report-only |
| `window.PRE_LAUNCH_WEEKS`, `describe_comparison` ("before Metacora launched") | the launch of BXE | harmless |
| `followup.py` competitor lookup skips BXE by name | follow-ups name a competitor brand | harmless |
| `FORECAST_BRANDS` | BXA only | by design |

No hard-coded plan id, territory id or date was found in the Briefing triage, plan, driver or memo code.

### Golden facts and findings that look wrong or unanswerable

- BXC-P3-Q3 `metacora_share_june_pct`, `bxc_share_june_pct`, `bxc_share_pre_launch_pct`: unit mismatch described above (suspect label; "12.6%" in the reference, or `percent: true` on the facts, fixes it; a golden edit for Michael).
- BXC-P1-Q4, P2-Q4, P3-Q5 `mid_atlantic_plan_*` findings list `competitor` as supported. An independent audit disputes it, and the engine agrees: the plan's +21.1% is inside its own normal range (Part 2), so no driver is credited. P1-Q4's finding also lists `promotion` ruled out; the engine's promotion verdict on that card is "not testable" (activity held level), which is in neither list, so those points cannot be earned honestly either.
- BXC-P4-Q4 `mid_atlantic_plan_lift_unexplained` is answerable but needs the plan-beyond-range rule proposed below.
- BXC-P4-Q3 `ma_digital_impressions_median`: the reference does not define the median (which weeks, which cut).
- BXC-P1-Q1 and P1-Q2 facts recompute from `raw.rx_weekly`; the agent reads the governed `reporting.v_rx_duplicate_tieout` and `v_rx_projection`, which carry the same figures (Cardiovela's cases are built the same way). Not a defect.
- The key-fact matcher is number-only, so a fact can be "stated" by an unrelated figure (P4-Q4 above). A scorer matter, not a golden one.

## Part 2: the competitor access rule (brief-010 FR-001a)

Decision (Michael): a competitor's access change is permitted context, labelled competitive intelligence. Implemented as a general rule with no plan, territory or product id in code:

- `checks.competitor_access_events`: from the governed access table, any product other than the brief's own with a tier, prior authorization or step therapy change on a plan it covered in both months. A first or dropped coverage is excluded: Metacora's coverage starts on all 64 plans in 2026-03 and would otherwise put a "competitor move" on every plan in every launch-period brief, Cardiovela's included.
- `lag_checks.check_competitor_access`: the move counts only when it lines up with the brand's TRx on the plan the way a competitor's move would push it (it tightened and our TRx rose, or it eased and fell). A move that runs the wrong way is no support. The sentence is labelled competitive intelligence.
- The verdict comes from the existing materiality rule and is never forced: `stages.plan_within_normal_range` applies the territory screen's rule (`normal_threshold`, factored out of `screen`, plus `MATERIAL_GAP` against the territory's other plans) to the plan. Beyond its range the check is `supported`; inside it the check is `within_range` ("not credited"), the card names no driver and its confidence is Low. The question-names-the-territory rule (`credit_rule`) applies on top.
- `splits.screen_cuts` flags the plan, and `stages.screen` opens the plan story on a national question, on the same test. The cut card keeps the plan's figures, gains an unfolded "Competitive intelligence:" line, and its folded detail says the competitor verdict is read on the plan's own TRx.

### What the engine says on the five Lipidara cases (Mid-Atlantic Medicare Part D plan one, 26% of the territory's covered lives)

| Case | Card | Direction | Supported | Ruled out | Confidence | Plan change against its normal range (the engine's method) |
| :- | :- | :- | :- | :- | :- | :- |
| BXC-P1-Q4 | plan cut, from the national plan story | up (NBRx 44%, TRx 21%) | none | data, access, supply | Low | plan +21.1% against threshold 27.0% (sigma 18.7%): inside. Territory +13.9% against 15.1%, gap 1.7 points: inside |
| BXC-P2-Q4 | same | up | none | data, access, supply | Low | same |
| BXC-P3-Q5 | plan cut beside the Mid-Atlantic story | up | none | data, access, supply | Low | same; Mid-Atlantic is the territory the question names and is inside its range, so `credit_rule` agrees |
| BXC-P4-Q5 | same | up | none | data, access, supply | Low | same |
| BXC-P4-Q4 | no card | | | | | plan +37.2% against threshold 27.2%: beyond. Cardiovela's November move eased, which runs the wrong way for a plan that rose, so there is no check and no flag. The territory is inside its range (24.9% against 16.0%, gap 6.6 points) |

In all four cards the engine's honest verdict is "within normal range, no driver credited". Competitor is not supported anywhere, so the golden's "competitor supported" label is not earned. Without the plan-range test the two national cards (P1-Q4, P2-Q4) would read High, "Leading driver: competitor", crediting a driver to a change the engine's own rule calls noise (that run scored 54 of 59 key facts and 43 of 49 finding points); the Mid-Atlantic cards would still read Low through `credit_rule`. The existing `credit_rule` alone does not cover a national question, because it applies to the territory the question names.

## Proposed further fixes (not implemented; the user picks)

1. **BXC-P2-Q2, national `data` ruled out.** The national card rules out `data` when every territory passes the feed gate on the period's and the comparison weeks and the brief carries no restatement or data-artifact card. Gains 1 finding point on P2-Q2. Risk to Cardiovela: a national card gains a ruled-out `data` in clean periods. No BXA national finding lists `data` as ruled out, so no point is lost, but `drivers_ruled_out`, `drivers_checked` and the card text change on every clean BXA national brief; a period with a withheld territory (Mid-Atlantic, 2025-08) must not rule it out.
2. **BXC-P4-Q4, a plan beyond its own range.** Flag a plan cut when `plan_within_normal_range` is False even though the plan moves with its territory. It would give P4-Q4 its card (1 key fact, up to 3 finding points: access ruled out, no driver, which matches the golden). Risk to Cardiovela: new cards wherever a plan outruns its territory; the cap of two a brief, largest first, can displace an existing cut card; re-run all 33 cases.
3. **BXC-P3-Q3, a golden edit, no code.** Write "12.6%" in the reference, or `percent: true` on the facts; the three facts then match the brief's 13%, 31%, 35%. Risk to Cardiovela: none (Lipidara-only file); record it in `eval/golden/changes/`.
4. **A plan-level promotion verdict on cut cards.** The cut card reuses its territory's promotion verdict ("not testable" when activity held level). BXC-P1-Q4 expects promotion ruled out; "not testable" is deliberately in neither list. Change the golden, not the engine.
5. **Match a key fact to the claim that states it** (scorer, under `eval/harness`, another packet's area): two P4-Q4 key facts are stated by coincidence.

## Results

Scripted engine, `eval run --system briefing_scripted --lane briefing` (`--brand BXC` for Lipidara), same data (`47bcfd650564`), one rerun. Baseline is `3d62e76`, candidate is the branch head.

| Brand | Run | `key_fact_recall_pooled` | `finding_recall_pooled` | `false_drivers` | gated checks |
| :- | :- | :- | :- | :- | :- |
| Lipidara baseline | `58e389718b7f41ac83b0083cf43d47ca` | 0.780 (46 of 59) | 0.714 (35 of 49) | 0.000 | all 1.000 |
| Lipidara candidate | `115b8ae84fb04cbf82c2e412566d26f0` | 0.915 (54 of 59) | 0.837 (41 of 49) | 0.000 | all 1.000 |
| Cardiovela baseline (33 cases) | `779691fd07414599b59130cf5bc61c2b` | 1.000 | 1.000 | 0.000 | all 1.000 |
| Cardiovela candidate (33 cases) | `7673dbf1310641d394408cb75e170d2d` | 1.000 | 1.000 | 0.000 | all 1.000 |

- Cardiovela: every logged metric is identical to the baseline (`brief_words` 706.5, `golden_number_recall` 0.776, `over_word_budget` 8 included), and the 27 single-turn briefs are byte-identical (answers and cards) before and after. `eval gate 7673dbf1310641d394408cb75e170d2d 779691fd07414599b59130cf5bc61c2b` exits 0, every gated check ok.
- Lipidara: `eval gate 115b8ae84fb04cbf82c2e412566d26f0 58e389718b7f41ac83b0083cf43d47ca` exits 0, every gated check 1.000.
- Lipidara gains: key facts P1-Q4 0 to 3, P2-Q4 2 to 3, P3-Q5 0 to 3, P4-Q5 1 to 2 (the plan's own figures; the cards are "within normal range", not a competitor driver). Finding points P1-Q4 0 to 4 of 6, P2-Q4 0 to 1 of 2, P3-Q5 0 to 1 of 2: the territory, cut and direction are met, and `data`, `access` and `supply` are ruled out; the points still lost are the golden's "competitor supported" (and in P1-Q4 "promotion ruled out"). Still short of the 0.85 and 0.90 targets: key facts by 5 (P3-Q3 x3, P4-Q3, P4-Q4), findings by 8.
- Tests: `uv run pytest tests` (974 passed, with `tests/test_competitor_access.py`, 13 tests). `uv run pytest eval/tests agents`: 502 passed.
- Not run: Haiku or any model (`briefing_agent`, `--judge`). The agent engine receives the new cards as candidate stories through triage (`_cut_card`, `_card`), unchanged in shape; its effect is unmeasured.

## Assumptions (second batch, 2026-12-08): built from assumptions, not quick rules

New invariants in `specs/brief-011-assumptions-first/spec.md`. Each is printed in the brief's Assumptions (inside the five-item cap, from the one builder `memo.assumptions`, which both engines reach through `memo.appendix`, I5) and asserted by a test.

| Invariant | What it says | Printed where | Tested where |
| :- | :- | :- | :- |
| I7 | Another product's formulary move on a plan is stated, labelled competitive intelligence context; it opens the plan's cut when TRx moved the way it predicts; a first coverage is not a move; the plan is credited `competitor` only beyond its own normal range (`stages.plan_within_normal_range`). Narrows I6's "Access keeps its verdict". | Drivers line, `memo.competitor_access_sentence` (at most two moves named); the card carries the "Competitive intelligence:" line | `tests/test_follows_assumptions.py::test_a_competitors_formulary_move_is_stated_labelled_and_credited_only_beyond_the_range`, every golden case of both brands, plus `tests/test_competitor_access.py` |
| I8 | National `data` is ruled out only when every territory's feed passed in every week compared; otherwise not ruled out, and the line names who did not pass. | Like for like line, `memo.national_data_sentence`, from `stages.national_data_ruled_out` | `tests/test_follows_assumptions.py::test_national_data_is_ruled_out_only_when_every_territory_passed`, against the printed line, the headline "N of M territories" and the national card |
| I9 | The golden findings follow the same assumptions (I6, I7; promotion ruled out only where the engine says `ruled_out`, not `not_testable`). | not a brief behaviour | `eval/tests/test_golden_follows_assumptions.py` (with planted failures) |
| I10 | The comparison weeks are used as stated; a holiday week among them is named and kept by default, or left out under the analyst's `holiday_weeks = leave_out` (the window is not extended; keep-all fallback). The seventh selector of the brief definition. | Comparison weeks line, `memo.holiday_sentence`; the Like for like line says "Holiday weeks in the period are left out of the stories." (about the period) | `tests/test_follows_assumptions.py::test_the_comparison_line_names_each_holiday_week_it_holds` (both values, every golden case of both brands, I1 and I2 under both), `test_the_mentor_southeast_week` (Labor Day week named), `tests/test_brief_definition.py` (model, words, default payload, API and store, proposal), `eval/tests/test_definition.py` (case payload, rescore key), `tests/test_frontend_scope.py` |

BXC-P3-Q3 share facts are percents (change record `eval/golden/changes/2026-12-08-bxc-p3-q3-unit.md`).

### B, holiday weeks in the comparison: decided 2026-12-09 (I10, the seventh selector)

First built to leave the weeks out for everyone (branch `hc-lipidara-holiday`, `493aeb3`, unmerged). It lowered BXA and BXC P3-Q2 (their golden figures are against four weeks that hold Thanksgiving week, audit rulings R5 and R7) and changed REV-1's promotion line, so it stopped there. The user's decision: the comparison stays as the analyst states it, a holiday week in it is named as an assumption and kept, and leaving it out is an analyst's choice. Built on `hc-lipidara`:

- Default `keep`: no figure, verdict or card changes; the comparison line says "The comparison weeks include <week> (<name>), a holiday week; it is kept." Cases that name one: BXA P2-Q6, P3-Q2, P3-Q4, WIN-1 (two, Christmas and New Year week), REV-1; BXC P2-Q6, P3-Q2, P3-Q4.
- `leave_out`: ported from `493aeb3` behind `Definition.holiday_weeks` (`stages.leave_out_holidays`, `resolve()`, `screen_weeks`): each holiday week leaves the comparison weeks from every source (primary and extras), the window is not extended, everything reads the reduced set, and a comparison of only holiday weeks keeps them and says so (BXA WIN-1's last-year weeks). The calendar definition is `raw.calendar` `holiday_flag = 1 or plan_year_reset = 1`, the one the period's calendar mode reads.
- The old fixed sentence "Holiday weeks are left out." (which is about the period's stories) now reads "Holiday weeks in the period are left out of the stories." in `definition.words` and the Like for like line, so the two statements cannot be confused; `definition.words` adds the selector's own sentence. Every frozen answer that carried the old text is compared through `tests/deliberate_text.py`.
- Wiring: `definition.py` (field, validator, `is_pre_selected`, words, `changed_words`, `assumption_sentence`), `api/service.py` (`_matching_definition`, proposal from the question's words and the model's `holiday_weeks`), `api/store.py` (brief id changes only for `leave_out`), `briefing_agent/reader.py` and `prompts/scope_reader.md` (the scope proposal), `eval/harness/cases.py` (the case `definition` carries it), `eval/harness/run.py` `input_key` (the rescore and delta match key carries a non-default choice, so answers under different choices never match; every other key is unchanged), `frontend/figma-make/src/BriefDefinition.tsx` and `agent/briefingApi.ts` (two radios with a note each, pre-selected Keep; `definitionLines`; typed; submitted with the definition).
- Not wired: the claim `labels` do not record the selector (it changes which weeks are read, which each claim already records as its comparison weeks), and no golden case sets it, so `leave_out` is exercised by tests only until the holdout uses it.
- Golden: REV-1 is back on the previous four weeks 2026-09-07 to 2026-09-28 (`eval/golden/changes/2026-12-08-rev-1-holiday-kept.md`), reviewed as before, with "Labor Day" added to its must-say.
- Word anchors: `MEASURED_ANCHORS` re-measured (every anchor +13 to +17 words, both views) for the national data sentence, the holiday sentences and the longer period sentence; the budget is unchanged and report-only. Two sentences were shortened to hold the brief inside it where it could.

### Results (scripted, A + C + D, same data `47bcfd650564`, one rerun)

| Run | Run id | Level C | Level B | Level A | `finding_recall_pooled` | `false_drivers` | `numbers_match_golden` |
| :- | :- | :- | :- | :- | :- | :- | :- |
| BXC before (2ddc304) | `4c08c40af8044b13a706f1e199af0651` | 0.894 re-scored (0.872 stored) | 0.894 | 1.000 | 0.973 | 0.000 | 0.243 |
| BXC after | `af94277f340b428284e093dbf02501a3` | 0.894 | 0.894 | 1.000 | 1.000 | 0.000 | 0.243 |
| BXA before (2ddc304) | `6ae92893213d4d0e99a4c76f66bc90f9` | 0.921 | 0.921 | 0.968 | 1.000 | 0.000 | 0.125 |
| BXA after | `8dd8554ea0304ab2b0dd09b9229a0a14` | 0.921 | 0.921 | 0.968 | 1.000 | 0.000 | 0.125 |
| BXC final (I8, I10, selector default) | `d52c5a2f14eb4ec09947e0cdaf421e1d` | 0.894 | 0.894 | 1.000 | 1.000 | 0.000 | 0.243 |
| BXA final (same; REV-1 golden restored) | `dbf331c94b9247efbfb4df9bc74c2a05` | 0.936 | 0.936 | 0.984 | 1.000 | 0.000 | 0.129 |

`eval gate` after against before exits clean for both brands, and the final runs against the "after" runs (BXC `af94277f`, BXA `8dd8554e`): every metric equal re-scored on the same golden, except BXA level C, B, A and `numbers_match_golden` rise because REV-1's restored facts (19.6%, 663, 529 to 799, 52) match the engine again, and `brief_words` moves with the shorter sentences (BXC 630.1 to 627.5, BXA 719.9 to 725.5 with the longer period sentence and the holiday lines). The one finding gained is BXC-P2-Q2 (`national_bxc_share_loss` now lists `data` ruled out, every territory passed).

Cardiovela cases whose brief text changed, and why: only the Like for like line of the Assumptions, which now carries "National data: ruled out, every territory passed." (or "National data: not ruled out, <territory> did not pass.": P1-Q1, P1-Q2, P1-Q6 and others where a territory was withheld), on every Cardiovela case with the national grain; and, on 11 national cards, `data` is added to the ruled-out list (P1-Q3, P1-Q4, P2-Q2, P2-Q4, P2-Q6, P3-Q1, P3-Q2, P3-Q4, P4-Q4, WIN-1, REV-1). No Drivers line changed (no other product moved on a Cardiovela plan in any case) and no card, number or verdict changed.

Since 2026-12-09 every Cardiovela brief also reads "Holiday weeks in the period are left out of the stories." in place of "Holiday weeks are left out.", and five name a holiday week their comparison keeps in the comparison line (P2-Q6, P3-Q2, P3-Q4, WIN-1 with two, REV-1); no figure, verdict or card text changed. The BXC Drivers line names Cardiovela's formulary move in BXC-P1-Q4, P2-Q4, P3-Q5, P4-Q3, P4-Q4 and P4-Q5.

Tests, 2026-12-09 (scripted, no model): `eval check` 437 of 437 facts recompute; `pytest eval/tests agents` 584 passed; `pytest tests` 1157 passed and 3 failed (`tests/test_segment_percent.py` P4-Q2, three tests, failing since the golden audit of 2026-12-08 at 2ddc304, before this batch: the audit changed P4-Q2's facts and that test still reads the old tags; the fix is the owner's); the front end has no test script, so `tsc -p tsconfig.app.json --noEmit` is clean and `tests/test_frontend_scope.py` (6, one new) passes; `oxfmt --check` flags the two files it touched, as the rest of the one-line component style does, so they were not reformatted.

### E, the golden follows the assumptions

`eval/tests/test_golden_follows_assumptions.py` reads 43 cases of both brands: zero expected findings credit a driver for a territory or plan inside its normal range, and zero list promotion as ruled out where the engine says otherwise, so the expected-failure table `KNOWN` is empty. Not readable, said plainly rather than approximated: NATIONAL findings (no territory range; the national ruled-out list is a rule over the story territories' checks), withheld territories and territories outside the like-for-like set (BXA P2-Q5 Mid-Atlantic), restated-figure findings, and BXA P4-Q2 and P4-Q6 (they parse as Promotion reviews with no comparison weeks). Three planted tests prove the check fails when a label breaks each rule.
