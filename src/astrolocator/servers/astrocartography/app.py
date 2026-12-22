"""The Astrocartography API: the deterministic routes. Never imports the assistant or ADK."""

from astrolocator.servers.astrocartography.routes import router
from astrolocator.servers.common.app import create_app

app = create_app("AstroLocator Astrocartography API", router)
