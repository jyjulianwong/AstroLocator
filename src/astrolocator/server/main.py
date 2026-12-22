from mangum import Mangum

from astrolocator.server.app import app
from astrolocator.server.lambda_handler import build_handler

# What the calc Lambda points at (`astrolocator.server.main.handler`); local uvicorn
# points at `astrolocator.server.app:app` directly.
handler = build_handler(Mangum(app))
