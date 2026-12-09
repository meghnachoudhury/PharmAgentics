"""brief-002 Phase A: the code triage plan P1 reviews, the record of who made each call, and the
stage flow shown with the brief. Types in specs/brief-002-triage-investigation/data-model.md.

Every number on a card is a claim from this run's registry (shared Principle I); counts are written
as names. Each card answers the first four questions of the course's five-question triage
(docs/planning/data-plan-triage.md): Decision, Population, Granularity, Time.
"""
from __future__ import annotations

import hashlib

from pharmagentics.tools import queries as qy
from pharmagentics.tools import continuing, splits, stages
from pharmagentics.tools.checks import launch_date
from pharmagentics.tools.registry import digits_outside_tokens

from .pipeline import COMPETITOR, MAX_STORIES, Front, cut_id, story_id

INVESTIGATE_ACTION = ("Investigate: a data check first, then access, promotion, supply and competitor, "
                      "in a fixed order (manager off).")


def _names(territories) -> str:
    return ", ".join(qy.name(t) for t in territories) or "none"


def _time(p) -> str:
    W, B = p.weeks, p.baseline
    weeks = f"week of {W[0]}" if len(W) == 1 else f"weeks {W[0]} to {W[-1]}"
    base = f"; baseline {B[0]} to {B[-1]}" if B else ""
    text = weeks + base + "." + (" Calendar weeks are left out of the stories." if p.calendar_note else "")
    return text[0].upper() + text[1:]


def _population(p) -> str:
    withheld = [t for t in p.terrs if t not in p.ok]
    text = f"Like-for-like territories (every week passes the feed gate): {_names(p.ok)}."
    return text + (f" Withheld: {_names(withheld)}." if withheld else "")


CUT_ACTION = "Code builds this card from the plan's own figures and its checks; there is nothing to investigate."


def _cut_card(reg, f: Front, cut: dict, rank: int) -> dict:
    """A plan cut card as a candidate story (brief-010 FR-007): code's screen found a plan that runs against its
    territory or holds the access change; the manager may keep or drop it, and code fills every number."""
    p, t, plan = f.p, cut["territory"], cut["plan"]
    figures = splits.cut_figures(reg, p, t, plan)
    first = figures["measures"][0]
    name = splits.readable(plan)
    name = name[:1].upper() + name[1:]
    why = " and ".join(x for x, on in (("its change runs against the territory's", cut["against"]),
                                       ("an access change on this plan falls in or just before the period", cut["access"]),
                                       ("another product's formulary move on this plan (competitive intelligence) lines up with its TRx", cut.get("competitor")))
                       if on)
    moved = (f"{name} in {qy.name(t)}: {p.brand_id} {first['label']} averaged {first['after']} a week against {first['before']} before "
             f"({first['word']} {first['pct']}), while {qy.name(t)} was {figures['territory_word']} {figures['territory_pct']}.")
    return {
        "id": cut_id(cut), "kind": "cut", "territory": t, "title": f"{name} in {qy.name(t)}", "rank": rank,
        "proposed": "investigate", "what_moved": moved,
        "decision": f"A plan cut card beside the {qy.name(t)} story: {why} (code screen). " + CUT_ACTION,
        "population": _population(p), "granularity": f"{name}, in {qy.name(t)}.", "time": _time(p),
    }


def _continuing_card(reg, f: Front, event: dict, rank: int) -> dict:
    """A continuing card as a candidate story (brief-010 FR-012): a promotion lapse or access restriction that began
    before the comparison weeks and still runs; code measures it against the weeks before it began and builds the card."""
    p, t = f.p, event["territory"]
    first = continuing.figures(reg, p, event)[0]
    title = continuing.subject(event)
    cause = "rep coverage lapse" if event["kind"] == "lapse" else "access restriction"
    moved = (f"{title} (continuing since {event['start']}): {p.brand_id} {first['label']} averaged {first['after']} a week in these weeks "
             f"against {first['before']} in the four weeks before the {cause} began ({first['word']} {first['pct']}).")
    return {
        "id": continuing.continuing_id(event), "kind": "continuing", "territory": t, "title": f"{title} (continuing)", "rank": rank,
        "proposed": "investigate", "what_moved": moved,
        "decision": (f"The {cause} began on {event['start']}, before the comparison weeks, so the change on those weeks hides it "
                     f"(code screen). " + CUT_ACTION),
        "population": _population(p), "granularity": f"Territory {qy.name(t)}" + (f", {splits.readable(event['plan'])}." if event["plan"] else "."),
        "time": _time(p),
    }


