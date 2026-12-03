"""Google Cloud deployment for UAT (core-007 US4, US5). Free-tier resources only.

Every gcloud call passes --project, so the global gcloud config is never changed.

  uv run python deploy/gcp.py setup    --project ID --billing ACCOUNT_ID   # once
  uv run python deploy/gcp.py keycloak --project ID                        # realm or Keycloak change
  uv run python deploy/gcp.py app      --project ID                        # manual app deploy (CI does this on main)
  uv run python deploy/gcp.py agent    --project ID                        # the cloud CPU agent host (a Cloud Run job)
  uv run python deploy/gcp.py feedback --project ID                        # download UAT feedback, print the report, write feedback/class-demo-feedback.xlsx
  uv run python deploy/gcp.py telemetry --project ID [--store DB ...]     # golden-set scores from local MLflow -> the app
  uv run python deploy/gcp.py uat      --project ID                        # live use from the bucket -> local MLflow
  uv run python deploy/gcp.py mirror   --project ID                        # the live site's saved state -> local/state-live (read-only)
  uv run python deploy/gcp.py status   --project ID
  uv run python deploy/gcp.py live     --project ID                        # what on the live site is behind main, and what to run (read-only)
  uv run python deploy/gcp.py rollback --project ID [--service app|keycloak]
  uv run python deploy/gcp.py team     --project ID [--member EMAIL ...] [--viewer EMAIL ...] [--remove EMAIL ...]   # owner only
  uv run python deploy/gcp.py env-pull --project ID [--force]               # shared deploy/.env.uat -> local
  uv run python deploy/gcp.py env-push --project ID                         # local deploy/.env.uat -> shared
  uv run python deploy/gcp.py anthropic-key --project ID                    # .env's ANTHROPIC_API_KEY -> app secret (FR-032)

What it creates (us-central1): an Artifact Registry repo that keeps 2 images per name; a
Cloud Storage bucket for approvals and UAT events; five secrets (session secret, OIDC client
secret, rendered realm, worker token, the team's shared .env.uat); three service accounts (app runtime, Keycloak runtime, GitHub
deployer); Workload Identity Federation for GitHub Actions on main; two Cloud Run services
scaled to zero; a $1 budget alert. Secrets come from deploy/.env.uat (deploy/make_env.py).

Team operation (FR-029, FR-030): `team` gives each teammate's Google account a deployer role set
(deploy, roll back, status, logs, the shared env file; no billing, no granting access), and the
whole deploy/.env.uat is kept in Secret Manager as pa-env-uat so teammates can pull it.
Teammates pass --account with their own Google account, or omit it to use their active one.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ENV_FILE = HERE / ".env.uat"
REALM = HERE / "keycloak" / "realm-pharmagentics.json"
REPO = "pharmagentics"
APP, KC = "pharmagentics-app", "pharmagentics-keycloak"
SA = {"app": "pa-app", "kc": "pa-keycloak", "deployer": "pa-deployer", "agent": "pa-agent"}
SECRETS = {"session": "pa-session-secret", "client": "pa-oidc-client-secret", "realm": "pa-keycloak-realm",
           "worker": "pa-worker-token", "anthropic": "pa-anthropic-key"}
AGENT_MODEL = "anthropic:claude-haiku-5-5"  # the app's built-in agent worker (core-007 FR-032)
# The Forecast lane's language model on the hosted app. "rules" is code only: the site has no Ollama for the team's
# local Qwen 3 4B, and Alvin and Sienna keep the hosted lane code-only until the designs are set (2026-12-03). To
# switch, name a model here (e.g. AGENT_MODEL) and run `gcp.py app`; CI deploys keep whatever this last set.
FORECAST_MODEL = "rules"
APIS = ["run.googleapis.com", "artifactregistry.googleapis.com", "secretmanager.googleapis.com",
        "iam.googleapis.com", "iamcredentials.googleapis.com", "sts.googleapis.com",
        "cloudresourcemanager.googleapis.com", "billingbudgets.googleapis.com", "storage.googleapis.com"]
AGENT_JOB = "pharmagentics-agent"  # the cloud CPU agent host (core-007 FR-031)
ENV_SECRET = "pa-env-uat"  # the whole deploy/.env.uat, shared with the team (FR-030)
# FR-029: what a teammate needs for keycloak, app, rollback, status, logs and env-pull/env-push.
# Not included: billing, budgets, project deletion, or setting the project's IAM policy (granting access).
TEAM_PROJECT_ROLES = ("roles/viewer", "roles/run.admin", "roles/artifactregistry.writer",
                      "roles/secretmanager.secretVersionManager", "roles/secretmanager.secretAccessor")
GCLOUD = shutil.which("gcloud") or "gcloud"


class Ctx:
    def __init__(self, project: str, region: str):
        self.project, self.region = project, region

    def gc(self, *args: str, input: str | None = None, check: bool = True, quiet_fail: bool = False) -> str:
        cmd = [GCLOUD, *args, f"--project={self.project}", "--quiet"]
        if not quiet_fail:
            print("  $ gcloud " + " ".join(a if len(a) < 90 else a[:87] + "..." for a in args))
        r = subprocess.run(cmd, input=input, capture_output=True, text=True)
        if check and r.returncode != 0:
            sys.exit(f"gcloud failed ({r.returncode}): {' '.join(args[:4])}\n{r.stderr.strip()}")
        return r.stdout.strip() if r.returncode == 0 else ""

    def ok(self, *args: str) -> bool:
        return subprocess.run([GCLOUD, *args, f"--project={self.project}", "--quiet"], capture_output=True).returncode == 0

    @property
    def number(self) -> str:
        return self.gc("projects", "describe", self.project, "--format=value(projectNumber)", quiet_fail=True)

    def url(self, service: str) -> str:
        return f"https://{service}-{self.number}.{self.region}.run.app"  # Cloud Run's deterministic URL

    def sa(self, key: str) -> str:
        return f"{SA[key]}@{self.project}.iam.gserviceaccount.com"

    @property
    def registry(self) -> str:
        return f"{self.region}-docker.pkg.dev/{self.project}/{REPO}"

    @property
    def bucket(self) -> str:
        return f"{self.project}-uat-state"


def read_env() -> dict[str, str]:
    if not ENV_FILE.is_file():
        sys.exit(f"{ENV_FILE} is missing. Run: uv run python deploy/make_env.py")
    env = {}
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def render_realm(env: dict[str, str], app_url: str) -> str:
    values = {**env, "PHARMAGENTICS_APP_URL": app_url}
    missing = sorted(set(re.findall(r"\$\{([A-Z0-9_]+)\}", REALM.read_text(encoding="utf-8"))) - set(values))
    if missing:
        sys.exit(f"No value in {ENV_FILE.name} for: {', '.join(missing)}")
    text = re.sub(r"\$\{([A-Z0-9_]+)\}", lambda m: values[m.group(1)], REALM.read_text(encoding="utf-8"))
    json.loads(text)
    return text


def _norm(text: str) -> str:
    """Compare settings files by their lines only: no trailing spaces, no blank lines. (gcloud on Windows hands a
    secret back with doubled line endings, which read as a blank line after every line.)"""
    return "\n".join(line.rstrip() for line in text.splitlines() if line.strip())


def shared_env(c: Ctx) -> str | None:
    """The team's copy of deploy/.env.uat in Secret Manager, or None if it was never pushed."""
    if not c.ok("secrets", "describe", ENV_SECRET):
        return None
    return c.gc("secrets", "versions", "access", "latest", f"--secret={ENV_SECRET}", quiet_fail=True)


