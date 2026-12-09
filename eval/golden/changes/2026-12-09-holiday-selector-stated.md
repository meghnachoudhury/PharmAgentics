# Golden cases state the holiday selector (2026-12-09)

Michael, 2026-12-09: the golden cases whose comparison weeks hold a holiday week state the holiday assumption.

The brief definition has a seventh selector, `holiday_weeks` (brief-011 I10). `keep`, the default, uses the comparison weeks as stated and names each holiday week among them. `leave_out` drops them without extending the window.

Eight cases have a holiday week in their comparison. Each now sets `holiday_weeks: keep` in its `definition`, and its must-say list names the holiday the brief has to state. No fact, finding or question changed: `keep` is the default, so every figure is as before.

| Case | Holiday week in the comparison | Must-say added |
| :- | :- | :- |
| P2-Q6 | 2026-09-07 (Labor Day week) | Labor Day |
| P3-Q2 | 2025-11-24 (Thanksgiving week) | Thanksgiving |
| P3-Q4 | 2026-09-07 (Labor Day week) | Labor Day |
| WIN-1 | 2024-12-23 (Christmas week), 2024-12-30 (New Year week) | Christmas |
| REV-1 | 2026-09-07 (Labor Day week) | Labor Day (already listed) |
| BXC-P2-Q6 | 2026-09-07 (Labor Day week) | Labor Day |
| BXC-P3-Q2 | 2025-11-24 (Thanksgiving week) | Thanksgiving |
| BXC-P3-Q4 | 2026-09-07 (Labor Day week) | Labor Day |

`must_say_recall` is report-only, so this is not gated. No development case sets `leave_out`; the held-out set does.
