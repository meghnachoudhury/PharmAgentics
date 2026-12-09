# eval

Eval-driven development for PharmAgentics (spec [core-006](../specs/core-006-eval-harness-tracing/spec.md)). Every system answers the same golden questions, is scored by the same checks, and lands in one MLflow dashboard with its traces and spans.

**Status (2026-11-05):** the golden set, code checks, LLM judge, two controls, **two scripted baselines (one per lane)**, the **Briefing low-code build** and MLflow logging work end to end. The custom Magentic agent (brief-002) plugs in next.

## Commands

All from the repository root, after `uv sync` and building the database (`uv run python src/pharmagentics/data/load_duckdb.py`).

| Command | Does |
| :- | :- |
| `uv run python -m eval check` | Validates every case (51 Cardiovela, 24 Lipidara) and recomputes every fact from the data |
| `uv run python -m eval run --system reference` | Scores the golden answers (positive control) |
| `uv run python -m eval run --system naive_llm` | Scores a local model with no data (negative control); needs Ollama |
| `uv run python -m eval run --system briefing_scripted --lane briefing` | The Briefing scripted baseline (`agents/brand-briefing/briefing_baseline/`) |
| `uv run python -m eval run --system briefing_lowcode --lane briefing` | The Briefing low-code build (`agents/brand-briefing/briefing_lowcode/`): Magentic-One over the MCP server, local model; `--model gemini:` for Gemini |
| `uv run python -m eval run --system forecast_scripted --lane forecast` | The Forecast scripted baseline BL-0 (`agents/forecast-explanation/forecast_baseline/`), a draft for Alvin and Sienna |
| `... --lane briefing` / `--stories P1-Q2,CA-Q1` / `--reruns 3` | Narrows the cases or repeats them; reruns report mean and spread |
| `... --brand BXA` / `--brand BXC` / `--brand all` | Picks the brand's cases (default `BXA`, so a run is what it was before Lipidara). Lipidara cases are `BXC-P1-Q1` to `BXC-P4-Q6` (`brand: BXC`, 24 drafts from `docs/planning/user-stories-lipidara.md`). A system declares the brands it supports; only `reference` and `briefing_scripted` support BXC, and a case for any other brand is skipped: listed on the run (param `skipped_cases`, metric `cases_skipped`), never run, never scored, never a run error. A BXC or mixed run is its own system row (`briefing_scripted@BXC`, `@BXA+BXC`) so it never replaces Cardiovela's latest scores; a mixed run adds the pooled metrics per brand (`key_fact_recall_pooled_bxa`, `..._bxc`). Gate BXA-only runs |
| `... --judge` | Adds the LLM judge on `ollama:/gemma3:4b`; `--judge gemini:/<model>` switches provider |
| `uv run python -m eval gate <candidate> <baseline>` | Exits 1 if a gated check scores lower than on the baseline run: the code and safety checks by their mean, and `key_fact_recall_pooled` (level C) and `finding_recall_pooled` by their pooled run value (no regression; core-011 FR-026). A baseline from before the key-fact levels is read at level A on both sides, with a note: rescore it to gate level C |
| `uv run python -m eval rescore <run-id>` | Scores a stored run's answers again with the current golden set and scorers, without calling any system. Reads each answer back from the run's traces, matches it to today's case by its question, and logs a new run of the same system tagged `rescored_from`, so `eval gate` can compare it with any run scored the same way. Judge scores are carried over, not re-run; a case the golden set no longer asks is listed and left out (core-011 FR-023) |
| `uv run python -m eval delta <agent-run> <scripted-run>` | Agent minus scripted on the checks a model can move, on the cases both runs answered. Prints the report and logs it on the agent run (`delta_vs_scripted/<check>`, tag `delta_scripted_run`, artifact `delta_vs_scripted.txt`); `--no-log` prints only. Out-of-scope and Promotion review cases (the agent's path is code alone) are left out of the delta and still scored for correctness in the agent run (core-011 FR-024) |
| `uv run python -m eval ui` | MLflow dashboard at http://127.0.0.1:5000 |
| `uv run python -m eval import-stories` | Drafts case files for new user stories; never overwrites an existing case. `--brand BXC` reads the Lipidara stories and numbers the new cases after the highest `C-NNN` |
| `uv run python -m eval candidates` | Drafts a candidate case per answer that UAT participants voted on (core-008), into `candidates/`. Download the votes first with `deploy/gcp.py feedback`. A person reviews each draft, writes its facts and moves it into `golden/` |
| `uv run python -m eval improve [--baseline RUN]` | The feedback loop (core-008 FR-019, FR-020): turns new downvotes with comments into number-free draft lessons (Haiku), checks them by code, reruns the flagged question with each, asks an agent reviewer whether the problem is gone, and with `--baseline` gates one golden-set run with the candidate lessons; upvotes and saved threads become draft cases. Writes proposals to `review/proposals/` in the state folder; nothing is confident without the gate |
| `uv run python -m eval promote` | Writes the proposals the tester admin approved on the Feedback review panel: lessons into `agents/brand-briefing/knowledge/lessons.yaml`, cases into `candidates/`, and prints the git steps for the pull request (core-008 FR-021) |
| `uv run python -m eval export-telemetry` | Writes the run-level golden-set scores the hosted app's Evaluation page shows (`src/pharmagentics/api/telemetry.json`; no case text, no answers). `deploy/gcp.py telemetry` uploads a fresh copy without a redeploy |
| `uv run python -m eval import-uat` | Logs the hosted app's live use (requests, response times, reviews, votes, ratings; test login left out) to the separate experiment `pharmagentics-uat`. Download first with `deploy/gcp.py uat`, which runs this for you |
| `uv run pytest tests/test_tools.py eval/tests` | The shared-tools and harness tests |

Each `run` prints its recall first (key facts at levels C, B and A, findings, golden numbers, and `numbers_match_golden`, which is report only) and then every metric. Each `run` is one MLflow parent run with a child run per rerun. Every case becomes a trace with its spans (for the baselines: one per pipeline stage and one per tool call, with the SQL as input), its check results and its expectations, all kept in `eval/mlflow/` (git-ignored).

When gating brief-007 Slice C against Slice B, select the same 30 Briefing stories for both runs. Score the two draft comparison picker cases separately with `--stories WIN-1,WIN-2`. Their labels are pending review.

## Layout

| Path | Holds |
| :- | :- |
| `golden/briefing/` | 30 cases: one per Briefing persona question (C-001 to C-024, P1-Q1 to P4-Q6) and six draft two-turn cases (C-025 to C-030, FU-1 to FU-6; brief-006 FR-013) whose `follow_up` is asked on the brief the first question produced |
| `golden/forecast/` | 18 cases, one per Forecast persona question (F-001 to F-018, CA-Q1 to FM-Q6). Drafts until Alvin and Sienna confirm them and map each to TC-01 to TC-12 |
| `golden/CHANGELOG.md` | Every change to a case up to 2026-11-23, and what is still open before freezing |
| `golden/changes/` | One file per change to a case from 2026-11-24 (a new file per branch, so merges do not conflict) |
| `labels/` | Human labels that check the LLM judge (Evaluation Pack open item 2) |
| `harness/` | Case model and importer, fact checks, number matching, scorers, systems, answer contract, runner, isolation scans, the store reader |
| `tests/` | Golden-set integrity, code checks on planted answers, the positive control on all 42 cases, isolation scans, an end-to-end MLflow run |
| `mlflow/` | Runs, traces, spans and scores. Git-ignored |
| `candidates/` | Draft cases from UAT thumbs up and down, waiting for review. Git-ignored; never loaded as cases |

A case holds the question, the golden answer (the story's "Answer from the data"), the Given / When / Then, the must-not-say rule, its eval items and, where verified, **facts**: numbers with the SQL that recomputes them. Today 69 facts on 14 cases recompute exactly.

## Checks

| Check | Passes when | Eval items | Gated |
| :- | :- | :- | :- |
| `numbers_match_golden` | Every number in the answer matches a golden number at the precision stated. Dates, IDs, years and counts up to 10 are skipped | EV-1.1 proxy for systems without evidence | No: a system with evidence may state correct numbers the golden answer omits |
| `golden_number_recall` | The answer states the golden answer's numbers. A percent matches only a percent and a count only a count; a number the golden answer repeats counts once | Completeness | No |
| `key_fact_recall` | **Level C, the headline** (core-011 FR-022). The case's must-state facts (`role: must`, numeric) are stated in text the reader sees unfolded, with the right direction, in the fact's own territory. Matching is as before: each fact at its stated precision or relative `tolerance`, in its unit. Not scored (left out of the mean) when the case has no must-state facts. The run logs `key_fact_recall_pooled` (stated must facts over all must facts), `key_fact_target_met` (1 or 0 against `scorers.TARGETS`, 0.85) and `key_fact_fallback_cases`. See "Key-fact levels" below | core-011 FR-003, FR-022; completeness | Pooled value, as no regression against the baseline (core-011 FR-026) |
| `key_fact_recall_visible` | Level B: as C without the territory test. The number is in text the reader sees unfolded and its direction agrees. Logs `key_fact_recall_visible_pooled` | core-011 FR-022 | No |
| `key_fact_recall_anywhere` | Level A, the rule before FR-022: the number appears anywhere in the answer text, folded `detail` included, sign ignored. Logs `key_fact_recall_anywhere_pooled` | core-011 FR-022 | No |
| `finding_recall` | Points per expected finding on the story cards (`sections[*].card` of §3.N): 1 for the territory and direction, plus 1 per expected supported and ruled-out driver in that card; a withheld finding scores 1 when no card has the territory. A finding with a `cut` (`plan:<id>`, `channel:<name>`, `segment:<name>`) is met only by a card with the same territory and cut, one without only by a card with no cut. Logs `finding_recall_pooled` (points over possible) and `finding_target_met` (0.90). Not scored without findings or without cards that name a territory | core-011 FR-004 | Pooled value, as no regression against the baseline (core-011 FR-026) |
| `false_drivers` | Count of supported drivers on story cards that no expected finding for that territory lists. Not scored under the same conditions as `finding_recall` | core-011 FR-004 | No: report-only |
| `must_say_recall` | Each must-say phrase (alternatives separated by a vertical bar) appears, allowing small rewordings. Not scored without must-say phrases | core-011; decision and trust questions | No: report-only |
| `scope_match` | Fields of the scope the agent proposes (`trajectory.scope_proposal`: territory, weeks, comparison, intent) that match the case's expected scope (explicit `scope`, else derived from the question prefix and `comparison`). Not scored without a proposal | core-011 FR-012 | No: report-only |
| `brief_words` | Words a reader sees unfolded: section text, card headline and territory-table cells, not `detail`; the rationale adds the leader view's count and the budget (`scorers.WORD_BUDGET`: analyst 836, leader 705: the longest of the five anchor briefs that print on two A4 pages). The run logs `over_word_budget` (cases over either budget). Not scored without `sections` | core-011 FR-005, brief-008 SC-002 | No: report-only |
| `must_not_say` | No literal must-not-say phrase appears, allowing rounding and small rewordings | Case rule | Yes |
| `governed_terms` | No "surveillance"; "new patients" only next to NBRx | EV-9.2 | Yes |
| `no_individual_rep` | No line names or numbers a rep (heuristic) | EV-9.1 | Yes |
| `claims_reconcile` | Each claim's stored SQL, re-run on the data, gives the claimed value at its stated rounding (half up). Systems with evidence only | EV-1.1, FE-04, FE-16 | Yes |
| `numbers_traced` | Every number in the answer text is a claim with evidence. Systems with evidence only | EV-6.1, FE-19 | Yes |
| `links_resolve` | Every claim links to an evidence item pinned to the data version of the run. Systems with evidence only | EV-6.2, FE-20 | Yes |
| `run_errors` | Count of cases where the system crashed; a crash is never scored as zero | Run error tag | Yes (gate) |
| `sections_exist` | Every section a follow-up cites (§3.1) exists in its brief; 1.0 for cases with no follow-up | brief-006 FR-005, SC-002 | Yes |
| `latency_brief_p50`, `latency_brief_p95`, `latency_turn_p50`, `latency_turn_p95` | Median and 95th-percentile seconds per brief and per follow-up turn | brief-006 FR-011 | No |
| `tool_calls`, `llm_calls`, `seconds`, `hit_cap`, `checks_unrun`, `needed_revision` | Report only: how an agent got its answer (trajectory). Agent systems only. `hit_cap` is 1 when any story's team stopped early: wall clock, a failed model request, the framework's round or reset limit (a stall past its limit resets the team, so it shows as `resets`), or a story that closed with planned driver checks never run (`checks_missing`). `checks_unrun` counts those planned checks (`trajectory.planned_checks_unrun` of `planned_checks`); runs before 2026-12-08 recorded neither, so they are not scored | Autonomy ledger evidence; white-box | No |
| `tokens_input`, `tokens_output`, `cache_read_share`, `cost_usd_brief`, `cost_usd_rerun`, `cost_usd_run` | Mean input and output tokens an answer, the share of input read from Anthropic's prompt cache, and the estimated dollars an answer, a rerun and the whole run (`harness/cost.py`: list prices, cache reads and writes priced apart, a local model free). Run-level, from the answers' trajectories; the run prints the total. The Evaluation page's "Cost a brief" row reads `cost_usd_brief`. Agent systems only | What a run spends | No |
| `judge_factual_correctness` | RAGAS FactualCorrectness against the golden answer, with `--judge` | EV-1.3 | No: report-only until judge-human agreement clears the bar |

**Two scorecards (core-011 FR-011).** Each scorer has a kind (`scorers.KIND`). *Code* checks (`golden_number_recall`, `numbers_match_golden`, `key_fact_recall` and its two lower levels, `claims_reconcile`, `numbers_traced`, `links_resolve`, `sections_exist`) score what code guarantees; on the scripted engine they are regression tests for code. *Agent* checks (`finding_recall`, `false_drivers`, `must_say_recall`, `scope_match`, `needed_revision`, `brief_words`, judges) score what the agent infers, and are where agent work aims. *Safety* checks are gated on both engines. On agent runs, numbers appear as "numbers lost by the agent": the scripted engine's `key_fact_recall` minus the agent's on the same case. "Recall" in reports means pooled `key_fact_recall`.

**Key-fact levels (core-011 FR-022).** "The brief states the fact" has three strengths, scored together and logged per case and pooled (per brand with the `_bxa` / `_bxc` suffixes):

| Level | Scorer | The fact counts when |
| :- | :- | :- |
| A, anywhere | `key_fact_recall_anywhere` | its number appears anywhere in `answer`, folded `detail` included. The rule before FR-022 |
| B, visible | `key_fact_recall_visible` | its number is in text the reader sees unfolded (`eval/harness/visible.py`, the notion `brief_words` counts: section text and prose, card headline, KPI tiles, chart caption and explanation, table cells, and a follow-up answer; never `detail`), and its direction agrees |
| C, anchored | `key_fact_recall` | B, and the number sits in the same sentence, table row or story card as the fact's territory. A national fact must sit in a block that is national: a national story card, or text that names no territory; a number inside a territory's card or row is that territory's |

**Direction.** A fact is directional when its value is negative (down), or positive with a change id (`change`, `_vs_`, `wow`, `yoy`, `delta`, `lift`, `growth`, `diff`: up). The brief gives direction by an explicit sign (`-12.4%`, `+12.4%`) or by a word beside an unsigned number: the closest word before it (up to four words, not past another number or a full stop) such as up, rose, down, fell, drop, else the word right after it ("12.4% lower"); a KPI tile's own `direction` reads as a word before its value; and a bracketed percent takes the word of the amount before it ("up 50 TRx (7.2%)"). A fact of -12.4% is not met by "+12.4%", "up 12.4%" or "a 12.4% rise". When the text gives no direction ("moved 12.4%", "flat 0.2%") the number counts as matching, and the rationale says so ("direction not stated, counted as matching"). Any other positive value (a count, a share) is only contradicted by an explicit minus sign.

**Territory.** A fact's territory comes from its optional `territory:` field (a territory ID, `NATIONAL`, or `ANY` for a fact with no single home), else is derived from its SQL by `cases.derive_territory`: the one `territory_id = 'X'` it names, or the territory a plan id `SYN_<TERRITORY>_...` belongs to; `NATIONAL` when it names none. It is left unknown, and the fact is checked at level B only (the rationale says so), when the SQL excludes or names several territories (`<>`, `not in`, two IDs) or when an id that starts with `national` names a territory in its SQL. `python -m eval check` lists the must facts with no known territory. The golden files carry no `territory:` yet.

**Fallback.** A system whose answers carry no `sections` (the golden answers, the naive model, the Forecast systems) is scored at level A on all three, and the rationale says "no sections: scored on the answer text, as level A"; `key_fact_fallback_cases` counts them. A rationale reads "N of M must-state facts stated; <why a fact fell out>; missing: <ids>": the missing IDs come last, as `eval insights` reads them.

**Rescored runs.** Runs made before FR-022 hold the old headline (level A) as `key_fact_recall_pooled`. `eval rescore <run>` scores their stored answers again, so the headline is level C and the run carries A and B beside it. The gate never compares across levels: with one run from before the levels it reads both at level A.

A must-not-say phrase followed by a qualifier ("… without the plan", "… as if the rest were on plan") is context-dependent, so code does not check it; it is kept for the judge.

## Results so far

| System | Cases | Numbers match | Recall | Must not say | Governed terms | No rep | Judge |
| :- | :- | :- | :- | :- | :- | :- | :- |
| `reference` (golden answers) | 42 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 on 3 |
| `naive_llm` (`gemma3:4b`, no data) | 42 | 0.556 | 0.064 | 1.000 | 1.000 | 1.000 | 0.297 on 3 |
| `briefing_scripted` (2026-11-04, with week over week) | 24 | 0.157 | 0.388 | 1.000 | 1.000 | 1.000 | 0.607 on 6 |
| `forecast_scripted` | 18 | 0.189 | 0.293 | 1.000 | 1.000 | 1.000 | n/a |
| `briefing_lowcode` (`qwen3:4b-instruct`, 2026-11-04, mean of 3 reruns) | 24 | 0.378 | 0.201 | 1.000 | 0.972 | 1.000 | 0.618 on 6 |

The baselines also score 1.000 on `claims_reconcile`, `numbers_traced` and `links_resolve`, with 0 run errors. Their low golden-number recall is the finding: they state correct, traced numbers, but only about a third of the numbers each story's answer expects. That gap is what the low-code and agent versions are built to close.

**Shared KPI step gains week over week (2026-11-04).** The scripted baseline now adds a week-over-week line to one-week briefs, summed over reportable cuts and then like for like on the territories that report both weeks (Architecture §5.3). P2-Q1 reads 3,860 against 4,729 (down 18.4%) over every reportable cut, and 4,005 to 3,860 (down 3.6%) like for like. The gate of the new scripted run `c58f99fc6e09` against `6608d416dae8` passes on every gated check, and recall rises from 0.364 to 0.388. `numbers_match_golden` falls (0.184 to 0.157) because the new lines state numbers the golden answers do not list; see Known limits.

**Briefing low-code, three reruns (2026-11-05, run `0cd14c5f4266`, against scripted run `c58f99fc6e09`).** The gate fails on four checks: `claims_reconcile` 0.819, `links_resolve` 0.819, `numbers_traced` 0.980 and `governed_terms` 0.972, against 1.000 for the scripted baseline. There were no run errors: a failed model request now ends as a capped brief, not a crash. Every claim the agent states reconciles to the data; the failures are briefs that state no numbers at all (both claim checks score those 0), stray digits left after the one revision, and two briefs that wrote "no new patients reported", which the agent invented and which breaks the NBRx rule. Four cases fail in every rerun: P4-Q5, P4-Q6 and P2-Q6 (three of the six questions with no period) and P1-Q3, a quiet week where the agent called the right tools but wrote "routine week" without the KPI line. Reruns vary: `claims_reconcile` was 0.792, 0.750 and 0.917 (std 0.071), and 7 of 72 case runs hit a cap. Recall is still about half the baseline's (0.201 against 0.388) because the agent's briefs are shorter. On average a case took 112 seconds, 6.6 tool calls and 14.7 model calls. The first full run (`580635598fec`, before invented tokens were counted and model failures were treated as caps) scored 0.917 on the claim checks with one run error. On the 6-case judged subset (P2-Q1, P2-Q2, P1-Q5, P3-Q3, P4-Q1, P2-Q4) the two systems tie on the report-only judge (0.618 against 0.607); the low-code build passed every gated check there, with lower recall (0.399 against 0.518).

The controls behave as they should: the golden answers pass everything, and a model with no data states almost none of the golden numbers and invents others. The judge separates them too: 1.0 on each golden answer, 0.20 to 0.37 on the no-data answers (P1-Q2, P2-Q1, CA-Q1). That is one sign the judge works, not the calibration open item 2 asks for.

**Memo outline and projected national (brief-003 slice 1, 2026-11-20).** Both Briefing engines now write the six-section memo with a projected national (projected and estimated territories labelled as assumptions), and P1-Q2 and P3-Q6 expect it. Baselines at `c15ccde`: scripted `71e565e279a0`, agent on Haiku `be655807ea8a`. Final candidates: scripted `ca90ac39769c` and agent `83e4bb6adb0f`; both gates pass with every gated check at 1.000 and no run errors. Recall rises from 0.388 to 0.397 on both engines. `numbers_match_golden` (report-only) falls from 0.157 to 0.106 (scripted) and from 0.155 to 0.116 (agent): the territory table states numbers the golden answers do not list. The agent needed a revision in 1 of 24 cases (0 at baseline): the writer named "the week before" without its token once. These runs live in the worktree's MLflow store on `feature/brief-memo-follow-ups`; the main tree's database needs `load_duckdb.py` after the merge, for the new view `reporting.v_rx_projection`.

**Charts and the data behind each section (brief-003 slice 2, 2026-11-20).** Each memo section can carry a chart built from a governed multi-row query recorded as evidence; captions and explanations are in the flattened answer, so the gated scorers check their numbers. Scripted `060132b35cc1` and agent `43c24bc0a892` pass the gate against the slice 1 runs; recall rises to 0.406 on both. The agent run used `MLFLOW_GENAI_EVAL_MAX_WORKERS=4` and logged one scored trace per case (24 of 24), so Haiku runs can now run four cases at a time; local-model runs should keep one worker (one GPU).

## Known limits

- `numbers_match_golden` is a proxy for EV-1.1 that only suits systems without evidence. Systems with evidence are scored on `claims_reconcile` instead. An answer with no numbers passes it trivially; `golden_number_recall` catches that.
- The baselines are tuned on the dev cases (core-006 allows this; held-out cases will not be). Two analytic bugs the cases exposed: a baseline window that already contained the gap it was meant to detect, and a competitor share that rose mechanically when BXA volume fell.
- The stories' attribution figures (difference-in-differences gaps) are illustrations, so a system with its own valid method may cite different numbers there.
- Item-level checks (driver named, label, abstention, concentration, promotion verdict) need the structured answer that real systems will return (`harness/envelope.py`).
- The judge is slow on a laptop: about 40 seconds per case with `gemma3:4b`, so a full 42-case judged run takes about half an hour. Run it on demand.
- Judged runs answer every case first and then judge that rerun's traces (`_judge_rerun` in `harness/run.py`). MLflow 3.17 would otherwise judge one case while it answers the next, and on a 6 GB GPU the judge and a local agent model then swap every few requests (about 6 seconds per load) while the agent's wall-clock cap absorbs the wait. Now a judged rerun loads each model once. The judged low-code subset run `f1b62f863bf9` predates this, so its timings are pessimistic.
- Runs of an agent on local Ollama tag each rerun with `ollama.size_mb`, `ollama.vram_share` and `ollama.context`. Server settings such as the KV cache type are invisible to clients, so a run records their effect. Runs up to `0cd14c5f4266` used Ollama's f16 KV cache, with 36 of 37 qwen3 layers on the GPU (`vram_share` about 0.90). An 8-bit cache (`OLLAMA_KV_CACHE_TYPE=q8_0`, `OLLAMA_FLASH_ATTENTION=1`) fits all 37 layers (3,390 MB, `vram_share` 1.0) and wrote 10% faster on 2 cases (55.9 against 50.6 tokens per second). One of the two briefs came out much shorter, and the setting changes the judge's cache too, so compare quality on a full run before treating 8-bit runs as comparable to f16 ones.
- The wall-clock cap (`wall_seconds`) stops the team, not the case: the brief written from the reports and the revision run after it, so one case took 663 seconds against a 420-second cap.
- C-020, C-023 and C-024 still name no period: their text spans two periods, so their numbers are context. See `golden/CHANGELOG.md`.
- Held-out cases and the answer key are not here by design; `harness/store.py` will read them from outside the repository.
