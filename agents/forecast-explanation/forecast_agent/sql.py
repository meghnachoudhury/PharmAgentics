"""SQL builders for the Forecast lane. Every number in an answer is one of these queries, run through the
governed Registry, so an evidence item can be re-run on the pinned data and must give the same value."""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar

from pharmagentics.tools.brands import FORECAST_BRANDS, PRODUCTS, forecast_brand
from pharmagentics.tools.queries import RX

# The brand every Forecast query, sentence and prompt is about (core-010). One run is about one brand: the API sets it
# with use_brand() for the run, its follow-ups and its report, and S.BRAND, S.BRAND_NAME and S.BRAND_LABEL read it.
# A context variable, so two runs about different brands in two threads never see each other's brand; the agent
# framework runs tools through asyncio.to_thread, which carries it. Unset, it is the first forecast brand, Cardiovela.
_BRAND: ContextVar[str] = ContextVar("forecast_brand", default=FORECAST_BRANDS[0])


def brand() -> str:
    return _BRAND.get()


@contextmanager
def use_brand(value: str | None):
    """Everything inside is about this brand. It must have a forecast series (it is put into SQL)."""
    token = _BRAND.set(forecast_brand(value or FORECAST_BRANDS[0]))
    try:
        yield
    finally:
        _BRAND.reset(token)


def __getattr__(attr: str) -> str:
    if attr == "BRAND":
        return brand()
    if attr == "BRAND_NAME":
        return PRODUCTS[brand()]
    if attr == "BRAND_LABEL":
        return f"{PRODUCTS[brand()]} ({brand()})"
    raise AttributeError(attr)


FVA = "raw.forecast_vs_actual_weekly"
TERRITORIES = ["NEW_ENGLAND", "MID_ATLANTIC", "GREAT_LAKES", "SOUTHEAST", "SOUTH_CENTRAL", "MOUNTAIN", "PACIFIC", "NORTHWEST"]


def dates(weeks) -> str:
    return "(" + ",".join(f"DATE '{w}'" for w in weeks) + ")"


def _terrs(cut) -> str:
    """A cut is NATIONAL, one territory id, or a list of territory ids."""
    if isinstance(cut, str):
        return f"territory_id = '{cut}'"
    return "territory_id in (" + ",".join(f"'{t}'" for t in cut) + ")"


def fva(col: str, weeks, cut="NATIONAL") -> str:
    return (f"select coalesce(sum({col}), 0) from {FVA} where product_id = '{brand()}' and {_terrs(cut)} "
            f"and week_start in {dates(weeks)}")


def pct_of_forecast(weeks, cut="NATIONAL") -> str:
    return f"select 100.0 * ({fva('variance_trx', weeks, cut)}) / nullif(({fva('forecast_trx', weeks, cut)}), 0)"


def rate(weeks, cut) -> str:
    """Miss as a fraction of forecast."""
    return f"({fva('variance_trx', weeks, cut)}) / nullif(({fva('forecast_trx', weeks, cut)}), 0)"


def excess(terr: str, weeks, controls: list[str]) -> str:
    """The territory's miss beyond what the control territories' miss rate predicts for its forecast."""
    return (f"select ({fva('variance_trx', weeks, terr)}) - ({fva('forecast_trx', weeks, terr)}) * "
            f"({rate(weeks, controls)})")


def at_rate(terr_or_cut, weeks, controls: list[str]) -> str:
    """What the control territories' miss rate predicts for this cut's forecast."""
    return f"select ({fva('forecast_trx', weeks, terr_or_cut)}) * ({rate(weeks, controls)})"


def pct_rate(weeks, cut) -> str:
    return f"select 100.0 * {rate(weeks, cut)}"


def share_of(part_sql: str, whole_sql: str) -> str:
    return f"select 100.0 * ({part_sql}) / nullif(({whole_sql}), 0)"


def bias_rate(launch: str) -> str:
    """The national forecast's usual error before the competitor launch, on final actuals only."""
    return (f"(select sum(variance_trx) / nullif(sum(forecast_trx), 0) from {FVA} where product_id = '{brand()}' "
            f"and territory_id = 'NATIONAL' and actual_is_provisional = 0 and week_start < DATE '{launch}')")


