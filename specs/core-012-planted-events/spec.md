# Feature Specification: core-012 Planted Events (does the engine name the cause when the cause is known?)

**Feature branch**: `hc-planted`
**Created**: 2026-12-09
**Status**: Draft (first scripted result in `docs/handoffs/2026-12-09-planted-events.md`)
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
- **FR-011**: No planted event, variant, key or sealed parameter is committed. `eval/tests/test_isolation.py` still passes, and `eval/tests/test_planted.py` runs on a temp store with two fake events and a fake system.

### Out of scope

- Changing an engine, a golden case or a scorer so that the planted score improves. A planted score is read, not tuned on; a rule change made after a score is seen is logged as such in the handoff.
- LLM judges. Scoring reads cards only.
- The Forecast lane.

## Known limits (stated in the report's write-up)

- The plants follow a simple response model (a lagged, proportional TRx response to the lever). The engine's checks assume a similar model, so a high recall on promotion, supply and access shows the checks do what they say on clean, isolated causes. It does not show the checks hold on messy real causes. The control run and the nulls and traps bound the false-attribution side only.
- The competitor check reads a rival's share over the 13 weeks before the window; a surge that starts with the change is a definitional blind spot, so a competitor plant that starts with the window is not named. That is a finding about the definition, not a harness fault.
- 60 events (30 per brand) give wide intervals: one event moves a by-kind rate by a sixth.

## Success Criteria

- **SC-001**: `python -m eval planted --system briefing_scripted` finishes with no run error, prints the report of FR-007 and logs one opening.
- **SC-002**: The control run credits no driver more often than the nulls and traps do; if it does, the harness or the injector is investigated before any number is read.
- **SC-003**: `uv run pytest eval/tests/test_planted.py eval/tests/test_isolation.py` passes with no store on the machine.
