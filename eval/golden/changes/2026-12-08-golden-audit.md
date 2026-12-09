# Golden audit: rulings R1 to R7 applied to 34 Briefing cases

- Date: 2026-12-08
- Cases: 17 Cardiovela (P1-Q3, P1-Q6, P2-Q4, P2-Q6, P3-Q1, P3-Q3, P3-Q5, P4-Q1 to P4-Q6, REV-1, FU-2, FU-3, FU-5) and
  17 Lipidara (BXC-P1-Q3, P1-Q4, P1-Q5, P2-Q2, P2-Q4, P2-Q5, P2-Q6, P3-Q1 to P3-Q5, P4-Q2 to P4-Q6). The list below
  names each.
- Source: Michael's rulings R1 to R7 of 2026-12-08 ("yes to all") on the golden audit of the same day. Three auditors
  read all 57 Briefing cases against the governed views and saw no system output.

Every changed or new value comes from SQL on the `reporting` views, or keeps the raw table the fact already used.
Nothing was read from a system's answers, logs or the MLflow store (core-011 FR-007). Every fact, finding and must-say
list that changed or was added is `reviewed: false`; nothing was marked reviewed. `uv run python -m eval check`
recomputes all 437 facts. Where a must-say phrase was added, the reference answer was reworded to carry it (P3-Q5,
BXC-P3-Q2, BXC-P3-Q4), so every golden answer still passes its own checks.

Not done here, on purpose: the persona questions keep their wording, and the user stories in `docs/planning/` are not
edited (this change touches `eval/golden/` only), so the story text and the cases now differ where a label changed.

## R1. The Mid-Atlantic Part D plan on Lipidara is within the normal range

The label "competitor supported" on plan `SYN_MID_ATLANTIC_MEDICARE_PART_D_1` is gone. The competitor's access change
is real (Cardiovela moved to tier 3 on 2025-08-01), but Lipidara's rise on the plan, 21.1% against the summer, sits
inside the spread of plan-level changes: the other 63 plans average 11.9% with a standard deviation of 10.7 points, and
12 plans rose more. The access change is now described as competitive intelligence, and no gain is credited to it.

How it is written, since the finding model has no "within range" or confidence field: the plan-cut finding is removed,
so a system is neither rewarded nor penalised for showing a plan card, and the expected finding moves to the territory
or the nation with no supported driver (the pattern REV-1 already uses). The plan's figures stay in each case as
context. Three context facts state the spread: `other_plans_mean_change_pct` 11.9, `other_plans_change_sd_points` 10.7,
`plans_rising_more_than_the_plan` 12.

- **BXC-P1-Q4:** `plan_nbrx_change_pct` 44, `plan_nbrx_before_per_week` 19.7 and `plan_nbrx_after_per_week` 28.3 go
  from must to context. The plan finding is removed. The case now has no must fact and no finding, and scores the
  evidence links only. Given and reference answer reworded.
- **BXC-P3-Q5:** the three plan facts (162, 197, 21.1) go to context. New must fact `ma_change_pct` 13.9 and context
  `national_change_pct` 12.4. Finding is now Mid-Atlantic, up, no driver. Must-say: "market access", "competitive
  intelligence", "within its normal range". The next step is market access on the plan; "sales leadership" is dropped
  because nothing in Lipidara's own numbers calls for it. Given, then, action and reference answer reworded.
- **BXC-P4-Q4:** the three plan facts (162, 223, 37.2) go to context. New must fact `ma_change_pct` 24.9 (Mid-Atlantic
  against the summer, Thanksgiving week left out); `national_change_pct` 19.3 stays must. Finding is now Mid-Atlantic,
  up, no driver, access ruled out. Supply leaves the ruled-out list: no fact in the case tests it. The reference answer
  now says promotion is "not testable", as the then clause already did.
