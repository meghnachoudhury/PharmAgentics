"""Extra checks after the rules investigate (fcst-002, the advisor experiment). A fixed menu of checks that code runs;
each adds a sentence to "Extra checks" or rules a driver out on a territory's card. No check can accept a driver or
overturn a verdict the rules reached. Who chooses the checks is the experiment:

    run(case, "all")            every check, every question (arm B)
    run(case, "model", spec)    the model reads the verdict cards and picks checks from the menu (arm C)

Every sentence is written by code and holds no digit except an ISO date."""
from __future__ import annotations

import json
import os
from typing import Annotated

from pharmagentics.tools.queries import REASONS, name, shift

from . import sql as S
from .engine import OWNER, Case, no_digits

ADVISOR_SECONDS = float(os.environ.get("FORECAST_ADVISOR_SECONDS", "60"))
NEAR_WEEKS = 2        # a holiday this many weeks either side of the asked weeks is named
FEED_WEEKS = 13       # feed problems this many weeks either side are named
REF_WEEKS = 6         # final weeks before the asked weeks that set a territory's competitor share
SHARE_SLACK = 0.5     # percentage points: a share this close to the peers' range counts as inside it

CHECKS = {
    "competitor_local": "For a territory with its own miss: was a competitor's share there out of line with the other "
                        "territories in the final weeks before these weeks? In line rules the competitor out as that "
                        "territory's local driver.",
    "holiday_nearby": "Does a holiday fall just before or after these weeks, where an analyst might wrongly expect it "
                      "to explain the miss?",
    "data_elsewhere": "Are other weeks near these, or other territories, flagged by the feed (duplicates, missing keys, "
                      "restatements), so the analyst knows which nearby numbers are not final?",
    "owners_ruled_out": "For each driver ruled out, name the team that would know of it, so they can confirm nothing "
                        "was missed.",
}


def run(case: Case, by: str, spec: str | None = None) -> dict:
    """Run the checks `by` chooses; return what was chosen and why, for the trajectory."""
    if by == "model" and spec:
        chosen, why, calls = choose(case, spec)
    else:
        chosen, why, calls = list(CHECKS), "every check runs", 0
    for c in chosen:
        lines = globals()[f"_{c}"](case)
        case.advice += [{"check": c, "text": no_digits_but_dates(t)} for t in lines]
    if chosen:
        case.decide("model" if by == "model" and spec else "rules", "extra_checks", ", ".join(chosen), why)
    return {"by": by, "chosen": chosen, "llm_calls": calls}


def no_digits_but_dates(text: str) -> str:
    from pharmagentics.tools.registry import digits_outside_tokens

    if digits_outside_tokens(text):
        raise AssertionError(f"an extra check wrote a digit: {text!r}")
    return text


# ---- the checks ------------------------------------------------------------------------------------------------
def _ref_weeks(case: Case, launch: str) -> list[str]:
    """The final weeks just before the asked weeks, after the launch, with no provisional actual anywhere."""
    bad = {w for (w,) in case.reg.rows(f"select distinct week_start::varchar from {S.FVA} where product_id = '{S.BRAND}' "
                                       "and actual_is_provisional = 1")}
    out, w = [], shift((case.usable or case.weeks)[0], -1)
    for _ in range(REF_WEEKS * 2):
        if w < launch or w < case.first:
            break
        if w not in bad:
            out.append(w)
            if len(out) == REF_WEEKS:
                break
        w = shift(w, -1)
    return sorted(out)


def _competitor_local(case: Case) -> list[str]:
    if case.abstained or not case.usable:
        return []  # attribution is withheld, so there is no local miss to explain
    case.discover()
    comps = [e for e in case._found or [] if e.driver == "competitor"]
    local = {e.territory for e, _ in case.accepted() if e.territory != "ALL"}
    if case.cut != "NATIONAL":
        local.add(case.cut)
    lines = []
    for ep in comps:
        ref = _ref_weeks(case, ep.signal["launched"])
        if len(ref) < 3:
            continue
        pid, pname = ep.signal["product"], ep.label.split(" launch")[0]
        for t in sorted(local):
            peers = case.peers(t, ref)
            mine = case.reg.scalar(S.product_share(ref, pid, [t]))
            others = [case.reg.scalar(S.product_share(ref, pid, [p])) for p in peers]
            others = [x for x in others if x is not None]
            if mine is None or len(others) < 3:
                continue
            span = f"the final weeks before these ({ref[0]} to {ref[-1]})"
            if mine <= max(others) + SHARE_SLACK:
                case.advised_out.setdefault(t, set()).add("competitor")
                lines.append(f"{pname}'s share in {name(t)} over {span} was in line with the other territories or "
                             f"below them, so {pname} does not explain {_possessive(name(t))} own miss.")
            else:
                lines.append(f"{pname}'s share in {name(t)} over {span} was above every other territory's; check "
                             f"whether it took more of {name(t)} than elsewhere.")
    return lines


