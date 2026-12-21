from mangum import Mangum

from astrolocator.server.app import app

# What the calc Lambda points at (`astrolocator.server.main.handler`); local uvicorn
# points at `astrolocator.server.app:app` directly.
handler = Mangum(app)
