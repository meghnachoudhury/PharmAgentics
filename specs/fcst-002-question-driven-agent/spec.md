# Feature Specification: Question-driven Forecast-Explanation agent

**Feature Branch**: `fcst-002-question-driven-agent`

**Created**: 2026-11-20

**Status**: Draft (Forecast lane; owners Alvin and Sienna; written with Sienna, not yet reviewed by Alvin)

**Input**: Redesign of the Forecast lane so the agent owns the investigation: the analyst asks in words; code reads the scope, finds candidate episodes in the data and computes every number; an investigator (rules or a model) chooses comparisons and verdicts; follow-ups refine one report. Built in `agents/forecast-explanation/forecast_agent/`. `fcst-001` stays reserved for Alvin's v1 spec.

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Ask a question, confirm the scope, get an attribution (Priority: P1)

The Commercial Analyst types a question about the BXA forecast miss. The agent shows how it read the question (intent, weeks, territory) before running; the analyst can change the territory or weeks. The answer gives the miss, each driver's contribution with its method and confidence, the residual, and who should check what.

**Why this priority**: It replaces the territory and week form with the personas' own questions (CA, BM, FM stories) and is the core of the lane.

**Independent Test**: Ask the eighteen Forecast golden questions; score with `python -m eval run --system forecast_rules --lane forecast`.

**Acceptance Scenarios**:

1. **Given** the week of 2026-08-24, **When** the analyst asks how much each driver explains, **Then** the answer gives the miss of −1,036, Metacora about −655, a Southeast local driver, the usual bias and a residual, and the parts plus the residual equal the miss.
2. **Given** a question with a provisional week inside a long period (March to September 2026), **When** the agent runs, **Then** it sets the provisional weeks aside, says so, and still attributes the rest.
3. **Given** a single provisional week (New England, 2026-05-04), **When** the agent runs, **Then** it names no driver and says why.
4. **Given** a question about another product's forecast or a commercial action, **When** it is read, **Then** nothing runs and the scope card says why.

### User Story 2 - The investigator's decisions are visible and bounded (Priority: P1)

The analyst sees which episodes were found, which comparison each used, which control territories were dropped, and why each was accepted or rejected, labelled by who decided (code, rules, agent, analyst).

**Independent Test**: The analyst view lists decisions and comparisons; the leadership view never does (`tests/test_forecast_api.py`).

**Acceptance Scenarios**:

1. **Given** a model as investigator, **When** it gives a reason containing a digit, **Then** the tool refuses it.
2. **Given** a model that fails or leaves a candidate undecided, **When** the run ends, **Then** the rules decide what is open and the decision log says so.

### User Story 3 - Follow-ups on one report (Priority: P2)

The analyst asks follow-ups on a finished report: rerun for another territory or period, drop control territories, explain a decision, or show the miss week by week.

**Acceptance Scenarios**:

1. **Given** the 2026-08-24 report, **When** the analyst asks to drop South Central from the controls, **Then** a linked rerun gives Southeast about −204 and a residual about −145.

### User Story 4 - Driver recovery is measured (Priority: P2)

The team sees, per system, whether it accepts the drivers that act in a window and no others, with a confusion matrix and the misses listed.

**Independent Test**: `python -m eval drivers --system forecast_rules` and `--system forecast_agent --model <spec>`; the app's Driver recovery tab.

### Edge Cases

