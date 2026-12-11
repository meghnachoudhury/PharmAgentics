"""Sign-in (core-007 FR-011 to FR-015). The server holds the session; the browser only gets a
signed, HTTP-only cookie, so no token reaches the frontend code.

PHARMAGENTICS_AUTH selects the mode:
- "oidc" (default): authorization-code flow with PKCE against Keycloak. Needs
  PHARMAGENTICS_OIDC_ISSUER (the public realm URL), PHARMAGENTICS_OIDC_CLIENT_ID and
  PHARMAGENTICS_OIDC_CLIENT_SECRET. PHARMAGENTICS_OIDC_METADATA_URL optionally points at an
  internal address for the discovery document (docker-compose: http://keycloak:8080/...).
- "dev": stand-in identities, one per role, for local work and tests. Refused on Cloud Run.
"""
from __future__ import annotations

import html
import logging
import os
from urllib.parse import urlencode
from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from . import brand_access, rbac

router = APIRouter()
logger = logging.getLogger(__name__)

# The display name is the persona's first name (the app greets by it; brief-008 FR-012 shows the name only):
# Ace is the analyst in both lanes, Marcus the Insights Manager, Diana the Brand Director, Magdalena the Marketer,
# Miranda the Brand Manager, Farah the Forecasting Manager. The roles tell the stand-ins apart on the sign-in page. Every Briefing login holds both
# brand grants, as in the realm (core-010; Session 2026-11-27); Forecast logins hold both since Lipidara's forecast series (2026-12-09).
DEV_USERS = {
    "dev-analyst": ("Ace", ["briefing-analyst", "forecast-viewer", "brand-bxa", "brand-bxc"]),
    "dev-insights": ("Marcus", ["briefing-insights", "forecast-viewer", "brand-bxa", "brand-bxc"]),
    "dev-director": ("Diana", ["briefing-director", "forecast-viewer", "brand-bxa", "brand-bxc"]),
    "dev-marketer": ("Magdalena", ["briefing-marketer", "forecast-viewer", "brand-bxa", "brand-bxc"]),
    "dev-analyst-no-brands": ("No brands", ["briefing-analyst"]),  # a fixture: the analyst role with no brand grant (tests, "No brand access")
    "dev-forecast-analyst": ("Ace", ["forecast-analyst", "brand-bxa", "brand-bxc"]),
    "dev-forecast-manager": ("Miranda", ["forecast-manager", "brand-bxa", "brand-bxc"]),
    "dev-forecast-forecasting": ("Farah", ["forecast-forecasting", "brand-bxa", "brand-bxc"]),
    # Like uat-tester in the Keycloak realm: four Briefing personas, three Forecast personas, and Forecast Viewer.
    "dev-tester": ("Tester", ["tester", "brand-bxa", "brand-bxc"]),
    "dev-norole": ("No role", []),
}


def mode() -> str:
    m = os.environ.get("PHARMAGENTICS_AUTH", "oidc")
    if m == "dev" and os.environ.get("K_SERVICE"):
        raise RuntimeError("PHARMAGENTICS_AUTH=dev is refused on Cloud Run; use oidc.")
    return m


_oauth = None


def _client():
    global _oauth
    if _oauth is None:
        from authlib.integrations.starlette_client import OAuth

        issuer = os.environ.get("PHARMAGENTICS_OIDC_ISSUER", "").rstrip("/")
        client_id = os.environ.get("PHARMAGENTICS_OIDC_CLIENT_ID")
        secret = os.environ.get("PHARMAGENTICS_OIDC_CLIENT_SECRET")
        if not (issuer and client_id and secret):
            raise HTTPException(status_code=503, detail="Sign-in is not configured on this server.")
        oauth = OAuth()
        oauth.register(
            "keycloak", client_id=client_id, client_secret=secret,
            server_metadata_url=os.environ.get("PHARMAGENTICS_OIDC_METADATA_URL")
            or f"{issuer}/.well-known/openid-configuration",
            # Keycloak scales to zero and needs about 16 s to start (core-007 SC-004 allows 60 s with a cold start),
            # so wait longer than httpx's default of 5 s.
            client_kwargs={"scope": "openid profile", "code_challenge_method": "S256", "timeout": 50.0},
        )
        _oauth = oauth
    return _oauth.keycloak


