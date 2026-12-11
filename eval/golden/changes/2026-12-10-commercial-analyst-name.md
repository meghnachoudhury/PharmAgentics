# CA-Q1 to CA-Q6: the analyst persona is "Commercial Analyst"

- Date: 2026-12-10
- Cases: CA-Q1, CA-Q2, CA-Q3, CA-Q4, CA-Q5, CA-Q6
- Source: docs/planning/user-stories.md Part B (renamed first); specs/fcst-002-question-driven-agent/spec.md FR-024

Sienna, 2026-12-10: the Forecast analyst persona is called "Commercial Analyst", as in the Briefing lane, never
"Commercial Analytics Analyst". The `persona` label of the six CA cases changed from "CA Commercial Analytics Analyst"
to "CA Commercial Analyst". Only the label changed: no question, fact, finding or must-say. `uv run python -m eval
check` passes (437 of 437 facts recompute). The Evaluation page's snapshot (`src/pharmagentics/api/telemetry.json`)
shows the old label until its next export.
