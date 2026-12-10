"""The fixed catalog of driver checks both lanes share. Each check computes a verdict by code:
supported, ruled_out or insufficient (and, for promotion, not_separable or not_testable), with a sentence whose numbers
are claim tokens."""
from __future__ import annotations

from dataclasses import dataclass

from . import queries as q
from .registry import Registry
from .brands import briefing_brand

DRIVERS = ("access", "promotion", "supply", "competitor", "data")
OWNER = {  # function to involve (Evaluation Pack EV-7.3)
    "access": "market access", "promotion": "sales leadership and marketing",
    "supply": "supply chain and trade", "competitor": "marketing and sales",
    "data": "the data vendor and commercial analytics",
}
DECISION = {  # what a next check unlocks (brief-003 §5 Next checks)
    "access": "whether the plan's coverage change needs a pull-through response",
    "promotion": "whether to change call plans or campaign timing in the territory",
    "supply": "whether to escalate supply with trade partners",
    "competitor": "whether to adjust the response to Metacora",
    "data": "whether the restated week changes any figure already reported",
    "unresolved": "whether to open a deeper review of the territory",
}


@dataclass
class Check:
    driver: str
    verdict: str  # supported | ruled_out | insufficient | not_separable | not_testable (promotion only) | within_range (none is a call on the card)
    text: str  # template with claim tokens
    detail: dict | None = None


def access_events(reg: Registry, terr: str | None, weeks, brand_id: str = "BXA") -> list[dict]:
    """BXA plans whose tier, prior authorization, step therapy or coverage changed in the months of `weeks`."""
    brand_id = briefing_brand(brand_id)
    months = sorted({w[:7] + "-01" for w in weeks})
    sql = f"""
    with a as (select plan_id, territory_id, payer_channel, month, formulary_tier t, prior_authorization pa,
        step_therapy st, covered c, lag(formulary_tier) over w pt, lag(prior_authorization) over w ppa,
        lag(step_therapy) over w pst, lag(covered) over w pc
      from raw.access_status_monthly where product_id = '{brand_id}' window w as (partition by plan_id order by month))
    select plan_id, territory_id, payer_channel, month::varchar, t > pt or pa > ppa or st > pst or c < pc as restricted
    from a where pt is not null and (t <> pt or pa <> ppa or st <> pst or c <> pc)
      and month in ({",".join(f"DATE '{m}'" for m in months)})"""
    if terr and terr != "NATIONAL":
        sql += f" and territory_id = '{terr}'"
    return [dict(plan=r[0], territory=r[1], channel=r[2], month=r[3], restricted=bool(r[4])) for r in reg.rows(sql)]


def competitor_access_events(reg: Registry, terr: str | None, weeks, brand_id: str = "BXA") -> list[dict]:
    """Formulary moves by the other products on a plan in the months of `weeks` (competitive intelligence): a tier,
    prior authorization or step therapy change on a plan the product covered in both months. A product's first or
    dropped coverage is a market entry or exit, which the competitor check reads, so it is not a move here. The
    governed access table holds every product's row per plan, so no product id is named: any product other than the
    brief's own counts. Each event carries `product` and `restricted` (the competitor's coverage got tighter)."""
    brand_id = briefing_brand(brand_id)
    months = sorted({w[:7] + "-01" for w in weeks})
    sql = f"""
    with a as (select plan_id, territory_id, payer_channel, product_id, month, formulary_tier t, prior_authorization pa,
        step_therapy st, covered c, lag(formulary_tier) over w pt, lag(prior_authorization) over w ppa,
        lag(step_therapy) over w pst, lag(covered) over w pc
      from raw.access_status_monthly where product_id <> '{brand_id}' window w as (partition by plan_id, product_id order by month))
    select plan_id, territory_id, payer_channel, month::varchar, product_id, t > pt or pa > ppa or st > pst as restricted
    from a where pt is not null and c = 1 and pc = 1 and (t <> pt or pa <> ppa or st <> pst)
      and month in ({",".join(f"DATE '{m}'" for m in months)})"""
    if terr and terr != "NATIONAL":
        sql += f" and territory_id = '{terr}'"
    return [dict(plan=r[0], territory=r[1], channel=r[2], month=r[3], product=r[4], restricted=bool(r[5])) for r in reg.rows(sql)]


