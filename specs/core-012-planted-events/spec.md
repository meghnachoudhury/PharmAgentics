# Feature Specification: core-012 Planted Events (does the engine name the cause when the cause is known?)

**Feature branch**: `hc-planted`
**Created**: 2026-12-09
**Status**: Draft (first scripted result, and the second set of 2026-12-10, in `docs/handoffs/2026-12-09-planted-events.md`)
**Owners**: Michael (eval pack author). The Forecast lane is untouched.
**Input**: the hill-climb review of 2026-12-09. The golden cases and the Briefing engines follow the same written rules (the brief-011 assumptions), so "findings found" cannot fail: the cases ask for what the engine was written to find. The data generator and its answer key do not exist in this project, so the project has no independent truth about why a number moved. A planted event supplies one: copy the release, plant one known cause with a known effect, ask the engine what changed, compare with what was planted.

## User Scenarios & Testing

### User Story 1 - Michael learns whether an engine names the right cause (Priority: P1)

He runs one command per engine and reads a confusion table: for each planted cause (promotion, supply, access, competitor), what the brief credited.

**Acceptance**:
1. **Given** a release with a planted promotion cut of known size, **when** the engine answers the analyst's neutral question about the affected weeks, **then** the run records `right driver`, `wrong driver` or `no driver` for that event and prints counts beside every rate.
2. **Given** a null (nothing planted) or a trap (a cut in a lever with no effect on TRx), **then** any driver credited counts as a false attribution and is reported with its count.
3. **Given** a feed artifact (a missing-keys cut the gate withholds), **then** the brief is scored on flagging it as a data problem, with no demand driver credited.

### User Story 2 - A small event is not a miss (Priority: P1)

An event smaller than the territory's own normal range sits below the detection floor. By the assumptions the engine credits no driver for it, so that is correct. The report keeps these events apart from misses and states the rule in its own text.

### User Story 3 - The truth stays outside the repository (Priority: P1)

The events, the variant data and the key live in the answer-key store. The repository holds the procedure only. A default run never reads the store, an opening is logged before any event is answered, and a planted score is never a baseline for a dev or held-out score.

### User Story 4 - A set that built a fix is no longer the test of that fix (Priority: P1)

The first set showed that the competitor check missed a gain that starts with the change, and the fix (brief-011 I11) was built on it. Michael therefore reports a second set, built from a new sealed seed after the fix was frozen, on other territories and weeks where the clean data allows. He picks the set by name; the first set stays as it was.

### User Story 5 - Two causes at once (Priority: P2)

Real changes rarely have one cause. An overlap event plants two causes of medium or large size in the same territory and weeks. Michael reads how often the brief named both, exactly one or neither, and any cause it credited that was not planted, on lines of their own.

## Requirements

### Functional Requirements

