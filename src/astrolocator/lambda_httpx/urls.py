import re

import httpx

LAMBDA_SCHEME = "lambda"
# The same function as an ordinary-looking URL: `https://<function-name>.lambda/...`. Libraries
# that only fetch https URLs (an A2A agent card, for one) need this form. `.lambda` is not a
# real top-level domain, so without the transport mounted it fails to resolve rather than
# reaching anything.
HOST_SUFFIX = ".lambda"
# Lambda function names: letters, digits, hyphens and underscores, up to 64 characters.
_NAME = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def function_name(url: httpx.URL | str) -> str:
    """The function a `lambda://<name>/<path>` or `https://<name>.lambda/<path>` URL names.

    A URL host is case-insensitive in `httpx`, so use lowercase function names.
    """
    parsed = httpx.URL(url)
    host = parsed.host
    if parsed.scheme == LAMBDA_SCHEME:
        name = host
    elif host.endswith(HOST_SUFFIX):
        name = host.removesuffix(HOST_SUFFIX)
    else:
        raise ValueError(
            f"not a Lambda URL (lambda://<name> or https://<name>{HOST_SUFFIX}): {url}"
        )
    if not _NAME.match(name):
        raise ValueError(f"not a valid Lambda function name: {name!r}")
    return name


def https_url(url: str) -> str:
    """`lambda://<name>` as `https://<name>.lambda`; anything else is returned unchanged."""
    if not url.startswith(f"{LAMBDA_SCHEME}://"):
        return url
    return f"https://{function_name(url)}{HOST_SUFFIX}{httpx.URL(url).path.rstrip('/')}"
