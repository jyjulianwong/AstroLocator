"""Lambda entry-point wrapper: answers scheduled warm-up pings, forwards everything else."""

import logging
from collections.abc import Callable
from typing import Any

from astrolocator.servers.common.services import warm_up

logger = logging.getLogger(__name__)


def build_handler(
    http_handler: Callable[[Any, Any], Any],
    warm: Callable[[], None] = warm_up,
) -> Callable[[Any, Any], Any]:
    """`warm` does the service's one-off work at init (default: the calculation services; a
    service that needs none passes a no-op)."""
    try:
        warm()
    except Exception:  # never let a warm-up problem stop the function from starting
        logger.exception("warm-up failed")

    def handler(event: Any, context: Any) -> Any:
        # EventBridge's scheduled ping keeps a container warm; it is not an HTTP request.
        if isinstance(event, dict) and event.get("source") == "aws.events":
            return {"warm": True}
        return http_handler(event, context)

    return handler
