# PharmAgentics team guide

How to use, host, run and deploy the PharmAgentics web app. For the design behind it, see `specs/core-007-rbac-uat-deployment/` (accounts, roles, deployment) and `specs/brief-002-triage-investigation/` (triage review, the agent team). Deeper deployment detail is in [`deploy/README.md`](../../deploy/README.md).

## What is live

**App:** https://pharmagentics-app-18389319270.us-central1.run.app (Google Cloud project `pharmagentics`, us-central1). Synthetic data only.

| Sign-in account | Role | What it sees |
| :- | :- | :- |
| `uat-briefing-analyst` | Commercial Analyst (P1) | Runs briefs, reviews the triage plan, sees every number's source, sends a brief for sign-off or rejects it, reads what was returned |
| `uat-briefing-insights` | Insights Manager (P2) | Reads the analyst's full view of briefs sent for sign-off, read-only; signs off or returns them (comment required; single numbers can be flagged) |
| `uat-briefing-director` | Brand Director (P3) | Executive summaries of signed-off briefs only; no evidence |
| `uat-briefing-marketer` | Marketer (P4) | The same executive summaries as the Director, for now; no evidence |
| `uat-forecast-analyst` | Commercial Analyst (CA) | Asks Forecast questions, drafts reports, sends each to the Brand Manager, the Forecasting Manager, or both |
| `uat-forecast-manager` | Brand Manager (BM) | Reviews the Forecast reports sent to them: approves, returns or rejects |
| `uat-forecast-forecasting` | Forecasting Manager (FM) | Reviews the Forecast reports sent to them: approves, returns or rejects |
| `uat-tester` | Test view (not a persona) | Both lanes. "View as" in the account menu switches between **Analyst** (P1 and CA), **Insights Manager** (P2), **Leadership** (P3 and BM), **Marketer** (P4) and **Forecasting Manager** (FM), with exactly those roles' rights, so one login sees everything the personas see. For the team and the mentor; its events and feedback are marked `test` |

The seven passwords are shared on purpose (toy project, synthetic data): they are in [`deploy/demo-credentials.env`](../../deploy/demo-credentials.env), and `uv run python deploy/make_env.py` prints them. Never commit `deploy/.env.uat` (it holds the service secrets) or paste those secrets into chat, issues or slides.

After the app has been idle, the first sign-in takes 15 to 30 seconds while the sign-in service wakes up. A "Starting the sign-in service" page retries by itself.

If you ran `env-pull` on 2026-11-19, run it again to get the right worker token: `uv run python deploy/gcp.py env-pull --project pharmagentics --account <you> --force`. Before `env-push` or `gcp.py keycloak`, check with Michael: those replace the live secrets for everyone.

## One-time setup