- A window that straddles an episode, or holds provisional weeks.
- A control territory with its own episode (contaminated control).
- An access restriction that is later eased (the easing is not a new driver).
- A holiday week (already in the forecast; never a driver).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: A model, when configured, MUST read a question into a scope (weeks, territory, intent) through one tool call; code MUST check every field against the release and fall back to the keyword rules when the reading is unusable. The scope MUST be shown before any investigation runs; the analyst MAY edit intent, territory and weeks, and the run MUST use the confirmed scope.
- **FR-002**: A week whose actual is provisional in any territory MUST NOT enter a comparison; if every week asked about is provisional, the answer MUST abstain.
- **FR-003**: Candidate episodes MUST be discovered from the agent-visible context tables (promotion, inventory, access, market basket, calendar), not from a hand-written calendar.
- **FR-004**: A local driver's contribution MUST be the territory's miss beyond the control territories' rate over the episode's usable weeks; a broad launch's contribution MUST be the relative basket-share loss applied to the forecast; the usual bias MUST be the pre-launch national error rate.
- **FR-005**: The answer MUST report a residual so that the parts plus the residual equal the miss; every figure MUST be a claim token from one governed query.
- **FR-006**: Confidence MUST be set per driver by code and may only be lowered: no control group, association only, few or contaminated controls, a gap that predates the episode, control noise, a failed leave-one-out or recovery check, overlap.
- **FR-007**: The rules MUST investigate by default. A model MAY investigate only as the comparison arm (`FORECAST_INVESTIGATOR=model`), acting only through engine operations (compare, accept, reject, abstain, finish) with a step budget and a wall-clock cap; candidates it leaves open are decided by the rules and labelled so. A model MUST NOT supply a number.
- **FR-008**: Follow-ups MUST map to one operation (rerun, explain, weekly) run by code; a rerun MUST be stored as a linked run that can be submitted.
- **FR-009**: The leadership view MUST NOT include the decision log, comparisons, candidates, progress or evidence.
- **FR-011**: A model MAY word the summary using claim tokens only; code MUST refuse the text (and keep the code summary) if it holds a stray digit or unknown token, omits the residual, adds a driver or territory, recommends a commercial action, or uses a banned term.
- **FR-012**: The whole pipeline MUST run with no model configured, with the same numbers.
- **FR-013**: A report MUST start from a finished question; its contents are the question's investigation (always) and the follow-ups the analyst pins on the question page (another question's pins MAY be added). The report MUST be drafted from all pinned content and redrafted when the pins change. A model MAY revise it on request; code MUST refuse a version that omits a pinned item, types a number or an unknown token, states drivers without the residual or a driver without its confidence word, overclaims, names a driver or territory no finding holds, or recommends a commercial action, and keep the last good version. Each version MUST keep the findings it used. A question MUST be submitted through its report; the Brand Manager reviews a submitted version, never the working thread.
- **FR-015**: A territory whose gap beyond its peers has no driver MUST be split by payer channel and specialty (and by plan within a channel that stands out), each segment beside the same segment elsewhere; the answer MUST say where the gap sits and never claim a cause. The rules choose the splits by default; a model MAY choose them only as a comparison arm.
- **FR-014**: Charts MUST be built by code from an answer's stored numbers only. A model MAY choose whether and which charts to show (at most two per answer), in follow-ups and in reports, by id or marker; code MUST refuse a chart a finding does not offer.
- **FR-010**: Both arms MUST be scored on the golden set and on driver recovery, and a merge MUST pass `eval gate` against the previous Forecast run.
- **FR-016** *(review 2026-11-22)*: Any scope or argument a model chooses MUST be checked by code before it reaches a query. A follow-up rerun's territory MUST be a territory id, a territory name or NATIONAL, and its weeks MUST be dates inside the release (snapped to Monday weeks); otherwise the follow-up answers in words and runs nothing. The engine MUST refuse an unknown cut, a week that is not an ISO date, and a plan split's payer channel that the data does not hold.
- **FR-017** *(review 2026-11-22)*: Work that runs after the response (an investigation, a follow-up, a report draft) MUST NOT stay "running" for ever. Work that no thread in the app holds and that has been silent for two minutes, or any that has been silent for an hour, MUST show as failed with a message to ask again, and asking again MUST start it again. Every change to a stored run MUST read, change and save it under one lock, so a background save never overwrites a review.
- **FR-018** *(UAT review 2026-11-27, C-7)*: An answer that attributes nothing (paused attribution, or out of scope) MUST NOT offer a report. The server MUST refuse to create one (409). The answer MUST NOT show the verification line, and it MUST offer only follow-ups that fit it: week by week, or the same question elsewhere. Follow-up suggestions about drivers or control territories MUST appear only when the answer holds drivers or comparisons.
- **FR-019** *(UAT review 2026-11-27, C-2, C-6)*: The question reader and the follow-up router MUST read dates as the app prints them ("Aug 24, 2026", "24 Aug 2026", "8/24/2026") as they read ISO dates. Such a question counts as clear and needs no model. Sample questions and the Overview's question MUST print weeks in the reader's date setting.
- **FR-020** *(UAT review 2026-11-27, C-11, C-12)*: No model or vendor name MAY appear on the Forecast screens. Which engine investigated MUST show in the analyst view only.
- **FR-021** *(core-010, 2026-11-29)*: Every Forecast route MUST require a grant for a brand with a forecast series (Cardiovela, BXA; Lipidara, BXC, since 2026-12-09, FR-023). Every run and report MUST store its brand: a rerun takes its parent's brand, and a report takes the brand of the run it starts from. Every read, list, follow-up, pin, review and vote MUST check the stored brand against the account's grants. A record of an ungranted brand MUST read as not found (404) and be left out of lists. A report MUST cover one brand. Records saved before the brand was stored count as Cardiovela's. The brand MUST be one setting (`forecast_agent/sql.py`, from `tools/brands.FORECAST_BRANDS`) that every query, sentence and prompt uses. A question MAY name a brand with no forecast series (from the Overview); it then finishes at once, says so in words with no figure, and is stored under that brand (core-010, 2026-12-02).
- **FR-022** *(2026-12-03)*: As in the Briefing lane, the analyst MUST choose an engine for each question: **Scripted** (the default; no model: code reads the question, investigates and writes) or **Agent** (a language model reads the question, words the answer, picks charts, routes follow-ups and drafts and revises the report; code computes every number and checks every sentence; the investigation stays the rules', FR-007). The Agent engine MUST run on Claude Haiku when the Anthropic key is set (the Briefing agent's own Anthropic model if it names one), else on local Qwen 3 4B when Ollama answers, else MUST NOT be offered. `FORECAST_AGENT_MODEL` MAY override the model for trials. The model MUST NOT be named on screen (FR-020) or chosen by the caller. A question's follow-ups, reruns and report MUST use the engine the question was asked with: a Scripted question's report is drafted by code, offers no revision box, and says how to change it (pin or unpin; it redrafts itself).
- **FR-023** *(2026-12-09)*: Lipidara (BXC) MUST be explained like Cardiovela, from its own locked forecast series. The analyst MUST choose the brand on the Forecast form from the forecast brands the account holds (Cardiovela first; the Overview's "Explain the forecast miss" sets it). The brand MUST be one setting per run (`forecast_agent/sql.py` `use_brand`): the run, its follow-ups, reruns and report MUST all use the run's stored brand, and two runs about different brands at once MUST NOT see each other's. Driver checks MUST read the run's brand, and wording that depends on a sign MUST follow the data (the usual forecast bias "ran high" or "ran low"). The brand MUST show on the run, its list row and the scope card. Lipidara has no golden cases yet; until Alvin and Sienna write them, Lipidara answers are checked by tests only, not scored.
- **FR-024** *(2026-12-10)*: The lane MUST have one login per persona of the user stories (Part B): the Commercial Analyst (CA, `forecast-analyst`), the Brand Manager (BM, `forecast-manager`) and the Forecasting Manager (FM, `forecast-forecasting`, login `uat-forecast-forecasting`); the tester MUST be able to view as FM. BM and FM sit side by side, not one above the other: BM acts on the commercial side of a miss, FM on the forecast itself. On submit, the analyst MUST choose who reviews the report (BM, FM, or both); the app MUST suggest the reviewers from the report's "What to check next" (a forecast-side owner suggests FM, a commercial owner BM, otherwise BM) and say why. A leader MUST see only the reports sent to them. Each recipient MUST decide on their own (approve, return or reject; a note for a return or a rejection) and only once per submitted version. The report MUST be approved once every recipient approves, MUST go back to the analyst on any return (the note names who returned it), and MUST be rejected on any rejection; a resubmission MUST clear the earlier decisions. A report or form run saved before recipients existed counts as sent to the Brand Manager. The analyst persona MUST be called "Commercial Analyst" everywhere.
- **FR-025** *(2026-12-10)*: In the analyst view, every number in a question's answer MUST open the evidence behind it (tool, data version, value, SQL, arguments), as in the Weekly brief: the numbers in the summary and the sections, the forecast, actual and miss figures, each driver's impact, and the numbers in the week-by-week and gap-split follow-ups. The server records where each number sits in its text (`cites`: start, end, claim) and which evidence item computed each headline figure (`kpi_evidence`). A leader's view MUST carry none of it (no claims, evidence, citations or evidence ids). Charts are not linked; report pages: FR-027.
- **FR-026** *(2026-12-11)*: Every answer MUST state, in a "How this was measured" section after its data checks, each window and control group its numbers read, with dates: the period and any weeks set aside; the usual-bias window; for each credited driver its comparison weeks and control territories, the weeks before the episode and the week after it that test it, or the share-loss weeks and the four weeks before the launch; a territory's driver-check comparison weeks; and the rule by which the scripted engine credits no local driver. Every ISO date in an answer's evidence SQL MUST be a date the answer prints or fall inside a range it prints (the Forecast counterpart of brief-011 I1). An episode described outside the asked weeks MUST name its weeks; a "usual" level MUST say what it is. Leaders read this section, and a report's chapter MUST lead with it.
- **FR-027** *(2026-12-11)*: Every number code places in a report version (in its prose and its passages) MUST carry its place in that version. In the analyst's view each one MUST open the evidence it came from (a pinned finding keeps its run's evidence); a leader's view MUST carry positions only. A reviewer who returns or rejects a report MAY flag numbers, each with an optional note; flags MUST NOT go with an approval and MUST name numbers the version holds. The analyst MUST see each flag on its number and in a list, and flags from an earlier version only in the list.

