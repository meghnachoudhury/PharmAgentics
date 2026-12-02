# Releasing to the live site

The one checklist for anything that changes what the hosted app shows: the app, the sign-in pages, the Evaluation scores, the UAT logins and the cloud agent host. Coding agents follow it without being asked (`AGENTS.md`). Command reference and background: [`deploy/README.md`](../../deploy/README.md) and [`docs/team/TEAM.md`](../team/TEAM.md).

Live app: https://pharmagentics-app-18389319270.us-central1.run.app (project `pharmagentics`, region `us-central1`).

## What goes live how

| What changed | Goes live by | Who runs it |
| :- | :- | :- |
| App code: `src/`, `agents/`, `frontend/`, `data/`, `Dockerfile`, `pyproject.toml`, `uv.lock` | Merge to `main`. CI runs the full suite (about 7 minutes), then **Deploy UAT app** (about 2 minutes) | Automatic |
| Sign-in and sign-out pages, the realm, the UAT logins: `deploy/keycloak/`, `deploy/demo-credentials.env` | `deploy/gcp.py keycloak` | By hand, after the merge, from `main` |
| A new or changed UAT password or login | `deploy/make_env.py`, then `gcp.py env-push`, then `gcp.py keycloak` | By hand |
| Evaluation page scores (after `eval run`) | `gcp.py telemetry`, from the checkout whose `eval/mlflow/mlflow.db` holds the runs; live within 5 minutes, no redeploy | By hand |
| The Anthropic key | `gcp.py anthropic-key`, then `gcp.py app` | By hand |
| The cloud CPU agent host: `agents/brand-briefing/`, `src/`, `sql/`, `data/agent_visible/` | `gcp.py agent` (a 3 GB image). Only used when the app has no Anthropic key and no teammate hosts; optional | By hand |

A docs-only merge also runs CI and redeploys the app, with nothing visible changing.

## After every merge to `main`

1. **Wait for the deploy.** `gh run list --branch main -L 4` shows **DuckDB data foundation**, then **Deploy UAT app**; both must end in `success`. A failed or missing deploy: `gh workflow run deploy-uat.yml`.
2. **Ask the site what is behind.** This is read-only and prints the commands to run, in order:

   ```powershell
   uv run python deploy/gcp.py live --project pharmagentics
   ```

   It compares the app's and Keycloak's deployed images, and the agent host's, with the newest commit on `origin/main` that touches what each is built from. It compares the Evaluation export in the bucket with `src/pharmagentics/api/telemetry.json`, and your `deploy/.env.uat` with the team's shared copy, printing key names only.
3. **Run what it lists, in that order.** The order is env, then Keycloak, then scores.
4. **Check.** Run `live` again until it says "Nothing to run" (the optional agent host aside). Then hard-refresh the app (Ctrl+Shift+R). A Keycloak redeploy signs everyone out once.

## Before running a step

- **gcloud signed in.** "Reauthentication failed" or "Unauthenticated request" means run `gcloud auth login` (a browser opens). `live` stops with this message too.
- **Docker Desktop running** for `keycloak`, `app` and `agent`, which build images locally.
- **On an up-to-date `main`:** `git checkout main; git pull`. `keycloak` and `agent` build from the working tree, not from GitHub.
- `--account <you>` only when gcloud's active account is not the one with access to the project.

## When a step refuses

| Message | Meaning | Do |
| :- | :- | :- |
| `No value in .env.uat for: UAT_PASSWORD_...` | A login in the realm has no password in your file | `uv run python deploy/make_env.py`. It adds the tracked demo passwords and keeps every service secret |
| `Your .env.uat differs from the team's shared copy` | Someone changed one of the two copies | `live` lists which keys differ. If yours only adds keys (a new login), run `env-push`. Otherwise run `env-pull --force`, unless you know yours is right |
| `docker failed` / pipe not found | Docker Desktop is not running | Start it, then rerun |
| `Unauthenticated request ... uploadArtifacts` | gcloud's sign-in expired | `gcloud auth login`, then rerun; the built image is reused |

## For coding agents

- **When the user asks to deploy, publish or "put it live",** do the whole checklist above, then report what is live. Do not stop at the merge, and do not leave the user to ask which command comes next.
- **Steps that change shared state need the user's go-ahead in this session:** `env-push`, `telemetry`, `keycloak`, `agent` and `anthropic-key`. Ask once, naming each step and why, unless the user already asked for the deploy or allowed these commands in their Claude Code permissions. Never print a secret: compare env files by key name only.
- **Every pull request says which of these steps it needs after merge.** None, Keycloak, scores, logins or the agent host. The handoff repeats it.