def check_access(reg: Registry, terr: str, W, B, brand_id: str = "BXA", *, pct_format: str = "pct1") -> Check:
    events = access_events(reg, terr, W, brand_id=brand_id)
    if not events:
        return Check("access", "ruled_out", f"Access: ruled out. No {brand_id} access change in the {q.name(terr)} plans in these months.")
    e = events[0]
    plan_w, plan_b = q.mean_weekly(W, plan=e["plan"], product=brand_id), q.mean_weekly(B, plan=e["plan"], product=brand_id)
    change = reg.claim("get_plan_metric", q.pct_change(plan_w, plan_b), pct_format, plan=e["plan"], weeks=len(W))
    lives = reg.claim(
        "lookup_access_events",
        f"select 100.0 * (select max(covered_lives_weight) from raw.dim_plan where plan_id = '{e['plan']}') / "
        f"(select sum(covered_lives_weight) from raw.dim_plan where territory_id = '{terr}')", pct_format, plan=e["plan"])
    move = "added restrictions (tier, prior authorization or step therapy)" if e["restricted"] else "removed restrictions"
    trend = "fell" if e["restricted"] else "rose"
    from .splits import readable  # a reader's name for the plan (brief-008 FR-004); local: splits imports stages, which imports this

    return Check("access", "supported",
                 f"Access: supported. The {readable(e['plan'])} ({lives} of the territory's covered lives) {move} "
                 f"effective {e['month']}. {brand_id} volume on that plan {trend} {change}.", {"plan": e["plan"], "events": events})


def check_promotion(reg: Registry, terr: str, W, B, brand_id: str = "BXA", *, pct_format: str = "pct1") -> Check:
    a = reg.claim("lookup_promo", q.context_mean("promo_activity", "rep_calls_aggregated", W, terr, product=brand_id), "int", territory=terr)
    b = reg.claim("lookup_promo", q.context_mean("promo_activity", "rep_calls_aggregated", B, terr, product=brand_id), "int", territory=terr)
    change = (reg.scalar(q.pct_change(q.context_mean("promo_activity", "rep_calls_aggregated", W, terr, product=brand_id),
                                      q.context_mean("promo_activity", "rep_calls_aggregated", B, terr, product=brand_id))) or 0)
    if change <= -30:
        pct = reg.claim("lookup_promo", q.pct_change(q.context_mean("promo_activity", "rep_calls_aggregated", W, terr, product=brand_id),
                                                      q.context_mean("promo_activity", "rep_calls_aggregated", B, terr, product=brand_id)), pct_format, territory=terr)
        return Check("promotion", "supported",
                     f"Promotion: supported, as an association. Aggregated rep calls averaged {a} a week against {b} in the "
                     f"comparison weeks ({pct} lower). Method: this territory's weeks before, compared with the same weeks elsewhere.")
    return Check("promotion", "ruled_out", f"Promotion: ruled out. Aggregated rep calls held at {a} a week against {b} in the comparison weeks.")


def check_supply(reg: Registry, terr: str, W, B, brand_id: str = "BXA", *, pct_format: str = "pct1") -> Check:
    fill = reg.scalar(q.context_mean("inventory_weekly", "inventory_fill_rate", W, terr, product=brand_id))
    f = reg.claim("lookup_inventory", q.context_mean("inventory_weekly", "inventory_fill_rate", W, terr, product=brand_id), "dec2", territory=terr)
    if fill is not None and fill < 0.90:
        back = reg.claim("lookup_inventory", q.context_mean("inventory_weekly", "distribution_backorder_rate", W, terr, 100, product=brand_id), pct_format, territory=terr)
        return Check("supply", "supported", f"Supply: supported. {brand_id} inventory fill averaged {f} (close to full supply is normal), with {back} of orders backordered.")
    return Check("supply", "ruled_out", f"Supply: ruled out. {brand_id} inventory fill averaged {f}.")