def put_secret(c: Ctx, name: str, value: str, prune: bool = True) -> str:
    """Add a version and return its number. With `prune`, destroy older ones, so at most one version per secret is
    active (free tier: 6). A service that mounts the secret deploys with `prune=False`, pinned to the new version,
    and prunes after: destroying the version its running revision uses failed the Keycloak deploy (2026-11-23)."""
    if not c.ok("secrets", "describe", name):
        c.gc("secrets", "create", name, "--replication-policy=automatic")
    c.gc("secrets", "versions", "add", name, "--data-file=-", input=value)
    versions = c.gc("secrets", "versions", "list", name, "--filter=state=enabled", "--format=value(name)").split()
    newest = max((v.rsplit("/", 1)[-1] for v in versions), key=int, default="latest")
    if prune:
        prune_secret(c, name)
    return newest


def prune_secret(c: Ctx, name: str) -> None:
    """Destroy every enabled version of a secret except the newest."""
    versions = c.gc("secrets", "versions", "list", name, "--filter=state=enabled", "--format=value(name)").split()
    for v in sorted(versions, key=lambda x: int(x.rsplit("/", 1)[-1]))[:-1]:
        c.gc("secrets", "versions", "destroy", v.rsplit("/", 1)[-1], f"--secret={name}")


def docker(*args: str) -> None:
    print("  $ docker " + " ".join(args))
    if subprocess.run(["docker", *args]).returncode != 0:
        sys.exit("docker failed")


def git_sha() -> str:
    return subprocess.run(["git", "rev-parse", "--short=12", "HEAD"], capture_output=True, text=True, cwd=ROOT).stdout.strip() or "manual"


# ---- commands -------------------------------------------------------------------------------

