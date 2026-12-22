"""The Agent API: the assistant. A container image in AWS, because ADK is too big for a zip."""

from astrolocator.servers.agent.routes import router
from astrolocator.servers.common.app import create_app

app = create_app("AstroLocator Agent API", router)
