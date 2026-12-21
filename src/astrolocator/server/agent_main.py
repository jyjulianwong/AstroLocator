from mangum import Mangum

from astrolocator.server.agent_app import app

# What the agent Lambda points at (`astrolocator.server.agent_main.handler`).
handler = Mangum(app)
