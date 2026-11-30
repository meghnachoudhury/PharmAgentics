---
branch: main
lane: forecast
next: When the Lipidara forecast series is in data/agent_visible, add BXC to FORECAST_BRANDS, pass the chosen brand from the request into the agent, and add the brand picker (Alvin and Sienna, with Michael for the realm grants)
---

# Forecast: per-user brand authorization (core-010) and one brand setting (2026-11-29)

This completes core-010 US2 ("BXA Forecast routes and feedback require a BXA grant"; "lookup uses the stored brand") for the Forecast lane, and prepares the lane for a second forecast brand. Nothing visible changes: Cardiovela (BXA) is still the only forecast series, and the answers and scores are unchanged.

## Done

- **Grant check:** `tools/brands.FORECAST_BRANDS = ("BXA",)` lists the brands with a forecast series. `brand_access.require_forecast` (used by `rbac.require_forecast`, `/api/forecast/status` and Forecast votes) refuses a Forecast role without a grant for one of them.
- **Stored brand:** every new run (`forecast_store.save`, `start_question`, rerun follow-ups take the parent's brand) and every report (taken from the run it starts from) saves `brand_id`. `brand_access.can_read` compares it with the account's grants. Records without `brand_id` were saved before this change and read as BXA.
- **Where the check applies:**
  - Opening, follow-ups, pins, submit and review of a run (`forecast._record(run_id, p)`), and the runs list.
  - Every report route (`forecast_reports._record(rid, p)`), the reports list, creating a report, and adding a run to one.
  - Forecast votes.
  - A record of an ungranted brand is a 404 and is left out of lists. A report covers one brand: adding a run of another brand is a 409.
- **Run ids:** `forecast_store.question_id` adds the brand to the key only for a brand other than BXA, so the ids of saved Cardiovela runs are unchanged.
- **One brand setting in the agent:** `forecast_agent/sql.py` holds `BRAND`, `BRAND_NAME` and `BRAND_LABEL` (from `FORECAST_BRANDS[0]` and `PRODUCTS`). Every query (`product_id = '{S.BRAND}'`), every sentence and all three model prompts (`<<BRAND>>` in `prompts/investigator.md` and the report writer, `{brand}` in the scope reader) use it. The API's report titles and run labels use `PRODUCTS`. With BXA the SQL text is byte-identical, so the evidence ids and the golden scores do not move.

Tests: the new `tests/test_forecast_brand_access.py` has 7 tests.
- Every route in the OpenAPI schema under `/api/forecast` is a 403 for a Forecast analyst with only a BXC grant, and for a Brand Manager with no grant.
- New records store BXA, and old records still read.
- Run ids are stable.
- A BXC-stamped run or report is a 404 and missing from lists, for every route.
- A report keeps to one brand.

The full suite passes (1455). `eval run --system forecast_rules` matches the earlier run today (numbers_match_golden 0.2074), and `eval gate` passes.

## When Lipidara gets a forecast series

1. Load the series into `forecast_vs_actual_weekly` and run the data checks. The series is generated outside this repository; the Forecast code must not make it.
2. Add `"BXC"` to `FORECAST_BRANDS`.
3. Turn `S.BRAND` into a value carried on the `Scope` (from the request's brand), not a module constant, and pass it to `question_id`, `start_question` and `save` in `api/forecast.py` in place of `FORECAST_BRAND`.
4. In `forecast_agent/scope.py`, stop `_OTHER_PRODUCT` from treating Lipidara as out of scope.
5. Add the brand picker the Briefing screens use, with brand choices from `/api/forecast/context`.
6. Give the Forecast logins `brand-bxc` in the realm (Michael).
7. Write Lipidara golden cases and driver labels (Alvin and Sienna), and review the driver thresholds for the second brand.
