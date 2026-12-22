"""Bodies shared by every service.

Birth details travel in POST bodies (never URLs) and are never echoed back or logged.
"""

from pydantic import BaseModel

from astrolocator.astro.birth import BirthInput, UtcCandidate


class BirthRequest(BaseModel):
    birth: BirthInput


class ErrorBody(BaseModel):
    code: str
    message: str
    candidates: list[UtcCandidate] | None = None