# The avatar colours, down the rainbow by seniority, as in the app (frontend index.css --pa-rank-N, dark).
_RANKS = [({"briefing-director"}, "#f87171"), ({"forecast-manager", "forecast-forecasting"}, "#fb923c"), ({"briefing-insights"}, "#facc15"),
          ({"briefing-marketer"}, "#4ade80"), ({"briefing-analyst", "forecast-analyst"}, "#60a5fa")]


def _rank_color(roles: list[str]) -> str:
    if "tester" in roles:
        return "#a78bfa"
    return next((color for names, color in _RANKS if names & set(roles)), "#86868f")


def _set_user(request: Request, sub: str, name: str, roles: list[str]) -> None:
    known = rbac.known_role_names()
    request.session.clear()
    request.session["user"] = {"sub": sub, "name": name, "roles": [r for r in roles if r in known],
                               "brand_grants": [r for r in roles if r in brand_access.GRANTS]}


# The app's theme (DESIGN.md) for the pages the server renders itself. Fonts and the mark come from the UI's static
# files on the same origin; system fonts stand in if they are absent.
_PAGE_CSS = """
@font-face{font-family:"Space Grotesk";font-weight:300 700;font-display:swap;src:url("/fonts/space-grotesk-latin.woff2") format("woff2")}
@font-face{font-family:"IBM Plex Sans";font-weight:100 700;font-display:swap;src:url("/fonts/ibm-plex-sans-latin.woff2") format("woff2")}
:root{color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;min-height:100vh;display:grid;place-items:center;padding:48px 16px;background:#0e0e10;color:#f3f3f3;
  font:15px/1.5 "IBM Plex Sans",system-ui,sans-serif;-webkit-font-smoothing:antialiased}
main{width:100%;max-width:440px;background:#161619;border:1px solid #2e2e33;border-radius:22px;box-shadow:0 5px 0 #28282d;padding:32px}
.mark{display:block;width:56px;height:56px;margin-bottom:24px}
h1{margin:0;font:700 28px/1.25 "Space Grotesk",system-ui,sans-serif;letter-spacing:-0.02em}
h1 span{background:#3ecfb2;color:#0b0c10;padding:0.05em 0.4em 0.1em;border-radius:8px;box-shadow:3px 4px 0 #00857c}
p{margin:14px 0 0;color:#a3a3ab;font-size:14px}
form{margin-top:20px;display:grid;gap:12px}
button{display:flex;align-items:center;gap:12px;width:100%;padding:12px 16px;border:1px solid #86868f;border-radius:14px;background:transparent;color:#f3f3f3;
  text-align:left;font:500 15px/1.4 inherit;font-family:inherit;cursor:pointer;box-shadow:0 3px 0 #28282d;
  transition:background-color .15s,transform .15s,box-shadow .15s}
button:hover{background:#0e0e10}
button:active{transform:translateY(2px);box-shadow:0 1px 0 #28282d}
button:focus-visible{outline:2px solid #3ecfb2;outline-offset:2px}
small{display:block;margin-top:2px;color:#a3a3ab;font-size:12px;font-weight:400}
.av{flex:none;display:grid;place-items:center;width:32px;height:32px;border-radius:50%;color:#0b0c10;font:700 14px/1 "Space Grotesk",system-ui,sans-serif}
a.go{display:inline-block;margin-top:22px;padding:11px 20px;border-radius:12px;background:#3ecfb2;color:#0b0c10;font-weight:600;
  text-decoration:none;box-shadow:0 4px 0 #1f7a68}
a.go:hover{background:#62dbc3}
a.go:focus-visible{outline:2px solid #f3f3f3;outline-offset:2px}
@media (prefers-reduced-motion:reduce){button{transition:none}button:active{transform:none}}
"""


