---
branch: michael
lane: briefing
next: decide whether promotion should be named beside another cause (it is not, on 4 of 4 two-cause events); fix `gcp.py telemetry` so it keeps the holdout and planted rows
---

# Competitor gain inside the period (brief-011 I11) and the second planted set

Follows `2026-12-09-planted-events.md` and `2026-12-09-eval-hillclimb.md`. Michael asked for the competitor fix on 2026-12-10, then for a fresh planted set before shipping it.

## What changed in the engine

- The first planted set named 0 of 6 competitor gains: `check_competitor` read Metacora's share only in the weeks before the period, so a gain that starts with the change was invisible.
- **I11** (`specs/brief-011-assumptions-first/spec.md`): where the share reading rules the competitor out, the check also reads Metacora's own weekly volume in the territory, the period against the check's stated weeks. It supports `competitor`, as an association, only when the change is beyond the series' normal range (`stages.normal_threshold`, weeks since launch), beyond the other territories by the screen's material gap, and against the brand. Share inside the period is still never compared.
- **Effect, not cause:** when the brand's own supply or access changed in the same weeks, the rival's gain is read as patients switching and `competitor` stays ruled out with that reason (`checks.own_availability_cause`). Found on Pacific, week of 2026-06-08: without it the supply story also credited the competitor and two cases lost their supply key facts (Cardiovela key facts 0.936 to 0.873).
- Code: `src/pharmagentics/tools/checks.py` (`competitor_volume_move`, `own_availability_cause`, `COMPETITOR_GAIN_SENTENCE`). Both engines read it through `check_competitor`.
- The Assumptions' Drivers line gains "A gain inside the period is read from its own volume, not its share." after the share weeks (14 words). Pinned texts: `tests/deliberate_text.py`; anchor word counts re-measured in `eval/harness/scorers.py` (P1-Q2, P3-Q5, P4-Q1 +14).
- Tests: `tests/test_competitor_in_period.py` (7).

## Gates (single passes, against the candidates of 2026-12-09)

| Run | Key facts | Findings | Gate |
| :- | :- | :- | :- |
| Cardiovela, Scripted `8eee35f2` vs `8bce0de9` | 0.936 (0.936) | 1.000 (1.000) | pass |
| Cardiovela, Haiku `611932c6` vs `f866cbd9` | 0.936 (0.921) | 0.972 (0.972) | pass |
| Lipidara, Scripted `68c1fbee` vs `ffe134bf` | 0.894 (0.894) | 1.000 (1.000) | pass |
| Lipidara, Haiku `219417e7` vs `09abcad6` | 0.915 (0.915) | 1.000 (1.000) | pass |

The first Lipidara Haiku pass (`45a79c26`) had one crashed brief (a transient `InvalidStateError`) and one capped brief, and scored 0.830 / 0.946; the repeat had neither. The two Scripted golden runs predate a wording-only move of the new sentence.

## Planted events

- **First set, after the fix:** 24 of 24 on both engines (competitor 6 of 6), 0 of 20 false causes, control 0 of 60. Not independent for the competitor check: the fix was built on these events. It is no longer the set the Evaluation page reports.
- **Second set (`--set set2`, new seed, 72 events):** see "Second set (2026-12-10)" in `2026-12-09-planted-events.md` for the Scripted counts. Single causes 24 of 24; two causes at once, both named on 4 of 12. By pair: promotion with supply and supply with access name both; supply or access with a competitor gain name the supply or access cause only (I11's effect rule); promotion with access names access only, and promotion with a competitor gain names the competitor only. Control 0 of 72.
- **Second set, Haiku (`e920dde2`, 72 events, no errors, 109 minutes):** the same counts as Scripted, as expected, since the driver verdicts come from the shared checks. Single causes 24 of 24 (6 of 6 per kind), precision 1.00, nulls and traps 0 of 20, feed faults flagged 8 of 8, small events 6 of 8 with nothing credited and 2 (access) credited right. Two causes: both named on 4 of 12, one on 8, none on 0, no cause credited that was not planted; the same pairs as Scripted. Promotion lag recovered on 5 of 6 single events and 1 of 2 two-cause events.
- **Limits:** both sets' competitor events are made the same way and sit in the same short span of weeks after the launch, so the second set is independent in seed, territory and size but not in the kind of competitor event. Two events per pair.

## Evaluation page

`export-telemetry --add-planted` now carries the set name and, for two-cause events, counts by pair of causes (`_planted_pairs`). The page reports the newest set, adds the "Two causes planted, both named" row, and says why the first set is no longer reported.

## Open

- Promotion is not named beside access or a competitor gain (0 of 4), though it is beside supply (2 of 2). No stated assumption covers this; it is the next real gap.
- A competitor event of a different shape (a gain that builds over weeks, or one with no matching brand loss) has not been planted.
- `gcp.py telemetry` still rebuilds the export without the holdout and planted rows; copy the committed file to the bucket instead.
- Keycloak is behind by the Forecast lane's Lipidara logins (needs Docker running).

## Holdout rerun with I11 (2026-12-10, evening)

Michael asked for one rerun so the published holdout numbers describe the deployed engine. One pass, 8 unseen questions a brand, at 388bb14. Nothing was tuned on it and the misses were not read.

| Run | Key facts (2026-12-09) | Findings | Briefs that hit a limit |
| :- | :- | :- | :- |
| Cardiovela, Scripted `66623e39` | 0.708 (0.708) | 1.000 | 0 |
| Cardiovela, Haiku `624d86ba` | 0.750 (0.792) | 1.000 | 1 of 8 |
| Lipidara, Scripted `e0346f8e` | 0.815 (0.815) | 1.000 | 0 |
| Lipidara, Haiku `1308b67a` | 0.815 (0.778) | 1.000 | 2 of 8 |

Scripted is unchanged, so I11 did not move the holdout. The two Haiku moves are one key fact each way, which is single-pass variation. No false drivers and no run errors. `export-telemetry --include-heldout` rewrote `src/pharmagentics/api/telemetry.json` (the planted block is kept); the latest development runs are now the four I11 runs.
