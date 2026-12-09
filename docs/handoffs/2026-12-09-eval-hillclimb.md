---
branch: michael
lane: briefing
next: Michael decides on push and pull request; before a pull request, gate the agent on the mean of three Haiku passes
---

# Eval hill-climb, 2026-12-08 to 12-09: stricter key facts, golden audit, assumptions I7 to I10, first holdout

One session, on `michael` (36 commits on top of `main` 3d62e76, not pushed). Packet handoffs: `2026-12-08-hc-scorer.md` (scorers, rescore, delta, held-out split) and `2026-12-08-lipidara-diagnosis.md` (planner diagnosis, assumptions). Data version `47bcfd650564`. Forecast lane untouched.

## What changed

- **Key-fact recall has three levels** (core-011 FR-022 to FR-026). A: the number is anywhere in the answer (the old rule). B: in text the reader sees, with the right direction. C: B and in the fact's own territory. C is `key_fact_recall`. The old 100% on Cardiovela was level A counting numbers in folded detail.
- **`eval rescore`, `eval delta`, truthful caps, the recall gate.** A golden or scorer change re-scores stored answers with no model call. The gate now fails on a lower pooled level-C key-fact recall or pooled finding recall. `hit_cap` now reads the team's round and reset limits.
- **Golden audit** (`eval/golden/changes/2026-12-08-golden-audit.md`): three independent auditors, 57 cases, about 60 flags, Michael's rulings R1 to R7 applied to 34 cases. No stored value was wrong; the problems were windows, labels and must/context roles. The Mid-Atlantic plan "competitor supported" finding on Lipidara was within the plan's normal range and was removed (R1). REV-1 was changed and then restored (`2026-12-08-rev-1-holiday-kept.md`).
- **Assumptions, brief-011 I7 to I10**, each printed in the brief's Assumptions and tested in `tests/test_follows_assumptions.py`: a competitor's formulary move on a plan is competitive intelligence and is credited only beyond the plan's own range (I7); national `data` is ruled out only when every territory passed the gate (I8); the golden findings follow the same assumptions (I9, `eval/tests/test_golden_follows_assumptions.py`); holiday weeks in the comparison are kept and named by default, or left out by choice (I10).
- **Seventh selector `holiday_weeks`** (keep / leave_out) on the brief definition: model, API, both engines, the form, the case payload and the rescore key. Eight golden cases state it (`2026-12-09-holiday-selector-stated.md`).
- **Held-out split** (core-006 T020): `--heldout` reads cases from the store named by `PHARMAGENTICS_EVAL_STORE`, logs each opening first, keeps its own `@heldout` row, and refuses to gate against a dev run.

## Scores

Development set, final golden and scorers. Baseline is `main` 3d62e76, re-scored; candidate is `michael` 7126b38. Single passes.

| Brand, engine | Key facts (C) baseline | candidate | Findings baseline | candidate | Baseline run (re-scored) | Candidate run |
| :- | :- | :- | :- | :- | :- | :- |
| Cardiovela, scripted | 0.936 | 0.936 | 1.000 | 1.000 | `fd7a2273` | `8bce0de9` |
| Cardiovela, Haiku | 0.889 | 0.921 | 0.942 | 0.972 | `c8485799` | `f866cbd9` |
| Lipidara, scripted | 0.894 | 0.894 | 0.973 | 1.000 | `beef8da0` | `ffe134bf` |
| Lipidara, Haiku | 0.915 | 0.894, then 0.915 | 0.973 | 1.000 | `fd0ce422` | `45ac4fdf`, repeat `09abcad6` |

Gate: three pass. Haiku on Lipidara failed on one key fact of 47 in the first pass and matched the baseline in the repeat, so the difference is run-to-run noise. Published before this session (2026-11-27, level A, old labels): Cardiovela 1.000 / 1.000 and 1.000 / 0.971; Lipidara 0.780 / 0.714 on both engines.

Holdout, 16 unseen questions (8 a brand), one pass, commit 7126b38:

| Brand, engine | Key facts (C) | Level A | Findings | Other | Run |
| :- | :- | :- | :- | :- | :- |
| Cardiovela, scripted | 0.708 | 0.792 | 1.000 | gated checks 1.000 | `abbfa8e1` |
| Cardiovela, Haiku | 0.792 | 0.792 | 1.000 | `must_not_say` 0.875 (one case) | `9183c903` |
| Lipidara, scripted | 0.815 | 0.852 | 1.000 | gated checks 1.000 | `181ec604` |
| Lipidara, Haiku | 0.778 | 0.852 | 1.000 | `hit_cap` 0.375 | `c40f1bc9` |

Key facts miss the 0.85 target on the holdout in all four runs. The development key-fact numbers are therefore optimistic by roughly 10 to 20 points. Finding recall is 1.000, but the holdout's findings are weak evidence: the author left out driver verdicts the written rules did not decide, and there is no plan, channel or specialty case. `false_drivers` is 0 everywhere.

## What the numbers mean

- The development set cannot fail the engine on findings: labels and engine follow the same rules, and the audit and I9 made that tighter. Read 100% as "consistent with the stated assumptions", not as accuracy.
- Both brands come from one synthetic generator. Nothing here tests a new brand or event type; the generator and its answer key are not in this project (core-001 T007, T011, T023 are open).