def setup(c: Ctx, billing: str | None, github_repo: str) -> None:
    if not c.ok("projects", "describe", c.project):
        print(f"Creating project {c.project}")
        subprocess.run([GCLOUD, "projects", "create", c.project, "--name=PharmAgentics UAT", "--quiet"], check=True)
    info = c.gc("billing", "projects", "describe", c.project, "--format=value(billingEnabled,billingAccountName)",
                quiet_fail=True).split()
    if billing:
        c.gc("billing", "projects", "link", c.project, f"--billing-account={billing}")
    elif info and info[0].lower() == "true":
        billing = info[1].rsplit("/", 1)[-1]
        print(f"  billing already linked: {billing}")
    else:
        sys.exit(f"{c.project} has no open billing account linked. Link one in the console or pass --billing.")
    c.gc("services", "enable", *APIS)
    pn = c.number

    if not c.ok("artifacts", "repositories", "describe", REPO, f"--location={c.region}"):
        c.gc("artifacts", "repositories", "create", REPO, "--repository-format=docker", f"--location={c.region}")
    policy = HERE / "gcp-cleanup-policy.json"
    c.gc("artifacts", "repositories", "set-cleanup-policies", REPO, f"--location={c.region}", f"--policy={policy}", "--no-dry-run")

    if not c.ok("storage", "buckets", "describe", f"gs://{c.bucket}"):
        c.gc("storage", "buckets", "create", f"gs://{c.bucket}", f"--location={c.region}",
             "--default-storage-class=STANDARD", "--uniform-bucket-level-access", "--public-access-prevention")

    for key, title in (("app", "PharmAgentics app runtime"), ("kc", "PharmAgentics Keycloak runtime"),
                       ("deployer", "GitHub Actions deployer (main only)")):
        if not c.ok("iam", "service-accounts", "describe", c.sa(key)):
            c.gc("iam", "service-accounts", "create", SA[key], f"--display-name={title}")

    env = read_env()
    put_secret(c, SECRETS["session"], env["PHARMAGENTICS_SESSION_SECRET"])
    put_secret(c, SECRETS["client"], env["PHARMAGENTICS_OIDC_CLIENT_SECRET"])
    put_secret(c, SECRETS["realm"], render_realm(env, c.url(APP)), prune=False)  # Keycloak runs pinned to an older version; `keycloak` prunes
    put_secret(c, SECRETS["worker"], env["PHARMAGENTICS_WORKER_TOKEN"])
    put_secret(c, ENV_SECRET, ENV_FILE.read_text(encoding="utf-8"))  # FR-030; no service account reads it
    for key, secret in (("app", "session"), ("app", "client"), ("kc", "realm"), ("app", "worker")):
        c.gc("secrets", "add-iam-policy-binding", SECRETS[secret], f"--member=serviceAccount:{c.sa(key)}",
             "--role=roles/secretmanager.secretAccessor")
    c.gc("storage", "buckets", "add-iam-policy-binding", f"gs://{c.bucket}",
         f"--member=serviceAccount:{c.sa('app')}", "--role=roles/storage.objectUser")

    # GitHub Actions on main deploys the app: Workload Identity Federation, no stored key (FR-024).
    for role in ("roles/run.developer", "roles/artifactregistry.writer"):
        c.gc("projects", "add-iam-policy-binding", c.project, f"--member=serviceAccount:{c.sa('deployer')}",
             f"--role={role}", "--condition=None")
    c.gc("iam", "service-accounts", "add-iam-policy-binding", c.sa("app"),
         f"--member=serviceAccount:{c.sa('deployer')}", "--role=roles/iam.serviceAccountUser")
    if not c.ok("iam", "workload-identity-pools", "describe", "github", "--location=global"):
        c.gc("iam", "workload-identity-pools", "create", "github", "--location=global", "--display-name=GitHub Actions")
    if not c.ok("iam", "workload-identity-pools", "providers", "describe", "github-oidc",
                "--workload-identity-pool=github", "--location=global"):
        c.gc("iam", "workload-identity-pools", "providers", "create-oidc", "github-oidc", "--location=global",
             "--workload-identity-pool=github", "--issuer-uri=https://token.actions.githubusercontent.com",
             "--attribute-mapping=google.subject=assertion.sub,attribute.repository=assertion.repository,attribute.ref=assertion.ref",
             f"--attribute-condition=assertion.repository=='{github_repo}' && assertion.ref=='refs/heads/main'")
    c.gc("iam", "service-accounts", "add-iam-policy-binding", c.sa("deployer"), "--role=roles/iam.workloadIdentityUser",
         f"--member=principalSet://iam.googleapis.com/projects/{pn}/locations/global/workloadIdentityPools/github/attribute.repository/{github_repo}")

    # --billing-project: bill the Budgets API call to this project, not the gcloud default project.
    bp = f"--billing-project={c.project}"
    budgets = subprocess.run([GCLOUD, "billing", "budgets", "list", f"--billing-account={billing}", bp,
                              "--format=value(displayName)"], capture_output=True, text=True).stdout.split("\n")
    if f"{c.project} UAT" not in budgets:
        print("  $ gcloud billing budgets create ...")
        r = subprocess.run([GCLOUD, "billing", "budgets", "create", f"--billing-account={billing}", bp,
                            f"--display-name={c.project} UAT", "--budget-amount=1USD", f"--filter-projects=projects/{c.project}",
                            "--threshold-rule=percent=0.01", "--threshold-rule=percent=0.5", "--threshold-rule=percent=1.0",
                            "--quiet"], capture_output=True, text=True)
        if r.returncode != 0:
            first = (r.stderr.strip().splitlines() or ["no error text"])[0]
            print(f"  WARNING: budget alert not created ({first}). It needs Billing Account Administrator or "
                  f"Costs Manager on {billing}; or create it in the console: Billing > Budgets & alerts.")

    print("\nSetup done. Next: deploy/gcp.py keycloak, then deploy/gcp.py app.")
    print("For automatic deploys from main, set these GitHub repository variables:")
    for k, v in github_vars(c).items():
        print(f"  gh variable set {k} --body '{v}'")


def github_vars(c: Ctx) -> dict[str, str]:
    return {"GCP_PROJECT": c.project, "GCP_REGION": c.region, "GCP_DEPLOYER_SA": c.sa("deployer"),
            "GCP_WIF_PROVIDER": f"projects/{c.number}/locations/global/workloadIdentityPools/github/providers/github-oidc"}


def keycloak(c: Ctx) -> None:
    env = read_env()
    shared = shared_env(c)
    if shared is None:
        print(f"  NOTE: no shared copy of {ENV_FILE.name} yet; run env-push so teammates can deploy too.")
    elif _norm(shared) != _norm(ENV_FILE.read_text(encoding="utf-8")):
        sys.exit(f"Your {ENV_FILE.name} differs from the team's shared copy (FR-030). Run env-pull to take "
                 "the shared one, or env-push if your change (e.g. a new UAT password) should become it.")
    image = f"{c.registry}/keycloak:{git_sha()}"
    c.gc("auth", "configure-docker", f"{c.region}-docker.pkg.dev", quiet_fail=True)
    docker("build", "-t", image, str(HERE / "keycloak"))
    docker("push", image)
    version = put_secret(c, SECRETS["realm"], render_realm(env, c.url(APP)), prune=False)
    c.gc("run", "deploy", KC, f"--image={image}", f"--region={c.region}", f"--service-account={c.sa('kc')}",
         "--allow-unauthenticated", "--port=8080", "--cpu=1", "--memory=1Gi", "--min-instances=0",
         "--max-instances=1",  # one instance: Keycloak keeps sessions in memory (no database)
         "--cpu-boost", "--timeout=300", "--concurrency=40",
         f"--set-env-vars=KC_HOSTNAME={c.url(KC)}",
         f"--set-secrets=/opt/keycloak/data/import/realm-pharmagentics.json={SECRETS['realm']}:{version}")
    prune_secret(c, SECRETS["realm"])  # only once the new revision serves
    print(f"\nKeycloak: {c.url(KC)}  (realm pharmagentics; restart to reload accounts)")