def launch_date(reg: Registry) -> str | None:
    return reg.scalar("select min(effective_start)::varchar from raw.market_basket where product_id = 'BXE'")


def check_competitor(reg: Registry, terr: str, W, B, brand_id: str = "BXA", *, exact_comparison: bool = False,
                     pct_format: str = "pct1") -> Check:
    """Was Metacora already stronger here before the change? Shares inside the affected weeks are not
    compared: when {brand_id} volume drops, competitor share rises mechanically."""
    launched = launch_date(reg)
    if launched is None or launched > W[-1]:
        return Check("competitor", "ruled_out", f"Competitor launch: ruled out. Metacora did not launch until {launched}.")
    if exact_comparison and (not B or B[-1] < launched):
        return Check("competitor", "insufficient",
                     f"Competitor launch: inconclusive. The chosen comparison ends before Metacora launched on {launched}.")
    ref = competitor_weeks(W, B, launched, exact_comparison)
    here, elsewhere = q.share(ref, "BXE", terrs=[terr]), q.share(ref, "BXE", exclude=terr)
    gap = (reg.scalar(here) or 0) - (reg.scalar(elsewhere) or 0)
    h = reg.claim("compare_competitors", here, pct_format, territory=terr, weeks="before the change")
    e = reg.claim("compare_competitors", elsewhere, pct_format, scope="other territories", weeks="before the change")
    if abs(gap) < 3:
        gain = competitor_volume_move(reg, terr, W, ref, brand_id) if ref != list(W) else None
        own = own_availability_cause(reg, terr, W, brand_id) if gain is not None else None
        if gain is not None and own:  # I11: when the brand itself was short or restricted, the rival's gain is its effect
            return Check("competitor", "ruled_out",
                         f"Competitor launch: ruled out as a local cause. Before the change Metacora held {h} of the basket here against {e} elsewhere. "
                         f"Metacora's volume moved here in the period, which follows {brand_id}'s own {own} change.", {"in_period": False, "follows": own})
        if gain is not None:  # brief-011 I11: a gain that starts with the change, read from the competitor's own volume
            new, old = q.mean_weekly(W, terrs=[terr], product="BXE"), q.mean_weekly(ref, terrs=[terr], product="BXE")
            others = [t for t in gain["peers"]]
            c = reg.claim("compare_competitors", q.pct_change(new, old), pct_format, territory=terr, product="BXE", weeks=len(W))
            o = reg.claim("compare_competitors", q.pct_change(q.mean_weekly(W, terrs=others, product="BXE"), q.mean_weekly(ref, terrs=others, product="BXE")),
                          pct_format, scope="other territories", product="BXE", weeks=len(W))
            return Check("competitor", "supported",
                         f"Competitor: supported, as an association. Metacora's weekly prescriptions here {'rose' if gain['change'] > 0 else 'fell'} {c} "
                         f"against its comparison weeks, against {o} in the other territories, while {brand_id} moved the other way. "
                         f"Read from Metacora's own volume, not its share. Before the change Metacora held {h} of the basket here against {e} elsewhere.",
                         {"in_period": True})
        return Check("competitor", "ruled_out",
                     f"Competitor launch: ruled out as a local cause. Before the change Metacora held {h} of the basket here against {e} elsewhere.")
    return Check("competitor", "supported",
                 f"Competitor launch: supported. Before the change Metacora held {h} of the basket here against {e} elsewhere.")


def own_availability_cause(reg: Registry, terr: str, W, brand_id: str = "BXA") -> str | None:
    """brief-011 I11: "supply" or "access" when the brand's own availability changed here in the period (the supply
    check's fill threshold, or an access change on a plan: the two checks' own tests, read without claims). A rival's
    volume gain beside one of them is the effect of patients switching, not the cause of the brand's fall."""
    fill = reg.scalar(q.context_mean("inventory_weekly", "inventory_fill_rate", W, terr, product=brand_id))
    if fill is not None and fill < 0.90:
        return "supply"
    return "access" if access_events(reg, terr, W, brand_id=brand_id) else None


