from datetime import datetime, timezone
import logging

logger = logging.getLogger(__name__)


def utc_now_iso():
    """Return the current UTC timestamp in ISO 8601 format ending with 'Z'."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def normalize_utc(value):
    """Normalize an ISO 8601 timestamp string to UTC (YYYY-MM-DDTHH:MM:SSZ).

    Returns None when the input is missing, non-string, or cannot be parsed
    as a valid ISO 8601 datetime.
    """
    if value is None or not isinstance(value, str):
        return None

    text = value.strip()
    if not text:
        return None

    # Require a time component separator to avoid silently treating bare dates as midnight.
    if "T" not in text and "t" not in text and " " not in text:
        logger.warning("Invalid timestamp (missing time component): %r", value)
        return None

    normalized = text
    if normalized.endswith(("Z", "z")):
        normalized = normalized[:-1] + "+00:00"

    try:
        parsed = datetime.fromisoformat(normalized)
    except (ValueError, TypeError):
        logger.warning("Invalid ISO 8601 timestamp: %r", value)
        return None

    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)

    return parsed.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