def feedback(c: Ctx) -> None:
    """Download the app's feedback documents (session ratings and the questionnaire) from the state bucket and
    print the report (core-008). Read-only: it needs access to the bucket, which every deployer and the mentor have."""
    dest = ROOT / "local" / "feedback-export"
    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True)
    c.gc("storage", "cp", "--recursive", f"gs://{c.bucket}/feedback", str(dest), check=False)
    if not (dest / "feedback").is_dir():
        print("No feedback has been submitted yet (or the bucket cannot be read with this account).")
        return
    spec = importlib.util.spec_from_file_location("feedback_report", HERE / "feedback_report.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out, csv_dir = ROOT / "local" / "feedback-report.md", ROOT / "local" / "feedback-csv"
    xlsx = ROOT / "feedback" / "class-demo-feedback.xlsx"
    mod.main(["--state-dir", str(dest), "--out", str(out), "--csv", str(csv_dir), "--xlsx", str(xlsx)])
    print(out.read_text(encoding="utf-8"))
    print(f"\nWorkbook: {xlsx}\nSkim its free-text answers before you commit it: the repository is public (feedback/README.md).")


def telemetry(c: Ctx, stores: list[str] | None = None) -> None:
    """Export the golden-set scores and upload them; the app reads them within 5 minutes. `stores` are MLflow stores to
    read (worktrees keep their own); without any, the local eval/mlflow/mlflow.db."""
    if not stores and not (ROOT / "eval" / "mlflow" / "mlflow.db").is_file():
        print("No local MLflow store (eval/mlflow/mlflow.db): the app keeps its current scores.")
        return
    out = ROOT / "local" / "telemetry-eval.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    if stores:
        subprocess.run([sys.executable, "-c", "import sys; from pathlib import Path; from eval.harness.telemetry_export import export; "
                        "export(Path(sys.argv[1]), stores=[Path(s) for s in sys.argv[2:]])", str(out), *stores], cwd=ROOT, check=True)
    else:
        subprocess.run([sys.executable, "-m", "eval.harness.telemetry_export", str(out)], cwd=ROOT, check=True)
    c.gc("storage", "cp", str(out), f"gs://{c.bucket}/telemetry/eval.json", "--content-type=application/json")


def uat(c: Ctx) -> None:
    """Download the app's events, agent jobs and feedback, and log their aggregates to local MLflow (pharmagentics-uat)."""
    dest = ROOT / "local" / "uat-export"
    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True)
    for folder in ("events", "jobs", "feedback"):
        c.gc("storage", "cp", "--recursive", f"gs://{c.bucket}/{folder}", str(dest), check=False)
    subprocess.run([sys.executable, "-m", "eval", "import-uat", "--state-dir", str(dest)], cwd=ROOT, check=True)


DEV_LOGIN = {"briefing-analyst": "dev-analyst", "briefing-insights": "dev-insights", "briefing-director": "dev-director",
             "briefing-marketer": "dev-marketer", "forecast-analyst": "dev-forecast-analyst", "forecast-manager": "dev-forecast-manager"}


def mirror(c: Ctx) -> Path:
    """Copy the live app's saved state (briefs, Forecast runs and reports, threads, feedback, events, jobs, scores) into
    local/state-live, one way: the bucket is only read. Run the local app with PHARMAGENTICS_AUTH=dev and
    PHARMAGENTICS_STATE_DIR=local/state-live to see what the live site shows. Rerun for fresh data; it replaces the folder."""
    dest = ROOT / "local" / "state-live"
    shutil.rmtree(dest, ignore_errors=True)
    dest.mkdir(parents=True)
    c.gc("storage", "rsync", "--recursive", f"gs://{c.bucket}", str(dest))
    moved = remap_owners(dest)
    print(f"{dest}: {sum(1 for _ in dest.rglob('*.json'))} documents, {moved} live owners moved to dev logins.")
    return dest


def remap_owners(folder: Path) -> int:
    """Hand each live owner's records to the dev login of the same role, since "Your briefings", "Your reports" and Recents
    list a login's own records by pseudonym and a dev login hashes differently from a Keycloak user. The test login
    (events marked `test`) goes to dev-tester; an owner with no event goes by what it made."""
    sys.path.insert(0, str(ROOT / "src"))
    from pharmagentics.api.rbac import pseudonym

    roles: dict[str, dict[str, int]] = {}
    tester: set[str] = set()
    for f in (folder / "events").rglob("*.json"):
        e = json.loads(f.read_text(encoding="utf-8"))
        if user := e.get("user"):
            if e.get("test"):
                tester.add(user)
            roles.setdefault(user, {}).setdefault(e.get("role"), 0)
            roles[user][e.get("role")] += 1

    def login(user: str, made_in: str) -> str:
        if user in tester:
            return "dev-tester"
        if user in roles and (role := max(roles[user], key=roles[user].get)) in DEV_LOGIN:
            return DEV_LOGIN[role]
        return "dev-forecast-analyst" if made_in.startswith("forecast") else "dev-analyst"

    def is_owner(v: object) -> bool:
        return isinstance(v, str) and len(v) == 14 and v.startswith("u-")

    docs = {f: json.loads(f.read_text(encoding="utf-8")) for f in folder.rglob("*.json")}
    found: dict[str, str] = {}
    def collect(x: object, made_in: str) -> None:
        if isinstance(x, dict):
            for v in x.values():
                collect(v, made_in)
        elif isinstance(x, list):
            for v in x:
                collect(v, made_in)
        elif is_owner(x) and x not in found:
            found[x] = login(x, made_in)
    for f, d in sorted(docs.items(), key=lambda kv: kv[0].relative_to(folder).parts[0] != "events"):
        collect(d, f.relative_to(folder).parts[0])
    new = {u: pseudonym(name) for u, name in found.items()}

    def swap(x: object) -> object:
        if isinstance(x, dict):
            return {k: swap(v) for k, v in x.items()}
        if isinstance(x, list):
            return [swap(v) for v in x]
        return new.get(x, x) if is_owner(x) else x
    for f, d in docs.items():
        f.write_text(json.dumps(swap(d), indent=1, default=str), encoding="utf-8")
    return len(new)


