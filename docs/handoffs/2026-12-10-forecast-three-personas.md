---
branch: main
lane: forecast
next: After merge, Michael's release steps for the new login: `deploy/gcp.py env-push` (the FM password), then `deploy/gcp.py keycloak` (the realm also gives the Forecast logins Lipidara); Alvin reviews fcst-002 FR-023 and FR-024
---

# Forecast: three personas, and the analyst chooses who reviews each report (2026-12-10)

The Forecast lane now has one login per persona of the user stories (Part B): the Commercial Analyst (CA), the Brand Manager (BM) and, new, the **Forecasting Manager (FM)**. Spec: fcst-002 FR-024.

## The workflow

BM and FM sit side by side, not one above the other. The personas' own next actions show why:
- BM acts on the commercial side: the response, and who checks what.
- FM acts on the forecast: it logs the miss against the version, puts assumptions on the review agenda and forwards to Finance.

So the analyst picks the reviewers for each report:
- **Send for review** (on the report): Brand Manager, Forecasting Manager, or both.
- **The app suggests reviewers** from the report's "What to check next", and says why:
  - an owner on the forecast side ("Forecasting, …") suggests FM
  - a commercial owner (market access, sales leadership, supply chain) suggests BM
  - otherwise BM
- **Each recipient decides on their own**, once per submitted version (approve, return or reject; a note for a return or a rejection).
  - The report is approved when every recipient approves.
  - Any return brings it back to the analyst; the note names who returned it.
  - Any rejection ends the review.
  - A resubmission clears earlier decisions and defaults to the same reviewers.
- **A leader sees only what was sent to them.**
  - "Needs you" = waiting for their own decision.
  - "With others" = they decided and the other reviewer has not, or it went back to the analyst.
  - Recents dots follow the same rule.
- **Records saved before this change count as sent to the Brand Manager.** That covers older reports and form runs; form runs (`POST /api/forecast/runs`, not used by the UI) stay BM-only.

## What changed

- `src/pharmagentics/api/forecast_review.py` (new): recipients, decisions, the overall status, the suggestion, and the view fields (`recipients`, `awaits_you`).
- `forecast_reports.py`:
  - Submit takes `{"recipients": [...]}`; with none, it uses the suggestion.
  - Review goes through `forecast_review.decide`.
  - The list, open and review routes only show a leader what was sent to them.
  - The analyst's view carries `suggested`.
- `forecast.py`: `_visible` uses the same rule. A leader gets 404 for an unsubmitted form run (was 409 on review).
- **Roles and logins.**
  - `roles.json`: `forecast-forecasting` (FM, leadership view, read and review), and the tester view `forecasting`.
  - Realm: the role and `uat-forecast-forecasting` ("Farah", both brand grants).
  - `deploy/demo-credentials.env`: `UAT_PASSWORD_FORECAST_FORECASTING`.
  - `make_env.py`, `gcp.py` `DEV_LOGIN`, `auth.DEV_USERS` (`dev-forecast-forecasting`), the avatar rank (beside BM), `classification.json` clearance (proprietary), the feedback persona order, and the `view-as` schema.
- **UI.**
  - The **Send for review** choice with the suggestion and its reasons.
  - Status lines that name who it waits for or who approved.
  - Leader queues.
  - "View as → Forecasting Manager" for the tester.
- **Names.** The analyst persona is "Commercial Analyst" everywhere (Sienna):
  - the user stories, then the six CA golden cases (`eval/golden/changes/2026-12-10-commercial-analyst-name.md`; labels only, `eval check` passes)
  - `README.md`, `deploy/README.md`, `docs/team/TEAM.md`, `docs/guides/multi-brand-uat.md`, the Forecast agent README and the specs
  - The Evaluation snapshot (`telemetry.json`) keeps the old label until its next export.
- **Docs.** The README, deploy README, TEAM and multi-brand guide list the FM login. `README.md` publishes its password like the others. core-007 notes the new role.

## Checks

- `uv run pytest`: 1829 passed, 1 skipped.
- New: `tests/test_forecast_recipients.py`. It covers:
  - FM's role, and the tester's FM view
  - the suggestion rule
  - one reviewer only, both reviewers, return then resubmit, rejection
  - bad recipients
  - legacy records
- Updated: `test_deploy.py` (eight logins), `test_forecast_review.py` (404 for an unsubmitted run), `test_forecast_api.py` (the report test sends to BM).
- Browser (local, dev sign-in, system Chrome), all as expected:
  1. The analyst sent a report to both leaders.
  2. The Brand Manager approved: it showed "Awaiting the Forecasting Manager · approved by the Brand Manager".
  3. The Forecasting Manager saw it under Needs you and approved.
- No model was called.

## After merge (release steps; they change shared state, so they need the go-ahead)

1. The app deploys on merge.
2. `uv run python deploy/make_env.py`, then `deploy/gcp.py env-push --project pharmagentics` (adds the FM password to the shared env).
3. `deploy/gcp.py keycloak --project pharmagentics`: the FM login, and Lipidara for the Forecast logins (from 2026-12-09).

Until step 3, the hosted site has no FM login. A report sent to FM waits there.

## Open

- Alvin reviews FR-023 and FR-024.
- FM has no action beyond the review yet, such as "add to the forecast review agenda" (the personas' actions happen outside the app).
- Who signs off a Forecast report "for leadership", and whether a Brand Director should see approved Forecast reports, is not decided. Today the Approved list is what both leaders see.
