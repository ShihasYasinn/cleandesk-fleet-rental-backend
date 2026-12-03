"""Global utility helpers shared across Django apps."""

import logging
from datetime import date
from typing import Any, Optional

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

from commons.services import AppException

logger = logging.getLogger(__name__)


def parse_date_range(
    start_raw: Optional[str],
    end_raw: Optional[str],
    *,
    allow_empty: bool = False,
    allow_past: bool = True,
    today: Optional[date] = None,
) -> Optional[tuple[date, date]]:
    """Parse and validate an ISO YYYY-MM-DD date range.

    Raises `AppException('INVALID_DATE_RANGE')` when dates are missing,
    malformed, reversed, or in the past (when `allow_past=False`).
    """
    if not start_raw and not end_raw:
        if allow_empty:
            return None
        raise AppException(
            "INVALID_DATE_RANGE",
            message="Both start_date and end_date are required.",
        )

    if not start_raw or not end_raw:
        raise AppException(
            "INVALID_DATE_RANGE",
            message="Both start date and end date must be provided together.",
        )

    try:
        start_date = date.fromisoformat(str(start_raw).strip())
        end_date = date.fromisoformat(str(end_raw).strip())
    except ValueError as exc:
        raise AppException(
            "INVALID_DATE_RANGE",
            message="Dates must be formatted as YYYY-MM-DD.",
        ) from exc

    if end_date < start_date:
        raise AppException(
            "INVALID_DATE_RANGE",
            message="End date cannot be earlier than start date.",
        )

    if not allow_past and today is not None and start_date < today:
        raise AppException(
            "INVALID_DATE_RANGE",
            message="Start date cannot be in the past.",
        )

    return start_date, end_date


def broadcast_channel_event(
    group_name: str,
    handler_type: str,
    payload: dict[str, Any],
) -> None:
    """Safely send an event to a Django Channels group from synchronous code."""
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return

    try:
        async_to_sync(channel_layer.group_send)(
            group_name,
            {
                "type": handler_type,
                "payload": payload,
            },
        )
    except Exception:
        logger.warning(
            "Failed to broadcast WebSocket event '%s' to group '%s'.",
            handler_type,
            group_name,
            exc_info=True,
        )
