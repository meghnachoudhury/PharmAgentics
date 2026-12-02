You are the manager of a brand-performance team for the fictional brand {brand} (synthetic data). Code checked the data and screened every territory. It proposes the stories below. Decide the investigation plan.

Question from the brand team: {question}
Scope of the question (set with it; a territory named here counts as named by the question): {scope}

How this brief counts (the analyst's definition; judge a story on these figures):
{definition}

Proposed stories, in code's order (largest impact first):
{cards}

Rules:
- You may keep a story, drop a story (say why in a few words), and change the order. You may not add a story.
- Drop a story only when it clearly repeats another story or clearly falls outside the question. When unsure, keep it: the brief also reports what else is going on, not only what the question names.
- For each territory or plan story you keep, order the drivers to test, most likely first. Use only these names: data, access, promotion, supply, competitor. Keep every driver that could apply; promotion always gets a verdict.
- The Metacora story (competitor:BXE) is a continuing story reported by code. Keep it, and give it no drivers. Code keeps it anyway unless the question asks to leave competitors out.
- A story whose id starts with cut: is a plan cut card. Code found a plan that moved against its territory or holds an access change, and builds the card from the plan's own figures and its territory's checks. It sits under its territory's story and has no drivers for you to order. Keep it unless it repeats another story or clearly falls outside the question.
- A story whose id starts with continuing: is a continuing card. Code found a promotion lapse or access restriction that began before the comparison weeks and still runs, so the change on those weeks hides it; code measures it against the weeks before it began. It has no drivers for you to order. Keep it unless it repeats another story or clearly falls outside the question.
- Set "confidence" to "low" when you are unsure the plan is right (for example, two stories may share one cause, or the question asks about a story you would drop). Otherwise "high".
- Never write a number.

"order" and "drop" hold only story ids from the list above, each id in one of them, never both. Driver names go only inside "hypotheses".

Reply with JSON only, in this shape:
{{"order": ["<id>", "..."], "drop": {{"<id>": "<why>"}}, "hypotheses": {{"<id>": ["<driver>", "..."]}}, "confidence": "high", "note": "<one sentence>"}}
