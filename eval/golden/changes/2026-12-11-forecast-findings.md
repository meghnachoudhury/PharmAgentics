# F-001 to F-018: expected findings, must-say phrases, and BM-Q2's supply line

- Date: 2026-12-11
- Cases: all 18 Forecast cases (findings on 13, must-say on 18); BM-Q2's reference answer
- Follows: `2026-12-11-forecast-facts.md` (the audited facts)
- Source: docs/planning/user-stories.md (Forecast, Part B). BM-Q2's answer now differs from the source (see "Correction")

## Why

Every Forecast check so far scores numbers, and code writes every number, so a model cannot move those scores. The judgment a model could add (which drivers are real, which are ruled out, which caveats an answer must carry) had nothing scoring it. These additions let `finding_recall`, `false_drivers` and `must_say_recall` score it, as they do for Briefing. All three are report-only.

## Findings

Written from the event map in `2026-12-11-forecast-facts.md` (who had which episode in which weeks), not from any engine's output. A finding lists the drivers true in the case's own period:

- Metacora (`competitor`, NATIONAL): any period from 2026-03-02.
- Great Lakes coverage gap (`promotion`): periods touching 2026-02-02 to 04-06.
- Pacific supply (`supply`): periods touching 2026-06-01 to 06-29.
- Southeast coverage gap (`promotion`): periods touching 2026-08-03 to 08-31.
- Mid-Atlantic access (`access`): Aug to Oct 2025.
- South Central, 2026-08-31 to 09-28: down, no driver, with promotion, supply, access and data ruled out (FM-Q3).
- New England, 2026-05-04: withheld, since the actual is provisional (CA-Q1).

A driver is listed as ruled out only where the case's answer rules it out (for example CA-Q3: access, supply and the holiday; CA-Q4: competitor and promotion for Pacific). Cases whose question asks for no driver judgment (CA-Q6, BM-Q5, FM-Q1, FM-Q4, FM-Q6) have no findings.

## Must-say phrases

Phrases the case's answer depends on, mostly the rule decisions: "provisional" (CA-Q1, BM-Q1, FM-Q5), "residual" or "not explained" (BM-Q3, BM-Q4, BM-Q6), "control" (FM-Q4), the owners (BM-Q5), the episodes by name (BM-Q2, FM-Q2), "Labor Day" (CA-Q3), "Medicare Part D" (CA-Q5). Alternatives are separated by a vertical bar. Every golden answer contains every phrase (reference control: must_say_recall 1.000).

Findings and must-say phrases are `reviewed: false` until Sienna and Alvin review them.

## Correction

BM-Q2 (Mar to Sep 2026) said supply was "ruled out for this period". Pacific's BXA fill was 0.69 to 0.72 throughout June (`raw.inventory_weekly`), inside the period, so that was wrong; the answer also left out the last weeks of the Great Lakes coverage gap (March to early April). The answer now lists both as local, earlier episodes, and rules out access only (no BXA change since November 2025). The fact audit missed this because the line carried no number; only the statements were wrong.

## Scores (report-only), one run each

| System | key_fact_recall | finding_recall | false_drivers | must_say_recall | Run |
| :- | :- | :- | :- | :- | :- |
| `reference` (golden answers) | 1.000 | n/a (no cards) | n/a | 1.000 | |
| `forecast_rules` | 1.000 | 0.986 | 0 | 0.944 | `de582954` |
| `forecast_agent` (Haiku writes) | 1.000 | 0.986 | 0 | 0.889 | `6577dcc6` |
| `forecast_investigator` (Haiku investigates) | 0.981 | 0.944 | 0 | 0.870 | `a5c0ebc4` |

Gaps every engine shares: CA-Q4 never tests Metacora for Pacific (no "ruled out competitor"); CA-Q3 does not mention Labor Day; CA-Q1 does not raise Great Lakes' duplicates; BM-Q5 names no Market access owner. The model systems also drop "control" on FM-Q4, whose question names no period. The investigator rejected Metacora for the week of 2026-08-24 (BM-Q3, BM-Q6), losing the Metacora figure, the residual and a finding.

## To do in the user stories master

Drive (Michael owns the master), then `docs/planning/user-stories.md`: BM-Q2's third point as above.