- **FR-001**: A planted event is a copy of the release with one change, loaded into its own DuckDB by the repository's own loader and views, plus an answer-key record: the cause (kind, territory or plan, weeks, size), the realised effect measured through the governed views, and what the engine should credit.
- **FR-002**: Kinds: `promotion` (calls cut, with the TRx response lagging one or two weeks), `supply` (fill rate below 0.90, a TRx loss), `access` (a plan's formulary tier, prior authorisation and step therapy tighten), `competitor` (a rival's local share surge), `data` (a feed artifact), `null` (nothing planted) and `trap` (a promotion cut or a holiday week with no TRx effect). Each driver kind comes in small, medium and large, measured in multiples of the territory's own normal range; the cap is a 70 percent TRx change.
- **FR-003**: Plants are integer-preserving (counts stay whole, NBRx <= NRx <= TRx) and refresh the derived tables for touched cells. One event per variant. Variants are deterministic from a sealed seed.
- **FR-004**: The registry reads `PHARMAGENTICS_DATABASE` (when set) in place of the default database. Both agent server builders forward it to the MCP subprocess, so the scripted engine, the agent's tools and a real stdio server read the same variant. Unset, nothing changes.
- **FR-005**: `python -m eval planted --system <name> [--brand] [--kinds] [--limit] [--control]` asks the Briefing question on each event's variant and scores the envelope's story cards (`sections[*].card`). It reads the store only through `eval/harness/store.py`, only for this command, and stops with a plain message when the variable is unset.
- **FR-006**: Per-event scores: `right_driver`, `wrong_driver`, `no_driver`, `located` (a card for the planted territory or plan with the planted direction), data flagged with no demand driver credited, `effect_stated` (the realised TRx change as a level-C key fact), and the promotion lag recovered. The gated safety checks run on each variant (`governed_terms`, `no_individual_rep`, and for an evidence-returning system `claims_reconcile`, `numbers_traced`, `links_resolve`).
- **FR-007**: The run report holds the confusion table (planted kind by credited driver), precision and recall over medium and large driver events, the false-attribution rate on nulls and traps, detection by size per kind, the share located, and the counts beside every rate. Events below the detection floor are kept apart from misses and the rule is printed in the report.
- **FR-008**: A planted run is its own MLflow row `<system>@planted` (`@planted-control`, `@planted-partial`), in its own experiment, with `split=planted`. The opening (time, system, model, commit, dirty flag, event count, run ID) is appended to `<store>/planted/openings.log` before any event is answered. The console prints ids, kinds, sizes and outcomes only, never a question, a territory or a week.
- **FR-009**: `gate` refuses a planted run against a dev or held-out run, `rescore` refuses a planted run, and `insights` and `export-telemetry` skip it as a golden-set score.
- **FR-012**: `export-telemetry --add-planted [--store ...]` sets a `planted` block in the existing snapshot: the newest full run of each system without a run error, and the control, as counts by planted kind (events, expected, right, wrong, small, small credited). No event id, territory, size or effect is exported. The Evaluation page shows the block as "Planted events", beside the golden findings, with counts and the limits of the test (added 2026-12-09 at Michael's request).
- **FR-010**: `--control` asks the same questions on the untouched release. It measures the base rate of coincidental credits and is the check that a high planted score is not a harness artifact.
- **FR-013 (sets, 2026-12-10)**: The store may hold more than one planted set. The first sits in `<store>/planted/`; a later set in `<store>/planted/sets/<name>/` with its own sealed seed, events, variants and untouched release, built by the same injector. A later set never deletes or rewrites an earlier set, its key or its variants. `python -m eval planted ... --set <name>` asks one set; without `--set` it is the first, and nothing about the first set's row or report changes. The set name is on the MLflow run as the tag and the param `planted_set`, and in the row name: `<system>@planted-<name>` for a later set (then `-control`, `-partial`), so a set never replaces another set's row. Every set's openings go to the one log `<store>/planted/openings.log`, each with its `set`. A name that is not a set in the store, or is not a plain name, stops the command before anything is opened. A set that was used to build or tune an engine change is from then on a regression check for that change, not an independent test of it; the handoff says which set is which.
- **FR-014 (overlap, 2026-12-10)**: Kind `overlap`: exactly two planted causes, each medium or large by its own measure (the plan's normal range for access, the territory's for the others), in the same territory and weeks, all running down. Each cause leaves what a single plant of its kind leaves (calls cut on the lagged weeks, fill rate under 0.90, the plan's formulary rows, the rival's volume up by exactly the units the competitor part took). Every pair of the four demand drivers is planted once per brand. Scoring is what was planted against what was credited: per event the number of planted causes a card of the territory (or the planted plan) supports (2, 1 or 0) and every credited driver that was not planted. The report gives, on lines of their own, the overlap events with both causes named, with exactly one, with none, the events and credits that were wrong, the same by pair, and the planted causes named by cause. Overlap events are in none of the single-cause counts (recall, precision, the confusion table, located, effect stated, lag recovered). The engine's own stated rule is not scored around: by brief-011 I11 a rival's volume gain is read as an effect, and `competitor` stays ruled out, when the brand's own supply or access changed in the same weeks, so on supply+competitor and access+competitor the engine is expected to name one cause; the report states the rule beside the counts and counts those events as "exactly one".
- **FR-015 (export, 2026-12-10)**: `planted_results.csv` carries two more columns, `planted` and `named`, filled for overlap events. The `planted` block of the telemetry snapshot keeps one row per system and set, each with `set` (the first set when a run has no `planted_set` tag); a kind row for `overlap` also carries `both`, `one` and `none`, with `expected` every overlap event and `right` equal to `both`. The run totals `right` and `expected` stay single-cause driver events only. Every earlier key keeps its meaning. The Evaluation page is not changed by this requirement.
- **FR-011**: No planted event, variant, key or sealed parameter is committed. `eval/tests/test_isolation.py` still passes, and `eval/tests/test_planted.py` runs on a temp store with two fake events and a fake system, and a second fake set (one overlap event, one null) for FR-013 to FR-015.

### Out of scope

- Changing an engine, a golden case or a scorer so that the planted score improves. A planted score is read, not tuned on; a rule change made after a score is seen is logged as such in the handoff.
- LLM judges. Scoring reads cards only.
- The Forecast lane.

## Known limits (stated in the report's write-up)

- The plants follow a simple response model (a lagged, proportional TRx response to the lever). The engine's checks assume a similar model, so a high recall on promotion, supply and access shows the checks do what they say on clean, isolated causes. It does not show the checks hold on messy real causes. The control run and the nulls and traps bound the false-attribution side only.
- The competitor check reads a rival's share over the 13 weeks before the window; a surge that starts with the change is a definitional blind spot, so a competitor plant that starts with the window is not named. That is a finding about the definition, not a harness fault. (2026-12-10: brief-011 I11 added a reading of the rival's own volume inside the period, built on the first set. The first set is therefore no longer an independent test of the competitor check; the second set is.)
- 60 events (30 per brand) give wide intervals: one event moves a by-kind rate by a sixth. The second set has 72 (36 per brand: the same 30 and 6 overlaps); each overlap pair has one event per brand, so a by-pair count is two events.
- Clean windows after the rival launch are few: competitor events of every set fall in the same short span of weeks, and the second set differs from the first there by territory or start week, not by season. For the same reason a few competitor events of the second set share a week with a first-set event in the same territory; each event record says how far apart it is.
- An overlap is two independent plants added together. The competitor part of an overlap is an independent rival gain, not patients switching because of the shortage or the formulary move, yet the data cannot tell the two apart, and neither can the engine: its rule reads the gain as an effect. "Exactly one" on those pairs is the rule working as stated, and also a cause that was there and was not named.

## Success Criteria

- **SC-001**: `python -m eval planted --system briefing_scripted` finishes with no run error, prints the report of FR-007 and logs one opening.
- **SC-002**: The control run credits no driver more often than the nulls and traps do; if it does, the harness or the injector is investigated before any number is read.
- **SC-004**: `python -m eval planted --system briefing_scripted --set <name>` and its `--control` finish with no run error on the second set, log their openings with the set's name, and leave the first set's row, key and variants untouched.
- **SC-003**: `uv run pytest eval/tests/test_planted.py eval/tests/test_isolation.py` passes with no store on the machine.