def _card(reg, f: Front, s: dict | None, rank: int, proposed: str) -> dict:
    p = f.p
    if s is None:  # the continuing competitor story
        launched = launch_date(reg)
        share = reg.claim("compare_competitors", qy.share(p.weeks, "BXE"), "pct", product="BXE")
        return {
            "id": COMPETITOR, "kind": "competitor", "territory": None, "title": "Competitor Metacora (continuing)", "rank": rank,
            "proposed": proposed,
            "what_moved": f"Metacora (launched {launched}) held {share} of the four-brand basket in these weeks.",
            "decision": (f"A continuing story since launch on {launched}; code links it instead of rediscovering it. "
                         "Report its status: share of the basket, weeks since launch and direction."),
            "population": "Every territory's four-brand basket.",
            "granularity": "National basket of four brands.",
            "time": _time(p),
        }
    t = s["territory"]
    if s["kind"] == "plan":
        x, b = qy.mean_weekly(p.weeks, plan=s["plan"], product=p.brand_id), qy.mean_weekly(p.baseline, plan=s["plan"], product=p.brand_id)
        change = reg.scalar(qy.pct_change(x, b)) or 0
        name = splits.readable(s["plan"])
        moved = (f"{name} in {qy.name(t)}: {p.brand_id} TRx averaged {reg.claim('get_metric', x, 'int', plan=s['plan'])} a week "
                 f"against {reg.claim('get_metric', b, 'int', plan=s['plan'])} before "
                 f"({stages.word(change)} {reg.claim('get_metric', qy.pct_change(x, b), 'pct', plan=s['plan'])}).")
        why = (f"Another product's formulary move on this plan (competitive intelligence), and its {p.brand_id} TRx moved past the plan-level threshold (code screen)."
               if s.get("competitor") else
               f"A payer access change on this plan, and its {p.brand_id} TRx moved past the plan-level threshold (code screen).")
        grain = f"{name}, in {qy.name(t)}."
    else:
        moved = stages.territory_change(reg, p, t)
        why = ("The question names this territory, so code always proposes it." if t == p.focus else
               "Its change is beyond its own normal range and beyond the other territories' change (code screen).")
        grain = f"Territory: {qy.name(t)}. Cuts of the change by plan, specialty and channel."
    return {
        "id": story_id(s), "kind": s["kind"], "territory": t, "title": qy.name(t) if s["kind"] == "territory" else f"{qy.name(t)}, {splits.readable(s['plan'])}",
        "rank": rank, "proposed": proposed, "what_moved": moved,
        "decision": why + " " + (INVESTIGATE_ACTION if proposed == "investigate" else
                                 f"Over the story cap of this brief; code leaves it for the next one."),
        "population": _population(p), "granularity": grain, "time": _time(p),
    }


def build_plan(reg, f: Front) -> dict:
    """The triage plan for P1 (data-model.md TriagePlan), rendered, with this run's claims and evidence."""
    p = f.p
    cards: list[dict] = []
    if not p.calendar and not p.promotion_review:
        for i, s in enumerate(f.found):
            cards.append(_card(reg, f, s, len(cards) + 1, "investigate" if i < MAX_STORIES else "over_cap"))
        for c in f.cuts:  # cut cards sit beside their territory stories, never over the cap
            cards.append(_cut_card(reg, f, c, len(cards) + 1))
        for e in f.continuing:  # continuing cards follow the regular territory and cut cards (FR-012)
            cards.append(_continuing_card(reg, f, e, len(cards) + 1))
        if p.has("national") and stages.competitor_status(reg, p) is not None:
            cards.append(_card(reg, f, None, len(cards) + 1, "investigate"))
    texts = [c[k] for c in cards for k in ("what_moved", "decision", "population", "granularity", "time")]
    bad = digits_outside_tokens("\n".join(texts))
    if bad:
        raise AssertionError(f"digit outside a claim token on a triage card: {bad[:3]}")
    withheld = [t for t in p.terrs if t not in p.ok]
    dropped = [{"territory": qy.name(t), "reason": "Within its normal range (code screen).", "layer": "code"} for t in f.quiet]
    for t in withheld:
        reasons = sorted({r for (w, tt), (h, rs) in p.status.items() if tt == t and h != "PASS" for r in (rs or "").split(";") if r})
        words = ", ".join(qy.REASONS.get(r, r.lower()) for r in reasons) or "failed checks"
        dropped.append({"territory": qy.name(t), "reason": f"Withheld at the feed gate ({words}). It cannot be investigated.",
                        "layer": "code"})
    state = "CALENDAR" if p.calendar else ("TRIAGE_REVIEW" if cards else "ROUTINE")
    proposed_ids = [c["id"] for c in cards if c["proposed"] == "investigate"]
    pinned = [p.comparison.model_dump_json(), *p.baseline] if p.comparison is not None else []
    if p.brand_id != "BXA":
        pinned.append(p.brand_id)
    d = p.definition
    if not d.is_pre_selected or d.extra_comparisons:  # a different definition is a different plan; the pre-selected one keeps today's ID
        pinned.append(d.model_dump_json(exclude={"comparison"}))
        pinned += [c.model_dump_json() for c in d.extra_comparisons]
    plan_id = "t-" + hashlib.sha256("|".join([p.question, reg.data_version, *pinned, *proposed_ids]).encode()).hexdigest()[:12]
    for c in cards:
        for k in ("what_moved", "decision", "population", "granularity", "time"):
            c[k] = reg.render(c[k])
    return {
        "plan_id": plan_id, "brand_id": p.brand_id, "question": p.question, "data_version": reg.data_version, "state": state,
        "weeks": list(p.weeks), "baseline": list(p.baseline), "focus": p.focus,
        "promotion_review": p.promotion_review,
        "comparison": p.comparison.model_dump(mode="json") if p.comparison is not None else None,
        "definition": p.definition.to_json(),
        "baseline_source": p.baseline_source,
        "context": reg.render("\n".join(x for x in f.out if x)),  # stages 1 to 3 as the brief will state them
        "stories": cards, "dropped": dropped, "withheld": withheld, "candidates": len(f.found),
        "claims": reg.claims, "evidence": reg.evidence,
    }


