---
branch: feature/changes
lane: shared
next: Review approved-only Forecast access and the new shared demo password, then redeploy Keycloak from the team's shared environment after merge.
---

# Approved Forecast reports for Briefing

The four Briefing logins can open Forecast and read approved reports for their authorized brands. The tester's Insights Manager and Marketer views have the same Forecast access. The Analyst, Leadership, and Forecasting Manager tester views retain their existing Forecast workflows.

- The API applies report approval and brand checks to list and open requests. Feedback on a Forecast run uses the same visibility rule. Forecast Viewer is a permission role. Feedback continues to group users by their business personas.
- Briefing and Forecast Evaluation access stays scoped to the existing workflows. The Forecast driver snapshot requires Forecast Evaluation access.
- The frontend shows the Approved queue to viewers and keeps investigation and review controls tied to their respective permissions.
- The shared `uat-tester` password in `deploy/demo-credentials.env` and the README is proposed for team review. The existing Keycloak password placeholder uses that value on the next realm deployment.

## Validation

- Loaded and checked the existing 14-table DuckDB release. The focused API and deployment suite passed 313 tests.
- The full regression suite passed with 1,898 tests and 19 subtests passing and one test skipped.
- TypeScript and the standalone production Vite build passed using the frozen pnpm lockfile.
- Local Chromium checks covered the seven persona logins, all five tester views, the Forecast Analyst investigation, both Forecast reviewer approvals, and Briefing sign-off. Single-brand viewer sessions for Cardiovela and Lipidara each opened only their own approved report and received 404 for the other brand.
- Rendered the Keycloak realm offline with the new tester password and checked that regenerating the environment retained existing service secrets.

## After merge

Michael should use the team's existing shared deployment configuration from updated `main`. The application deployment and the Keycloak rollout are separate release steps. Follow the [release guide](../guides/release.md).

```sh
uv run python deploy/make_env.py
uv run python deploy/gcp.py env-push --project pharmagentics
uv run python deploy/gcp.py keycloak --project pharmagentics
```

After the Keycloak rollout, sign out and back in. Check that the new tester password works and that the four Briefing logins receive the Forecast Viewer role.