def cloud_env(c: Ctx) -> list[str]:
    """Environment that tells the app how to start the cloud agent host; empty until that job exists."""
    if not c.ok("run", "jobs", "describe", AGENT_JOB, f"--region={c.region}"):
        return []
    out = [f"PHARMAGENTICS_CLOUD_AGENT_JOB={AGENT_JOB}", f"PHARMAGENTICS_GCP_PROJECT={c.project}",
           f"PHARMAGENTICS_CLOUD_AGENT_REGION={c.region}"]
    eta = (read_env() if ENV_FILE.is_file() else {}).get("PHARMAGENTICS_CLOUD_ETA_MINUTES")
    return out + ([f"PHARMAGENTICS_CLOUD_ETA_MINUTES={eta}"] if eta else [])


def agent(c: Ctx, image: str | None = None) -> None:
    """Build and deploy the cloud agent host: Ollama (CPU) with the model, plus the worker, as a Cloud Run job.
    The app starts it on demand (cloud.py); it exits when idle, so it bills only while it works."""
    read_env()
    if not c.ok("iam", "service-accounts", "describe", c.sa("agent")):
        c.gc("iam", "service-accounts", "create", SA["agent"], "--display-name=PharmAgentics cloud agent host (job)")
    c.gc("secrets", "add-iam-policy-binding", SECRETS["worker"], f"--member=serviceAccount:{c.sa('agent')}",
         "--role=roles/secretmanager.secretAccessor")
    if image is None:
        image = f"{c.registry}/agent:{git_sha()}"
        c.gc("auth", "configure-docker", f"{c.region}-docker.pkg.dev", quiet_fail=True)
        docker("build", "-f", str(HERE / "agent" / "Dockerfile"), "-t", image, str(ROOT))
        content_check(image)
        docker("push", image)
    # 8 vCPUs and 8 GiB: the 4B model needs about 6 GiB. One task, no retries, one hour at most.
    c.gc("run", "jobs", "deploy", AGENT_JOB, f"--image={image}", f"--region={c.region}",
         f"--service-account={c.sa('agent')}", "--cpu=8", "--memory=8Gi", "--tasks=1", "--parallelism=1",
         "--max-retries=0", "--task-timeout=3600s",
         f"--set-env-vars=PHARMAGENTICS_APP_URL={c.url(APP)}",
         f"--set-secrets=PHARMAGENTICS_WORKER_TOKEN={SECRETS['worker']}:latest")
    # The app may start this job and nothing else; teammates who can deploy may deploy it.
    c.gc("run", "jobs", "add-iam-policy-binding", AGENT_JOB, f"--region={c.region}",
         f"--member=serviceAccount:{c.sa('app')}", "--role=roles/run.invoker")
    admins = c.gc("projects", "get-iam-policy", c.project, "--flatten=bindings[].members",
                  "--filter=bindings.role=roles/run.admin", "--format=value(bindings.members)", quiet_fail=True).split()
    for m in admins:
        if m.startswith("user:"):
            c.gc("iam", "service-accounts", "add-iam-policy-binding", c.sa("agent"), f"--member={m}",
                 "--role=roles/iam.serviceAccountUser")
    c.gc("run", "services", "update", APP, f"--region={c.region}", "--update-env-vars=" + ",".join(cloud_env(c)))
    print(f"\nCloud agent host: job {AGENT_JOB} (8 vCPU, 8 GiB, CPU only). The app starts it when an agent job "
          "waits and no teammate's machine is hosting.")


