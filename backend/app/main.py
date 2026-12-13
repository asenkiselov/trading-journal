from fastapi import Depends, FastAPI, Response
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.db import database_is_up, make_engine
from app.settings import Settings

# the screens load nothing from other sites
CONTENT_SECURITY_POLICY = (
    "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
    "object-src 'none'; frame-ancestors 'none'; base-uri 'none'"
)


def create_app(settings=None):
    settings = settings or Settings.load()
    # the built-in API docs pages load scripts from another site, so they are off
    app = FastAPI(title="Trading Journal", docs_url=None, redoc_url=None)
    app.state.engine = make_engine(settings)
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=[h.strip() for h in settings.allowed_hosts.split(",")]
    )

    @app.middleware("http")
    async def security_headers(request, call_next):
        response = await call_next(request)
        response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.get("/api/health")
    def health(response: Response, up: bool = Depends(database_is_up)):
        if not up:
            response.status_code = 503
        return {"app": "ok", "database": "ok" if up else "unavailable"}

    if settings.static_dir:
        app.mount("/", StaticFiles(directory=settings.static_dir, html=True), name="screens")
    return app
