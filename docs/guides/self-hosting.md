# Host it yourself

How to run your own copy of PharmAgentics: on your laptop, or on the internet in your own Google Cloud project. It is
written for someone outside the team. Teammates deploying to our project use [`../team/TEAM.md`](../team/TEAM.md) and
[`release.md`](release.md).

The cloud steps are the ones we used to create our own project. We have not rerun them from scratch on a second
project, so tell us if a step fails.

## What you get

Two containers:

- **The app**: the web UI and the API in one image, with the synthetic data inside it.
- **Keycloak**: the sign-in service, with seven demo logins (one per role and one tester).

The app keeps briefings, sign-offs and feedback as small JSON files, in a Docker volume locally and in a Cloud
Storage bucket in the cloud. There is no database server to run.

## On your laptop

You need [Git](https://git-scm.com/downloads), [uv](https://docs.astral.sh/uv/getting-started/installation/) and
[Docker Desktop](https://www.docker.com/products/docker-desktop/).

```bash
git clone https://github.com/mwc2150/PharmAgentics.git
cd PharmAgentics
uv sync
uv run python deploy/make_env.py     # once: writes deploy/.env.uat and prints the logins
docker compose up --build            # sign-in service on :8081, app on :8080
```

Open http://localhost:8080. `make_env.py` writes random service secrets and copies the demo passwords from
[`deploy/demo-credentials.env`](../../deploy/demo-credentials.env). `deploy/.env.uat` is git-ignored: keep it that
way.

To skip the sign-in service, build the image and start it with stand-in accounts, one per role:

```bash
docker build -t pharmagentics:uat .
docker run --rm -p 8080:8080 -e PHARMAGENTICS_AUTH=dev pharmagentics:uat
```

### Engines and models

Each lane has a Scripted engine, which is code only, and an Agent engine, which needs a language model. With no
model set up, use Scripted: everything else in the app works the same.

| To get | Do |
| :- | :- |
| The agent engines on Claude Haiku 5.5 | Put `ANTHROPIC_API_KEY=...` in a file named `.env` in the repository root and restart the stack. An agent briefing costs about one cent |
| The Forecast agent on a local model | Install [Ollama](https://ollama.com/download), run `ollama pull qwen3:4b-instruct-2507-q4_K_M` and restart the stack. The app finds Ollama on your machine |
| The Briefing agent team on a local model | Start a worker beside Ollama: `uv run python agents/brand-briefing/run_worker.py --app http://localhost:8080`. A 6 GB GPU is enough |

Before you use an Anthropic key, set a monthly spend limit on it in the Anthropic Console (Settings, then Limits).
The app has no spend cap of its own, and anyone who can sign in can start an agent briefing.

## On Google Cloud

Everything is sized for the free tiers: both services scale to zero, and the setup adds a $1 budget alert. You need:

- a Google Cloud billing account that is open (the free tiers still need one)
- the [gcloud CLI](https://cloud.google.com/sdk/docs/install), signed in with `gcloud auth login`
- Docker Desktop running, because the images are built on your machine
- `deploy/.env.uat` from the laptop steps above

1. **Change the demo passwords.** The seven passwords in `deploy/demo-credentials.env` are public in our repository.
   Edit them in your copy, then run `uv run python deploy/make_env.py` again so your `.env.uat` has the new ones.

2. **Create the project and deploy.** Pick a new project ID. Every command takes `--project`, so your default gcloud
   project is never changed.

   ```bash
   uv run python deploy/gcp.py setup    --project <your-project-id> --billing <BILLING_ACCOUNT_ID> --github-repo <you>/<your-fork>
   uv run python deploy/gcp.py keycloak --project <your-project-id>
   uv run python deploy/gcp.py app      --project <your-project-id>
   uv run python deploy/gcp.py status   --project <your-project-id>
   ```

   `setup` creates the project, an image registry, a storage bucket, the secrets and three service accounts.
   `keycloak` and `app` build and deploy the two services. `status` prints the app's address.

3. **Optional: the agent engines on Claude Haiku.** Store your key, then deploy the app again. The key is never
   printed and only the app can read it.

   ```bash
   uv run python deploy/gcp.py anthropic-key --project <your-project-id>
   uv run python deploy/gcp.py app           --project <your-project-id>
   ```

   With a key the app keeps its CPU on between requests so the agent can work, and the instance is billed while it
   is up. It still scales to zero when idle.

4. **Optional: deploy on every merge.** `setup` prints four `gh variable set` lines. Run them in your fork, and a
   push to `main` deploys the app after the tests pass
   ([`.github/workflows/deploy-uat.yml`](../../.github/workflows/deploy-uat.yml)). The sign-in service is never
   deployed from CI: run `gcp.py keycloak` by hand after you change a login or the sign-in pages.

To go back one version: `uv run python deploy/gcp.py rollback --project <your-project-id>`.

## Good to know

- **The Evaluation page shows our scores.** The image carries the scores file committed in
  `src/pharmagentics/api/telemetry.json`. After your own `eval run`, `uv run python deploy/gcp.py telemetry --project
  <your-project-id>` uploads yours.
- **The image holds no evaluation data.** `.dockerignore` is an allow-list, and the deploy checks that `eval/`,
  `SoT/` and `.env` files are absent before it pushes.
- **Windows line endings.** The app pins a data version from the exact bytes of `data/agent_visible/*.csv`. Git
  checks them out with LF endings on every system; do not convert them.
- **More detail.** [`deploy/README.md`](../../deploy/README.md) covers the roles, the cloud CPU agent host, costs and
  every `gcp.py` command.
