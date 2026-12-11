"""Role-based access (core-007). The server decides every view from the signed-in role.

The policy lives in roles.json. A signed-in user is a Principal kept in the signed
session cookie (see auth.py); its role names come from Keycloak realm roles, or from
the stand-in identities in development mode.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from fastapi import HTTPException, Request

POLICY_FILE = Path(__file__).with_name("roles.json")
ANALYST, LEADERSHIP, INSIGHTS, MARKETER, FORECASTING = "analyst", "leadership", "insights", "marketer", "forecasting"


@dataclass(frozen=True)
class Role:
    name: str
    lane: str
    persona: str
    label: str
    views: tuple[str, ...]
    actions: tuple[str, ...]
    states: tuple[str, ...] = ()  # Briefing: the review states of a brief this role may list and open (brief-005)


@lru_cache(maxsize=1)
def policy() -> dict:
    return json.loads(POLICY_FILE.read_text(encoding="utf-8"))


def roles() -> dict[str, Role]:
    return {name: Role(name, r["lane"], r["persona"], r["label"], tuple(r["views"]), tuple(r["actions"]), tuple(r.get("states", ())))
            for name, r in policy()["roles"].items()}


def test_views() -> dict[str, dict[str, str]]:
    """What the test login can look at: each choice names the persona it acts as in each lane (a lane with none is absent)."""
    return (policy().get("test_role") or {}).get("views", {})


def test_role() -> str | None:
    """The realm role of the test login, which switches between the analyst and the leadership roles."""
    return (policy().get("test_role") or {}).get("name")


def known_role_names() -> set[str]:
    return set(roles()) | ({test_role()} - {None})


def lane_available(lane: str) -> bool:
    return bool(policy()["lanes"].get(lane, {}).get("available"))


@dataclass(frozen=True)
class Principal:
    sub: str
    name: str
    role_names: tuple[str, ...]
    view_as: str = ANALYST  # the test login only: which persona it is looking at (a key of test_views())
    brand_grants: tuple[str, ...] = ()

    @property
    def is_tester(self) -> bool:
        return test_role() in self.role_names

    def role(self, lane: str) -> Role | None:
        """The user's role in a lane. Roles not in the policy are ignored; if a user holds two roles
        in one lane by mistake, the more restricted one (fewer views) applies. The test login gets the
        lane's role of the persona it has chosen to view as (none if the lane has no such persona)."""
        if self.is_tester:
            persona = test_views().get(self.view_as, {}).get(lane)
            return next((r for r in roles().values() if r.lane == lane and r.persona == persona), None)
        known = [r for n, r in roles().items() if n in self.role_names and r.lane == lane]
        return min(known, key=lambda r: (len(r.views), r.name)) if known else None

    def tag(self) -> dict:
        """Marks events and feedback from the test login so UAT results can leave them out."""
        return {"test": True} if self.is_tester else {}

    @property
    def lanes(self) -> list[Role]:
        return [r for lane in ("briefing", "forecast") if (r := self.role(lane))]


def principal(request: Request) -> Principal | None:
    user = request.session.get("user")
    if not user:
        return None
    view_as = user.get("view_as") if user.get("view_as") in test_views() else ANALYST
    return Principal(user["sub"], user.get("name", ""), tuple(user.get("roles", [])), view_as,
                     tuple(user.get("brand_grants", [])))


def require_user(request: Request) -> Principal:
    p = principal(request)
    if p is None:
        raise HTTPException(status_code=401, detail="Sign in first.")
    return p


def require_briefing(request: Request) -> tuple[Principal, Role]:
    p = require_user(request)
    role = p.role("briefing")
    if role is None:
        raise HTTPException(status_code=403, detail="Your account has no Briefing role.")
    return p, role


def require_forecast(request: Request) -> tuple[Principal, Role]:
    p = require_user(request)
    role = p.role("forecast")
    if role is None:
        raise HTTPException(status_code=403, detail="Your account has no Forecast role.")
    from .brand_access import require_forecast as require_forecast_brand

    require_forecast_brand(p)  # a grant for a brand with a forecast series (Cardiovela, Lipidara); records check their own
    return p, role


def evaluation_lanes(p: Principal) -> set[str]:
    """The effective lanes whose Evaluation data this account may see."""
    return {
        r.lane
        for r in p.lanes
        if r.name != "forecast-viewer" and (p.is_tester or r.lane == "forecast" or "evaluation" in r.actions)
    }


def can_evaluate(p: Principal) -> bool:
    """Evaluation is available to the tester, P1, P2 and the Forecast business personas."""
    return p.is_tester or bool(evaluation_lanes(p))


def allow(role: Role, action: str) -> None:
    if action not in role.actions:
        raise HTTPException(status_code=403, detail=f"The {role.label} role cannot {action}.")


def view_for(role: Role, requested: str | None) -> str:
    """Default to the role's first view; refuse a view the role does not hold (FR-004)."""
    if requested is None:
        return role.views[0]
    if requested not in role.views:
        raise HTTPException(status_code=403, detail=f"The {role.label} role cannot open the {requested} view.")
    return requested


def pseudonym(sub: str) -> str:
    """Stable participant ID for UAT events; never the name or email (FR-025)."""
    key = (os.environ.get("PHARMAGENTICS_PSEUDONYM_KEY") or os.environ.get("PHARMAGENTICS_SESSION_SECRET") or "dev").encode()
    return "u-" + hmac.new(key, sub.encode(), hashlib.sha256).hexdigest()[:12]
