"""Application factory. Run: ``uvicorn --factory dps.main:create_app --port 9400``."""

from __future__ import annotations

import logging
import uuid

from fastapi import FastAPI, Request

from dps import __version__, errors
from dps.advisory.advisor import Advisor
from dps.api.access import CpAccessChecker, SpringCpAccessChecker
from dps.api.auth import Authenticator
from dps.api.evidence import router as evidence_router
from dps.api.jobs import router as job_router
from dps.api.one_api import router as documents_router
from dps.api.review import router as review_router
from dps.db import Base, Database, require_snapshot_isolation
from dps.ingest.file_store import FileStore
from dps.ops import observability as obs
from dps.settings import Settings, llm_allowed, runtime_settings

CORRELATION_HEADER = "X-Correlation-Id"


def create_app(settings: Settings | None = None, *, cp_checker: CpAccessChecker | None = None,
               create_schema: bool = False, advisor: Advisor | None = None) -> FastAPI:
    settings = settings if settings is not None else runtime_settings()
    obs.setup("dps-api")
    app = FastAPI(title="Document Processing Service", version=__version__)
    app.state.settings = settings
    app.state.db = Database(settings.database_url)
    require_snapshot_isolation(app.state.db.engine)
    app.state.store = FileStore(settings.storage_dir)
    app.state.store.sweep_incoming()  # one API: uploads a killed process left half-written
    app.state.authenticator = Authenticator(settings)

    @app.middleware("http")
    async def _tenant_scope(request, call_next):  # G2: every read below is scoped to this deployment's tenant
        from dps.api.access import reset_tenant, set_tenant

        token = set_tenant(settings.tenant_id)
        try:
            return await call_next(request)
        finally:
            reset_tenant(token)
    app.state.cp_checker = cp_checker or SpringCpAccessChecker(settings.core_base_url, settings.core_timeout_seconds)
    # Phase 3a: every model call is masked, cached and kept within the monthly budget (ai_guard).
    # Phase 3: through the model gateway (routes, retries, breaker, budgets) like every other model call.
    completion = None
    if llm_allowed(settings) and not advisor:  # pragma: no cover - only if the bank ever approves an LLM
        from dps.agent.gateway import from_settings

        completion = from_settings(settings, app.state.db.session_factory).completion("strong")
    app.state.advisor = advisor or Advisor(completion)
    if create_schema:  # tests / local only; production uses Alembic migrations
        Base.metadata.create_all(app.state.db.engine)

    @app.middleware("http")
    async def correlation_id(request: Request, call_next):
        cid = request.headers.get(CORRELATION_HEADER) or str(uuid.uuid4())
        request.state.correlation_id = cid
        timer = obs.Timer()
        # Every line written while serving the request carries its id; the trace continues Core's or the gateway's.
        with obs.bound(request_id=cid), obs.span(f"{request.method} {request.url.path}", headers=dict(request.headers),
                                                 **{"http.request.method": request.method}):
            response = await call_next(request)
            if request.url.path != "/health":
                ms = round(timer.seconds * 1000)
                with obs.bound(user=getattr(request.state, "user", None)):
                    obs.event("REQUEST", f"{request.method} {request.url.path} {response.status_code} {ms} ms",
                              method=request.method, path=request.url.path, status=response.status_code, ms=ms)
                obs.count("dps.http.requests", 1, method=request.method, status=response.status_code)
                obs.observe("dps.http.duration", timer.seconds, method=request.method)
        response.headers[CORRELATION_HEADER] = cid
        return response

    errors.install(app)
    app.include_router(documents_router)  # the one API for CTS: POST /dps/v1/documents
    app.include_router(job_router)  # CTS job API (contracts/dps-jobs-api.yaml)
    app.include_router(evidence_router)  # page images, runs, ask, usage, /api/data/values
    app.include_router(review_router)  # review, reclassify, quality, /api/v1/ai/covenant-status
    logging.getLogger("dps").info("DPS %s started (auth=%s)", __version__, settings.auth_mode.value)
    return app

