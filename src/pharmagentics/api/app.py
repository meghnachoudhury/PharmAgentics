"""HTTP API for PharmAgentics Briefing, with role-based views (core-007).

Run locally with stand-in identities:
  PHARMAGENTICS_AUTH=dev uv run uvicorn pharmagentics.api.app:app --reload
With Keycloak: see deploy/README.md (docker compose).

Set PHARMAGENTICS_STATIC_DIR to a built frontend (vite build output) to serve the
UI from the same origin as the API; the container image does this (core-007 FR-017).

Every data route needs a signed-in user with a Briefing role. The server decides the view:
the Commercial Analyst (P1) gets the analyst view, runs briefs and sends them for sign-off; the
Insights Manager (P2) reads the analyst view and signs a brief off or returns it; the Brand
Director (P3) and the Marketer (P4) get only the leadership view, only of signed-off briefs.
"""
from __future__ import annotations

import hmac
import logging
import os
import secrets
from contextlib import asynccontextmanager
import time
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from . import agent_host, auth, security_headers, brand_access, classification, cloud, feedback, forecast, jobs, overview, rbac, service, store, telemetry, views
from . import signoff
from .schemas import (AgentJobRequest, BriefingQuery, BriefingScope, BriefingScopeRequest, InsightMark, ReleaseContext, ReviewRequest, SignoffRequest,
                      ViewAs, WorkerPoll, WorkerProgress, WorkerResult)
from pharmagentics.tools import events as events_mod
from pharmagentics.tools.brands import FORECAST_BRANDS

logger = logging.getLogger(__name__)

DEFAULT_ORIGINS = (
    "http://localhost:5500,http://127.0.0.1:5500,"
    "http://localhost:5173,http://127.0.0.1:5173,"
    "http://localhost:8443,http://127.0.0.1:8443"
)
origins = [s.strip() for s in os.environ.get(
    "PHARMAGENTICS_ALLOWED_ORIGINS", DEFAULT_ORIGINS
).split(",") if s.strip()]

_secret = os.environ.get("PHARMAGENTICS_SESSION_SECRET")
if not _secret:
    if os.environ.get("K_SERVICE"):
        raise RuntimeError("PHARMAGENTICS_SESSION_SECRET must be set on Cloud Run.")
    _secret = secrets.token_urlsafe(32)  # local only: sessions end when the process restarts

@asynccontextmanager
async def _lifespan(_app: FastAPI):
    """Start the built-in agent worker when an Anthropic model is configured (core-007 FR-032)."""
    if agent_host.start(accept_result):
        logger.info("Agent jobs run in this app on %s", agent_host.model())
    yield
    agent_host.stop()


app = FastAPI(
    lifespan=_lifespan,
    title="PharmAgentics API",
    version="0.2.0",
    description="The Briefing and Forecast lanes over the governed data, with role-based views (core-007).",
    openapi_tags=[
        {"name": "app", "description": "Health and who is signed in."},
        {"name": "briefing", "description": "Briefing lane: briefs, triage review, agent jobs and the local worker."},
        {"name": "forecast", "description": "Forecast lane: runs, submission and review."},
        {"name": "feedback", "description": "UAT feedback: the session rating and the platform questionnaire."},
    ],
)
app.add_middleware(
    CORSMiddleware, allow_origins=origins, allow_credentials=False,
    allow_methods=["GET", "POST"], allow_headers=["Content-Type"],
)
app.add_middleware(
    SessionMiddleware, secret_key=_secret, session_cookie="pa_session", max_age=8 * 3600,
    same_site="lax", https_only=bool(os.environ.get("K_SERVICE") or os.environ.get("PHARMAGENTICS_SECURE_COOKIES")),
)


@app.middleware("http")
async def _ui_cache(request: Request, call_next):
    """The UI page is revalidated on every load, so a deploy shows at once; the built files under /assets carry a
    content hash in their names, so a browser may keep them for good. Without a header a browser guesses, and kept
    showing the previous release for hours after a deploy (2026-11-23). Files with fixed names (the logo, the
    favicons) are revalidated too: a browser kept the old logo after the v1 logo change."""
    response = await call_next(request)
    if "cache-control" not in response.headers:
        if request.url.path.startswith("/assets/"):
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        elif not request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-cache"
    return response