1. **Repository.** Clone it, install [uv](https://docs.astral.sh/uv/getting-started/installation/), run `uv sync`, then load the data: `uv run python src/pharmagentics/data/load_duckdb.py`.
2. **Tools.** Install [Docker Desktop](https://www.docker.com/products/docker-desktop/) and the [gcloud CLI](https://cloud.google.com/sdk/docs/install).
3. **Google access.** Send Michael the Google account you want to use (Columbia or Gmail). He grants it with `deploy/gcp.py team`. Then run `gcloud auth login` and sign in with that account.
4. **Shared settings.** Pull the team's `deploy/.env.uat` (sign-in passwords, worker token, secrets):

   ```powershell
   uv run python deploy/gcp.py env-pull --project pharmagentics --account <your Google account>
   ```

After that, every command in this guide works with `--account <your Google account>`.

## Use the app

1. Sign in as `uat-briefing-analyst`, choose a territory and a week, pick an engine, and generate.
   - **Scripted:** instant. The fixed order of checks runs with the manager off.
   - **Agent team:** the manager, Data Forensics and the Driver Investigator run on a teammate's GPU machine if one is hosting (see below), or else on the cloud CPU host, which starts by itself. Experimental; you can type your own question.
2. **Triage review.** Code proposes the stories to investigate. On the agent engine, the manager's changes are shown and flagged. Keep, drop or reorder the stories, then approve.
3. **The brief.** Every underlined number is a claim: click it to see the query and record behind it. "How this brief was made" shows each stage and who did it: code, an agent or a person.
4. Send the brief for sign-off, or reject it. `uat-briefing-insights` signs it off, or returns it with a comment (you read it on the brief, rerun, and send again). Only signed-off briefs reach `uat-briefing-director` and `uat-briefing-marketer`.

## Who runs the agent team

The web app never runs a model. When someone picks **Agent team**, the request goes into a queue and a *worker* takes it. There are two kinds:

1. **A teammate's machine** (fast, free): anyone can run the worker next to Ollama on their own GPU (below). Any number can host at once; each takes one request at a time, and the app shows who is online. A teammate's machine always goes first.
2. **The cloud CPU host** (slow, always available): if the queue has work and nobody is hosting, the app starts a Cloud Run job (`pharmagentics-agent`) that runs the same qwen3 model on CPU inside our own project. It works through the queue and shuts itself down when idle. Measured on Cloud Run (8 CPU cores, no GPU): about a minute and a half to start, under a minute for the triage plan, and about 14 minutes for a full brief. Your own GPU does the same brief in about a minute and a half. It has a monthly budget set to stay inside Google Cloud's free tier; when the budget is used up, the UI says so and requests wait for a teammate's machine. No prompt leaves the project.

So nobody has to keep a PC on for the app to work; hosting just makes it faster.

## Host the agent team on your machine

1. Install [Ollama](https://ollama.com/download) and pull the model: `ollama pull qwen3:4b-instruct-2507-q4_K_M`. A GPU with 6 GB or more is best; a CPU works, but slowly.
2. Load the data (setup step 1). Your data version must match the app's. It does as long as both come from the same `data/agent_visible/` release.
3. Start the worker and leave it running:

   ```powershell
   uv run python agents/brand-briefing/run_worker.py --app https://pharmagentics-app-18389319270.us-central1.run.app
   ```

   It shows in the app under your computer's name (`--name` changes it). Stop it with Ctrl+C.

Your machine only calls out to the app. Nothing on it becomes reachable from the internet, and Ollama stays on localhost. Don't run evals while you host: one GPU runs one model at a time.

## Run everything on your laptop

```powershell
uv run python deploy/make_env.py        # only if you did not env-pull; makes local secrets
docker compose up --build               # Keycloak on :8081, app on :8080
uv run python agents/brand-briefing/run_worker.py --app http://localhost:8080   # optional: local agent host
```

Open http://localhost:8080. Without Keycloak, `docker run --rm -p 8080:8080 -e PHARMAGENTICS_AUTH=dev pharmagentics:uat` gives you a page of stand-in accounts, one per role.

## Deploy, check and roll back

The step-by-step checklist, and what each kind of change needs, is [`docs/guides/release.md`](../guides/release.md). Start with `live`: it says what on the site is behind `main` and what to run.

```powershell
uv run python deploy/gcp.py live     --project pharmagentics --account <you>   # what is behind main, and the commands (read-only)
uv run python deploy/gcp.py status   --project pharmagentics --account <you>   # URLs and live revisions
uv run python deploy/gcp.py app      --project pharmagentics --account <you>   # build and deploy the app
uv run python deploy/gcp.py rollback --project pharmagentics --account <you>   # previous app revision, no rebuild
uv run python deploy/gcp.py keycloak --project pharmagentics --account <you>   # only after a realm or password change
uv run python deploy/gcp.py agent    --project pharmagentics --account <you>   # the cloud CPU agent host (agent code, prompts or data changed)
```

The agent host is a separate image from the app: it carries the agent code, the model and the same data release. After changing `agents/brand-briefing/briefing_agent/` or the data release, run `agent` as well as `app`. The app refuses a brief from a host on another data version, so a stale host shows up as a failed job, never a wrong number.

Once the GitHub repository variables are set, a merge to `main` deploys the app automatically, but only after CI passes (tests, golden set, image content check). Keycloak never deploys from CI.

**Add a UAT participant:** add a user with one realm role to `deploy/keycloak/realm-pharmagentics.json`, with `"value": "${UAT_PASSWORD_<NAME>}"`. Add `UAT_PASSWORD_<NAME>=...` to your `deploy/.env.uat`, then run `env-push` followed by `keycloak`. `keycloak` refuses to deploy if your `.env.uat` differs from the shared copy. Run `env-pull` first if someone else changed it.

## Rules

- **Ground truth never enters the repo, the image or the app.** The answer key and held-out parameters stay in the private store (`AGENTS.md`, hard rules). Agent code never reads `eval/`.
- **Every number is a claim filled by code.** The app refuses an agent brief with a number that has no claim behind it.
- **Don't create cloud resources by hand.** Use `deploy/gcp.py`. Everything is sized for the free tiers, with a $1 budget alert and a monthly cap on the cloud agent host. Your access covers deploys, rollbacks, logs and secrets, but not billing or granting access.
- **Access:** teammates get the deployer role set from the project owner (`gcp.py team --member`). Mentors and other readers get read-only access (`gcp.py team --viewer`): the project Viewer role, with no secret values, deploys or billing.
- Say "competitive intelligence", never "surveillance". "New patients" means NBRx only. No output names a rep.

## Forecast lane

The Forecast section in the app is a placeholder for Alvin and Sienna. To wire in the lane:
- Add routes in `src/pharmagentics/api/forecast.py`, following the Briefing routes in `app.py`.
- Replace `ForecastWorkspace` in `frontend/figma-make/src/App.tsx`.
- Set `lanes.forecast.available` to true in `src/pharmagentics/api/roles.json`.

The roles CA (analyst view) and BM (leadership view) already exist.

## Feedback: the session rating and the questionnaire

Every signed-in user, in every role, can give two kinds of feedback (spec: `specs/core-008-uat-feedback/`):

- **Rate the session.** The button in the page header (a face, "Rate this session") takes one click: Good, Fine or Bad, with an optional note. If you sign out without rating, the app asks once and lets you skip. A session is one sign-in, and the last rating counts.
- **The platform questionnaire.** In the account menu ("Platform questionnaire", about five minutes), or from the banner that invites you until you answer or dismiss it. It has the ten System Usability Scale statements, a few questions on trusting what PharmAgentics says, a recommend score and three written questions. Everything is optional, and you can reopen it to change your answers. Please do not write names or personal details in the text answers.

Answers are stored under an anonymous participant ID (the same one as the other UAT events), never your name or email. Nobody can read other people's answers in the app. To read everything, any teammate with access to the project runs:

```powershell
uv run python deploy/gcp.py feedback --project pharmagentics --account <you>      # the cloud copy: downloads, then prints the report
uv run python deploy/feedback_report.py --out local/feedback-report.md --csv local/feedback-csv   # a local run
```

The report shows sessions rated good, fine and bad by persona with the notes, the System Usability Scale score (68 is the commonly cited average), each question's mean, the net promoter score and the written answers. Do not post it publicly: written answers are stored as typed.

To change a question, edit `src/pharmagentics/api/questionnaire.json` and raise its `version`. The tests reject a malformed edit.

## Data version mismatch

The data version is a hash of the exact bytes of `data/agent_visible/*.csv`, line endings included. `.gitattributes` makes git check those files out with LF on every OS, so everyone computes the same version. If you cloned before that change on Windows, your CSVs may still have CRLF endings, and your worker's briefs are refused. Fix it once:

```powershell
Remove-Item data/agent_visible/*.csv          # they are tracked: nothing is lost
git checkout -- data/agent_visible            # restores them from git with LF endings
uv run python src/pharmagentics/data/load_duckdb.py
```

`git ls-files --eol data/agent_visible/*.csv` should show `w/lf` for every file. Mac and Linux checkouts are already right.

## When something is off

| You see | Do |
| :- | :- |
| "No host online" on Agent team | Nobody is hosting and the cloud host is off or out of budget this month; start a worker on your machine (above) |
| An agent request sits at "Starting the cloud CPU host" | A cold start takes about a minute; after that it is slow (CPU). If it never starts, check `gcp.py status` and the job's logs; the app shows the reason under the engine card |
| An agent job fails with "did not pass the traceability check" | The agent stated a number with no claim; the app refused it as designed. Run it again or use Scripted |
| "Ran on data version X, not this app's Y" | Your local data differs from the app's. Reload it from the same release, and see "Data version mismatch" below |
| `keycloak` says your `.env.uat` differs | `env-pull` (take the team's) or `env-push` (if your change should become the team's) |
| `401` from the worker | Your worker token is stale: `env-pull` |
| UAT passwords a teammate shared do not work on the hosted app | Their `make_env.py` made new local passwords; only the shared copy is live. Everyone `env-pull`s and signs in with those. A new password goes live only after `env-push` and then `keycloak` |
