---
branch: main
lane: forecast
next: Tell Alvin (Haiku was his open item) and have him review fcst-002 FR-018 to FR-022; check live once the deploy finishes (the Agent engine needs the app's Anthropic key, which live has)
---

# Forecast: Scripted and Agent engines, as the Briefing lane (2026-12-03)

Sienna's decision, 2026-12-03: Forecast works like Briefing, on the hosted app and locally. The analyst picks an engine for each question, and the Agent engine runs on Haiku with Qwen as the backup. Earlier the same day, d4d9dde pinned live to code only; this replaces it.

## What changed

- **Two engines on the question form** (`ForecastWorkspace` in `App.tsx`), styled like Briefing's:
  - **Scripted**, the default as in Briefing: no model. Code reads, investigates and writes.
  - **Agent**: a language model reads the question, words the answer, picks charts, routes follow-ups, and drafts and revises the report. Code computes every number and checks every sentence. The investigation stays with the rules in both engines (FR-007).
  - The scope card shows the engine. The answer header shows "Scripted" or "Agent" in the analyst view. No model name appears anywhere (FR-020).
- **The model behind Agent** (`api/forecast.py` `question_model`):
  - Claude Haiku when `ANTHROPIC_API_KEY` is set (the Briefing agent's own Anthropic model if `PHARMAGENTICS_AGENT_MODEL` names one).
  - Otherwise local Qwen 3 4B when Ollama answers.
  - Otherwise the Agent option is greyed out: "Not available right now: no language model is connected".
  - `FORECAST_AGENT_MODEL` still overrides it for trials (`rules`: no Agent engine).
  - Hosted: the app has the key, so Agent runs on Haiku with no extra setting. `deploy/gcp.py` no longer sets a Forecast model; the line from d4d9dde is removed.
- **The engine stays with the thread.** The run stores `request.engine` (`engine_choice` in the run view). Follow-ups, reruns and the report use the question's engine. A Scripted question's report is drafted by code, and asking for a revision gets a 409. Runs saved before this count as Agent if they used a model.
- **API.** `ForecastAsk.engine` is `scripted`, `agent`, or empty. Empty means Agent when a model exists, as before, so evals and old callers are unchanged. `/api/forecast/context` lists `engines`; `/api/forecast/status` gives `engines`.
- **Also in this change:**
  - Haiku clients are closed inside each call's event loop (no "Event loop is closed" in logs).
  - The follow-up router's chart tool schema builds again.
  - The scope card prints dates in the reader's format.
- **Spec and Docker.** fcst-002 FR-018 to FR-022 (FR-022 is the engines) and the SC-004 note; the `compose.yaml` comments.

Checked:
- Haiku end to end: a vague question read by the model, then the answer, follow-ups, report and a revision. All numbers come from code.
- Screenshots of the form and the scope card (local Chrome).
- The full suite: 1463 passed. New tests: `test_the_agent_engine_runs_on_haiku_with_the_key_else_local_qwen`, `test_the_analyst_picks_scripted_or_agent_and_the_thread_keeps_it`, `test_with_no_model_only_scripted_is_offered` and `test_deploy::test_the_hosted_forecast_agent_engine_follows_the_briefing_agents_model`.
- The Forecast package was gated earlier today (`8e498eb1`, passes).

**Cost.** Agent questions draw on the Anthropic key: Michael's on the hosted app, yours locally (`.env`, about $5 of credit). A question plus a report is about a cent or two. Scripted costs nothing.

**After merge:** none beyond the automatic deploy. If anyone set `FORECAST_AGENT_MODEL` on the live service by hand, remove it.