@app.middleware("http")
async def _security_headers(request: Request, call_next):
    """Security headers on every response, API and static files (UAT review 5.1); see security_headers.py."""
    response = await call_next(request)
    for name, value in security_headers.headers_for(request).items():
        response.headers[name] = value
    return response
app.include_router(auth.router)
app.include_router(feedback.router)  # UAT feedback (core-008)
app.include_router(classification.router)  # data classification labels (core-009)
app.include_router(forecast.router)  # Forecast lane scaffold (Alvin and Sienna)
app.include_router(overview.router)  # the analyst's brand overview (Weekly briefing, Overview tab)
app.include_router(telemetry.router)  # golden-set scores from the exported MLflow snapshot
from . import threads  # noqa: E402  (brief-006: follow-up threads; own line to keep merges small)
app.include_router(threads.router)
from . import review  # noqa: E402  (core-008 FR-021: the Feedback review list, tester admin only)
app.include_router(review.router)
from . import agents_info  # noqa: E402  (brief-009: the agent team for the How it works tab; before the /{brief_id} route)
app.include_router(agents_info.router)

Briefing = Depends(rbac.require_briefing)


def _no_store(response: Response) -> None:
    # Briefs are per-user, role-shaped responses: never cache them in a browser or proxy.
    response.headers["Cache-Control"] = "no-store"


def _who(p: rbac.Principal, role: rbac.Role) -> dict:
    return {"user": rbac.pseudonym(p.sub), "role": role.name, "persona": role.persona, **p.tag()}


@app.get("/api/health", tags=["app"])
def health() -> dict:
    return {"service": "pharmagentics_briefing_api", "database_ready": service.DB.is_file()}


@app.get("/api/me", tags=["app"])
def me(response: Response, p: rbac.Principal = Depends(rbac.require_user)) -> dict:
    """Who is signed in and what they may open (FR-008). Only the user's own details."""
    _no_store(response)
    brands = brand_access.allowed_brands(p)
    lanes = {r.lane: {"role": r.name, "persona": r.persona, "label": r.label, "views": list(r.views),
                      "actions": list(r.actions), "available": rbac.lane_available(r.lane)
                      and (r.lane != "forecast" or bool(brands & set(FORECAST_BRANDS)))} for r in p.lanes}
    return {"name": p.name, "username": p.sub, "auth_mode": auth.mode(), "lanes": lanes, "brand_ids": sorted(brands),
            "evaluation": rbac.can_evaluate(p), "tester": p.is_tester, "view_as": p.view_as if p.is_tester else None}


@app.post("/api/me/view-as", tags=["app"])
def view_as(body: ViewAs, request: Request, response: Response, p: rbac.Principal = Depends(rbac.require_user)) -> dict:
    """Switch the tester's effective Briefing and Forecast roles to the configured view."""
    if not p.is_tester:
        raise HTTPException(status_code=403, detail="Only the test login can switch views.")
    request.session["user"] = {**request.session["user"], "view_as": body.view}
    return me(response, rbac.principal(request))


@app.get("/api/briefing/context", tags=["briefing"], response_model=ReleaseContext)
async def context(response: Response, who=Briefing) -> ReleaseContext:
    _no_store(response)
    try:
        release = await run_in_threadpool(service.release_context)
        return brand_access.context(release, who[0])
    except service.MissingDatabase as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Cannot read synthetic data release")
        raise HTTPException(status_code=500, detail="Could not read data release") from exc


