# PharmAgentics Spec Index

One Spec Kit feature per component. Specs say WHAT and WHY. Each `plan.md` says HOW. Each `tasks.md` is the work list.

**2026-11-22:** specs work together with the handoffs in [`docs/handoffs/`](../docs/handoffs/); `uv run python -m pharmagentics.devtools.status` summarises them (since 2026-11-23 the open-items list is [`docs/open-items.md`](../docs/open-items.md)). Code may run ahead of its spec while iterating, and the spec is brought up to date in the same pull request (`AGENTS.md`, Workflow). Specs are never deleted. A superseded spec or decision is marked **History** here, with what replaced it.

**History (2026-10-23):** updated to the Oct 21–22 sources; the Oct 16 numbering (001 to 010) is retired.

**History (2026-10-29):** the project moved to eval-driven development. Only the five `brief-###` specs (`brief-001` to `brief-005`, the Briefing lane's own) keep their `spec.md` but have no `plan.md` or `tasks.md`; those were scrapped and will be re-planned against the golden set in [`eval/`](../eval/README.md). The `core-*` specs, which serve both lanes, keep their plans, and so do any future `fcst-*` specs.

**Sources, in order of precedence** (all in [`docs/planning/`](../docs/planning/README.md)): the Proposal; each lane's personas and evaluation pack; the [System Architecture](../docs/planning/system-architecture.md); each lane's architecture doc ([Briefing](../docs/planning/briefing-architecture.md)). The [user stories](../docs/planning/user-stories.md) supply the acceptance scenarios.

**Constitutions:** shared [`.specify/memory/constitution.md`](../.specify/memory/constitution.md) v2.0.0 and Briefing lane [`.specify/memory/constitution-briefing.md`](../.specify/memory/constitution-briefing.md) v1.1.0.

## Namespaces (System Architecture §8, S12 Proposed)

| Prefix | Scope | Owners |
| :- | :- | :- |
| `core-###` | Shared platform both lanes stand on: data world, semantic layer, load-pin-gate, tool and handoff contracts, run orchestrator, eval harness and tracing | Both teams |
| `brief-###` | Briefing lane: stages 3a to 7 | Michael, Meghna |
| `fcst-###` | Forecast lane: stages 3b to 7. `fcst-001` is reserved for Alvin's `001-forecast-explanation-v1` when the `alvin-forecast-explanation` branch merges. `fcst-002-question-driven-agent` (draft, 2026-11-20) specifies the question-driven agent in `agents/forecast-explanation/forecast_agent/` | Alvin, Sienna |

A `core` spec records what each lane needs from the shared part. It does not specify a lane's internals. Forecast requirements in `core` specs restate the Forecast team's own documents and are marked **(Forecast lane; Alvin and Sienna confirm)**.

## Specs

| Spec | Feature | Stages | Eval items | User stories (acceptance anchors) | Depends on | Replaces (Oct 16) |
| :- | :- | :- | :- | :- | :- | :- |
| [core-001](core-001-data-world/spec.md) | Data world: foundation, generator, injection library | Data | supports all | P1-Q1, P1-Q2, P2-Q1, CA-Q1, CA-Q6 | none | 001-data-generator |
| [core-002](core-002-semantic-layer/spec.md) | Semantic layer | Cross-cutting | EV-9.2 | P1-Q6, P3-Q3 (terms) | core-001 | 002-semantic-layer |
| [core-003](core-003-load-pin-gate/spec.md) | Load, pin and validation gate | 1, 2 | EV-1.2, EV-2.1, EV-2.3, EV-2.4; FE-01 to FE-03 | P1-Q1, P1-Q2, P2-Q1, P2-Q5, P3-Q6, CA-Q1 | core-001, core-002 | 003-validation-gate |
| [core-004](core-004-tool-handoff-contracts/spec.md) | Tool interface and handoff contracts | 4 (tools), all handoffs | EV-4.3, EV-6.1, EV-9.1, EV-9.3; FE-20, FE-30 | P1-Q4, P2-Q4, P3-Q5, P4-Q2 | core-002, core-003 | 005-tool-contracts |
| [core-005](core-005-run-orchestrator/spec.md) | Run orchestrator | 1 to 7, both lanes | EV-8.5; FE-21, FE-26 | P1-Q6, P2-Q6, CA-Q6 | core-002 to core-004 | 009 (orchestrator part) |
| [core-006](core-006-eval-harness-tracing/spec.md) | Eval harness and tracing | Cross-cutting | all EV; FE-30 and the shared harness for FE | all 42 (dev anchor cases) | core-001, then all | 010-eval-harness-tracing |
| [core-007](core-007-rbac-uat-deployment/spec.md) | Role-based access and UAT deployment (Google Cloud, Keycloak, UAT tracking in MLflow) | Cross-cutting (serving) | EV-9.3, EV-9.4; FE-30 | P1-Q2, P1-Q4, P3-Q1, P3-Q6; CA, BM (roles only) | core-006, brief-005 | new (2026-11-11) |
| [core-008](core-008-uat-feedback/spec.md) | UAT feedback: a session rating under each answer, thumbs up or down per answer, golden-set candidates from votes, a platform questionnaire (SUS), with a report | Cross-cutting (UAT) | none (not scored) | none | core-007 | new (2026-11-15) |
| [core-009](core-009-data-classification/spec.md) | Data classification per tab (public, proprietary, confidential, sensitive): labels now, enforcement by role later (Meghna) | Cross-cutting (serving) | none (not scored) | none | core-007 | new (2026-11-19) |
| [core-010](core-010-multi-brand-access/spec.md) | Per-user brand grants and BXC scripted Briefing; preserve BXA workflows | Cross-cutting (serving and brand scope) | EV-1.1, EV-9.1, EV-9.3; existing BXA scripted gate | core-010 US1–US3 | core-007, core-008, core-009 | new (2026-11-20) |
| [core-011](core-011-eval-revamp/spec.md) | Eval revamp: key-fact recall over tagged golden facts, finding recall over story cards, a brevity count, `eval insights` per-case history, a per-case Evaluation page view, scorer kinds (code, agent, safety), `scope_match`, numbers lost by the agent, unit-aware matching, golden definitions aligned | Cross-cutting (eval) | EV-1.1, EV-1.3; Briefing B-VII | all Briefing cases | core-006, brief-008 | none |
| [core-012](core-012-planted-events/spec.md) | Planted events: copy the release, plant one known cause with a known effect, ask the engine what changed, compare with what was planted; confusion table, detection by size, false attribution on nulls and traps, a control run; the truth stays in the answer-key store | Cross-cutting (eval) | EV-1.1, EV-1.3 | none | core-006, core-011, brief-011 | none (2026-12-09) |
| [brief-001](brief-001-competitive-intelligence/spec.md) | Competitive intelligence | 3a | EV-3.1 to EV-3.4 | P1-Q3, P1-Q5, P3-Q1, P3-Q2 | core-002, core-003 | 004-competitive-intelligence |
| [brief-002](brief-002-triage-investigation/spec.md) | Triage, manager and specialists (Phase A built 2026-11-11: code triage, P1 plan review, stage flow; Phase B, build 3, next) | 4a | EV-2.2, EV-4.1 to EV-4.5, EV-5.1, EV-5.2, EV-5.4, EV-7.2 | P2-Q1 to P2-Q4, P3-Q4, P4-Q1, P4-Q2, P4-Q4, P4-Q5 | brief-001, core-004 | 006-triage-investigation |
| [brief-003](brief-003-narrative-renderer/spec.md) | Narrative and renderer | 5 | EV-1.1 to EV-1.3, EV-7.1 to EV-7.5, EV-8.5 | P1-Q6, P3-Q3, P3-Q5, P3-Q6, P4-Q3, P4-Q6 | brief-002 | 007-narrative-renderer |
| [brief-004](brief-004-verifier/spec.md) | Verifier | 6 | EV-1.1, EV-5.3, EV-6.1, EV-9.1, EV-9.2 | P1-Q1, P1-Q4, P2-Q5, P3-Q6 | brief-003 | 008-verifier |
| [brief-005](brief-005-review-signoff/spec.md) | Review, sign-off and feedback | 7 | EV-6.2, EV-6.3, EV-8.1 | P1-Q1, P1-Q4, P1-Q6, P2-Q5 | brief-004, core-005 | 009 (review part) |
| [brief-006](brief-006-follow-ups/spec.md) | Follow-ups and threads: the bottom message bar, section-referenced follow-ups, saved and shared threads | 5–7 | EV-1.1, EV-9.1 | P1, P3 | brief-003 v3, core-007, core-008 | new (2026-11-19) |
| [brief-007](brief-007-windows-and-evidence/spec.md) | Windows, assumptions and evidence: 4-week default baseline and a comparison picker, a release-wide Promotion review, per-territory and split tables, feed-quality counts, lag-tested drivers, an Assumptions block | 3–6 | EV-1.2, EV-2.1, EV-3.2, EV-3.4, EV-4.3, EV-4.5, EV-7.3, EV-7.5 | P1-Q2, P1-Q3, P2-Q4, P2-Q5, P3-Q5, P4-Q1 to P4-Q6 | brief-002, brief-003 v3, brief-006 | new (2026-11-20) |
| [brief-008](brief-008-readable-memo/spec.md) | A readable memo: two pages at most, paragraphs, a KPI strip, a territory table, charts and story cards for both views; leaders keep the assumptions; first and last week plus a previous-N-weeks comparison; Haiku proposes the scope and the analyst confirms it; brief-007 gaps fixed | 3–7 (rendering) | EV-1.1, EV-7.1 to EV-7.5, EV-9.3 | P1-Q3, P2-Q4, P3-Q5, P4-Q1, P4-Q5, P4-Q6 | brief-003 v3, brief-007 | new (2026-11-22) |
| [brief-009](brief-009-agent-transparency/spec.md) | Agent transparency: four actors (Manager, Data Forensics, Driver Investigator, Writer), a live timeline of each run with links to the claims it produced, a "How it works" tab | 4a–6 | EV-4.1 to EV-4.5, EV-9.1 | P1-Q4, P2-Q3 | brief-002, brief-008 | new (2026-11-22) |
| [brief-010](brief-010-target-analyses/spec.md) | The analyses the core-011 targets need: plan cut cards, segment and channel percent, restatement detail, a national competitor card | 3–6 | EV-1.1, EV-1.3 | P1-Q1, P1-Q4, P1-Q5, P2-Q2, P2-Q4, P2-Q5, P3-Q4, P3-Q6, P4-Q2, P4-Q4 | brief-008, brief-009, core-011 | new (2026-11-22); code after the golden review |
| [brief-011](brief-011-assumptions-first/spec.md) | The brief follows its Assumptions: no unstated comparison window, driver checks on the stated weeks, a lapse in the comparison named, asked-about territories inside their normal range say so (v2 format: invariants and acceptance tests) | 3–6 | EV-1.1, EV-4.3, EV-7.3 | P4-Q3; mentor review 2.1 | brief-007, brief-010 | new (2026-11-27) |
| [brief-012](brief-012-signoff-and-personas/spec.md) | Two-step sign-off with the Insights Manager (P2), the Marketer (P4) as a reader, P2 follow-ups, the Evaluation page closed to the Briefing leaders, seven UAT logins; the Forecast lane unchanged (v2 format) | 7 | EV-6.2, EV-6.3, EV-9.3 | P2-Q5; personas P2, P4 | brief-005, brief-006, core-007 | new (2026-11-27) |
| [brief-013](brief-013-promotion-verdict-and-marketer/spec.md) | A promotion verdict a marketer can act on (controls first, not testable, new patients first, four channels, a range against territories without a promotion change, re-check date) and the Marketer view (v2 format) | 4a–7 | EV-4.3, EV-4.5, EV-7.3 | P4-Q1 to P4-Q6 | brief-007, brief-011, brief-012 | new (2026-11-27) |
| [brief-014](brief-014-lipidara-briefing/spec.md) | Lipidara (BXC) on the Briefing lane: both engines, the same checks, 24 golden cases, a gate per brand (v2 format) | 3–7 | EV-1.1, EV-9.1 | BXC-P1-Q1 to BXC-P4-Q6 | core-010, brief-011 | new (2026-11-27) |
| [brief-015](brief-015-briefing-workspace/spec.md) | The Briefing workspace in v2: the Overview apart from New briefing, the brand a field of the form, written dates read, selector descriptions on hover, nothing covering a reason box, a frosted band (v2 format) | 7 (UI) | EV-9.3 | UAT review C-6, U-5, U-6, U-12 | brief-008, brief-012 | new (2026-11-27) |

**Build order** (Briefing Architecture §14, three builds): scripted baseline first (core-001 to core-005, brief-001, a fixed-order brief-002, then brief-003 to brief-005), then low-code, then the Magentic agent. core-006 starts early so every build is scored on the same cases.

## Shared decisions every spec uses

A spec that changes one of these logs it here and in the source doc's decision log.

| Decision | Value | Source |
| :- | :- | :- |
| Data world | The repo's DuckDB foundation (seed 7, `day1-v1`) is the one world for both lanes. Never hard-code its size | System D7; user, 2026-10-16 |
| Answer key | Lives outside the repository. No answer-key, true-data, counterfactual or held-out file is ever committed | System §3.1, §3.7; user, 2026-10-23 |
| Restatement window | **Open (S4).** Briefing proposes 3 weeks; the release restates week 2026-04-06 on 2026-07-13, 14 weeks later. The window is a semantic-layer setting; out-of-window restatements are flagged and disclosed, never applied silently | System S4; Eval item 18 |
| As-of snapshots | The release ships one pull with restated values applied. A run that must show the value as it stood on an earlier date rebuilds it from `restatement_log` prior values (core-003) | user story P2-Q5; data check 2026-10-23 |
| Confidence (Briefing) | High, Medium, Low. Low means abstain. Forecast keeps its own scale until S10 | Briefing Arch §5.4; System §6 |
| Business impact | Absolute change in TRx 30-day equivalents (proposed) | Briefing A4 |
| Investigation requests | One `briefing.investigation_request` per run | Briefing A15 |
| All cuts fail | Publish a data-health notice only (proposed) | Briefing A7 |
| P2 returns a brief | Back to the analyst with a required comment and optional flags on single claims; the analyst re-runs and sends again. **History:** "back to the narrative stage with comments (proposed)" | Briefing A8; brief-012 |
| Orchestration | One run orchestrator for both lanes; each lane keeps its own trigger, states and Magentic loop | System §3.4, S2 |
| Lane names | `briefing.` and `forecast.` prefixes on colliding names | System §6 |
| Inventory driver | **Proposed (S5).** `lookup_inventory` and an inventory catalog entry are kept for the Briefing lane. User stories P1-Q5 and P3-Q3 need it (Pacific supply, June 2026) | User, 2026-10-16 (X3); System S5 |
| Promotion | One tested driver with a verdict either way; stated as an association with its method named; no attribution or ROI model | Briefing decision 20; A16 |
| Comparison group | A territory change is compared with the other territories over the same weeks; territories with their own active event are dropped from the control set | User stories (method note), P4-Q5, FM-Q4 |
| Loop caps | Values live in the semantic layer; starting values in core-002 plan | Eval item 17 |
| Test runner | pytest, which also runs the existing `unittest` suite unchanged (proposed answer to S15) | System S15 |
| Roles and views | Briefing: P1 (analyst), P2 (Insights Manager, signs off), P3 (Brand Director) and P4 (Marketer, the leadership cut plus a promotion read); leaders see only signed-off briefs. Forecast: CA and BM as before (Alvin and Sienna confirm); FM has no role. **History:** "one analyst and one leader per lane; P2, P4 and FM have no role" (core-007, 2026-11-11) was replaced by brief-012 | core-007; brief-012; Michael, 2026-11-27 |
| Hosting | UAT app on Google Cloud within the free tiers; free Keycloak. **History:** "scripted engine live, no language model in the cloud; agent output only as committed snapshots" was replaced by core-007 FR-032 (the app runs the agent team on Claude Haiku when given the key) | core-007; Michael, 2026-11-11 |

## Open items by spec

Markers `[NEEDS CLARIFICATION: …]` stay in the spec that owns them, at most three per spec, each tied to an open-item ID.

| Spec | Open |
| :- | :- |
| core-001 | Answer-key format for both lanes (S10, Eval 8); held-out seed ownership (Eval 11); calibration class (A12) |
| core-002 | Rep-activity aggregation floor (Eval 5); cap values (Eval 17); restatement window (S4) |
| core-003 | Restatement window and out-of-window handling (S4); all-cuts-fail behavior (A7) |
| core-004 | Agent framework (A3); one tool-record shape (S9). The aggregation floor it applies is held in core-002 |
| core-005 | Proposal amendment (S2); runtime handoff (S1) |
| core-006 | Rerun count (Eval 15); rubric anchors (Eval 13); shared vocabulary (S10) |
| core-009 | Open items 1 (level per tab, clearance per role) and 2 (how levels combine with role and view checks): Meghna |
| core-007 | Forecast role-to-view mapping, CA analyst and BM leader (Alvin and Sienna confirm). Open items 1 (approval: analyst alone in UAT) and 2 (agent output: committed snapshots) closed 2026-11-11 |
| brief-001 | Business impact (A4); multiple-testing control (A5) |
| brief-002 | Triage junction (A1); plan-review default (A10) |
| brief-003 | Length limit (Eval 4; the memo outline settled the template on 2026-11-19); promotion reach and campaign data (A16, Eval 19) |
| brief-004 | Judge agreement bar (Eval 2) |
| brief-005 | Sign-off level (A9); whether reviewers may overwrite a number by hand |

Not tied to one spec: Eval items 1, 6, 7, 14 (mentor or team); S13 (dropped agents' folders); S14 (data-use review per provider); A13 (owner names); A14 and S8 ("surveillance" in the repo README, data README and Proposal).

## Dev anchor cases

Each user story is anchored on a real week of the `day1-v1` release. core-006 turns each anchor into a dev case (`C-###` for Briefing, `TC-##` for Forecast). The story's Given / When / Then is the case; its "must not say" is the case's fail phrase.

| Anchor | Weeks | Briefing stories | Forecast stories | Main spec |
| :- | :- | :- | :- | :- |
| Great Lakes duplicate keys | 2026-07-06 | P1-Q1 | CA-Q1 | core-003 |
| New England incomplete, late, low-coverage feed | 2026-05-04 | P1-Q2 | CA-Q1 | core-003 |
| Mid-Atlantic restatement (692 → 742, recorded 2026-07-13) | 2026-04-06 | P2-Q1, P2-Q5, P3-Q6 | — | core-003 |
| Quiet week, normal territory swings | 2025-04-21 | P1-Q3 | — | brief-001 |
| Holiday and plan-year-reset weeks | 2025-12-22, 2025-12-29 | P3-Q2 | — | brief-001 |
| Mid-Atlantic Part D plan access restriction | 2025-08-04 to 2025-10-27 | P1-Q4, P2-Q2, P2-Q4 | CA-Q5 | brief-002 |
| Mid-Atlantic access restored, seasonal rise | 2025-11-03 to 2025-12-15 | P4-Q4 | — | brief-002 |
| Metacora launch and share gain | 2026-03-02 onward; 2026-04-27; 2026-09-28 | P3-Q1, P3-Q4 | BM-Q2, FM-Q2, FM-Q5 | brief-001, brief-002 |
| Great Lakes promotion lapse | 2026-02-02 to 2026-04-06 | P4-Q1, P4-Q2, P4-Q5 | FM-Q4 | brief-002 |
| Pacific supply shortfall | 2026-06-01 to 2026-06-29; 2026-06-08 | P1-Q5, P3-Q3 | CA-Q4 | brief-002, brief-003 |
| Southeast promotion lapse | 2026-08-03 to 2026-08-31; 2026-08-24 | P1-Q6, P3-Q5, P4-Q2, P4-Q6 | CA-Q2, CA-Q3, BM-Q1, BM-Q3, BM-Q5, BM-Q6, FM-Q1, FM-Q6 | brief-002, brief-003 |
| South Central gap with no visible driver | 2026-08-31 to 2026-09-28 | P2-Q3 | BM-Q4, FM-Q3 | brief-002 |
| Held-out stretch with artifacts and holidays | to be generated | P2-Q6 | — | core-006 |

The release counts 6 seeded business events; 5 show a driver in the context tables. Whether the South Central gap is the sixth event or noise is decided by the answer key, which only core-006 reads.

## Working on a spec in Antigravity or Claude Code

Spec Kit finds the active spec from `.specify/feature.json` (git-ignored) or the `SPECIFY_FEATURE_DIRECTORY` variable, not from the branch name. Before running `/speckit-clarify`, `/speckit-plan`, `/speckit-tasks`, `/speckit-analyze` or `/speckit-implement` on an existing spec, point it at the folder:

```powershell
'{"feature_directory":"specs/brief-002-triage-investigation"}' | Out-File -Encoding ascii .specify/feature.json
```

New specs: run `/speckit-specify` and then rename the created folder into its namespace (`core-`, `brief-` or `fcst-`), and update `feature.json` to match.

## Source layout

```text
data/agent_visible/            the 14-table release; agent tools read only this (via DuckDB)
local/pharmagentics.duckdb     built by the loader; git-ignored
sql/                           reporting views (v0 gate)
semantic_layer/                versioned YAML (core-002)
src/pharmagentics/             shared data layer and orchestration (core-001 to core-005)
  data/          loader and checker (core-001, built)
agents/
  brand-briefing/              Briefing lane (Michael, Meghna)
  forecast-explanation/        Forecast lane (Alvin, Sienna)
eval/                          eval harness, golden set and MLflow store (core-006)
SoT/                           dated Drive exports of the source docs; drops git-ignored
tests/                         data-foundation tests
```

Outside the repository, never committed: the generator, the answer key, the pre-artifact true data, the counterfactual components and the sealed held-out parameters. Only `eval/harness/store.py` reads them, through a path set in an environment variable (core-006).
