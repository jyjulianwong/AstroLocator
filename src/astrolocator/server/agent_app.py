"""The assistant API: the deterministic routes plus /v1/chat. Run locally with

    uvicorn astrolocator.server.agent_app:app

In AWS the calc Lambda serves everything except /v1/chat, which this app (a container Lambda
with ADK installed) serves; API Gateway routes by path.
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from astrolocator.common.logging import configure_logging
from astrolocator.common.settings import get_settings
from astrolocator.server.chat import router as chat_router
from astrolocator.server.restrictions import apply_restrictions
from astrolocator.server.routes import router

_settings = get_settings()
configure_logging(_settings.log_level)

app = FastAPI(title="AstroLocator Assistant API")
apply_restrictions(app)
_origins = [o.strip() for o in _settings.cors_allowed_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware, allow_origins=_origins, allow_methods=["GET", "POST"], allow_headers=["*"]
)
app.include_router(router)
app.include_router(chat_router)
