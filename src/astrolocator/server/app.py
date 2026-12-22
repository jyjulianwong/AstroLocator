from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from astrolocator.common.logging import configure_logging
from astrolocator.common.settings import get_settings
from astrolocator.server.restrictions import apply_restrictions
from astrolocator.server.routes import router

_settings = get_settings()
configure_logging(_settings.log_level)

app = FastAPI(title="AstroLocator API")

apply_restrictions(app)
_allowed_origins = [
    origin.strip() for origin in _settings.cors_allowed_origins.split(",") if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


app.include_router(router)
