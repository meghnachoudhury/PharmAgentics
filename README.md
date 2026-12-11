# PharmAgentics

*Columbia University IEOR4573E capstone, Fall 2026.*

Live app: [pharmagentics-app-18389319270.us-central1.run.app](https://pharmagentics-app-18389319270.us-central1.run.app) (logins [below](#try-the-app))

When a drug brand's weekly prescriptions move, a commercial analyst has to work out what changed, where, and why,
before anyone can act on it. The same happens when a forecast misses. PharmAgentics is a multi-agent system that does
that first pass. One agent team writes the weekly brand-performance briefing. A second explains a forecast miss by
splitting it into drivers and an unexplained remainder. An analyst reviews each draft, and nothing reaches a brand
leader until a person signs it off.

A language model never writes a number here. Every figure in a briefing or a report is filled in by code from a
saved query, and the reader can open the query and the records behind it. The app refuses a draft that states a
number with no query behind it.

All data is synthetic: two fictional brands, Cardiovela and Lipidara, across eight territories and 104 weeks.

```mermaid
flowchart LR
  A["Synthetic data<br/>14 tables, 104 weeks<br/><i>data/agent_visible</i>"]
  B["Governed views<br/>DuckDB, checked feeds<br/><i>sql/, src/.../data</i>"]
  C["Shared tools<br/>queries, driver checks,<br/>claim tokens<br/><i>src/.../tools, mcp_server</i>"]
  D["Briefing agent team<br/>Manager, Data Forensics,<br/>Driver Investigator, Writer<br/><i>agents/brand-briefing</i>"]
  E["Forecast agent<br/>reads the question,<br/>code does the math<br/><i>agents/forecast-explanation</i>"]
  F["Verification<br/>every number has<br/>a query behind it<br/><i>src/.../tools</i>"]
  G["Review and sign-off<br/>web app with roles<br/><i>src/.../api, frontend</i>"]
  A --> B --> C
  C --> D --> F
  C --> E --> F
  F --> G
```

Each box is one part of the system, with the folder that holds its code. Beside the flow, the evaluation harness
([`eval/`](eval/)) asks every version of each agent the same questions and scores the answers. Agent code cannot read
`eval/`, and the answer key for the held-out questions is kept outside this repository.

On the questions we built against, the Briefing agents find 89% to 94% of the key facts. On 16 held-out questions
they find 71% to 82%, under our 85% target, so the first numbers were optimistic. When we plant one known cause in a
copy of the data, the agents name it in 24 of 24 cases and credit nothing when nothing was planted. When we plant
two causes at once they name both in only 4 of 12 ([Results](#results)).

Built with Python and uv, DuckDB, FastAPI, React, Microsoft Agent Framework (Magentic-One) with tools served over
MCP, Claude Haiku 5.5 and local Qwen 3 4B on Ollama, MLflow, Keycloak, Docker and Google Cloud Run.

_Last updated 2026-12-10._

## Try the app

Open the [live app](https://pharmagentics-app-18389319270.us-central1.run.app) and sign in as `uat-tester`. This
login can switch between five views from the account menu (top right, "View as"). After a quiet spell the first
sign-in takes 15 to 30 seconds while the sign-in service wakes up.

| Login | Password | Role |
| :- | :- | :- |
| `uat-tester` | `CedarMangoKite47` | Five views, switched from the account menu |
| `uat-briefing-analyst` | `1kS0UoPCUFR9aqw4` | Commercial Analyst: writes a briefing and sends it for sign-off |
| `uat-briefing-insights` | `Potk5cY8snyayrHb` | Insights Manager: signs a briefing off or returns it |
| `uat-briefing-director` | `J41a1R8lgkZUmkv2` | Brand Director: reads signed-off briefings only |
| `uat-briefing-marketer` | `mZIJQCNASQgmhUXz` | Marketer: signed-off briefings, with a promotion read |
| `uat-forecast-analyst` | `UHzTdiSH0hPIHmnC` | Commercial Analyst: explains a forecast miss and sends the report for review |
| `uat-forecast-manager` | `eIaf0-YtGvg7nPca` | Brand Manager: reviews the forecast reports sent to them (the commercial side) |
| `uat-forecast-forecasting` | `_-I6WjEXNxwtdeDA` | Forecasting Manager: reviews the forecast reports sent to them (the forecast itself) |

The four Briefing logins can also read approved Forecast reports for their authorized brands. The tester's
**Insights Manager** and **Marketer** views have the same Forecast access.

The passwords are public on purpose: the data is synthetic and the logins exist so that anyone can look around.

### A five-minute tour

1. **Overview.** Pick a brand and a week. Each territory is shown against its own normal range, so you can see which
   changes are worth a look. Any figure opens the query behind it.

   ![The Overview: one week of Lipidara by territory](docs/img/overview.png)

2. **Weekly briefing.** Click a territory with a material change and choose **Brief this week**. Pick the
   **Scripted** engine (instant, no model) or the **Agent team** (about a minute), then **Generate briefing**. You
   first review the plan: which changes to investigate. Approve it and the briefing appears. Click any underlined
   number to see its query and records. **Send for sign-off** passes it to the Insights Manager.

   ![A briefing: every underlined number opens its evidence](docs/img/briefing.png)

3. **Sign-off.** In the account menu, switch to **Insights Manager** and sign the briefing off, or return it with a
   comment. Then switch to **Leadership**: the Brand Director sees a short summary of signed-off briefings and no
   evidence.

4. **Forecast explanation.** Switch back to **Analyst**, open **Forecast explanation** and pick an example question,
   such as how much of a week's miss each driver explains. Confirm how the app read the question, then choose
   **Investigate**. The answer splits the miss into drivers and a remainder that stays labelled unexplained. You can
   ask follow-ups, pin findings and draft a report, then send it to the Brand Manager, the Forecasting Manager, or both.

   ![A forecast miss split by driver, with the unexplained part kept](docs/img/forecast.png)

5. **Evaluation.** This page shows how the app is used and how each engine scored, with the limits of each score
   stated next to it. **Settings** (bottom left) has a light theme.

## Run it yourself

You need [Git](https://git-scm.com/downloads), [uv](https://docs.astral.sh/uv/getting-started/installation/) (it
installs Python 3.12 and every package) and, for the web app,
[Docker Desktop](https://www.docker.com/products/docker-desktop/). The commands work on Windows, macOS and Linux.
No API key is needed: without one, both lanes run on their scripted engines.

1. Clone the repository and install the environment.

   ```bash
   git clone https://github.com/mwc2150/PharmAgentics.git
   cd PharmAgentics
   uv sync
   ```

2. Build the database from the synthetic data and check it.

   ```bash
   uv run python src/pharmagentics/data/load_duckdb.py
   uv run python src/pharmagentics/data/check_duckdb.py
   ```

3. Run the tests. There are about 1,800 and they take several minutes.

   ```bash
   uv run pytest
   ```

4. Start the web app. The first command writes local secrets and prints the seven logins, which are the same as
   above. The second builds and starts the app and its sign-in service.

   ```bash
   uv run python deploy/make_env.py
   docker compose up --build
   ```

   Open http://localhost:8080 and sign in.

5. Optional: turn on the agent team. Put an Anthropic API key in a file named `.env` in the repository root, then
   start the stack again. The file is git-ignored. An agent briefing costs about one cent on Claude Haiku 5.5. Set a
   monthly spend limit on the key in the Anthropic Console first.

   ```text
   ANTHROPIC_API_KEY=sk-ant-...
   ```

To put the app on the internet in your own Google Cloud project (free tiers, automatic deploys from `main`), follow
[Host it yourself](docs/guides/self-hosting.md).

## Results

All numbers are from 2026-12-10 and are for the Briefing agents. A **key fact** is a number the briefing must show to
answer the question, counted only when it is visible, has the right direction and sits with the right territory. A
**finding** is a conclusion: which territory moved, which way, and the verdict on each driver.

| Brand, engine | Key facts, development | Key facts, held out | Findings, development | Findings, held out |
| :- | :- | :- | :- | :- |
| Cardiovela, scripted | 0.94 | 0.71 | 1.00 | 1.00 |
| Cardiovela, agent on Haiku | 0.94 | 0.75 | 0.97 | 1.00 |
| Lipidara, scripted | 0.89 | 0.82 | 1.00 | 1.00 |
| Lipidara, agent on Haiku | 0.92 | 0.82 | 1.00 | 1.00 |

Our targets are 0.85 for key facts and 0.90 for findings. How to read the table:

- **Development** is the 57 questions we built against. **Held out** is 16 questions written apart from the system
  and never tuned on. They were run once on 2026-12-09 and once more after the competitor change described below;
  the scripted scores did not move and each agent score moved by one key fact. Each number is one pass. The Lipidara
  agent's development number is a repeat: the first pass had one crashed briefing and scored 0.83.
- **Key facts miss the target on every held-out run.** The development numbers are optimistic by 10 to 20 points.
- **The findings scores say less than they seem to.** The expected answers and the engines follow the same written
  rules, so a score of 1.00 means "consistent with the stated assumptions", not "correct about the world".

Because of that last point we built a separate test. We copy the data, plant a known cause (a promotion cut, a
supply gap, an access change, a competitor gain, a feed fault, or nothing), and ask what changed. The table is the
second set of 72 events. The scripted engine and the agent on Haiku gave the same counts on every line.

| Planted | Events | Result, both engines |
| :- | -: | :- |
| One cause, medium or large: promotion, supply, access, competitor | 24 | 24 named, 6 of 6 for each kind |
| One cause, too small to detect on purpose | 8 | 6 left alone, 2 small access changes named |
| Feed fault | 8 | 8 flagged |
| Nothing, or a trap | 20 | 0 false causes |
| Two causes in the same territory and weeks | 12 | both named in 4, one in 8, none in 0 |

How to read it:

- **The first set found a real miss, and we fixed it.** On the first 60 events both engines named 18 of 24 single
  causes and 0 of 6 competitor gains, because the check read the rival's share only before the period. The check now
  also reads the rival's own volume inside the period, and the briefing states that assumption.
- **The second set is a fresh draw, but not fully independent for competitor.** Its competitor events are made the
  same way as the ones the fix was built on; only the territories, weeks and sizes differ.
- **Two causes at once is the weak spot.** Of 24 planted causes, 16 were named. Four of the eight misses are by
  design: when the brand's own supply or access changed in the same weeks, a rival's gain is read as an effect of it.
  The other four are a gap: promotion is never named beside an access change or a competitor gain.
- **No cause was credited that was not planted**, in any event or in the control run on the unchanged data.
- **The agent matched the scripted engine on every line**, which means the verdicts come from the shared checks, not
  from the model reasoning about causes on its own. The plants are clean. Real causes are messier.

The Forecast agent's 18 golden questions are drafts that its owners have not confirmed yet, so we publish no Forecast
score. The app's Evaluation page shows the same numbers with each run behind them.

## Reproduce the evaluation

After steps 1 and 2 above:

```bash
uv run python -m eval check                                                   # validate the cases, recompute every fact
uv run python -m eval run --system briefing_scripted --lane briefing --brand BXA
uv run python -m eval run --system briefing_scripted --lane briefing --brand BXC
uv run python -m eval ui                                                      # MLflow dashboard, http://127.0.0.1:5000
```

The scripted runs need no model and reproduce the scripted development scores. For the agent, add
`--system briefing_agent --model anthropic:claude-haiku-5-5` with your key in `.env`. To compare two runs,
`uv run python -m eval gate <candidate-run-id> <baseline-run-id>` fails if a gated check got worse.

The held-out questions and the planted events cannot be rerun from this repository. Their answer key lives in a
private store so that neither the agents nor the people building them can read it. [`eval/README.md`](eval/README.md)
explains every check and command.

## Where everything is

| Path | Holds |
| :- | :- |
| [`data/agent_visible/`](data/agent_visible/) | The synthetic data release: 14 tables and their dictionary |
| [`src/pharmagentics/`](src/pharmagentics/) | Shared platform: data loader and checks, governed tools, MCP server, web API, roles |
| [`agents/brand-briefing/`](agents/brand-briefing/) | Briefing: the scripted baseline, a low-code build and the agent team, with their prompts |
| [`agents/forecast-explanation/`](agents/forecast-explanation/) | Forecast: the scripted baseline and the question-driven agent |
| [`eval/`](eval/) | Golden questions, scorers, controls and the gate |
| [`frontend/figma-make/`](frontend/figma-make/) | The web app (React, Vite) |
| [`deploy/`](deploy/) | Docker Compose settings, the sign-in service and the Google Cloud script |
| [`specs/`](specs/) | One spec per component: what it does and why |
| [`docs/`](docs/) | Guides, architecture decisions, and a dated handoff for every work session |
| [`tests/`](tests/) | Data, tools, API and UI tests |

[`CHANGELOG.md`](CHANGELOG.md) lists what changed in each version, and [`GLOSSARY.md`](GLOSSARY.md) defines the
terms. [`PRODUCT.md`](PRODUCT.md) and [`DESIGN.md`](DESIGN.md) describe who the product is for and how it looks. If
you're changing the code, read [`AGENTS.md`](AGENTS.md) first. Teammates: the deploy and hosting guide for our own
project is [`docs/team/TEAM.md`](docs/team/TEAM.md).

## Where we left off

Now: both agents run in the live app on two brands, with a scripted engine and an agent engine each, two-step
sign-off for briefings, and an evaluation that reports development, held-out and planted-event results side by side.

Unfinished: key facts are under target on the held-out questions and the misses have not been read yet. When two
causes overlap, promotion goes unnamed beside an access change or a competitor gain. The Forecast golden questions
still need their owners' review, and Lipidara has none yet. About one agent briefing in five stops at a step limit.

Next: read the held-out misses without tuning on them, decide how overlapping causes are read, and write a second
held-out set that includes plan, channel and specialty questions. [`docs/open-items.md`](docs/open-items.md) has the full list.

## Team and acknowledgements

PharmAgentics was built by four of us. Michael Chen and Meghna Choudhury built the weekly briefing agent, and Alvin
(Disheng) Jiang and Sienna (Xinyue) Mao built the forecast explanation agent. Meghna also built the synthetic data
release.

We thank our mentor, Dr. Fikreab S. Admasu, for guiding the project and for reviewing the app as a user would. We
also thank Professor Andi Cupullari for curating the course that this project grew out of.

The code is released under the [MIT License](LICENSE).
