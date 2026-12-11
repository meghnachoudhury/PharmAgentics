# Changelog

What changed in each version of PharmAgentics. The detail behind every entry is in the dated handoffs in
[`docs/handoffs/`](docs/handoffs/).

## Since v2 (2026-11-28 to 2026-12-10)

- Lipidara joins the Forecast lane, and Forecast has a Scripted and an Agent engine, as Briefing does.
- Key-fact scoring is stricter: a number counts only when it is visible, has the right direction and sits with the
  right territory. The earlier 100% on Cardiovela counted numbers in folded detail.
- A first held-out run (16 questions) and planted events (60 variants of the data with one known cause each), both
  shown on the Evaluation page with their limits.
- The competitor check also reads the rival's own volume inside the period, after the planted events showed it
  missed every competitor gain that starts with the change. The briefing states the assumption.
- A second set of planted events (72, including two causes at once) replaces the first on the Evaluation page.
- The briefing states how it treats holiday weeks and a competitor's formulary move, with the other assumptions.
- Web app: a grouped sidebar with icons, a low-confidence line on briefings, and a link preview card for the app URL.

## v2 (2026-11-24 to 2026-11-27)

### Weekly briefing

- The brief follows its Assumptions: no comparison window it does not state, nothing credited inside the normal range, and a promotion lapse the period falls in is named (brief-011).
- Lipidara (BXC) joins Cardiovela, with lag-tested driver checks, the lapse rule, the Promotion review, plan and continuing cards by brand, and 24 new golden cases (brief-014).
- Two-step sign-off: the Commercial Analyst sends, and the Insights Manager signs off or returns the brief with a comment and flags on single claims. A review history keeps every step (brief-012).
- The promotion verdict tests controls first, says "not testable" where no channel moved, reads new patients first and covers four channels. The Marketer sees that read under each territory story, with a budget note (brief-013).
- Two tabs: New briefing, with six example questions and **Your briefing questions** (every brief started from a question) under the form, and **Your briefings**, sorted into Approved, Needs you, With the reviewer and a Rejected fold. A brief made and left stays there to open.
- Follow-ups: free text goes to the agent (up to 20 per brief); the suggested questions stay scripted and free. The Insights Manager can ask follow-ups on a brief sent for sign-off.
- The question reader takes written dates (Aug 24, 2026; 24 Aug 2026; 8/24/2026).

### Forecast explanation

- Tabs New explanation and **Your reports** (the Brand Manager: Reports), with the same sections as Your briefings; questions and reports are listed together.
- "Explain the forecast miss" on an Overview territory fills the question in for roles with Forecast access. The engine, access and logins are unchanged.

### Evaluation

- The Evaluation page names each Briefing run's brand (Briefing agent · Cardiovela, · Lipidara).
- Every run logs its tokens and estimated cost; How it works shows what a brief costs. Prompt caching cut a Cardiovela agent brief from $0.030 to $0.025 in a two-case test, with the same scores.
- A UAT review of v1 (`docs/reviews/2026-11-27-uat-review-v1.md`, 39 findings) and a `uat-review` skill to repeat it.

### Web app

- **Overview**, its own workspace and the first item in the sidebar: the week's figures by territory, each with its queries, and a drawer that offers "Brief this week" or "Explain the forecast miss". The Commercial Analyst and the Insights Manager open it; the Director and the Marketer see who to ask for access.
- **Settings**: light or dark theme (dark by default), density, motion, date style, footnotes, and a default brand and engine, kept per browser.
- **Recents** at the foot of the sidebar: the last six things each role works on, with All briefings and All reports beside it.
- Motion: page transitions, tile headings, figures that roll in and charts that draw as they scroll into view. Reduced motion turns it off.
- Hover text sits beside the pointer instead of under it; the data classification is a small chip with a four-step level meter.
- The sign-in and sign-out pages match the app and say v2, and all seven UAT logins work on the hosted app.

### Platform and deployment

- Prompt caching for the agent's tool loops (`PHARMAGENTICS_ANTHROPIC_CACHE=off` turns it off).
- `GET /api/briefing/mine` lists a login's own briefs in every state; the Overview has its own role action (`overview`).
- Security headers, the approval rate counted over decided briefs only, and readable plan names, from the UAT review.

## v1 (to 2026-11-23)

The version shown at the class demo: the Briefing agent on Cardiovela with one-step approval, the first Forecast
agent, role-based sign-in, the hosted app and the first golden set. The entries up to 2026-11-23 are kept in
[`docs/handoffs/2026-11-23-project-state-history.md`](docs/handoffs/2026-11-23-project-state-history.md).