def app(c: Ctx, image: str | None = None) -> None:
    if image is None:
        image = f"{c.registry}/app:{git_sha()}"
        c.gc("auth", "configure-docker", f"{c.region}-docker.pkg.dev", quiet_fail=True)
        docker("build", "--build-arg", f"PHARMAGENTICS_VERSION={git_sha()}", "-t", image, str(ROOT))
        content_check(image)
        docker("push", image)
    # FR-032: with the Anthropic key in Secret Manager (gcp.py anthropic-key), the app runs the agent team itself.
    # Its worker thread works between requests, so the CPU must not be throttled outside them; that bills the
    # instance for as long as it is up (it still scales to zero when idle).
    builtin = c.ok("secrets", "describe", SECRETS["anthropic"])
    c.gc("run", "deploy", APP, f"--image={image}", f"--region={c.region}", f"--service-account={c.sa('app')}",
         "--allow-unauthenticated", "--port=8080", "--cpu=1", f"--memory={'1Gi' if builtin else '512Mi'}",
         "--min-instances=0", "--max-instances=1",  # the agent job queue's index lives in memory (core-007 FR-028)
         "--cpu-boost", "--timeout=120", "--concurrency=40",
         "--no-cpu-throttling" if builtin else "--cpu-throttling",
         "--set-env-vars=" + ",".join([
             "PHARMAGENTICS_AUTH=oidc", f"PHARMAGENTICS_OIDC_ISSUER={c.url(KC)}/realms/pharmagentics",
             "PHARMAGENTICS_OIDC_CLIENT_ID=pharmagentics-app", f"PHARMAGENTICS_STATE_BUCKET={c.bucket}",
             *([f"PHARMAGENTICS_AGENT_MODEL={AGENT_MODEL}"] if builtin else []), f"FORECAST_AGENT_MODEL={FORECAST_MODEL}",
             *cloud_env(c)]),
         f"--set-secrets=PHARMAGENTICS_SESSION_SECRET={SECRETS['session']}:latest,"
         f"PHARMAGENTICS_OIDC_CLIENT_SECRET={SECRETS['client']}:latest,"
         f"PHARMAGENTICS_WORKER_TOKEN={SECRETS['worker']}:latest"
         + (f",ANTHROPIC_API_KEY={SECRETS['anthropic']}:latest" if builtin else ""))
    telemetry(c)
    print(f"\nApp: {c.url(APP)}" + (f"  (agent team on {AGENT_MODEL})" if builtin else ""))


def anthropic_key(c: Ctx) -> None:
    """Store ANTHROPIC_API_KEY from the repository's git-ignored .env as a secret only the app can read (FR-032).
    The value is never printed. Run `gcp.py app` afterwards so the app picks it up."""
    key = ""
    env = ROOT / ".env"
    if env.is_file():
        for line in env.read_text(encoding="utf-8").splitlines():
            if line.startswith("ANTHROPIC_API_KEY="):
                key = line.split("=", 1)[1].strip().strip('"').strip("'")
    if not key:
        sys.exit("No ANTHROPIC_API_KEY line in the repository's .env.")
    put_secret(c, SECRETS["anthropic"], key)
    c.gc("secrets", "add-iam-policy-binding", SECRETS["anthropic"], f"--member=serviceAccount:{c.sa('app')}",
         "--role=roles/secretmanager.secretAccessor")
    print(f"Stored as {SECRETS['anthropic']}, readable by the app only. Now run: gcp.py app")


def content_check(image: str) -> None:
    """FR-018: no eval package, no ground truth, no .env in the image."""
    script = ("test ! -e /app/eval && test ! -e /app/.env && test ! -e /app/SoT && "
              "! find / -xdev \\( -name 'answer_key*' -o -name '*counterfactual*' -o -name 'heldout_params*' "
              "-o -name '*true_before_feed_artifacts*' \\) 2>/dev/null | grep -q .")
    docker("run", "--rm", "--entrypoint", "sh", image, "-c", script)
    print("  content check passed: no eval/, SoT/, .env or ground-truth files")


def status(c: Ctx) -> None:
    for svc in (APP, KC):
        rev = c.gc("run", "services", "describe", svc, f"--region={c.region}",
                   "--format=value(status.latestReadyRevisionName)", check=False, quiet_fail=True)
        print(f"{svc}: {c.url(svc)}  revision {rev or '(not deployed)'}")
    job = c.gc("run", "jobs", "describe", AGENT_JOB, f"--region={c.region}",
               "--format=value(status.latestCreatedExecution.name)", check=False, quiet_fail=True)
    print(f"{AGENT_JOB}: {'deployed' if c.ok('run', 'jobs', 'describe', AGENT_JOB, f'--region={c.region}') else '(not deployed)'}"
          + (f"  last execution {job}" if job else ""))
    for k, v in github_vars(c).items():
        print(f"  {k}={v}")


def rollback(c: Ctx, service: str) -> None:
    svc = APP if service == "app" else KC
    revs = c.gc("run", "revisions", "list", f"--service={svc}", f"--region={c.region}",
                "--sort-by=~metadata.creationTimestamp", "--format=value(metadata.name)").split()
    if len(revs) < 2:
        sys.exit("No earlier revision to roll back to.")
    c.gc("run", "services", "update-traffic", svc, f"--region={c.region}", f"--to-revisions={revs[1]}=100")
    print(f"{svc}: all traffic on {revs[1]} (was {revs[0]}). Undo with: update-traffic --to-latest")


def _member(m: str) -> str:
    return m if ":" in m else f"user:{m}"


def team(c: Ctx, add: list[str], remove: list[str], viewers: list[str] | None = None) -> None:
    """Grant or revoke access. `add`: the FR-029 deployer role set. `viewers`: read-only (the project Viewer
    role and nothing else: no secret values, no deploys, no billing), for example a mentor. Needs the owner."""
    for raw in viewers or []:
        m = _member(raw)
        print(f"Granting read-only access: {m}")
        c.gc("projects", "add-iam-policy-binding", c.project, f"--member={m}", "--role=roles/viewer", "--condition=None")
    for raw in add + remove:
        m, granting = _member(raw), raw in add
        verb = "add-iam-policy-binding" if granting else "remove-iam-policy-binding"
        print(f"{'Granting' if granting else 'Revoking'} deployer access: {m}")
        for role in TEAM_PROJECT_ROLES:
            c.gc("projects", verb, c.project, f"--member={m}", f"--role={role}", "--condition=None", check=granting)
        for key in ("app", "kc", "agent"):  # deploy Cloud Run services and jobs that run as these accounts
            if key == "agent" and not c.ok("iam", "service-accounts", "describe", c.sa("agent")):
                continue  # the cloud agent host is not deployed yet; `gcp.py agent` grants the team then
            c.gc("iam", "service-accounts", verb, c.sa(key), f"--member={m}",
                 "--role=roles/iam.serviceAccountUser", check=granting)
        c.gc("storage", "buckets", verb, f"gs://{c.bucket}", f"--member={m}",
             "--role=roles/storage.objectViewer", check=granting)  # UAT events for the MLflow import (FR-026)
        if not granting:  # a revoked person loses a read-only grant too
            c.gc("projects", verb, c.project, f"--member={m}", "--role=roles/viewer", "--condition=None", check=False)
    for label, role in (("deployer access", "roles/run.admin"), ("read-only access", "roles/viewer")):
        members = c.gc("projects", "get-iam-policy", c.project, "--flatten=bindings[].members",
                       f"--filter=bindings.role={role}", "--format=value(bindings.members)", quiet_fail=True)
        print(f"\nWith {label}:", ", ".join(sorted(x for x in members.split() if x.startswith("user:"))) or "(none)")
    if add:
        print("Each teammate: install gcloud and Docker, run `gcloud auth login`, then\n"
              f"  uv run python deploy/gcp.py env-pull --project {c.project} --account <their Google account>")