def _page(title: str, body: str, *, head: str = "", status_code: int = 200, headers: dict[str, str] | None = None) -> HTMLResponse:
    return HTMLResponse(f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="theme-color" content="#0e0e10">{head}
<title>{html.escape(title)} · PharmAgentics</title><link rel="icon" type="image/svg+xml" href="/favicon.svg">
<link rel="icon" href="/favicon.ico" sizes="any"><style>{_PAGE_CSS}</style></head>
<body><main><img class="mark" src="/pa-mark.svg" alt="PharmAgentics" width="56" height="56">{body}</main></body></html>""",
                        status_code=status_code, headers=headers)


@router.get("/auth/login", include_in_schema=False)
async def login(request: Request):
    if mode() == "dev":
        buttons = "".join(
            f'<button name="username" value="{html.escape(u)}"><span class="av" aria-hidden="true" style="background:{_rank_color(r)}">'
            f'{html.escape(n[:1].upper())}</span><span>{html.escape(n)}'
            f'<small>{html.escape(", ".join(r) or "no role")}</small></span></button>'
            for u, (n, r) in DEV_USERS.items())
        return _page("Development sign-in", f"""<h1><span>Development sign-in</span></h1>
<p>Stand-in identities for local work. The deployed app signs in through Keycloak instead.</p>
<form method="post" action="/auth/dev-login">{buttons}</form>""")
    redirect_uri = str(request.url_for("auth_callback"))
    client = _client()  # a 503 here means sign-in is not configured, which is not a cold start
    try:
        return await client.authorize_redirect(request, redirect_uri)
    except Exception:  # noqa: BLE001 - any failure to reach Keycloak (timeouts, refused connections; the transport's types vary)
        logger.warning("Sign-in service unreachable; showing the retry page", exc_info=True)
        return _starting_page()


def _starting_page() -> HTMLResponse:
    """The sign-in service did not answer in time (a cold start that ran long): retry instead of a bare 500."""
    return _page("Starting sign-in", """<h1>Starting the sign-in service</h1>
<p>It sleeps when nobody is using it and takes a few seconds to wake. This page retries by itself.</p>""",
                 head='<meta http-equiv="refresh" content="5">',
                 status_code=503, headers={"Retry-After": "5", "Cache-Control": "no-store"})


@router.post("/auth/dev-login", include_in_schema=False)
async def dev_login(request: Request, username: str = Form(...)):
    if mode() != "dev" or username not in DEV_USERS:
        raise HTTPException(status_code=404)
    name, roles = DEV_USERS[username]
    _set_user(request, username, name, roles)
    return RedirectResponse("/", status_code=303)


@router.get("/auth/callback", name="auth_callback", include_in_schema=False)
async def callback(request: Request):
    if mode() != "oidc":
        raise HTTPException(status_code=404)
    try:
        token = await _client().authorize_access_token(request)  # validates the ID token (issuer, audience, signature, nonce)
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001 - a stale or doubled sign-in page (mismatching state), an expired code, a Keycloak error
        logger.warning("Sign-in callback failed; offering a fresh sign-in", exc_info=True)
        request.session.clear()
        return _page("Sign-in did not finish", """<h1>Sign-in did not finish</h1>
<p>The sign-in page was out of date, perhaps open in another tab or reached with the back button. Nothing was lost.</p>
<a class="go" href="/auth/login">Sign in again</a>""", status_code=400, headers={"Cache-Control": "no-store"})
    claims = token.get("userinfo") or {}
    _set_user(request, claims["sub"], claims.get("name") or claims.get("preferred_username", ""), list(claims.get("roles", [])))
    return RedirectResponse("/", status_code=303)


@router.get("/auth/logout", include_in_schema=False)
async def logout(request: Request):
    request.session.clear()
    if mode() != "oidc":
        return RedirectResponse("/", status_code=303)
    client = _client()
    try:
        metadata = await client.load_server_metadata()
    except Exception:  # noqa: BLE001 - Keycloak unreachable: the app session is already gone, which is the sign-out
        logger.warning("Sign-in service unreachable at sign-out", exc_info=True)
        return RedirectResponse("/auth/signed-out", status_code=303)
    # No id_token_hint: Keycloak keeps no database and makes new signing keys whenever it wakes from idle, so a
    # token from before then is refused ("invalid_token") and the person was left on its error page (2026-11-23).
    # Without the hint Keycloak asks "Do you want to log out?" once, then returns to the signed-out page.
    params = {"post_logout_redirect_uri": f"{str(request.base_url).rstrip('/')}/auth/signed-out", "client_id": client.client_id}
    return RedirectResponse(f"{metadata['end_session_endpoint']}?{urlencode(params)}", status_code=303)


@router.get("/auth/signed-out", include_in_schema=False)
async def signed_out(request: Request):
    """Where sign-out ends: a page that waits, so the next sign-in starts fresh and may use another account."""
    if request.session.get("user"):
        return RedirectResponse("/", status_code=303)
    return _page("Signed out", """<h1>You are signed out</h1>
<p>Sign in again with the same account or another one.</p>
<a class="go" href="/auth/login">Sign in</a>""", headers={"Cache-Control": "no-store"})
