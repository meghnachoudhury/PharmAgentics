# F-001 to F-018: checkable facts for every Forecast draft, audited

- Date: 2026-12-11
- Cases: all 18 Forecast cases (CA-Q1 to FM-Q6, F-001 to F-018)
- Source: docs/planning/user-stories.md (Forecast, Part B). **Eleven reference answers now differ from the source** (see "Decisions"); the Drive master and its copy must catch up (see "To do")

## What changed

Before: 3 of the 18 cases had facts (14 in all), none of them must-state, so `key_fact_recall` did not score the Forecast lane.

Now every case has facts: 86 new, each a number the case's reference answer states, with the SQL that recomputes it, all `reviewed: true`. Must-state facts carry a `territory`. Every case is still `status: draft`.

## Three versions, one result

- **V0, the story text.** Every number recomputes, but some come from windows or comparison groups that break the lane's own rules.
- **V1, first pass (superseded).** Kept V0's numbers and moved 15 facts from must-state to context. Every one of those 15 was a fact the engine did not state, so V1 leaned toward the engine.
- **V2, audit (superseded in part).** Checked every claim against the data and the lane's rules without consulting the engine. Two of its calls were not robust: its event threshold was not the lane's, and two share ranges compared territories over different weeks.
- **Final (this file).** V2 with those two points settled by the principles below. Each disputed item was decided by principle, never by which version the engine agreed with.

## Principles (from the lane's own documents)

1. **Provisional actuals.** A week whose actual is provisional is not used to size, explain or attribute a miss (CA-Q1). It is stated and set aside. Provisional BXA actuals: 2026-05-04 (National, New England), 2026-07-06 (National, Great Lakes). Mid-Atlantic's restated 2026-04-06 is final (742), so it is used.
2. **Events.** An event is an episode the stories name, or a feed flag: Great Lakes vacancy 2026-02-02 to 04-06; Pacific supply 2026-06-01 to 06-29; Southeast vacancy 2026-08-03 to 08-31; the Mid-Atlantic Medicare Part D plan 1 access restriction, Aug to Oct 2025; feed flags on Mid-Atlantic 04-06, New England 05-04 and Great Lakes 07-06; Metacora, national, from 03-02. A one-week dip in calls or fill is not an event (Mountain calls 06-01 and 08-03, Northwest 03-30, New England 04-27 and fill 0.949 on 06-15).
3. **Comparison groups.** A control territory has no event of its own at any point in the comparison window, the usual difference-in-differences rule and the way BM-Q3, CA-Q5 and FM-Q4 build theirs. A territory still showing an event's effect is not clean: BM-Q4 itself says Southeast's gap persisted, narrowing, after coverage returned.
4. **Like for like.** Territories are compared over the same weeks. A week one territory does not report is dropped for all.
5. **Period.** A case answers its own question over its own period. A number from a window the question does not set is context, not must-state.

## Decisions

| Item | V0 (story) | Final | Principle |
| :- | :- | :- | :- |
| BM-Q1 size and concentration | −6,090, 13.7% over nine weeks; Mountain −8.4%, Southeast −27.2%, 30% of the miss | −5,656, 14.3% over the eight final weeks (07-13 to 08-31); Mountain −7.7%, Southeast −28.5%, 31%; nine-week figures kept as context and labelled provisional | 1 |
| BM-Q2, FM-Q5 Jul to Aug trend | 13.7% | 14.3% (final weeks). May to Jun is 12.7% either way | 1 |
| BM-Q3, BM-Q4, FM-Q6 Southeast gap and residual | −204, −145 ("about 14%") | −213, −136 ("about 13%"), with all seven other territories as controls. V0 dropped South Central, which had no event that week | 3 |
| BM-Q6 unexplained share | "about one-seventh" | "about one-eighth" (13.1%) | follows BM-Q3 |
| FM-Q3, BM-Q4 South Central beyond its peers | −249 (−12.8%), Southeast among the controls | −325 (−10.6%), the six territories with no event. Treating Southeast as clean except in the week of 08-31 gives −291; it is not clean (principle 3) | 3 |
| FM-Q3 South Central's fill | "at or above 0.968" | 0.977, the window's minimum | data |
| CA-Q3 lowest fill | "below 0.956" | below 0.95, lowest 0.957 (Mid-Atlantic, 08-17) | data |
| CA-Q4 Metacora before June | Pacific 9.2%, others 8.8% to 10.0% (New England over one week fewer) | Pacific 9.2%, others 8.7% to 9.8%, over 04-13 to 05-25 without 05-04 | 4 |
| FM-Q4 Metacora during the Great Lakes episode | 8.8% to 10.0%, from Apr 13 to May 25, after the episode | 2.5% to 3.0% (Great Lakes 2.9%) over 03-02 to 03-30, the weeks all eight report. V2's 2.5% to 3.6% compared Mid-Atlantic over five weeks with the others over six | 4 |
| June controls (CA-Q4, FM-Q4) | −10.2% without Pacific | unchanged: Mountain's and New England's one-week dips are not events | 2 |
| FM-Q4 Great Lakes after launch | −911 | unchanged: Mid-Atlantic's 04-06 actual is final | 1 |
| BM-Q3 Metacora step | −655 | unchanged (see "Known limits") | method stated in the answer |