def env_push(c: Ctx) -> None:
    read_env()  # exits if the file is missing
    text = ENV_FILE.read_text(encoding="utf-8")
    shared = shared_env(c)
    if shared is not None and _norm(shared) == _norm(text):
        print(f"Shared copy already matches {ENV_FILE.name}.")
        return
    put_secret(c, ENV_SECRET, text)
    print(f"Shared {ENV_FILE.name} updated ({ENV_SECRET}). Teammates: env-pull. "
          "Redeploy Keycloak (gcp.py keycloak) for password changes to take effect.")


def env_pull(c: Ctx, force: bool) -> None:
    shared = shared_env(c)
    if shared is None:
        sys.exit("No shared copy yet (the owner runs env-push), or you have no access (the owner runs gcp.py team).")
    if ENV_FILE.is_file() and _norm(ENV_FILE.read_text(encoding="utf-8")) != _norm(shared) and not force:
        sys.exit(f"Your {ENV_FILE.name} differs from the shared copy. Pass --force to replace it, "
                 "or env-push if yours should become the shared one.")
    ENV_FILE.write_text(_norm(shared) + "\n", encoding="utf-8")
    print(f"{ENV_FILE} written from the shared copy. Sign-in passwords: the UAT_PASSWORD_* lines.")


# The paths each live piece is built from. A commit on main that touches them and is not in the deployed image is
# not live yet (docs/guides/release.md).
APP_PATHS = ("src", "agents", "frontend", "data", "Dockerfile", ".dockerignore", "pyproject.toml", "uv.lock")
KEYCLOAK_PATHS = ("deploy/keycloak", "deploy/demo-credentials.env")
AGENT_PATHS = ("src", "sql", "data/agent_visible", "agents/brand-briefing", "deploy/agent", "pyproject.toml", "uv.lock")
TELEMETRY_SNAPSHOT = ROOT / "src" / "pharmagentics" / "api" / "telemetry.json"


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], capture_output=True, text=True, cwd=ROOT).stdout.strip()


def _not_live(deployed: str, paths: tuple[str, ...]) -> str | None:
    """The newest commit on origin/main touching `paths` ("<sha> <subject>"), if the deployed commit lacks it."""
    last = _git("log", "-1", "--format=%h %s", "origin/main", "--", *paths)
    if not last:
        return None
    if deployed and subprocess.run(["git", "merge-base", "--is-ancestor", last.split()[0], deployed],
                                   cwd=ROOT, capture_output=True).returncode == 0:
        return None
    return last


def _env_keys(text: str | None) -> dict[str, str]:
    lines = [line for line in (text or "").splitlines() if "=" in line and not line.lstrip().startswith("#")]
    return {k.strip(): v.strip() for k, _, v in (line.partition("=") for line in lines)}


