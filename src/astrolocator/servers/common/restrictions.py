"""Who may use the API, and what everyone else is told. The one place to change either.

Every request to both Lambdas passes through `check`. A blocked request gets a 403 whose body
carries the wording, and the client shows it on a full-page error screen. So a new rule or a
new message is an edit to this file only; the client needs no change.

To add a restriction: define a `Restriction`, write a function that takes the caller's IP and
returns it (or None to let the request through), and add the function to `RULES`.
"""

import html
import ipaddress
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from functools import lru_cache

from fastapi import FastAPI, Request, Response
from fastapi.responses import HTMLResponse, JSONResponse
from geoip2fast import GeoIP2Fast

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Restriction:
    code: str
    title: str
    message: str


# ------------------------------------------------------------------------------
# Policy
# ------------------------------------------------------------------------------

ALLOWED_COUNTRIES = frozenset({"GB"})  # ISO 3166-1 alpha-2

# Open to everyone. The deploy workflow's health check runs on GitHub runners outside the UK.
EXEMPT_PATHS = frozenset({"/astrocartography/v1/health", "/agent/v1/health"})

REGION_BLOCKED = Restriction(
    code="region_blocked",
    title="Not available in your region",
    message=(
        "AstroLocator is currently only available in the United Kingdom. "
        "If you're in the UK and using a VPN or proxy, turn it off and reload the page."
    ),
)


# ------------------------------------------------------------------------------
# Rules
# ------------------------------------------------------------------------------


@lru_cache(maxsize=1)
def _geoip() -> GeoIP2Fast:
    return GeoIP2Fast()


def country_of(ip: str) -> str | None:
    """Offline lookup, so visitor IPs are never sent to a third party.

    The bundled database is IPv4 only (GeoLite2, June 2024). API Gateway is IPv4 only unless
    dual-stack is turned on; replace this function before doing that.
    """
    code = str(_geoip().lookup(ip).country_code)
    return code if len(code) == 2 and code.isalpha() else None


def georestriction(ip: str) -> Restriction | None:
    """Blocks anything not known to be in an allowed country, including unknown addresses."""
    try:
        # Loopback and private addresses only occur in local development and tests; API Gateway
        # always reports the caller's public address.
        if not ipaddress.ip_address(ip).is_global:
            return None
    except ValueError:
        return REGION_BLOCKED
    return None if country_of(ip) in ALLOWED_COUNTRIES else REGION_BLOCKED


Rule = Callable[[str], Restriction | None]

# Checked in order; the first restriction wins.
RULES: tuple[Rule, ...] = (georestriction,)


def check(ip: str) -> Restriction | None:
    return next((found for rule in RULES if (found := rule(ip)) is not None), None)


# ------------------------------------------------------------------------------
# HTTP
# ------------------------------------------------------------------------------


def _response(restriction: Restriction, accept: str) -> Response:
    """The same refusal for every rule: a page for a browser, JSON for everything else."""
    if "text/html" in accept:
        title, message = html.escape(restriction.title), html.escape(restriction.message)
        return HTMLResponse(
            f'<!doctype html><html lang="en"><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">'
            f"<title>{title}</title>"
            f'<body style="font-family:system-ui,sans-serif;max-width:32rem;margin:20vh auto;'
            f'padding:0 16px;text-align:center"><h1>{title}</h1><p>{message}</p>',
            status_code=403,
        )
    # `restricted` is what the client looks for (client/src/lib/restrictions.ts).
    return JSONResponse(
        {
            "detail": {
                "restricted": True,
                "code": restriction.code,
                "title": restriction.title,
                "message": restriction.message,
            }
        },
        status_code=403,
    )


def apply_restrictions(app: FastAPI) -> None:
    """Call before adding CORS middleware, so that CORS wraps this and the browser is allowed
    to read a refusal."""

    @app.middleware("http")
    async def restrict(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        if request.url.path not in EXEMPT_PATHS:
            # Mangum fills this from API Gateway's sourceIp. Never read it from a request
            # header such as X-Forwarded-For, which the caller controls.
            ip = request.client.host if request.client else ""
            restriction = check(ip)
            if restriction is not None:
                logger.info("request restricted", extra={"data": {"code": restriction.code}})
                return _response(restriction, request.headers.get("accept", ""))
        return await call_next(request)