## Open

- **Nothing was tuned after the holdout** and nothing should be on these 16 cases (core-006 FR-016). The misses have not been read. The holdout labels are the author's drafts, approved by Michael as drafted, unreviewed case by case. `eval check --heldout` reports 8 id or item problems, not looked into.
- Agent runs: about one case in five hits a cap on the development set (truthful count); one Cardiovela brief breaks `governed_terms` on Haiku in baseline and candidate (0.970); gate agent changes on the mean of three passes.
- Golden: 15 "unsure" and 4 "likely" audit flags not applied (listed in the audit change record); P4-Q2 and P4-Q6 have no stated weeks; Lipidara labels are unreviewed drafts; the user stories in `docs/planning/` no longer match the changed cases.
- Engine: Cardiovela key facts shown only in folded detail are the remaining gap on the development set; Lipidara's promotion, lapse and supply thresholds never fire (unknown whether right); `continuing.screen` ignores a competitor's running restriction; branch `hc-lipidara-holiday` (holiday weeks removed outright) is superseded by the selector and unmerged.
- Front end: `oxfmt` rewrites `BriefDefinition.tsx` and `briefingApi.ts` wholesale and breaks the typecheck (oxfmt 0.2), so they are left unformatted; `tsc` is clean. The selector has had no browser check.
- Not done: export of telemetry for the Evaluation page, push, pull request, deploy. The live page and the second check-in slides still show the 2026-11-27 numbers.

## Where things are

- Run logs: `local/hillclimb-*.log` and `.status`. MLflow store: `eval/mlflow/` in the main tree.
- Private store, outside the repo: `../pa-eval-store` (`heldout/briefing/`, `REVIEW.md`, `FROZEN.sha256`, `openings.log`). The variable is set only inside `local/hillclimb-holdout.sh`.
- Worktrees `../pa-hc-scorer`, `../pa-hc-lipidara`, `../pa-hc-golden` and their branches are merged and can be removed.

## Evaluation page

Branch `hc-page` (cut from `michael`, not pushed). The export and the page now show the scores above honestly (core-011 FR-027 to FR-029).

- **Export.** `eval export-telemetry --include-heldout` wrote `src/pharmagentics/api/telemetry.json` from the 2026-12-09 store: the four candidates (`8bce0de9`, `f866cbd9`, `ffe134bf`, `09abcad6` as the latest Haiku Lipidara run), their re-scored baselines (`fd7a2273`, `c8485799`, `beef8da0`, `fd0ce422`) and the four held-out runs (`abbfa8e1`, `9183c903`, `181ec604`, `c40f1bc9`, run-level only). A re-scored run carries `rescored_from` and `baseline` and is never the latest or a per-case row; every run carries `scoring_version` (`2026-12-08` or `before-2026-12-08`, read from the level metrics); the three key-fact levels and `checks_unrun` are in the run metrics. The held-out runs are also listed in a top-level `holdout`.
- **Page.** Under the usage tiles: "What the scores mean" (the three approved definitions), "Scores by brand and engine" (key facts and findings, development and holdout, against 85% and 90%, met or not met), a Limits note, and "Key facts at three levels" (anywhere, visible, visible in the right territory). The holdout findings show 100% with the qualifier "right territory and direction on every holdout finding; driver verdicts not yet independently tested". A "Re-scored baselines" list sits under the controls; "All runs" holds development runs only, with a Kind column and the earlier-rule note on runs scored before 8 December, and re-scored and holdout runs are listed apart. Labels read "Key facts found", "Findings found" and "Briefs that hit a limit". Per-case tables now pick the current golden version per brand (each brand has its own), so Cardiovela and Lipidara tables both lead.
- **Not changed.** Access rules; the 01:44 re-scores of 2026-12-09 (earlier golden, level metrics present) count as `2026-12-08` because the version is read from the run, and they appear only as baselines.
- **To go live.** After a merge: the app deploys from `main`; the scores need `deploy/gcp.py telemetry` (`docs/guides/release.md`). The telemetry file now holds held-out run-level scores; hosting them is Michael's call.

## Release (2026-12-09)

- Pull request #46 merged to `main` (3ea2e7b); CI and "Deploy UAT app" passed; the app is live on that commit. Local full run before the merge: 1,766 passed, 1 skipped.
- Scores: the committed `src/pharmagentics/api/telemetry.json` was copied to the bucket (`telemetry/eval.json`), and `gcp.py live` reports the scores up to date. `gcp.py telemetry` was not used: it rebuilds the export without `--include-heldout`, which would drop the four holdout rows from the Evaluation page. Open: give `gcp.py telemetry` a way to keep them.
- Not done: Keycloak is behind by b246e51 (Forecast logins gain `brand-bxc`, from the Forecast lane's Lipidara change). It needs Docker running: `uv run python deploy/gcp.py keycloak --project pharmagentics`. The optional cloud agent host is also behind.
- Planted events (core-012) are on `hc-planted`, on their own pull request: `docs/handoffs/2026-12-09-planted-events.md`.
