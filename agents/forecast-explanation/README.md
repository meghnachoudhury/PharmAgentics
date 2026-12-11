# Forecast-Explanation Agent

The Forecast lane (Alvin, Sienna): when the locked weekly TRx forecast differs from the actual, it explains what moved, how much each driver explains, how strong the evidence is, how much stays unexplained, and who should check what. It never changes a forecast and never recommends a commercial action.

The rule it keeps: **V = A − F = Σc + r.** The miss V is the sum of the driver contributions c plus a residual r. The residual is reported, never absorbed into a driver. When the actual is provisional or the controls are weak, the agent pauses attribution instead of guessing. Every number comes from a deterministic query over `data/agent_visible/`; a language model, if one is used, only chooses which tool to call and words the result.

## The question-driven agent (`forecast_agent/`, fcst-002, 2026-11-20)

A model where the language is, code where the math is. The analyst asks in words; the app's Forecast page runs this engine. The older form flow (`feagent/`, below) still answers `POST /api/forecast/runs` until it is retired.

| # | Step | Who | Module |
| :- | :- | :- | :- |
| 1 | Read the question into period, territory and intent | **Model**, with code checking every field (keyword rules when no model is set or its reading is unusable) | `reader.py`, `scope.py` |
| 2 | Confirm the scope card (intent, territory, weeks). A question that names no period is flagged (`needs_period`, by code or by the model's `period_given`): the card asks for the weeks and Investigate waits until they are chosen; asked directly with no period, the engine answers with that question instead of guessing | **Analyst** | UI |
| 3 | Data gate: set aside provisional weeks; abstain if all are | Code | `engine.py` |
| 4 | Miss, and each territory's miss beyond its clean peers (the territories with no episode of their own in those weeks) | Code | `engine.py` |
| 5 | Find episodes in the context tables (no hand-written calendar) | Code | `engine.py` |
| 6 | Investigate: compare each episode with controls; accept or reject | **Rules** by default; the model only as the comparison arm | `policy.py` (`agent.py`) |
| 7 | Robustness and confidence (can only lower it); split any gap with no driver by channel, specialty and plan | Code (**rules** choose the splits; the model only as an arm) | `engine.py`, `drill.py` |
| 8 | Write: every number a claim token; the summary worded by the model under hard checks, else code wording; the model picks which charts help | Code, **model** for the summary and chart choice | `write.py`, `prose.py`, `charts.py` |
| 9 | Verify: parts plus residual equal the miss; no digit from a model | Code | `write.py` |
| 10 | Follow-ups: the model picks one operation; code runs it | **Model** (keyword rules without one) | `followup.py` |
| 11 | Pin findings into a report; the model drafts and revises it on instruction; code checks every version | **Analyst**, **model** | `report.py` |
| 12 | Send the report to the Brand Manager, the Forecasting Manager, or both; each reviews it | **Analyst, Brand Manager, Forecasting Manager** | API (`forecast_review.py`) |

Settings: `FORECAST_AGENT_MODEL` is the language model for steps 1, 8 and 10 (e.g. `ollama:qwen3:4b-instruct-2507-q4_K_M`; `rules` means none). Unset, the app uses local Qwen 3 4B on Ollama when it answers at `OLLAMA_HOST` (`OLLAMA_MODEL`), as in `compose.yaml`, and code only otherwise. A hosted model (e.g. Haiku) is used for every question only when `FORECAST_AGENT_MODEL` names it: the team uses Qwen 3 4B until the designs are set. The Forecast eval commands default to Qwen too. **Trying Haiku (internal):** add `FORECAST_AGENT_MODEL=anthropic:claude-haiku-5-5` to the git-ignored `.env` (with `ANTHROPIC_API_KEY`) or export it before `docker compose up`, then restart the app; remove it to go back to Qwen. Users never see or choose the model. Measured 2026-11-22: Haiku reads 97.5% of the forty paraphrases fully right in about 2 s (Qwen 92.5% in about 10 s, rules 37.5%) and passes every gated check on the golden set at about 11 s a question.

Speed on local Qwen (`models.py`): every Forecast model call keeps Qwen loaded for 30 minutes (`FORECAST_OLLAMA_KEEP_ALIVE`) and uses an 8,192-token context that fits an 8 GB Mac's GPU (`FORECAST_OLLAMA_NUM_CTX`), growing only for a long report prompt. Clear questions (explicit dates and a recognized question type) are read by code with no model call; vague ones ("last August", "this summer", "Q3") go to the model. The UI shows each step as it runs, with its time. Measured on an 8 GB M1 (2026-11-22): a suggested question is read in 0 s (was about a minute), a vague one in 8 to 29 s, an answer in 29 s (was 40), a report draft in 76 s (was about 150). `FORECAST_INVESTIGATOR=model` makes the model investigate too (trials only). With no model the whole pipeline still runs with the same numbers.

Numbers: a local driver is the territory's miss beyond the control territories' rate over the episode's weeks (a control has no episode of its own anywhere in those weeks, whatever territory the question names, and the answer names any territory it left out; with fewer than four clean, all the others are used); a trend is computed on final weeks only, and the answer names the provisional weeks it left out; a launch is the brand's relative basket-share loss applied to the forecast; the usual bias is the pre-launch national error rate.

```powershell
uv run python -m eval run --system forecast_rules --lane forecast                    # no model anywhere
uv run python -m eval run --system forecast_agent --lane forecast --model <spec>     # the product: model reads and writes
uv run python -m eval scopes --reader rules            # question reading on 40 draft paraphrases
uv run python -m eval scopes --reader model --model <spec>
uv run python -m eval drivers --system forecast_rules  # driver recovery; --system forecast_investigator --model <spec>
```

Routes: `POST /api/forecast/scope` (read a question, run nothing; says who read it), `POST /api/forecast/ask` (start on the confirmed scope; answers at once with `job_status: running`), then `GET /api/forecast/runs/{id}` until `done`. The analyst view adds the live steps, the decision log, the comparisons and follow-ups; the leadership view keeps the summary, miss, attribution, unknowns and checks only.

Verdict cards (2026-12-11): every answer's trajectory carries `cards`, one per territory with its direction and the drivers accepted and ruled out (an episode rejected, or a detector that found none), so `finding_recall` and `false_drivers` score the investigation. An abstained case has none.

Extra checks (2026-12-11, an experiment, off by default): `answer(..., advisor="all")` runs a fixed menu of checks after the rules (`advisor.py`: a territory's competitor share before the weeks against its peers, a holiday just outside the weeks, nearby feed flags, an owner for each driver ruled out) and adds an "Extra checks" section; `advisor="model"` lets the model pick from the menu. A check can rule a driver out on a card, never accept one. Eval arms: `forecast_rules` (A), `forecast_advised_all` (B), `forecast_advised_model` (C, `--model`). Results: `docs/handoffs/2026-12-11-forecast-advisor-experiment.md`.

### Reports and charts

- **Reports** (`report.py`, `src/pharmagentics/api/forecast_reports.py`): a report starts from a finished question ("Create report" on its page). Its contents are that question's pins: the investigation, always, and the follow-ups the analyst pins on the question page (`POST/DELETE /api/forecast/runs/{id}/pins/{followup}`); another question's pins can be added. The report is drafted from all pinned content and redrafts itself when the pins change. It reads as a report: a title and the scopes covered; an executive summary (the forecast, actual and miss boxes, four to six sentences and the key points); one chapter per pinned item (the model's interpretation, then the investigation's own verified passages, such as the ranked gaps, the attribution and its method, what was investigated and where a gap sits, and its chart); conclusions with who checks what; and a note on method. Code places every passage, figure and chart; the model writes the summary, key points, chapter paragraphs and conclusions (it sees the passages with numbers masked and refers to numbers only through tokens), and revises them on request. Code checks each paragraph on its own (numbers only as tokens such as `{F1:miss}`, each driver's own confidence word beside it, also when named in words; no overclaiming, no new driver or territory, no commercial action) and keeps code's sentence for any paragraph it refuses; a section with nothing behind it in the findings gets no prose. To drop something, unpin it. A question is submitted to the Brand Manager through its report only. UI: contents on the left, report on the right with the revision box and "Submit to Brand Manager" at the end.
- **Charts** (`charts.py`, `frontend/figma-make/src/ForecastCharts.tsx`): code offers each answer a menu built from its own numbers (contributions from forecast to actual, territory misses beside their excess over peers, miss by week, forecast and actual by week); the model decides whether a chart helps the question and which (at most two), "plot it by territory" follow-ups pick one, and the report writer places charts with markers such as `[[chart F1 waterfall]]` that code checks. Without a model, code shows a default per intent. Colours were validated for the dark surface (blue and orange for two series; blue and red for signed values).

### Where an unexplained gap sits

- **Splits** (`engine.Case.split`, `drill.py`): a territory whose gap beyond its peers has no driver is split by payer channel and prescriber specialty, and by plan within a channel that stands out. Each segment's change is set beside the same segment in the other territories (a plan beside its channel elsewhere), over the usable weeks against the eight weeks before. A split is concentrated when its top segment holds at least two-fifths of the shortfall and fell behind its peers at least twice as far as the territory's other segments; small cells are flagged as noisy. The answer gets a "Where the unexplained gap sits" section, a check for the right owner and a segment chart; it says where, never why. Follow-up: "split the gap by plan and specialty".
- **Who chooses the splits:** the rules by default; `FORECAST_DRILL=model` lets the model choose (a comparison arm). On South Central, September 2026, the rules find the shortfall in one commercial plan; local Qwen ran the channel and specialty splits but did not go down to plans. The user stories' Great Lakes and Southeast lapses come out broad, as they say.

### Follow-ups, robustness and driver recovery

- **Follow-ups** (`followup.py`, `POST /api/forecast/runs/{id}/followups`, analyst only): each becomes one operation that code runs. *Rerun* for another territory or period, or with control territories dropped (a linked child run that can be submitted like any other); *explain* why an episode was accepted or rejected, from the verified report only; *weekly* breakdown with claim tokens. With a model configured, the model only picks the operation through tools; otherwise keyword rules pick it. Example: "Drop South Central from the controls and rerun" on the week of 2026-08-24 gives Southeast −204 and residual −145.
- **Robustness** (in `engine.py`): every accepted local driver gets a leave-one-out check over its controls and a check that the gap narrowed after the episode ended. A confirmed concern lowers confidence; a passed one is listed as a reason. These run in code on every driver, so no model skeptic chooses among them: running all of them is cheaper and cannot skip one.
- **Question reading** (`python -m eval scopes`): forty draft paraphrases of the persona questions with the scope a careful reader would take (`eval/labels/forecast_scopes.yaml`); period, territory and intent accuracy, rules against a model.
- **Driver recovery** (`python -m eval drivers --system forecast_rules`, or `forecast_investigator --model <spec>`): fifteen draft probes in `eval/labels/forecast_drivers.yaml`, taken from the user stories (not the answer key), including quiet windows, straddling windows, a contaminated control and an access reversal. It logs recall, false drivers and a confusion matrix to MLflow (experiment `pharmagentics-forecast-drivers`) and exports the latest run per system to `src/pharmagentics/api/forecast_drivers.json`, which the Evaluation page shows to Forecast roles. The labels are a draft until Alvin and Sienna confirm them.

## Built (the form engine, `feagent/`)

| Where | What |
| :- | :- |
| `feagent/` | The investigator: five governed tools, a bounded tool loop, the seven-stage pipeline, evidence-based confidence and a verification step |
| `forecast_baseline/` | The **scripted baseline** BL-0, the Forecast system the eval harness runs: `uv run python -m eval run --system forecast_scripted --lane forecast` |
| `tests/` | Unit tests for the tools, the estimators, verification, windows and the pipeline |
| `src/pharmagentics/api/forecast.py` | The browser-facing routes for the lane (below) |

### The seven stages

| # | Stage | Kind | Notes |
| :- | :- | :- | :- |
| 1 | Load and pin | code | Pins brand, territory, week and window to one data release |
| 2 | Validation gate | code | A provisional actual **flags** the run and pauses attribution |
| 3 | Detection | code | The miss against the locked forecast, and whether it is material |
| 4 | Investigation | agent | Scripted (stub) or a model choosing among the five tools; **abstains** when evidence is weak |
| 5 | Drafting | code | Headline, drivers, residual, what to check |
| 6 | Verification | code | Passes, **flags** or **fails** the report (below) |
| 7 | Human review | person | The pipeline result always reads `PENDING`; the decision is stored with the run: the Brand Manager approves, rejects or returns a submitted run (see the API) |

### How a driver is estimated

- **Primary estimate:** the forecast error of the exposed regions beyond what the named control regions' forecast error implies, summed to a total and split by region. The baseline for an event is the week before it starts.
- **Cross-check:** the change in actuals against the same controls. When the two disagree by more than a quarter of the miss, the run is flagged.
- **Confidence** is capped by the evidence, never raised by a model: no named control is inconclusive, fewer than two controls is at most medium, and a small gap relative to the spread across controls lowers it further. The reasons are listed on each driver.
- **Windows:** `window_weeks` (1 to 52) makes the tools explain the sum over that many weeks. A window past the data, or one containing a provisional week, is refused.

### What verification checks

Scope matches the request (week, territory, window); V equals A − F; drivers plus residual equal V; a provisional week is never attributed; every driver cites a real tool result for the right window with a matching number (within 0.5 TRx); confidence is not above its cap. A large residual (over half the miss), a driver against the direction of the miss, or disagreeing estimators raise warnings. Any failed check fails stage 6. The verdict is `PASS`, `WARN` or `FAIL` and shows as stage status `COMPLETE`, `FLAG` or `FAIL`.

### The report writer

Investigation is always scripted: no model chooses tools, and the numbers never come from a model. After stage 6, a **writer** turns the verified report into plain-language prose for the Commercial Analyst (full) and the Brand Manager (an executive summary with no evidence): the miss, the residual and the confidence in words, and what to check next with an owner. It may not add a TRx figure, a driver or a commercial action (price, targeting, budget, a change to the forecast).

| Order | Model | When |
| :- | :- | :- |
| 1 | **GPT Terra** | The server holds the key and makes the call. The caller cannot choose the model |
| 2 | **Qwen** through Ollama (`qwen2.5:7b`) | Terra has no key, times out, or returns an error or unusable text |
| 3 | The scripted report alone | Both fail: the run still succeeds, `writer_status` is `fallback_stub` and `report_model` is `none` |

Each piece of prose is checked in code before it is kept. It must be the expected JSON. Every number in it must be one the verified report already holds (a figure of ten or more may be rounded to the nearest whole number; a smaller one must be as given). It may name only drivers the report names, assign only owners the report names (or Commercial Analyst, Brand Manager), and recommend no commercial action. Prose that breaks a rule is dropped and the next model is tried; the scripted numbers are never changed. A paused attribution calls no model.

The run never waits for a model: `POST /api/forecast/runs` answers at once with `writer_status` `pending`, the prose is written after the response, and `GET .../runs/{id}` then shows `ok` or `fallback_stub` (`skipped` when the writer is off or the attribution is paused). The prose is stored with the run, so opening or re-running the same request spends nothing; a run that fell back is tried again on a re-run. `POST /api/forecast/runs` and `GET .../runs/{id}` return `narrative`, `report_model` and `writer_status`; the analyst view also returns `writer_attempts` (one short outcome per model tried) and the `analyst_notes` inside the narrative. The UI does not show the narrative yet; the report header says "Report coming soon".

## API

Roles come from `src/pharmagentics/api/roles.json`. The server decides the view from the signed-in role.

- The **Commercial Analyst (CA)** runs the agent, reads the full run, may preview the leadership view, and submits a run for approval.
- The **Brand Manager (BM)** and the **Forecasting Manager (FM)** do not run or submit: the persona document does not assume either operates the agent. Each reads the leadership view of what was **sent to them** and approves, rejects or returns it.
- **Reports go to one or both leaders** (fcst-002 FR-024, `src/pharmagentics/api/forecast_review.py`). On submit the analyst picks the reviewers; the app suggests them from the report's "What to check next" (a forecast-side owner points to FM, a commercial one to BM). Each recipient decides on their own: the report is approved when every recipient approves, returned to the analyst on any return, rejected on any rejection, and a resubmission clears the earlier decisions. Older form runs and reports saved before 2026-12-10 go to the Brand Manager.
- Nothing is approved by the system.

| Route | Who | What |
| :- | :- | :- |
| `GET /api/forecast/status` | any signed-in user | The caller's Forecast role, views and actions; the engine in use; whether the lane is open to the UI |
| `GET /api/forecast/cases` | CA | Three ready-made requests (below) |
| `POST /api/forecast/runs` | CA | Runs the pipeline, stores the run as `not_submitted`, and returns it for the caller's view |
| `POST /api/forecast/runs/{id}/submit` | CA | Sends a `not_submitted` or `returned` run to the Brand Manager (`pending_review`) |
| `GET /api/forecast/runs?status=` | CA, BM | Run summaries. BM sees only submitted runs |
| `GET /api/forecast/runs/{id}?view=` | CA, BM | One run in the caller's view, with its review state. BM gets `404` for a run that was never submitted |
| `POST /api/forecast/runs/{id}/review` | BM | `{"decision": "approved" \| "rejected" \| "returned", "note": "..."}`. A rejection or a return needs a note. Only a `pending_review` run can be decided (`409` otherwise) |

Review states: `not_submitted` → `pending_review` → `approved`, `rejected` or `returned`; a returned run can be submitted again. Running the same request again on the same data release returns the same run and keeps its review state. Every step is kept in `history` with the actor's role and a pseudonym (never a name), so a later evaluation log can read it. Runs are stored as JSON documents under `forecast_runs/` in the app's state folder or bucket, like the Briefing approvals.

Request body (extra fields are refused; the engine and model cannot be chosen by the caller):

```json
{"territory_id": "MID_ATLANTIC", "week_start": "2025-08-04", "window_weeks": 13, "view": "analyst"}
```

`territory_id` is one of the eight territories or `NATIONAL`. `window_weeks` defaults to 1. `view` is optional.

| View | Who may open it | Contains |
| :- | :- | :- |
| `analyst` | CA (the default for CA) | Seven stages with status and summary, the full report, drivers with evidence ids, the verification checks, the review history |
| `leadership` | BM (always); CA (on request, as a preview) | The review state and an executive summary: headline, forecast, actual, miss, drivers (name, impact, confidence), residual, what to check, caveats, the verification verdict. No stages, evidence or tool detail |

Bad input is `422`; an unknown week or a window past the data is `400` with a message. `workflow_status` reads "Processing Complete — Pending Human Approval" even for an abstained run, so decide the banner from `report.abstained` and the stage statuses.

### The three ready-made cases

| Case | Request | Expected |
| :- | :- | :- |
| New England, provisional actual | `NEW_ENGLAND`, `2026-05-04` | Miss −173; stage 2 `FLAG`, stage 4 `ABSTAINED`; no drivers |
| National miss | `NATIONAL`, `2026-08-24` | Miss −1,036; promotion about −212; a large unexplained residual, so stage 6 `FLAG` |
| Mid-Atlantic, 13 weeks | `MID_ATLANTIC`, `2025-08-04`, `window_weeks: 13` | Miss −730; payer access about −679; the two estimators disagree, so stage 6 `FLAG`. Without the window the agent would explain only the first week (−34) |

## Configuration

| Setting | Default | Meaning |
| :- | :- | :- |
| `FEAGENT_MODE` | `stub` | The engine for every request. `stub`: the scripted playbook, no language model. `ollama`: a local model through Ollama. `auto`: a local model if one is running, else stub. Anything else means `stub` |
| `OLLAMA_HOST`, `OLLAMA_MODEL` | `http://localhost:11434`, `gpt-oss:20b` | Used only when the mode is `ollama` or `auto` |
| `FEAGENT_WRITER` | `on` | `off` turns the writer off: runs keep the scripted report and `writer_status` is `skipped` |
| `OPENAI_API_KEY` | none | The GPT Terra key, set on the server only. Without it the writer goes straight to Qwen |
| `OPENAI_MODEL` | `gpt-6.1-terra` | The GPT Terra model id. Confirm it on the account |
| `OLLAMA_WRITER_MODEL` | `qwen2.5:7b` | The local writer. Separate from `OLLAMA_MODEL`, which is the investigator's in `ollama` and `auto` mode |
| `FEAGENT_WRITER_TERRA_TIMEOUT_SEC`, `FEAGENT_WRITER_LOCAL_TIMEOUT_SEC` | `25`, `45` | Per call, in the background. The run itself does not wait |
| `PHARMAGENTICS_DATA_DIR` | the repository's `data/agent_visible/` | Where the data release is read from |

**Investigation:** scripted (`stub`) for every request; `ollama` and `auto` exist for local trials only. **Report writer:** GPT Terra first, then local Qwen, then the scripted report. The key lives on the server, never in this repository or in a request. A provisional actual is stopped at the gate before any model is called, and a model's prose is checked as described above.

## Run and test locally

```powershell
uv sync
uv run python src/pharmagentics/data/load_duckdb.py
uv run pytest agents/forecast-explanation/tests tests/test_forecast_api.py -q
$env:PHARMAGENTICS_AUTH = "dev"; uv run uvicorn pharmagentics.api.app:app --port 8080   # then sign in as a Forecast role
```

The dev sign-in page lists a stand-in Commercial Analyst (`forecast-analyst`) and Brand Manager (`forecast-manager`). The lane stays "Coming soon" in the UI until `lanes.forecast.available` is set to `true` in `roles.json`; the routes work for the Forecast roles either way. The root `README.md` and `AGENTS.md` cover the rest of the app.

## Not built yet

- Logging runs and review decisions into the evaluation store (MLflow), a thumbs and comment control in the UI, and any rule beyond the one above (who else may approve, whether a returned run needs a different submitter).
- A pre-period check for a miss that began before the event, and calibration of the confidence and verification thresholds.
- Running `feagent` as an eval system on the Forecast golden cases (today only `forecast_baseline` is). The Forecast golden cases and scorers are drafts until Alvin and Sienna confirm them.
- Retrieval or summarising before the model, to send it less context.

Agent code never imports `eval/`; the harness imports it. Ground truth stays outside this repository.