def triage_record(plan: dict, order: list[str]) -> dict:
    """Who made each triage call (brief-002 FR-002): code proposed, dropped or capped; P1 kept, dropped or moved."""
    proposed = [c["id"] for c in plan["stories"] if c["proposed"] == "investigate"]
    calls = []
    for c in plan["stories"]:
        if c["proposed"] == "over_cap":
            calls.append({"story": c["id"], "title": c["title"], "outcome": "over_cap", "layer": "code"})
        elif c["id"] not in order:
            calls.append({"story": c["id"], "title": c["title"], "outcome": "dropped", "layer": "human"})
        else:
            moved = [s for s in proposed if s in order].index(c["id"]) != order.index(c["id"])
            calls.append({"story": c["id"], "title": c["title"], "outcome": "moved" if moved else "investigated",
                          "layer": "human" if moved else "code", "position": order.index(c["id"]) + 1})
    for d in plan["dropped"]:
        calls.append({"story": d["territory"], "title": d["territory"],
                      "outcome": "withheld" if d["reason"].startswith("Withheld") else "quiet", "layer": "code"})
    return {"plan_id": plan["plan_id"], "default": order == proposed, "order": list(order), "calls": calls,
            "reviewed_by": "Commercial Analyst (plan review)"}


def stage_flow(plan: dict, record: dict | None, verified: bool) -> list[dict]:
    """The seven stages with run states and actors (brief-002 FR-024; Briefing Architecture §6, §9)."""
    code = lambda name: {"kind": "code", "name": name}  # noqa: E731
    human = lambda name: {"kind": "human", "name": name}  # noqa: E731
    withheld = plan["withheld"]
    stage4_states, stage4_actors, stage4_note = [], [], "Skipped: no candidate story."
    if plan["state"] == "CALENDAR":
        stage3 = (["ROUTINE"], "Calendar week: lower volume is expected, so no story is opened.")
    elif plan["state"] == "ROUTINE":
        stage3 = (["ROUTINE"], "No material change.")
    else:
        stage3 = (["INVESTIGATION_REQUESTED"], "Candidate stories: " + ", ".join(c["title"] for c in plan["stories"]) + ".")
        stage4_states = ["TRIAGE_REVIEW", "INVESTIGATING", "EVIDENCE_RECEIVED"]
        stage4_actors = [code("triage rules (screen, caps, withheld cuts, continuing stories)"),
                         human("Commercial Analyst (plan review)"),
                         code("fixed order of checks (manager off)")]
        kept = [c["title"] for c in record["calls"] if c["outcome"] in ("investigated", "moved")] if record else []
        stage4_note = ("Investigated, in this order: " + (", ".join(kept) or "none") + "."
                       + ("" if not record or record["default"] else " The analyst changed the code plan."))
    return [
        {"stage": 1, "name": "Load and pin", "actors": [code("loader")], "states": ["LOADED"],
         "note": f"Data version {plan['data_version']}."},
        {"stage": 2, "name": "Validation gate", "actors": [code("feed-health gate")],
         "states": ["VALIDATION_WARNING" if withheld else "VALIDATED"],
         "note": ("Withheld: " + _names(withheld) + ".") if withheld else "Every cut passes."},
        {"stage": 3, "name": "Competitive intelligence", "actors": [code("governed KPIs and screen")],
         "states": stage3[0], "note": stage3[1]},
        {"stage": 4, "name": "Triage and investigation", "actors": stage4_actors, "states": stage4_states, "note": stage4_note},
        {"stage": 5, "name": "Narrative", "actors": [code("brief template (claim tokens)")], "states": ["DRAFTED"],
         "note": "Scripted template; agent builds use the constrained writer."},
        {"stage": 6, "name": "Verification", "actors": [code("number and wording checks")],
         "states": ["VERIFIED" if verified else "VERIFICATION_FLAGGED"], "note": "No digit outside a claim token."},
        {"stage": 7, "name": "Review and publish", "actors": [human("Commercial Analyst (approval)")],
         "states": ["IN_REVIEW"], "note": "The Brand Director sees it only after approval."},
    ]
