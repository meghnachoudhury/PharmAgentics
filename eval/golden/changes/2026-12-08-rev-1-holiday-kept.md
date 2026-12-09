# REV-1: the comparison keeps Labor Day week (ruling R4 undone for this case)

- Date: 2026-12-08
- Case: REV-1 (C-057)
- Source: the user's decision of 2026-12-08 on holiday weeks in the comparison (brief-011 I10), after the Lipidara second batch.

The golden audit of 2026-12-08 (ruling R4) left Labor Day week 2026-09-07 out of REV-1's comparison and restated its facts
(19.6% to 12.0%, 663 to 708, band 529 to 799 changed to 615 to 799, calls 52 to 50), setting them unreviewed. That is undone.

Why: the comparison is the analyst's stated assumption, the previous four weeks, and a holiday week inside it is named in the
Assumptions and kept, not removed (brief-011 I10; leaving it out is the analyst's choice, `holiday_weeks = leave_out`). Dropping the
week also broke BXA and BXC P3-Q2 (their expected figures are against four weeks that hold Thanksgiving week) and removed the true "calls
came back after the lapse of 2026-08-03 to 2026-08-31" line from the brief.

Restored from the file as it stood before the audit (`9416181^`): `se_change_pct` 19.6, `se_comparison_mean` 663, `se_band_low` 529,
`se_band_high` 799 and `se_calls_comparison` 52, each on the window 2026-09-07 to 2026-09-28 (four weeks), reviewed as they were,
and the reference answer to match. `eval check` recomputes every fact from the governed views. Added to `must_say`: "Labor Day", since
the brief names the holiday week that its comparison keeps ("The comparison weeks include 2026-09-07 (Labor Day week), a holiday week; it
is kept."). Nothing else in the case changed.
