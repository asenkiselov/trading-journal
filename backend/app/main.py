from fastapi import Depends, FastAPI, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app import auth
from app.agents import activity, activity_api, entries_api, keys_api
from app.backup import api as backup_api
from app.bars import api as bars_api
from app.db import database_is_up, make_engine
from app.importer import api as import_api
from app.journal import (
    attachments_api,
    fills_api,
    review_api,
    setups_api,
    splits_api,
    trades_api,
)
from app.ledger import api as ledger_api
from app.performance import api as performance_api
from app.plans import api as plans_api
from app.plans import link_api, watchlist_api
from app.research import api as research_api
from app.rules import api as rules_api
from app.rules import breaks_api
from app.settings import Settings
from app.sync import api as sync_api

# the screens load nothing from other sites
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
)


def _cross_site_write(request, allowed_origins):
    """API-P0-003: a browser names the page that sends a write, so others are refused."""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return False
    if "authorization" in request.headers and "origin" not in request.headers:
        return False  # an agent, not a page; its key is checked with every request
    origin = request.headers.get("origin")
    own = f"{request.url.scheme}://{request.headers.get('host')}"
    return origin != own and origin not in allowed_origins


def create_app(settings=None):
    settings = settings or Settings.load()
    # the built-in API docs pages load scripts from another site, so they are off
    app = FastAPI(
        title="Trading Journal",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        # runs for every route, so a new route is closed unless it is listed as public
        dependencies=[Depends(auth.require_sign_in)],
    )
    app.state.settings = settings
    app.state.engine = make_engine(settings)
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=[h.strip() for h in settings.allowed_hosts.split(",")]
    )

    allowed_origins = {o.strip() for o in settings.allowed_origins.split(",") if o.strip()}

    @app.middleware("http")
    async def web_safety(request, call_next):
        if _cross_site_write(request, allowed_origins):
            refused = JSONResponse({"detail": "Request from another site refused."}, 403)
            response = await activity.record(request, refused)
        else:
            try:
                answered = await call_next(request)
            except Exception:
                await activity.failed(request)
                raise
            response = await activity.record(request, answered)
        if request.url.path.startswith("/api"):
            response.headers["Cache-Control"] = "no-store"
        # a route may set a stricter one, as research files do
        if "content-security-policy" not in response.headers:
            response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, error):
        # the default answer repeats what was sent, which may be a password
        problems = [{"loc": e["loc"], "type": e["type"]} for e in error.errors()]
        return JSONResponse({"detail": problems}, 422)

    app.include_router(auth.router)
    for api in (trades_api, setups_api, fills_api, attachments_api, sync_api):
        app.include_router(api.router)
    app.include_router(review_api.exit_reasons)
    app.include_router(review_api.mistake_tags)
    app.include_router(backup_api.router)
    app.include_router(import_api.router)
    app.include_router(bars_api.router)
    app.include_router(ledger_api.router)
    app.include_router(rules_api.router)
    app.include_router(breaks_api.router)
    app.include_router(watchlist_api.router)
    app.include_router(plans_api.router)
    app.include_router(link_api.router)
    app.include_router(keys_api.router)
    app.include_router(activity_api.router)
    app.include_router(entries_api.router)
    app.include_router(research_api.router)
    app.include_router(performance_api.router)
    app.include_router(splits_api.router)

    @app.get("/api/health")
    def health(response: Response, up: bool = Depends(database_is_up)):
        if not up:
            response.status_code = 503
        return {"app": "ok", "database": "ok" if up else "unavailable"}

    if settings.static_dir:
        app.mount("/", StaticFiles(directory=settings.static_dir, html=True), name="screens")
    return app