def _holiday_nearby(case: Case) -> list[str]:
    W = case.usable or case.weeks
    if not W:
        return []
    near = {shift(W[0], -i): "before" for i in range(1, NEAR_WEEKS + 1)}
    near.update({shift(W[-1], i): "after" for i in range(1, NEAR_WEEKS + 1)})
    rows = case.reg.rows(f"select week_start::varchar, holiday_name from raw.calendar where holiday_flag = 1 "
                         f"and week_start in {S.dates(list(near))} order by 1")
    return [f"{_holiday(h)} falls in the week of {w}, {near[w]} these weeks, so it is "
            "not part of this miss." for w, h in rows if w not in case.weeks]


def _data_elsewhere(case: Case) -> list[str]:
    W = case.weeks
    if not W:
        return []
    lo, hi = shift(W[0], -FEED_WEEKS), shift(W[-1], FEED_WEEKS)
    rows = case.reg.rows("select week_start::varchar, territory_id, flag_reasons from reporting.v_feed_health "
                         f"where health_status = 'FLAG' and week_start between DATE '{lo}' and DATE '{hi}' order by 1, 2")
    provisional = set(case.reg.rows(f"select week_start::varchar, territory_id from {S.FVA} where product_id = "
                                    f"'{S.BRAND}' and actual_is_provisional = 1 and week_start between DATE '{lo}' "
                                    f"and DATE '{hi}'"))
    lines = []
    for w, t, fr in rows:
        if w in W and (case.cut in (t, "NATIONAL")):
            continue  # already in the data checks
        reasons = ", ".join(REASONS.get(r, r.lower().replace("_", " ")) for r in (fr or "").split(";") if r)
        status = ("its actual there is provisional, so do not read it as a market change" if (w, t) in provisional
                  else "its actual there is final, but check the flag before comparing with that week")
        lines.append(f"Nearby, {name(t)} in the week of {w} is flagged by the feed ({reasons}); {status}.")
    return lines


LABELS = {"access": "payer access change", "supply": "supply shortfall", "promotion": "rep coverage lapse"}


def _owners_ruled_out(case: Case) -> list[str]:
    card = next((c for c in case.cards() if c["territory"] == case.cut), None)
    if not card:
        return []
    where = "anywhere" if case.cut == "NATIONAL" else f"in {name(case.cut)}"
    return [f"{OWNER[d]}: no {LABELS[d]} for the brand appears {where} in these weeks; confirm none is known."
            for d in ("access", "supply", "promotion") if d in card["drivers_ruled_out"]]


def _holiday(h: str | None) -> str:
    words = (h or "a holiday").replace("_", " ").title()
    return words[:-len(" Week")] if words.endswith(" Week") else words


def _possessive(n: str) -> str:
    return n + ("'" if n.endswith("s") else "'s")


# ---- the model chooses -----------------------------------------------------------------------------------------
PROMPT = """You advise an analyst who explains why the weekly TRx forecast for a brand missed the actual. Fixed rules
have already investigated; their verdicts are below as cards (one per territory: the direction of its miss, the
drivers supported and those ruled out). You cannot change a verdict. You may ask for extra checks from this menu,
which code runs:
{menu}

Call run_checks exactly once with the ids of the checks that would make this answer more complete or more
defensible for the question asked, and a short reason in words (no digits). Choose none if none would help."""


def _brief(case: Case) -> str:
    cards = case.cards()
    return json.dumps({"question": case.scope.question, "intent": case.scope.intent, "territory": case.cut,
                       "weeks": [case.weeks[0], case.weeks[-1]] if case.weeks else [],
                       "provisional_weeks_set_aside": case.provisional, "attribution_withheld": bool(case.abstained),
                       "feed_flags_in_these_weeks": [{"territory": f["territory"], "reasons": f["reasons"]} for f in case.flags],
                       "cards": cards})


def choose(case: Case, spec: str) -> tuple[list[str], str, int]:
    from agent_framework import Agent, tool

    from pharmagentics.llm import chat_client

    from .models import options, run_closing

    got: dict = {}

    @tool
    def run_checks(checks: Annotated[list[str], "Check ids from the menu"],
                   reason: Annotated[str, "Why, in words"] = "") -> str:
        """Ask code to run these extra checks."""
        got.update(checks=checks, reason=reason)
        return "Recorded. Stop."

    menu = "\n".join(f"- {k}: {v}" for k, v in CHECKS.items())
    agent = Agent(client=(client := chat_client(spec)), name="advisor", instructions=PROMPT.format(menu=menu),
                  tools=[run_checks], default_options=options(spec))
    try:
        run_closing(client, agent.run(_brief(case)), ADVISOR_SECONDS)
    except Exception:  # noqa: BLE001 - no usable choice: no extra checks, and the trajectory says so
        return [], "the model gave no usable choice", 1
    chosen = [c for c in dict.fromkeys(got.get("checks") or []) if c in CHECKS]
    try:
        why = no_digits(" ".join(str(got.get("reason") or "").split())[:300] or "the model chose these")
    except Exception:  # noqa: BLE001 - a reason with a digit is replaced, never shown
        why = "the model chose these"
    return chosen, why, 1