def bias(weeks, cut, launch: str) -> str:
    return f"select ({fva('forecast_trx', weeks, cut)}) * {bias_rate(launch)}"


def bxa_share(weeks, terrs: list[str]) -> str:
    return (f"select 100.0 * sum(trx) filter (where product_id = '{brand()}') / nullif(sum(trx), 0) from {RX} "
            f"where week_start in {dates(weeks)} and {_terrs(terrs)}")


def product_share(weeks, product: str, terrs: list[str]) -> str:
    return (f"select 100.0 * sum(trx) filter (where product_id = '{product}') / nullif(sum(trx), 0) from {RX} "
            f"where week_start in {dates(weeks)} and {_terrs(terrs)}")


def share_loss(weeks, pre, terrs: list[str]) -> str:
    """Relative change in the brand's basket share against the weeks before launch, as a fraction."""
    return f"(({bxa_share(weeks, terrs)}) / nullif(({bxa_share(pre, terrs)}), 0) - 1)"


def competitor(weeks, cut, pre, terrs: list[str]) -> str:
    """The share loss applied to the forecast: what the forecast would have lost had the basket held to plan."""
    return f"select ({fva('forecast_trx', weeks, cut)}) * {share_loss(weeks, pre, terrs)}"


def minus(total_sql: str, parts: list[str]) -> str:
    if not parts:
        return total_sql
    return f"select ({total_sql}) - " + " - ".join(f"({p})" for p in parts)


def context_mean(table: str, col: str, weeks, terr: str, scale: float = 1.0) -> str:
    return (f"select {scale} * avg({col}) from raw.{table} where product_id = '{brand()}' and territory_id = '{terr}' "
            f"and week_start in {dates(weeks)}")


def monthly_national_pct(start: str, end: str) -> str:
    """The national miss as a share of forecast over final weeks only: a provisional actual never enters a trend."""
    return (f"select 100.0 * sum(variance_trx) / nullif(sum(forecast_trx), 0) from {FVA} where product_id = '{brand()}' "
            f"and territory_id = 'NATIONAL' and actual_is_provisional = 0 and week_start between DATE '{start}' and DATE '{end}'")


def provisional_national_weeks(start: str, end: str) -> str:
    return (f"select week_start::varchar from {FVA} where product_id = '{brand()}' and territory_id = 'NATIONAL' "
            f"and actual_is_provisional = 1 and week_start between DATE '{start}' and DATE '{end}' order by 1")


# ---- segment splits (where an unexplained gap sits) ---------------------------------------------------------------
SEG_DIMS = {"channel": "payer_channel", "specialty": "hcp_specialty", "plan": "plan_id"}


def seg_weekly(weeks, dim: str, seg: str, own: str | None, channel: str | None = None) -> str:
    """Average weekly TRx of the brand of one segment: in territory `own`, or in every other territory when `own` starts with '!'.
    A plan exists in one territory only, so its peers are the same payer channel elsewhere."""
    col = SEG_DIMS[dim]
    if own and own.startswith("!"):
        where = f"territory_id <> '{own[1:]}'"
        seg_sql = f"payer_channel = '{channel}'" if dim == "plan" else f"{col} = '{seg}'"
    else:
        where = f"territory_id = '{own}'"
        seg_sql = f"{col} = '{seg}'"
    return (f"select coalesce(sum(trx), 0) / {len(weeks)}.0 from {RX} where product_id = '{brand()}' and {where} "
            f"and {seg_sql} and week_start in {dates(weeks)}")


def seg_change(weeks, base, dim, seg, own, channel=None) -> str:
    return f"select 100.0 * (({seg_weekly(weeks, dim, seg, own, channel)}) / nullif(({seg_weekly(base, dim, seg, own, channel)}), 0) - 1)"


def seg_excess(weeks, base, dim, seg, terr, channel=None) -> str:
    """The segment's TRx over the weeks beyond what its peers' change since the baseline predicts."""
    own_w, own_b = seg_weekly(weeks, dim, seg, terr), seg_weekly(base, dim, seg, terr)
    peer_w, peer_b = seg_weekly(weeks, dim, seg, "!" + terr, channel), seg_weekly(base, dim, seg, "!" + terr, channel)
    return f"select {len(weeks)} * (({own_w}) - ({own_b}) * ({peer_w}) / nullif(({peer_b}), 0))"
