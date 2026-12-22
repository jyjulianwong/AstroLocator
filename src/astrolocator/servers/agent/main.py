from mangum import Mangum

from astrolocator.servers.agent.app import app
from astrolocator.servers.common.lambda_handler import build_handler

# What this service's Lambda points at (`astrolocator.servers.agent.main.handler`).
handler = build_handler(Mangum(app))