def competitor_volume_move(reg: Registry, terr: str, W, ref, brand_id: str = "BXA") -> dict | None:
    """brief-011 I11: did Metacora's own volume move here in the period, against the brand? Its weekly reportable TRx in
    the territory, the period against the competitor check's stated weeks (`ref`), read by the territory screen's
    materiality rule: the change reaches the series' own normal range (`stages.normal_threshold`) and differs from
    Metacora's change in the other territories by MATERIAL_GAP, so a national ramp after launch is not a local story.
    The brand must have moved the other way over the same weeks. Share inside the period is never compared: it rises
    mechanically when the brand's volume falls. Returns the change, the gap and the peer territories, or None. No claims."""
    from .stages import MATERIAL_GAP, _mean, normal_threshold  # local: stages imports this module

    if not (W and ref):
        return None
    need = [*W, *ref]
    series: dict[str, dict[str, dict[str, float]]] = {"BXE": {}, brand_id: {}}
    for product, t, w, x in reg.rows(f"select product_id, territory_id, week_start::varchar, sum(trx) from {q.RX} "
                                     f"where product_id in ('BXE', '{brand_id}') group by 1, 2, 3"):
        series[product].setdefault(t, {})[w] = float(x)
    own, brand = series["BXE"].get(terr), series[brand_id].get(terr)
    if not own or not brand or not all(w in own and w in brand for w in need):
        return None
    peers = {t: s for t, s in series["BXE"].items() if t != terr and all(w in s for w in need)}
    then, peers_then = _mean([own[w] for w in ref]), sum(_mean([s[w] for w in ref]) for s in peers.values())
    brand_then = _mean([brand[w] for w in ref])
    if not then or not peers_then or not brand_then:
        return None
    change = _mean([own[w] for w in W]) / then - 1
    gap = change - (sum(_mean([s[w] for w in W]) for s in peers.values()) / peers_then - 1)
    brand_change = _mean([brand[w] for w in W]) / brand_then - 1
    flagged_cal = {w for (w,) in reg.rows("select week_start::varchar from raw.calendar where holiday_flag = 1 or plan_year_reset = 1")}
    sold = {w: x for w, x in own.items() if x > 0}  # weeks before launch hold no volume and are no history
    if abs(change) >= normal_threshold(sold, W, flagged_cal) and abs(gap) >= MATERIAL_GAP and gap * change > 0 and change * brand_change < 0:
        return {"change": change, "gap": gap, "peers": sorted(peers)}
    return None


def competitor_weeks(W, B, launched: str, exact: bool) -> list[str]:
    """The weeks the competitor check reads Metacora's share over: the chosen comparison when the analyst picked one,
    else the weeks since launch inside B (the context weeks), else the period itself. One function, so the check
    and the Assumptions sentence that states its weeks cannot disagree."""
    return list(B) if exact else [w for w in B if w >= launched] or list(W)


COMPETITOR_GAIN_SENTENCE = "A gain inside the period is read from its own volume, not its share."  # brief-011 I11


def competitor_assumption(reg: Registry, W, B, *, exact: bool) -> str | None:
    """The Assumptions sentence for the competitor check's weeks (assumptions first: a check that reads other weeks
    than the comparison states them). B is what run_checks passes the check: the context weeks unless chosen."""
    launched = launch_date(reg)
    if exact or not W or launched is None or launched > W[-1]:
        return None  # a chosen comparison is read as stated; its own story line says when it predates the launch
    weeks = competitor_weeks(W, B, launched, exact)
    span = f"the week of {weeks[0]}" if len(weeks) == 1 else f"{weeks[0]} to {weeks[-1]}"
    return f"Metacora's local share: {span}. {COMPETITOR_GAIN_SENTENCE}"


