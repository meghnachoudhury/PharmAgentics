---
branch: main
lane: forecast
next: Alvin reviews fcst-002 FR-018 to FR-022; whoever next runs `deploy/gcp.py app` gets FORECAST_AGENT_MODEL=rules set explicitly (live already behaves so)
---

# Forecast: the hosted app stays code-only, and fcst-002 catches up (2026-12-03)

Sienna's decision, 2026-12-03: the hosted app runs the Forecast lane with no model until the designs are set. It has no Ollama for Qwen 3 4B, and Haiku there waits for Alvin. Local Docker keeps Qwen.

- **Deploy script.** `deploy/gcp.py` holds `FORECAST_MODEL = "rules"` and `gcp.py app` sets `FORECAST_AGENT_MODEL` from it. Today live behaves the same without it: no variable and no Ollama means code only. CI deploys change only the image, so the setting stays. To switch to Haiku later, change that one line and run `gcp.py app`. Test: `tests/test_deploy.py::test_the_hosted_forecast_lane_is_code_only_until_the_designs_are_set`.
- **Screens without a model:**
  - The report page no longer shows a greyed-out revision box with "needs a language model on the server". It says that code drafts the report from what is pinned, and that pinning or unpinning redrafts it.
  - The Your reports intro no longer says "the model drafts".
  - The running note mentions the steps "with the model" only when a step used one.
- **Spec.** `specs/fcst-002-question-driven-agent/spec.md` adds:
  - FR-018: no report from an answer that attributes nothing.
  - FR-019: written dates.
  - FR-020: no model names on screen.
  - FR-021: brand grants and stored brand, including Michael's Lipidara question path of 2026-12-02.
  - FR-022: hosted code-only.
  - Run and report store `brand_id`, and an assumption on the Lipidara series.
  The status stays a draft, not yet reviewed by Alvin.

After merge: no step beyond the automatic app deploy.