@app.post("/api/briefing/triage", tags=["briefing"])
async def briefing_triage(payload: BriefingQuery, response: Response, who=Briefing) -> dict:
    """Stages 1 to 3 and the code triage plan the analyst reviews before investigation (brief-002 US8)."""
    p, role = who
    rbac.allow(role, "run")
    brand_access.require_brand(p, payload.brand_id)
    brand_access.require_engine(payload.brand_id, "scripted")
    _no_store(response)
    started = time.perf_counter()
    try:
        plan = await run_in_threadpool(service.run_triage, payload)
    except service.MissingDatabase as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except (service.OutsideRelease, ValueError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Triage failed")
        raise HTTPException(status_code=500, detail="Triage failed. Check server logs.") from exc
    store.record_event("triaged", **_who(p, role), plan_id=plan["plan_id"], cards=len(plan["stories"]),
                       latency_ms=round((time.perf_counter() - started) * 1000), state=plan["state"])
    return plan


@app.post("/api/briefing/scope", tags=["briefing"], response_model=BriefingScope)
async def briefing_scope(payload: BriefingScopeRequest, response: Response, who=Briefing) -> BriefingScope:
    """Read a typed question into a proposed scope for the form (brief-008 FR-008). Analysts only. Nothing runs: the
    analyst confirms the form. A configured Anthropic model proposes it and code validates every field; otherwise,
    and after any failure, the code parser reads it."""
    p, role = who
    rbac.allow(role, "run")
    brand_access.require_brand(p, payload.brand_id)
    _no_store(response)
    try:
        scope = await run_in_threadpool(service.read_briefing_scope, payload.question, payload.brand_id)
    except service.MissingDatabase as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except service.OutsideRelease as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Scope reading failed")
        raise HTTPException(status_code=500, detail="Could not read the question. Set the scope by hand.") from exc
    store.record_event("scope_read", **_who(p, role), read_by=scope["read_by"])
    return BriefingScope.model_validate(scope)


@app.post("/api/briefing/query", tags=["briefing"])
async def briefing_query(payload: BriefingQuery, response: Response, who=Briefing) -> dict:
    p, role = who
    rbac.allow(role, "run")
    brand_access.require_brand(p, payload.brand_id)
    brand_access.require_engine(payload.brand_id, "scripted")
    _no_store(response)
    started = time.perf_counter()
    try:
        result = await run_in_threadpool(service.run_briefing, payload)
    except service.MissingDatabase as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except service.StalePlan as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (service.OutsideRelease, service.BadDecision) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Briefing request failed")
        raise HTTPException(status_code=500, detail="Briefing execution failed. Check server logs.") from exc
    latency_ms = round((time.perf_counter() - started) * 1000)
    record = store.save_brief(result.model_dump(mode="json"), by=rbac.pseudonym(p.sub))
    store.record_event("requested", **_who(p, role), brief_id=record["brief_id"], latency_ms=latency_ms,
                       engine=result.engine, system=result.system, data_version=result.data_version,
                       week_start=str(result.week_start), territory_id=result.territory_id,
                       triage_default=(result.triage or {}).get("default"))
    return views.analyst(record)


@app.get("/api/briefing/published", tags=["briefing"])
async def published(response: Response, who=Briefing) -> list[dict]:
    """Signed-off briefs on the current data version (FR-009), as leadership summaries' headers. `reviewed_at` is when
    the Insights Manager signed it off (a brief approved before sign-off existed keeps its approval time)."""
    p, role = who
    rbac.allow(role, "read")
    _no_store(response)
    version = await run_in_threadpool(service.current_data_version)
    return [{k: views.leader_payload(r, role.persona)[k] for k in ("brief_id", "brand_id", "week_start", "week_end", "territory_id", "engine", "reviewed_at", "abstained")}
            for r in store.approved(version, brand_access.allowed_brands(p))]


@app.get("/api/briefing/queue", tags=["briefing"])
async def queue(response: Response, who=Briefing) -> list[dict]:
    """The sign-off queue on the current data version. The Insights Manager (P2) gets the briefs sent for sign-off,
    those returned and those signed off; the analyst (P1) gets the ones waiting on P2 and the ones returned to them.
    Anyone else is refused. Rows carry no evidence."""
    p, role = who
    if "signoff" in role.actions:
        states = set(role.states)
    elif "review" in role.actions:
        states = {signoff.SENT, signoff.RETURNED}
    else:
        raise HTTPException(status_code=403, detail=f"The {role.label} role has no sign-off queue.")
    _no_store(response)
    version = await run_in_threadpool(service.current_data_version)
    rows = []
    for r in store.listed(states, version, brand_access.allowed_brands(p)):
        note = signoff.returned_note(r)
        rows.append({**{k: r["result"].get(k) for k in ("brand_id", "week_start", "week_end", "territory_id", "engine", "abstained")},
                     "brief_id": r["brief_id"], "review_status": signoff.state_of(r), "sent_at": r.get("reviewed_at"),
                     "signed_off_at": r.get("signed_off_at"), "returned_at": note["at"] if note else None})
    order = {signoff.SENT: 0, signoff.RETURNED: 1, signoff.SIGNED_OFF: 2}
    return sorted(rows, key=lambda x: order[x["review_status"]])


@app.get("/api/briefing/mine", tags=["briefing"])
async def mine(response: Response, who=Briefing) -> list[dict]:
    """The briefs this login generated on the current data version, in every review state, newest first: the analyst's
    Your briefings, so a brief made and left is still there to open, and the questions under New briefing (each row's
    question as asked, without its scope prefix). Only a role that runs briefs has them. Rows carry no evidence and
    name no person (a brief records a pseudonym of who made it)."""
    p, role = who
    rbac.allow(role, "run")
    _no_store(response)
    version = await run_in_threadpool(service.current_data_version)
    me = rbac.pseudonym(p.sub)
    rows = []
    for r in store.listed(set(signoff.STATES), version, brand_access.allowed_brands(p)):
        if r.get("created_by") != me:
            continue
        note = signoff.returned_note(r)
        state = signoff.state_of(r)
        rows.append({**{k: r["result"].get(k) for k in ("brand_id", "week_start", "week_end", "territory_id", "engine", "abstained")},
                     "brief_id": r["brief_id"], "question": service.typed_question(r["result"].get("question")),
                     "promotion_review": service.is_promotion_question(r["result"].get("question")),
                     "review_status": state, "created_at": r.get("created_at"),
                     "sent_at": r.get("reviewed_at") if state in (signoff.SENT, signoff.SIGNED_OFF) else None,
                     "signed_off_at": r.get("signed_off_at"), "returned_at": note["at"] if note else None,
                     "rejected_at": r.get("reviewed_at") if state == signoff.REJECTED else None})
    return sorted(rows, key=lambda x: x["created_at"] or "", reverse=True)


@app.get("/api/briefing/{brief_id}", tags=["briefing"])
async def open_brief(brief_id: str, response: Response, view: str | None = Query(default=None), who=Briefing) -> dict:
    p, role = who
    rbac.allow(role, "read")
    _no_store(response)
    chosen = rbac.view_for(role, view)
    record = brand_access.brief_for(p, role, brief_id)
    store.record_event("opened", **_who(p, role), brief_id=brief_id, view=chosen)
    return views.analyst(record) if chosen == rbac.ANALYST else views.leader_payload(record, role.persona)


def _moved(record: dict, p: rbac.Principal, role: rbac.Role, action: str, **fields) -> None:
    """The UAT event of one review transition: who, in which role, to which state."""
    store.record_event("reviewed", **_who(p, role), brief_id=record["brief_id"], decision=signoff.DONE[action],
                       state=signoff.state_of(record), **fields)


@app.post("/api/briefing/{brief_id}/review", tags=["briefing"])
async def review(brief_id: str, decision: ReviewRequest, response: Response, who=Briefing) -> dict:
    """P1's decision: send the brief for sign-off, or reject it (brief-005). Who may do what from which state is signoff.py's table."""
    p, role = who
    rbac.allow(role, "review")
    _no_store(response)
    action = "send" if decision.decision == "sent" else "reject"
    earlier = brand_access.brief_for(p, role, brief_id)
    signoff.require(role, earlier, action)
    if action == "reject" and not decision.reason:
        raise HTTPException(status_code=422, detail="A rejection needs a reason.")
    first_decision = not earlier.get("reviewed_at")
    try:
        record = store.move(brief_id, action, by=rbac.pseudonym(p.sub), persona=role.persona, comment=decision.reason)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="No such briefing.") from exc
    _moved(record, p, role, action, reason=decision.reason)
    # core-007 FR-025 (2026-11-23): the analyst's first send or reject is the moment they have what they need, so
    # it records the insight time, once per brief; the separate "I have what I need" button is gone from the app.
    if first_decision:
        store.record_event("insight", **_who(p, role), brief_id=brief_id, view="analyst")
    return views.analyst(record)


