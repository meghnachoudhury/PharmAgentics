---
branch: docs/readme-for-visitors
lane: shared
next: Michael sets a monthly spend limit on the Anthropic key, then commits and pushes
---

# README for outside readers (2026-12-10)

The root README was a team changelog. It is now written for a visitor (a hiring manager, or anyone curious): what the platform does, how to sign in and look around, how to run and host it, and what the evaluation found. Nothing is committed or pushed.

## What changed

- **`README.md`**, rewritten on the shape of the Qual2Cast README: the question, a Mermaid diagram with the folder under each box, the result in three sentences, Try the app (logins and a five-step tour with three screenshots), Run it yourself, Results, Reproduce the evaluation, Where everything is, Where we left off, Team.
- **`CHANGELOG.md`**, new: the README's "What's new in v2" section moved word for word, with short entries for the work since and for v1.
- **`docs/guides/self-hosting.md`**, new: laptop (Docker Compose, or one container with stand-in accounts), engines and models, and Google Cloud in the reader's own project with `gcp.py setup`.
- **`docs/img/`**, new: `overview.png`, `briefing.png`, `forecast.png` (in the README) and `evaluation.png` (spare). Taken from the live app as `uat-tester` with reduced motion, 1440 by 900 at 1.5x.
- **`docs/team/TEAM.md`**: the `env-pull` note and the "check with Michael before `env-push`" line moved here from the README. **`docs/README.md`**: index lines for the new guide and `img/`.

## Where the README's numbers come from

- Results: `docs/handoffs/2026-12-09-eval-hillclimb.md` (development candidates and the holdout, level-C key facts) and `2026-12-09-planted-events.md`. Rounded to two places. No Forecast score is shown, because its golden cases are drafts.
- Case counts: `uv run python -m eval check` (57 Briefing, 18 Forecast).

## Checked

- A fresh clone in a temp folder: `uv sync` (73 s with a warm cache), `load_duckdb.py`, `check_duckdb.py`, `eval check` and `make_env.py` all ran clean.
- Not checked: `docker compose up --build` (Docker Desktop was not running), the full `uv run pytest` (another session was working in this checkout), and the Google Cloud steps on a second project. The self-hosting guide says the last one plainly.

## Open

- **Spend limit.** The logins are public and the live app runs agent briefings on the team's Anthropic key. The app has no cap of its own. Michael sets a monthly limit in the Anthropic Console.
- **Live app state.** The briefing lists are empty for every login since the data version changed on 2026-12-09 (`cba99fa61a1e`), so a visitor in the Leadership view sees nothing. One scripted Lipidara brief (Mountain, week of Sep 14, 2026) was generated as the tester for the screenshot and left as a draft. Sending one brief through sign-off would give the Director and Marketer views something to show.
- **License.** MIT, added as `LICENSE` on Michael's go-ahead (2026-12-10), in the four team members' names.
- **Root files, left where they are.** `PRODUCT.md` and `DESIGN.md` are read at the root by the impeccable hook, `GLOSSARY.md` by the domain-modeling skill, `requirements.txt` is the pip path in `docs/guides/duckdb-first-run.md`, and `repomix.config.json` is named in ADR 0004.
- **Stale counts elsewhere.** `AGENTS.md`, `PRODUCT.md`, `docs/guides/build-and-run.md` and parts of `eval/README.md` still say 42 golden cases; the set has 75.
- **After merge:** no release step beyond the automatic app deploy. GitHub topics for the repository are not set.
- Later: a short Remotion demo video, linked from the README.