### Key Entities

- **Scope**: question, weeks, territory, intent, notes, out-of-scope reason.
- **Episode**: driver, territory (or ALL), active weeks, signal, status, reason.
- **Comparison**: method, weeks, controls, effect, statistics, flags, robustness.
- **Decision**: who (code, rules, agent, analyst), action, target, reason in words.
- **Follow-up**: question, operation, answer, linked run.
- **Run** and **Report**: each stores its `brand_id` (FR-021).

## Success Criteria *(mandatory)*

- **SC-001**: Golden number recall on the Forecast golden set at or above the old scripted baseline (0.29 on 2026-11-20); measured 0.59 for the rules arm.
- **SC-002**: Driver recovery on the draft probes: no false driver, and every expected driver recovered by the rules arm.
- **SC-004**: The model reader beats the keyword rules on the draft paraphrases (`python -m eval scopes`). Measured 2026-11-20 on the forty: rules 35% fully right (period 40%, intent 80%); local Qwen 4B 90% (period 90%, intent 100%), about fifteen seconds a question, never falling back. On the eighteen golden questions the product with Qwen scored 0.57 golden number recall against 0.59 for the rules, because Qwen read three intents differently; the analyst corrects these on the scope card. Rerun 2026-11-22 on the current reader (clear questions are now read by code, 12 of the 40, the same for every reader): rules 37.5%; local Qwen 4B 92.5% (run `300ab924`, 10.5 s a question); Claude Haiku 5.5 97.5% (run `301b4800`, 1.9 s a question; its one miss read an assumptions question as reliability). On the eighteen golden questions with Haiku (run `accf8a27`): all seven gated checks 1.000, golden number recall 0.593, about 11 s a question; `eval gate` against the rules run `227ed325` passed. The model stays a server setting for trials (`FORECAST_AGENT_MODEL`, like Briefing's `PHARMAGENTICS_AGENT_MODEL`); users never choose the model. Since 2026-12-03 the analyst chooses the engine (Scripted or Agent), and the Agent engine runs on Haiku with the key, else Qwen (FR-022).
- **SC-003**: The agent arm earns its place only if it beats the rules arm on driver recovery, exact answers or analyst ratings at an agreed cost. [NEEDS CLARIFICATION: cost budget per question, and which model (Haiku needs the team key) (open item for Alvin)]

## Assumptions

- The driver-recovery labels in `eval/labels/forecast_drivers.yaml` come from the user stories, not the private answer key, and stay a draft until Alvin and Sienna confirm them. [NEEDS CLARIFICATION: which golden cases also score driver recovery (open item for Alvin)]
- The form engine (`feagent/`, `POST /api/forecast/runs`) stays until Alvin agrees to retire it. [NEEDS CLARIFICATION: retire the form engine, or keep it as an ablation (open item for Alvin)]
- Lipidara's (BXC) locked forecast series arrived on 2026-12-09 (Meghna's data update): 936 rows with the same weeks, territories and forecast issues as Cardiovela's, reconciling exactly to its observed Rx. Any planted drivers and expected answers for it live in the private store and are not read here.
- The Briefing-to-Forecast handoff is out of scope here. [NEEDS CLARIFICATION: handoff contract with the Briefing lane (System Architecture section 5)]