@app.post("/api/briefing/{brief_id}/signoff", tags=["briefing"])
async def sign_off(brief_id: str, decision: SignoffRequest, response: Response, who=Briefing) -> dict:
    """P2's decision on a brief sent for sign-off: sign it off (it then reaches P3 and P4, frozen) or return it to P1 with a
    comment and, optionally, flags on single claims (brief-005; Session 2026-11-27). Both steps stay in the brief's trail."""
    p, role = who
    rbac.allow(role, "signoff")
    _no_store(response)
    action = "sign_off" if decision.decision == "signed_off" else "return"
    earlier = brand_access.brief_for(p, role, brief_id)
    signoff.require(role, earlier, action)
    flags: list[dict] = []
    if action == "return":
        if not decision.comment:
            raise HTTPException(status_code=422, detail="Returning a briefing needs a comment.")
        claims = earlier["result"].get("claims") or []
        if len({f.claim for f in decision.flags}) != len(decision.flags):
            raise HTTPException(status_code=422, detail="Each claim can be flagged once.")
        for f in decision.flags:
            if f.claim >= len(claims):
                raise HTTPException(status_code=422, detail=f"The briefing has no claim {f.claim}.")
            flags.append({"claim": f.claim, "value": claims[f.claim]["value"], "evidence_id": claims[f.claim]["evidence_id"], "note": f.note})
    elif decision.flags:
        raise HTTPException(status_code=422, detail="Flags go with a return, not a sign-off.")
    try:
        record = store.move(brief_id, action, by=rbac.pseudonym(p.sub), persona=role.persona, comment=decision.comment, flags=flags)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="No such briefing.") from exc
    _moved(record, p, role, action, comment=decision.comment, flags=len(flags))
    return views.analyst(record)


