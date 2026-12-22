from mangum import Mangum

from astrolocator.server.agent_app import app
from astrolocator.server.lambda_handler import build_handler

# What the agent Lambda points at (`astrolocator.server.agent_main.handler`).
handler = build_handler(Mangum(app))
