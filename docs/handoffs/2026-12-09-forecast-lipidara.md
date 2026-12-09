---
branch: main
lane: forecast
next: Meghna confirms the data drop (and whether Lipidara forecast drivers are planted, for golden cases); Alvin and Sienna write Lipidara Forecast golden cases; after merge run `deploy/gcp.py keycloak` so the hosted Forecast logins get the Lipidara grant
---

# Forecast: Lipidara joins the Forecast lane (2026-12-09)

Meghna's data update adds Lipidara's (BXC) locked forecast series to `data/agent_visible/forecast_vs_actual_weekly.csv`. The Forecast lane now explains Lipidara misses like Cardiovela's (fcst-002 FR-023, new; FR-021 updated).

## The data

- 936 new BXC rows. Same 104 forecast issues, 9 cuts (8 territories and NATIONAL), and four-week horizon as BXA. 4 provisional weeks.
- Cardiovela rows are byte-for-byte unchanged.
- Checked here:
  - The territory actuals equal observed BXC Rx in 832 of 832 territory weeks.
  - National equals the sum of territories in 104 of 104 weeks.
  - `variance_trx` = actual − forecast on every row.
  - `load_duckdb.py` and `check_duckdb.py` run clean. The three flagged feeds are the planted ones.
- `DATA_VALIDATION_REPORT.json`: `public_table_rows.forecast_vs_actual_weekly` 936 → 1872. The drop did not update it.
  - [NEEDS CLARIFICATION: did the generator plant Lipidara forecast drivers, and should `generated_events_business_count` (6) change? (Meghna)]
- The data version is now `cba99fa61a1e` (was `47bcfd650564`). `tests/fixtures/brief010_db_baseline.json` holds the version in its saved briefs; only that string changed, and the brief text is identical.
- Lipidara looks different from Cardiovela:
  - Its forecast ran low before the Metacora launch (+3.4% national; Cardiovela −0.6%). 2024 actuals are about 20% above forecast.
  - The investigation finds the Metacora share loss as for Cardiovela. Pacific's supply shortfall is Cardiovela's only; for Lipidara, supply is ruled out there.

## What changed

- **One brand per run.** `forecast_agent/sql.py`:
  - `use_brand(b)` sets a context variable. `S.BRAND`, `S.BRAND_NAME` and `S.BRAND_LABEL` read it, and it defaults to Cardiovela.
  - `forecast_brand()` refuses a brand with no series before it reaches SQL.
  - The agent framework runs tools through `asyncio.to_thread`, which carries the context.
- **Entry points.**
  - `forecast_agent.answer(..., brand=)`.
  - The API sets the brand for the scope card, the investigation, every follow-up (the parent's stored brand, including reruns) and report drafts (the report's stored brand).
  - The report writer's prompt is built per draft (`report.prompt()`), no longer at import.
- **Fixes found on Lipidara.**
  - The territory driver checks borrowed from Briefing (`tools/checks.py`) were called without a brand, so they read Cardiovela's access and inventory. They now pass `S.BRAND`.
  - "The national forecast ran X high" now says high or low from the sign.
  - The gap drill crashed when the weeks start the release, because there were no earlier weeks to compare. The split is now skipped and the skip is logged. This affected Cardiovela too.
  - The other-product rule in `scope.py` excludes the run's own brand: "the miss for Lipidara" is fine when the brand is Lipidara.
- **Brands and grants.**
  - `tools/brands.FORECAST_BRANDS = ("BXA", "BXC")`.
  - The Forecast logins hold both brand grants: `uat-forecast-analyst` and `uat-forecast-manager` in the realm, and the dev users.
  - A Lipidara-only account now opens Forecast, for Lipidara only. `tests/test_brand_access.py` was updated for this.
- **API.**
  - `/api/forecast/context` returns `brands` (the account's forecast brands, Cardiovela first).
  - Run views and list rows carry `brand_id` and `brand_name`.
  - The no-series message no longer says Cardiovela is the only brand.
- **UI.**
  - A Brand picker on the Forecast form, shown when the account holds more than one forecast brand.
  - The examples and the intro line use the chosen brand; the Overview still sets it.
  - The brand name appears on the run header and on each row of "Your forecast questions".

## Checks

- `uv run pytest`: 1464 passed.
- `tests/test_forecast_brand_access.py` was rewritten for two brands. It now checks:
  - a Lipidara run, follow-up and report end to end
  - the brand list per login
  - two brands investigated in parallel threads
  - the bias wording
- Eval gate (Cardiovela; no Lipidara cases exist): `eval gate 8dec8d1f1d134c119c0bff478307b3d7 5e6a143ae21f40c2a6fd7a175a99b928` exits 0. Every gated check is unchanged; `numbers_match_golden` stays 0.207.
- Frontend: `tsc` and the standalone `vite build` pass. Not checked in a browser.
- No model was called.

## After merge (release steps)

1. The app deploys on merge.
2. `uv run python deploy/gcp.py keycloak --project pharmagentics` gives the hosted Forecast logins the Lipidara grant. This changes shared state, so it needs the user's go-ahead. Until then, hosted Forecast logins see Cardiovela only.

## Open

- Lipidara Forecast golden cases (Alvin and Sienna). Until then, Lipidara answers are covered by tests only, not scored.
- Meghna's question above. Is the drop final? It is a local working copy; it is not on GitHub yet.
- The legacy form pipeline (`feagent`, `/api/forecast/runs`) and its three ready-made cases stay Cardiovela-only.