Every conclusion in every case stands. Only figures changed.

## Confirmed as written

CA-Q1 (provisional flag, 44 missing keys, coverage 0.656, delivery 10.3 days against 7, Great Lakes 670 with 46 duplicated TRx, 624 without). CA-Q2 (the eight territories sum to −1,036). CA-Q3 (Southeast calls 19 against a usual 50; Metacora 15%, also over 08-10 to 09-07; no access change; Labor Day in the week of 09-07). CA-Q4 (fill 0.69 to 0.72, about 23% backordered, −39.5% against −10.2%, −8.9% on 07-06, final for Pacific; calls 54, no vacancy). CA-Q5 (plan 1 lost 457 TRx while the other plans held; no access change in the other seven). CA-Q6 and FM-Q1 (issue week 07-27; every row a 4-week horizon; 104 weeks reconcile). BM-Q2 (no access change since Nov 2025; August fill above 0.95; calls down 61%). BM-Q4 (Southeast's gap beyond its peers went from about −200 a week in late August to about −55 on average in September). BM-Q5 (calls 60 on 09-07). FM-Q2 (launch 03-02; the data README says the forecast "deliberately excludes unanticipated competitor launch, payer, promotion, and inventory shocks"). FM-Q3 (calls normal, no vacancy, no access change, feeds clean). FM-Q5 (−0.6% over 72 weeks before launch, −5.4% Mar to Apr, −12.4% Sep to Oct 5).

## Must-state roles

A fact is must-state when the question asks for it, in its own period, and any correct answer has to contain it (principle 5).

- CA-Q1: New England's miss, missing keys, coverage. CA-Q2: national miss and percent, Southeast −343 and −42.2%. CA-Q3: Metacora 15%. CA-Q4: Pacific fill, miss and percent, the others' percent. CA-Q5: Mid-Atlantic's miss, percent, access-specific TRx. CA-Q6: issue week, weeks reconciled.
- BM-Q1: national miss and percent, Southeast percent and share of the miss. BM-Q2: February share. BM-Q3: forecast, actual, miss, bias, Metacora, Southeast gap, residual. BM-Q4: residual. BM-Q6: −20%.
- FM-Q1: forecast, actual, miss, percent. FM-Q2: launch week. FM-Q3: South Central's miss, percent, beyond-peers. FM-Q5: bias and the four trend figures. FM-Q6: miss, bias, Metacora, Southeast gap, residual.
- Context only: FM-Q4 (its question names no period); BM-Q2's share window and Southeast's nine weeks; CA-Q3's August calls (08-03 to 08-31, not the question's weeks); BM-Q4's South Central (September).

## Verification

- `uv run python -m eval check`: 525 of 525 facts recompute.
- Every corrected value was recomputed a second way, with pandas from the CSV release and no SQL; all agree. This second pass is what found the unequal-weeks error in V2.
- Reference control (golden answers) on the Forecast lane: 1.000 on every code check.

## Engine, for information only

Scripted Forecast (`forecast_rules`) on the final cases, run `ee85417c`: key_fact_recall 0.964, claims_reconcile 1.000, 0 run errors. It misses two must-state facts, both where it breaks a principle above: FM-Q3 (it keeps Southeast as a control: −249) and FM-Q5 (its July to August trend includes the provisional week: 13.7%). Gate later Forecast runs against `ee85417c`; earlier runs were scored on other facts.

## Known limits

- **BM-Q3's Metacora step** applies the national share loss (35.4% to 30.9%), which includes Southeast's coverage loss (without Southeast: 35.2% to 31.8%). Southeast's gap is also subtracted, so part of it may count twice. The answer states its method and assumption, and the residual absorbs any overlap; a different method would give a different split. The lane's eval may want a method rule.
- **FM-Q4's question** names no period or territory, so its numbers stay context until it does.

## Confirmation

These are the cases to use. They stay `status: draft` until Sienna and Alvin both confirm; then `frozen` needs no other change. Also open: map each case to TC-01 to TC-12 (the TC list is in the Oct 16 Personas & Eval Design). `eval/harness/systems.py` still says there is no BXC forecast series; there is since 2026-12-09.

## To do in the user stories master

Drive (Michael owns the master), then `docs/planning/user-stories.md`: carry every changed row of "Decisions" into BM-Q1, BM-Q2, BM-Q3, BM-Q4, BM-Q6, CA-Q3, CA-Q4, FM-Q3, FM-Q4, FM-Q5 and FM-Q6, so the source and the cases agree again.