@app.post("/api/uat/insight", tags=["briefing"], status_code=204)
async def insight(mark: InsightMark, who=Briefing) -> Response:
    p, role = who
    rbac.view_for(role, mark.view)
    brand_access.brief_for(p, role, mark.brief_id)
    store.record_event("insight", **_who(p, role), brief_id=mark.brief_id, view=mark.view)
    return Response(status_code=204)


# --- Agent jobs, run by the owner's local worker (core-007 FR-028; brief-002 Phase B) -----------------

def _job_view(job: dict, p: rbac.Principal, role: rbac.Role, after: int = 0) -> dict:
    out = {k: job[k] for k in ("id", "kind", "status", "created_at", "started_at", "finished_at", "error")}
    out["progress"] = [e for e in job.get("progress", []) if e["seq"] > after]  # run events so far; analysts only (jobs are)
    worker = job.get("worker")
    out["host_kind"] = None
    if worker:
        out["host_kind"] = {"cloud": "cloud_cpu", agent_host.NAME: "builtin"}.get(worker, "teammate")
    if job["status"] == "done" and job["kind"] == "triage":
        out["result"] = job["result"]
    elif job["status"] == "done" and job["kind"] == "brief":
        record = brand_access.brief_for(p, role, job["result"]["brief_id"])
        out["result"] = views.analyst(record)
    return out


def _wake_cloud_host() -> None:
    """Work is waiting and nobody is hosting: start the cloud CPU host (it has its own budget and cooldown)."""
    st = jobs.status()
    cloud.maybe_start(st["queued"], st["online"])


