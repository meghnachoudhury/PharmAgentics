---
branch: docs/release-runbook
lane: shared
next: open the pull request when Michael asks; after it merges, switch the main checkout back to main
---

# One live-site checklist

Michael asked (2026-11-27) for the GCP deploy and telemetry refresh steps to be written down as a repo rule, so he doesn't have to keep asking what to run.

- `docs/guides/release.md` is the one checklist. It covers what goes live how, the after-merge steps (wait for the deploy, run `gcp.py live`, run what it lists, check), prerequisites, the refusals and their fixes, and rules for coding agents.
- `deploy/gcp.py live` compares the live site with `origin/main`:
  - the app
  - the UAT env, by key names only and never values
  - the Keycloak and agent images
  - the bucket's telemetry export, against the repo snapshot

  It then prints the steps still to run, in order.
- The rule is linked from `AGENTS.md` ("Live site" hard rule), `deploy/CLAUDE.md`, `deploy/README.md`, `docs/README.md` and `docs/team/TEAM.md`.
- `tests/test_deploy.py`: two new tests (`_env_keys`, the watched paths). 13 passed.

Checked against the real site on 2026-11-27: everything was current except the optional cloud agent host, which has been stale since Nov 11.

## After merge

None. It changes docs and the `gcp.py` tool only, and the app redeploys itself as usual.
