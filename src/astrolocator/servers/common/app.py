"""What every service's FastAPI app has in common: docs, health, restrictions and CORS, all under
the service's own prefix so that one API Gateway can route to it by path."""

from fastapi import APIRouter, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from astrolocator.common.logging import configure_logging
from astrolocator.common.settings import get_settings
from astrolocator.servers.common.restrictions import apply_restrictions


def create_app(title: str, router: APIRouter) -> FastAPI:
    """`router.prefix` is the service's prefix, e.g. `/agent/v1`."""
    settings = get_settings()
    configure_logging(settings.log_level)
    prefix = router.prefix

    app = FastAPI(
        title=title,
        docs_url=f"{prefix}/docs",
        redoc_url=f"{prefix}/redoc",
        openapi_url=f"{prefix}/openapi.json",
        swagger_ui_oauth2_redirect_url=f"{prefix}/docs/oauth2-redirect",
    )
    apply_restrictions(app)
    origins = [o.strip() for o in settings.cors_allowed_origins.split(",") if o.strip()]
    app.add_middleware(
        CORSMiddleware, allow_origins=origins, allow_methods=["GET", "POST"], allow_headers=["*"]
    )

    @app.get(f"{prefix}/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(router)
    return app
