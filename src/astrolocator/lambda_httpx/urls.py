import re

import httpx

# A Lambda function is addressed as `https://<function-name>.lambda/<path>`. `.lambda` is not a
# real top-level domain, so without the transport mounted the name fails to resolve instead of
# reaching anything. The URL has to look like https because libraries that fetch from a URL (an
# A2A agent card, for one) refuse anything else.
HOST_SUFFIX = ".lambda"
# A function name is one DNS label, so at most 63 characters (Lambda itself allows 64):
# letters, digits, hyphens and underscores.
_NAME = re.compile(r"^[A-Za-z0-9_-]{1,63}$")


def is_lambda_url(url: httpx.URL | str) -> bool:
    return httpx.URL(url).host.endswith(HOST_SUFFIX)


def function_name(url: httpx.URL | str) -> str:
    """The function a `https://<name>.lambda/<path>` URL names.

    A URL host is case-insensitive in `httpx`, so use lowercase function names.
    """
    host = httpx.URL(url).host
    if not host.endswith(HOST_SUFFIX):
        raise ValueError(f"not a Lambda URL (https://<function-name>{HOST_SUFFIX}): {url}")
    name = host.removesuffix(HOST_SUFFIX)
    if not _NAME.match(name):
        raise ValueError(f"not a valid Lambda function name: {name!r}")
    return name