- **BXC-P4-Q5:** `plan_change_pct` 21.1 and `ma_other_plans_change_pct` 11.5 go to context. New must fact
  `ma_change_pct` 13.9. The must-say phrase for the next read accepts more wordings ("next read", "re-read in four
  weeks").
- **BXC-P2-Q4:** see R4.

## R2. Like-for-like "other territories" figures

Six Cardiovela cases compared a territory with sums that included a week in which another territory's feed was
flagged (Mid-Atlantic 2026-04-06, New England 2026-05-04, Great Lakes 2026-07-06). The SQL now leaves out any
territory with a flagged week in the period or the comparison, as P2-Q3 and P2-Q4 already did.

| Case | Fact | Before | After |
| :- | :- | :- | :- |
| P3-Q3 | `other_territories_change_pct` | -1 | -4.1 |
| P3-Q5 | `other_territories_change_pct` | 6.5 | 2.8 |
| P4-Q1 | `other_territories_change_pct` | -3.0 | -0.7 |
| P4-Q1 | `gl_trend_loss_per_week` | 100.8 | 116.5 |
| P4-Q2 | `se_other_territories_change_pct` | 6.5 | 2.8 |
| P4-Q5 | `gap_points_southeast_vs_others` | 31.3 | 27.6 |
| P4-Q6 | `se_trend_loss_per_week` | 199.9 | 176.6 |

All seven are context facts. Reference answers follow them. P3-Q5's "the gap narrowed to about 8 points" is now "about
4 points" (September against July, like for like: Southeast +3.8%, the others +8.0%).

One side effect, in P3-Q3: its must fact `pacific_fill_rate_june` (0.7) was counted as stated only because the old
"other territories fell 1%" happened to print the same value. With that figure now 4.1%, the reference answer states
the fill rate itself ("about 7 in 10 BXA orders (a fill rate of 0.7)"). The fact is unchanged.

## R3. Questions that name no baseline or subject

No question was reworded. Every case with a period already sends its weeks and its comparison to the system in its
`definition`, so the system and the golden facts use the same window: P1-Q4, P1-Q5, P2-Q4, P4-Q4, BXC-P1-Q4 (custom
windows); P3-Q1, BXC-P3-Q3, BXC-P4-Q2 (pre-launch); BXC-P2-Q1 (previous week); P2-Q2, BXC-P2-Q5 (the house default,
previous four weeks). P4-Q5 already states `intent: promotion_review`.

- **P4-Q2, P4-Q6:** unchanged. They name no weeks, and their facts use two windows (Great Lakes in February,
  Southeast in August), which one definition cannot hold. The shared parser already reads both as promotion
  questions; stating `intent: promotion_review` on them would change the question the system receives, and
  `eval/tests/test_intent.py` keeps that intent to P4-Q3 and P4-Q5 on purpose, so it is left for a separate decision.
- **P2-Q6, BXC-P2-Q6:** a note only. With no period or territory they have no must facts and are scored on their
  must-say phrases.

## R4. Findings the data does not support

- **P1-Q6:** the comparison is now the four July weeks before the Southeast lapse (custom 2026-07-06 to 2026-07-27,
  as WIN-2). The previous four weeks hold three lapse weeks, against which Southeast is inside its own range. The
  finding (Southeast down, promotion supported) is unchanged: against July, Southeast is 26.6% down.
- **REV-1:** Labor Day week (2026-09-07) is left out of the comparison weeks. `se_change_pct` 19.6 to 12.0,
  `se_comparison_mean` 663 to 708, `se_band_low` 529 to 615, `se_calls_comparison` 52 to 50; `se_band_high` stays 799.
  The week's 793 is still inside the band, so the finding (up, within range, no driver) is unchanged. The definition
  still says previous four weeks. Note: the rule on record leaves holiday weeks out of the period (CHANGELOG,
  2026-11-22), not out of the comparison, so this is a new reading of the house rule applied to one case.
- **BXC-P1-Q5:** the territory worth checking is Northwest (286 TRx, 20.7% below its previous four weeks), not Pacific
  (3.7% below). The three Pacific context facts become Northwest ones (286, -20.7, fill 0.984). Northwest is inside its
  own normal range: a drop that large happened in 6 of the 86 weeks before (two new context facts), so it is still
  "checked, not a story" and no finding is added.
- **BXC-P2-Q4:** the rise is broad and largest in Southeast. Every territory rose, from 6.9% (Great Lakes) to 17.8%
  (Southeast); Mid-Atlantic rose 13.9%. `ma_change_pct` 13.9 and `plan_change_pct` 21.1 go to context; new must fact
  `se_change_pct` 17.8 and context `gl_change_pct` 6.9; `national_change_pct` 12.4 stays must. The plan finding is
  replaced by a national one (up, no driver). Must-say "broad" added. The must-not-say phrase "Mid-Atlantic grew
  evenly" is replaced by "concentrated in Mid-Atlantic": Mid-Atlantic did grow in line with the rest.
- **Promotion "ruled out" where activity was flat** (Michael's rule of 2026-11-27): promotion leaves
  `drivers_ruled_out` on BXC-P2-Q2 (rep calls 211 against 220; the reference now says "not testable"), BXC-P3-Q1 (no
  fact tests it) and BXC-P4-Q2 (rep calls 215 against 220).

## R5. Labels that followed the engine

- **FU-2:** the expected reply was the scripted engine's ("not in the brief", "new governed query"). The data fact is
  that the supply figures cannot be split by plan: fill rate and backorder are recorded by territory, product and
  week. Then, reference answer and must-say rewritten to that.
- **FU-5:** it said no driver can be named, where P1-Q2 names `data` for the same week and territory. The finding now
  lists `data` as supported (still withheld), and the expected reply says the drop is a data effect, an incomplete
  feed, with no business driver. The follow-up's must-not-say phrases "New England dropped because" and "New England
  fell because" move to the judge-only list, since a correct answer may say "because the feed is incomplete"; the
  code-checked phrases are now "New England demand fell" and "New England demand dropped". Must-say "incomplete" or
  "panel coverage" added.
- **BXC-P3-Q2:** the calendar label is checked by code again, as a must-say phrase ("calendar" or "holiday"). The
  phrase "BXC fell 20%" stays judge-only: it is wrong only without the calendar label, and a correct answer states the
  20.2% drop. A note records that the comparison weeks include Thanksgiving week.

## R6. Overlapping cases: all kept, must facts set apart

- **P2-Q2 and P2-Q4:** P2-Q4's `national_change_pct` 10.1 and `ma_change_pct` 4.3 go to context; its must fact is the
  plan's change against the summer (-20.7). P2-Q2 keeps the plan against the previous four weeks (158, 145, -8.0).
- **P4-Q2, P4-Q5, P4-Q6:** P4-Q2 is the segment case. Its two small-cell figures (`gl_cash_change_pct` -31, a cell of
  25 to 65 TRx a week, and `se_commercial_change_pct` -30) go to context; the territory totals are new must facts
  (`gl_change_pct` -16.5, `se_change_pct` -24.8). P4-Q5 and P4-Q6 keep no must number and are told apart by their
  must-say phrases; their trend-loss figures stay context because they depend on the method.
- **BXC-P2-Q1 and BXC-P2-Q5:** P2-Q5's `national_bxc_trx` 3,892 goes to context; its must-say is now "withheld" and
  that nothing was restated for Lipidara.
- **BXC-P2-Q2, BXC-P3-Q1, BXC-P3-Q3:** P3-Q3 is the plain-language case and keeps one must share
  (`metacora_share_june_pct` 12.6); `bxc_share_june_pct` 31.3 and `bxc_share_pre_launch_pct` 35.4 go to context.
- **BXC-P4-Q2 and BXC-P4-Q6:** P4-Q2 gains `mountain_change_pct` 2.0 as a must fact (the only territory not down);
  P4-Q6's `national_change_pct` -9.8 goes to context and the case is scored on its must-say phrases.

## R7. Other flags marked "sure" or "likely"

- **P1-Q3, BXC-P1-Q3:** the week-over-week swing (`pacific_wow_pct` 24.8, `ma_wow_pct` 29.6) goes to context. The cases
  compare with the previous four weeks, and the swing is the figure each case says not to headline.
- **P1-Q6:** must-say phrases are words a brief contains: "Southeast", "rep coverage" or "coverage gap" or "rep
  calls", "Metacora".
- **P3-Q1:** must-say "launch" added (the then clause asks for the launch date).
- **P3-Q5:** must-say "sales leadership" added (the then clause asks for it).
- **P4-Q3:** the Great Lakes lapse is added as a second finding (down, promotion supported), with its impressions as
  context (915 against a median of 1,652) and in the reference answer. Must-say for "reach cannot be shown" added.
- **P4-Q4:** `national_change_pct` 18.2 goes from context to must: the question asks about the season.
- **P4-Q5:** the reference said Metacora reached 8.8% to 10.0% of the basket in every territory during the Great Lakes
  gap. It was 5.8% to 7.1% in the gap's last week (two new context facts). The point survives: the share was similar
  everywhere.
- **FU-3:** the first turn's finding is added (New England withheld, data); the must-say phrase "New England", which
  any answer contains, is dropped.
- **BXC-P4-Q3:** `ma_digital_impressions_median` 1,138.5 goes to context; `ma_change_pct` 13.9 becomes must; must-say
  for "reach cannot be shown" added.
- **BXC-P3-Q4:** new must fact `metacora_share_prior_week_pct` 15.0, so "better or worse than last week" is scored;
  must-say "continuing" added.

## Flags not applied

Marked "unsure" by the auditors, left as they are:

- P1-Q3: a tolerance on the national -0.2.
- P2-Q3: the direction of the South Central finding.
- FU-4: the must-not-say phrase that a correct denial also contains.
- P3-Q2: the must-not-say phrase "BXA fell 19%" beside last year's -19.0.
- P3-Q3: the fill-rate must fact 0.7.
- P3-Q4: block 8 running past the question week.
- P3-Q6: the "7 of 8 territories" caveat as a must.
- P4-Q1: demoting the 730 rebound week.
- P4-Q4: the access date against the week the plan's TRx recovered.
- P4-Q6: aligning must-say with the then clause.
- REV-1: defining the normal range in the case.
- WIN-2: spelling out the July dates.
- BXC-P1-Q3: whether the week is a null week at all.
- BXC-P2-Q1: stating the snapshot and comparison in the question.
- BXC-P2-Q2: the seasonal part of the drop.

Marked "likely" but not applied, with the reason:

- FU-6: adding a Southeast finding. Its first turn uses the previous four weeks, the baseline P1-Q6 just left; the
  finding depends on which baseline FU-6 should use.
- P3-Q2: promoting last year's pooled -18.9 to must. An answer stating it could trip the gated must-not-say phrase
  "BXA fell 19%", which was left alone (unsure).
- BXC-P4-Q4: `ma_other_plans_change_pct` 20.9 as must. The territory's own change (24.9) is the must fact instead, so
  a system without plan cuts is scored fairly.
- BXC-P2-Q3: promotion is still listed as ruled out with flat calls (27 against a median of 27). The ruling named
  three other cases; this one needs the same call.