@app.get("/api/agent/status", tags=["briefing"])
def agent_status(response: Response, who=Briefing) -> dict:
    _no_store(response)
    _wake_cloud_host()
    builtin = agent_host.model()
    return {**jobs.status(), "configured": bool(builtin or os.environ.get("PHARMAGENTICS_WORKER_TOKEN")),
            "builtin": {"model": builtin} if builtin else None, "cloud": cloud.status()}


@app.post("/api/agent/jobs", tags=["briefing"])
async def agent_submit(req: AgentJobRequest, response: Response, who=Briefing) -> dict:
    p, role = who
    rbac.allow(role, "run")
    brand_access.require_brand(p, req.query.brand_id)
    brand_access.require_engine(req.query.brand_id, "agent")
    _no_store(response)
    try:
        await run_in_threadpool(service._check_scope, req.query)
    except service.OutsideRelease as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    payload = {"query": req.query.model_dump(mode="json"), "question": service.normalize_question(req.query)}
    if req.kind == "brief":
        plan_job = brand_access.job_for(p, req.triage_job) if req.triage_job else None
        if plan_job is None or plan_job["kind"] != "triage" or plan_job["status"] != "done":
            raise HTTPException(status_code=400, detail="A brief job needs a finished triage job.")
        original = BriefingQuery.model_validate(plan_job["payload"]["query"])
        if (original.brand_id != req.query.brand_id or service.normalize_question(original) != service.normalize_question(req.query)):
            raise HTTPException(status_code=409, detail="The triage job belongs to a different scope.")
        plan = plan_job["result"]
        if req.decision is None or req.decision.plan_id != plan["plan_id"]:
            raise HTTPException(status_code=409, detail="The decision is not for that triage plan; review it again.")
        if req.query.model_dump(exclude={"triage"}) != original.model_dump(exclude={"triage"}):
            raise HTTPException(status_code=409, detail="The briefing scope changed. Review a new triage plan.")
        allowed = {c["id"] for c in plan["stories"] if c["proposed"] == "investigate"}
        if (bad := [s for s in req.decision.stories if s not in allowed]):
            raise HTTPException(status_code=400, detail=f"Not a story this plan proposes: {', '.join(bad)}")
        payload.update(plan=plan, decision=req.decision.model_dump(), triage_job=plan_job["id"])
    job = jobs.submit(req.kind, payload, by=rbac.pseudonym(p.sub))
    store.record_event("agent_job", **_who(p, role), job_id=job["id"], job_kind=req.kind)
    await run_in_threadpool(_wake_cloud_host)
    return _job_view(job, p, role)


@app.get("/api/agent/jobs/{job_id}", tags=["briefing"])
def agent_job(job_id: str, response: Response, after: int = Query(default=0, ge=0), who=Briefing) -> dict:
    """The job's status and, while it runs, its run events with seq above `after` (brief-009 FR-002)."""
    p, role = who
    rbac.allow(role, "run")
    _no_store(response)
    job = brand_access.job_for(p, job_id)
    if job["status"] == "queued":
        _wake_cloud_host()  # a poll is also the retry if the first start failed or the host went away
    return _job_view(job, p, role, after)


def _worker(authorization: str | None = Header(default=None)) -> None:
    token = os.environ.get("PHARMAGENTICS_WORKER_TOKEN")
    if not token:
        raise HTTPException(status_code=503, detail="Agent jobs are not configured on this server.")
    given = (authorization or "").removeprefix("Bearer ").strip()
    if not hmac.compare_digest(given.encode(), token.encode()):
        raise HTTPException(status_code=401, detail="Worker token required.")


@app.post("/api/worker/heartbeat", tags=["briefing"], dependencies=[Depends(_worker)], status_code=204)
def worker_heartbeat(poll: WorkerPoll) -> Response:
    """A worker busy on a job says it is alive. It never hands out work, so a job cannot be lost to it."""
    jobs.heartbeat(poll.model, poll.worker)
    return Response(status_code=204)


