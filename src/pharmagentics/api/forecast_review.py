"""Who reviews a Forecast report, and how their decisions add up (fcst-002 FR-024).

The Forecast lane has two leaders, side by side rather than one above the other (docs/planning/user-stories.md,
Part B): the Brand Manager (BM) acts on the commercial side of a miss, the Forecasting Manager (FM) on the forecast
itself. The Commercial Analyst sends each report to one or both. Each recipient approves, returns or rejects on
their own; the report is approved once every recipient has approved it, goes back to the analyst on any return,
and is rejected on any rejection. A resubmission clears the earlier decisions: the content changed.

A record (a report, or an older form run) keeps ``recipients`` (personas) and ``decisions`` (persona -> decision).
One saved before 2026-12-10 has neither: it was sent to the Brand Manager, the only reviewer then.
"""
from __future__ import annotations

from fastapi import HTTPException

from . import forecast_store, rbac
from .store import now

REVIEWERS = {"BM": "Brand Manager", "FM": "Forecasting Manager"}  # persona -> label, in the order they are shown
DECISIONS = ("approved", "returned", "rejected")


def recipients(record: dict) -> list[str]:
    return list(record.get("recipients") or ["BM"])


def decisions(record: dict) -> dict[str, dict]:
    return dict(record.get("decisions") or {})


def addressed_to(role: rbac.Role, record: dict) -> bool:
    """Analysts see every record, viewers see approved records, and reviewers see records sent to them."""
    if "run" in role.actions:
        return True
    if role.name == "forecast-viewer":
        return record.get("review_status") == forecast_store.APPROVED
    return record.get("review_status") != forecast_store.NOT_SUBMITTED and role.persona in recipients(record)


def waits_for(role: rbac.Role, record: dict) -> bool:
    """Whether this leader still has to decide on it."""
    return (record.get("review_status") == forecast_store.PENDING and role.persona in recipients(record)
            and role.persona not in decisions(record))


def chosen(asked: list[str] | None, suggested: list[str]) -> list[str]:
    """The recipients the analyst picked (known personas, in display order), or the suggestion when none were given."""
    if asked is None:
        return suggested
    picked = [p for p in REVIEWERS if p in set(asked)]
    if not picked or len(asked) != len(picked):  # an unknown or repeated persona is a mistake, not a choice
        raise HTTPException(status_code=422, detail="Send it to the Brand Manager, the Forecasting Manager, or both.")
    return picked


def start(record: dict, to: list[str], by: str) -> None:
    """Submitted (or resubmitted) to these recipients: earlier decisions are cleared."""
    record.update(review_status=forecast_store.PENDING, recipients=to, decisions={}, submitted_by=by, submitted_at=now(),
                  reviewed_by=None, reviewed_at=None, review_decision=None, review_note=None)


def decide(record: dict, role: rbac.Role, decision: str, note: str | None, by: str, flags: list[dict] | None = None) -> None:
    """One recipient's decision, and what it makes of the whole review."""
    if record.get("review_status") != forecast_store.PENDING:
        raise HTTPException(status_code=409, detail=f"Only a submitted item can be reviewed; this one is "
                                                    f"{str(record.get('review_status')).replace('_', ' ')}.")
    if role.persona not in recipients(record):
        raise HTTPException(status_code=403, detail="This was not sent to you for review.")
    if role.persona in decisions(record):
        raise HTTPException(status_code=409, detail="You have already decided on this version.")
    mine = {"decision": decision, "by": by, "at": now(), "note": note}
    if flags:  # numbers marked as wrong, on the version decided (a report's; a form run has no versions)
        mine.update(flags=flags, version=record.get("current"))
    record["decisions"] = {**decisions(record), role.persona: mine}
    record.update(reviewed_by=by, reviewed_at=now())
    if decision in ("rejected", "returned"):
        # The analyst reads why; a return from either leader brings it back, a rejection ends it.
        record.update(review_status=decision, review_decision=decision,
                      review_note=f"{REVIEWERS[role.persona]}: {note}" if note else None)
    elif all(decisions(record).get(p, {}).get("decision") == "approved" for p in recipients(record)):
        record.update(review_status=forecast_store.APPROVED, review_decision="approved", review_note=None)


def view(record: dict, role: rbac.Role | None = None) -> dict:
    """The review fields a screen shows: who it went to and what each decided."""
    d = decisions(record)
    out = {"recipients": [{"persona": p, "label": REVIEWERS[p], "decision": (d.get(p) or {}).get("decision"),
                           "at": (d.get(p) or {}).get("at"), "note": (d.get(p) or {}).get("note"),
                           "flags": (d.get(p) or {}).get("flags") or [], "flagged_version": (d.get(p) or {}).get("version")}
                          for p in recipients(record) if p in REVIEWERS]}
    if role is not None:
        out["awaits_you"] = waits_for(role, record)
    return out


# The suggestion follows the report's own "What to check next": an owner on the forecast side points to the Forecasting
# Manager, a commercial owner to the Brand Manager. The analyst can change it.
_FORECAST_SIDE = ("Forecasting",)
_COMMERCIAL_SIDE = ("Market access", "Sales leadership", "Supply chain")


def suggest(reports: list[dict]) -> dict:
    """Who a report should go to, with the reason for each, from the investigations it is built on."""
    fm = bm = None
    for rep in reports:
        if rep.get("intent") == "assumptions":
            fm = fm or "it asks whether forecast assumptions should be reviewed"
        for item in rep.get("what_to_check") or []:
            owner = str(item.get("owner") or "")
            if owner.startswith(_FORECAST_SIDE):
                fm = fm or "it raises a forecast assumption to review"
            elif owner.startswith(_COMMERCIAL_SIDE):
                bm = bm or "it names local commercial drivers to follow up"
    if not fm and not bm:
        bm = "the Brand Manager reviews a forecast explanation by default"
    reasons = {p: r for p, r in (("BM", bm), ("FM", fm)) if r}
    return {"recipients": [p for p in REVIEWERS if p in reasons], "reasons": reasons}
