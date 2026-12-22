"""Cloudflare Turnstile verification for the chat endpoint (the one route that spends money)."""

import httpx

VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"


async def verify(token: str | None, secret: str, client: httpx.AsyncClient | None = None) -> bool:
    """True if `secret` is empty (check disabled) or Cloudflare accepts the token."""
    if not secret:
        return True
    if not token:
        return False
    owned = client is None
    http = client or httpx.AsyncClient(timeout=5.0)
    try:
        response = await http.post(VERIFY_URL, data={"secret": secret, "response": token})
        return bool(response.json().get("success"))
    except (httpx.HTTPError, ValueError):
        return False
    finally:
        if owned:
            await http.aclose()
