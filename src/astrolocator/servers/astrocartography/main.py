from mangum import Mangum

from astrolocator.servers.astrocartography.app import app
from astrolocator.servers.common.lambda_handler import build_handler

# What this service's Lambda points at (`astrolocator.servers.astrocartography.main.handler`).
handler = build_handler(Mangum(app))