COMPETITOR_FLOOR = 5.0  # basket share (points) below which Metacora is not a national story


def check_competitor_national(reg: Registry, W) -> Check:
    """The national competitor check (brief-010 FR-006): is Metacora a material part of the basket on the brief's
    weeks? Supported once it has launched and holds at least the floor; ruled out before launch or below it.
    The text states no number, so it adds no claim; the card's own claims carry the shares."""
    launched = launch_date(reg)
    if launched is None or launched > W[-1]:
        return Check("competitor", "ruled_out", "Competitor launch: ruled out. Metacora had not launched in these weeks.")
    if (reg.scalar(q.share(W, "BXE")) or 0) < COMPETITOR_FLOOR:
        return Check("competitor", "ruled_out", "Competitor launch: ruled out. Metacora's basket share is below the floor for a national story.")
    return Check("competitor", "supported", "Competitor launch: supported. Metacora holds a material share of the basket.")


def check_data(reg: Registry, terr: str, W, B, brand_id: str = "BXA") -> Check:
    weeks = sorted(set(W) | set(B))
    flagged = reg.scalar(f"select count(*) from reporting.v_feed_health where territory_id = '{terr}' and health_status = 'FLAG' "
                         f"and week_start in {q._dates(weeks)}")
    if flagged:
        n = reg.claim("validate_feed", f"select count(*) from reporting.v_feed_health where territory_id = '{terr}' "
                      f"and health_status = 'FLAG' and week_start in {q._dates(weeks)}", "int", territory=terr)
        return Check("data", "insufficient", f"Data artifact: not ruled out. {n} {q.name(terr)} cut(s) in these weeks fail the feed gate.")
    return Check("data", "ruled_out", f"Data artifact: ruled out. Every {q.name(terr)} cut in these weeks passes the feed gate.")


def confidence(checks: list[Check]) -> tuple[str, str]:
    """High: one supported, every other ruled out. Medium: one supported with others open, or several
    supported. Low: none supported, so the agent abstains. Promotion alone is an association: Medium at most.
    A promotion that cannot be separated from a supported driver is an open alternative: that driver stays a candidate,
    never the sole leader, and the lead says so. A promotion that did not move (not_testable) is no competing explanation
    of the change, so it does not hold a story below High, though it is never called ruled out."""
    supported = [c for c in checks if c.verdict == "supported"]
    if not supported:
        return "Low", "unresolved, investigate next"
    if len(supported) == 1 and all(c.verdict in ("ruled_out", "not_testable") for c in checks if c is not supported[0]):
        level = "Medium" if supported[0].driver == "promotion" else "High"
    else:
        level = "Medium"
    lead = " and ".join(c.driver for c in supported)
    tangled = next((c for c in checks if c.driver == "promotion" and c.verdict == "not_separable"), None)
    if tangled is not None:
        lead += "; promotion cannot be separated from " + " and ".join(
            dict.fromkeys(d for d in ((tangled.detail or {}).get("promotion") or {}).get("separable_from") or [c.driver for c in supported]))
    return level, lead


def context_baseline(W, B) -> list[str]:
    """Reference weeks for context checks: at least 13, so a gap already under way in the last few weeks
    cannot hide itself in its own baseline."""
    return B if len(B) >= 13 else [q.shift(W[0], -i) for i in range(13, 0, -1)]


def run_checks(reg: Registry, terr: str, W, B, brand_id: str = "BXA", *,
               use_selected_baseline: bool = False, pct_format: str = "pct1") -> list[Check]:
    ref = B if use_selected_baseline else context_baseline(W, B)  # competitor only; its weeks are stated (memo.assumptions)
    return [check_data(reg, terr, W, B, brand_id), check_access(reg, terr, W, B, brand_id, pct_format=pct_format),
            check_promotion(reg, terr, W, B, brand_id, pct_format=pct_format), check_supply(reg, terr, W, B, brand_id, pct_format=pct_format),
            check_competitor(reg, terr, W, ref, brand_id, exact_comparison=use_selected_baseline, pct_format=pct_format)]