def live(c: Ctx) -> None:
    """Compare the live site with origin/main and print, in order, the commands that bring it up to date
    (docs/guides/release.md). Read-only: it changes nothing in the cloud or in the repository, and prints no secret."""
    if not c.ok("auth", "print-access-token"):
        sys.exit("gcloud needs a fresh sign-in: run `gcloud auth login`, then this again.")
    subprocess.run(["git", "fetch", "-q", "origin", "main"], cwd=ROOT)
    p = f"--project {c.project}"
    todo: list[str] = []

    def image_commit(svc: str, job: bool = False) -> str:
        image = c.gc("run", "jobs" if job else "services", "describe", svc, f"--region={c.region}",
                     f"--format=value(spec.template.spec.{'template.spec.' if job else ''}containers[0].image)", check=False, quiet_fail=True)
        tag = image.rsplit("/", 1)[-1]
        return tag.split(":", 1)[1].split("@")[0] if ":" in tag else ""

    print(f"Live site against origin/main ({_git('rev-parse', '--short=12', 'origin/main')}):")
    app_commit = image_commit(APP)
    missing = _not_live(app_commit, APP_PATHS)
    if missing:
        print(f"  app       NOT LIVE: {missing}  (deployed {app_commit or 'unknown'})")
        todo.append("App: CI deploys every merge to main about 10 minutes after it (check: gh run list --branch main -L 4). "
                    "If the deploy failed or never ran: gh workflow run deploy-uat.yml")
    else:
        print(f"  app       up to date (deployed {app_commit})")

    env_text = ENV_FILE.read_text(encoding="utf-8") if ENV_FILE.is_file() else None
    shared = shared_env(c)
    local_keys, shared_keys = _env_keys(env_text), _env_keys(shared)
    if env_text is None:
        print(f"  env       no local {ENV_FILE.name}")
        todo.append(f"Env: uv run python deploy/gcp.py env-pull {p}")
    elif shared is None:
        print("  env       no shared copy yet")
        todo.append(f"Env: uv run python deploy/gcp.py env-push {p}")
    elif _norm(shared) == _norm(env_text):
        print(f"  env       local {ENV_FILE.name} matches the shared copy")
    else:
        only_local = sorted(set(local_keys) - set(shared_keys))
        changed = sorted(k for k in set(local_keys) & set(shared_keys) if local_keys[k] != shared_keys[k])
        only_shared = sorted(set(shared_keys) - set(local_keys))
        print(f"  env       differs from the shared copy: only here {only_local or '-'}, only shared {only_shared or '-'}, "
              f"different values {changed or '-'} (names only)")
        if only_local and not changed and not only_shared:
            todo.append(f"Env: your file only adds {', '.join(only_local)}; share it: uv run python deploy/gcp.py env-push {p}")
        else:
            todo.append(f"Env: decide which copy is right before deploying Keycloak. Take the shared one: "
                        f"uv run python deploy/gcp.py env-pull {p} --force; or make yours the shared one: env-push")

    kc_commit = image_commit(KC)
    missing = _not_live(kc_commit, KEYCLOAK_PATHS)
    if missing:
        print(f"  keycloak  NOT LIVE: {missing}  (deployed {kc_commit or 'unknown'})")
        todo.append(f"Keycloak (needs Docker running): uv run python deploy/gcp.py keycloak {p}")
    else:
        print(f"  keycloak  up to date (deployed {kc_commit})")

    agent_commit = image_commit(AGENT_JOB, job=True)
    missing = _not_live(agent_commit, AGENT_PATHS) if agent_commit else None
    if not agent_commit:
        print("  agent     cloud CPU host not deployed (optional)")
    elif missing:
        print(f"  agent     behind: {missing}  (deployed {agent_commit}; only used when the app has no Anthropic key and no teammate hosts)")
        todo.append(f"Optional, the cloud CPU agent host (needs Docker; a 3 GB image): uv run python deploy/gcp.py agent {p}")
    else:
        print(f"  agent     up to date (deployed {agent_commit})")

    bucket = c.gc("storage", "cat", f"gs://{c.bucket}/telemetry/eval.json", check=False, quiet_fail=True)
    try:
        live_at = json.loads(bucket).get("exported") if bucket else None
    except ValueError:
        live_at = None
    repo_at = json.loads(TELEMETRY_SNAPSHOT.read_text(encoding="utf-8")).get("exported") if TELEMETRY_SNAPSHOT.is_file() else None
    if repo_at and (not live_at or live_at < repo_at):
        print(f"  scores    NOT LIVE: the Evaluation page reads the export of {live_at or 'none'}; the repository's is {repo_at}")
        todo.append(f"Scores (from the checkout whose eval/mlflow store has the runs): uv run python deploy/gcp.py telemetry {p}")
    else:
        print(f"  scores    up to date (export of {live_at})")

    print("\nNothing to run." if not todo else "\nTo do, in this order:\n" + "\n".join(f"  {i}. {t}" for i, t in enumerate(todo, 1)))


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["setup", "keycloak", "app", "agent", "feedback", "telemetry", "uat", "mirror", "status", "rollback", "github-vars",
                                       "team", "env-push", "env-pull", "anthropic-key", "live"])
    p.add_argument("--project", required=True)
    p.add_argument("--account", help="gcloud account to use (e.g. mwc2150@columbia.edu); the active account is not changed")
    p.add_argument("--region", default="us-central1")
    p.add_argument("--billing", help="billing account ID (setup only)")
    p.add_argument("--github-repo", default="mwc2150/PharmAgentics")
    p.add_argument("--image", help="app: deploy this pushed image instead of building")
    p.add_argument("--service", choices=["app", "keycloak"], default="app")
    p.add_argument("--member", action="append", default=[], help="team: Google account to grant (repeatable)")
    p.add_argument("--viewer", action="append", default=[], help="team: Google account to give read-only access (repeatable)")
    p.add_argument("--remove", action="append", default=[], help="team: Google account to revoke (repeatable)")
    p.add_argument("--force", action="store_true", help="env-pull: replace a local file that differs")
    p.add_argument("--store", action="append", default=[], help="telemetry: MLflow store to read (repeatable; default eval/mlflow/mlflow.db)")
    a = p.parse_args()
    if a.account:
        # Applies to every gcloud call and to Docker's gcloud credential helper, for this process only.
        os.environ["CLOUDSDK_CORE_ACCOUNT"] = a.account
    c = Ctx(a.project, a.region)
    if a.command == "setup":
        setup(c, a.billing, a.github_repo)
    elif a.command == "keycloak":
        keycloak(c)
    elif a.command == "app":
        app(c, a.image)
    elif a.command == "agent":
        agent(c, a.image)
    elif a.command == "feedback":
        feedback(c)
    elif a.command == "telemetry":
        telemetry(c, a.store)
    elif a.command == "uat":
        uat(c)
    elif a.command == "mirror":
        mirror(c)
    elif a.command == "status":
        status(c)
    elif a.command == "rollback":
        rollback(c, a.service)
    elif a.command == "team":
        team(c, a.member, a.remove, a.viewer)
    elif a.command == "env-push":
        env_push(c)
    elif a.command == "env-pull":
        env_pull(c, a.force)
    elif a.command == "anthropic-key":
        anthropic_key(c)
    elif a.command == "live":
        live(c)
    else:
        for k, v in github_vars(c).items():
            print(f"{k}={v}")


if __name__ == "__main__":
    main()