@app.post("/api/worker/next", tags=["briefing"], dependencies=[Depends(_worker)])
def worker_next(poll: WorkerPoll) -> Response:
    job = jobs.next_job(poll.model, poll.worker)
    if job is None:
        return Response(status_code=204)
    return JSONResponse({"id": job["id"], "kind": job["kind"], "payload": job["payload"]})


@app.post("/api/worker/jobs/{job_id}/progress", tags=["briefing"], dependencies=[Depends(_worker)])
def worker_progress(job_id: str, body: WorkerProgress) -> dict:
    """A worker's new run events for the job it is running. Counts as a heartbeat."""
    try:
        return {"stored": jobs.add_progress(job_id, body.events)}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="No running job with that ID.") from exc


def _charge_cloud(job: dict) -> None:
    """Jobs the cloud host ran count against this month's CPU budget (core-007 FR-031)."""
    if job.get("worker") == "cloud" and job.get("started_ts"):
        cloud.record_job_seconds(time.time() - job["started_ts"])


def accept_result(job_id: str, ok: bool, result: dict | None, error: str | None) -> dict:
    """A worker's result, posted over HTTP or from the built-in worker (FR-032): the same checks either way.
    Raises KeyError when no job with that ID is running."""
    job = jobs.get(job_id)
    if job is None or job["status"] != "running":
        raise KeyError(job_id)
    if not ok:
        _charge_cloud(jobs.complete(job_id, False, None, error))
        return {"status": "failed"}
    query = BriefingQuery.model_validate(job["payload"]["query"])
    try:
        brand_access.require_engine(query.brand_id, "agent")
        if job["kind"] == "triage":
            plan = result or {}
            if "events" in plan:
                plan["events"] = events_mod.clean(plan["events"])
            service._matching_brand(query.brand_id, plan)
            definition = service.effective_definition(query)
            service._matching_comparison(definition.primary_comparison, plan)
            service._matching_definition(definition, plan)
            if plan.get("state") != "OUT_OF_SCOPE":
                service._traceable(plan.get("claims", []), plan.get("evidence", []))
            plan.update(brand_id=query.brand_id, territory_id=query.territory_id, week_start=query.week_start.isoformat())
            if query.week_end is not None:
                plan["week_end"] = query.week_end.isoformat()
            _charge_cloud(jobs.complete(job_id, True, plan, None))
        else:
            brief = service.accept_agent_brief(query, result or {})
            record = store.save_brief(brief.model_dump(mode="json"), by=job["by"])
            _charge_cloud(jobs.complete(job_id, True, {"brief_id": record["brief_id"]}, None))
            store.record_event("requested", user=job["by"], role="briefing-analyst", persona="P1",
                               brief_id=record["brief_id"], engine="agent", system=brief.system,
                               data_version=brief.data_version, week_start=str(brief.week_start),
                               territory_id=brief.territory_id, triage_default=(brief.triage or {}).get("default"),
                               agent_seconds=((result or {}).get("envelope") or {}).get("trajectory", {}).get("seconds"))
    except Exception as exc:  # noqa: BLE001 - an untraceable or malformed result fails the job, visibly
        logger.warning("Agent result refused: %s", exc)
        _charge_cloud(jobs.complete(job_id, False, None, f"The agent's result did not pass the traceability check: {exc}"))
        return {"status": "failed"}
    return {"status": "done"}


@app.post("/api/worker/jobs/{job_id}", tags=["briefing"], dependencies=[Depends(_worker)])
async def worker_result(job_id: str, posted: WorkerResult) -> dict:
    try:
        return await run_in_threadpool(accept_result, job_id, posted.ok, posted.result, posted.error)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="No running job with that ID.") from exc


# Same-origin UI (core-007 FR-017). Mounted last so every /api and /auth route above wins.
_static = os.environ.get("PHARMAGENTICS_STATIC_DIR")
if _static and Path(_static).is_dir():
    app.mount("/", StaticFiles(directory=_static, html=True), name="ui")
