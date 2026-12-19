"""Structured JSON logger for CloudWatch Logs (Member 4).

Implements infrastructure/cloudwatch/logging-config.json:
- Required fields: timestamp (UTC ISO 8601), level, service, request_id, event, status
- Recursive secret redaction across dicts and lists via validators.redact_log_record()
- Sanitization of accidental secret patterns in exception messages
- Single-line JSON output compatible with CloudWatch Logs Insights
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os
import re
import sys
from typing import Any, Dict, Optional, TextIO

from infrastructure.dynamodb.validators import redact_log_record

_LEVEL_RANK = {
    "DEBUG": 10,
    "INFO": 20,
    "WARN": 30,
    "WARNING": 30,
    "ERROR": 40,
}

_SECRET_TEXT_PATTERNS = (
    re.compile(r"(AKIA|ASIA)[0-9A-Z]{16}"),
    re.compile(r"(?i)bearer\s+[A-Za-z0-9._\-+/=]+"),
    re.compile(r"(?i)(api[_-]?key|secret|token|password)\s*[:=]\s*['\"]?[^\s,'\";]+"),
)


def sanitize_message(text: str) -> str:
    """Redact common credential/token patterns from free-form log messages."""
    cleaned = str(text)
    for pattern in _SECRET_TEXT_PATTERNS:
        cleaned = pattern.sub("[REDACTED]", cleaned)
    return cleaned


def _utc_now_iso() -> str:
    return (
        datetime.now(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


class StructuredJsonLogger:
    """Single-line JSON logger with automatic secret redaction for AWS Lambda."""

    def __init__(
        self,
        service: str,
        *,
        level: Optional[str] = None,
        stream: Optional[TextIO] = None,
    ) -> None:
        self.service = service
        resolved_level = (level or os.getenv("LOG_LEVEL", "INFO")).strip().upper()
        if resolved_level == "WARNING":
            resolved_level = "WARN"
        self.level = resolved_level if resolved_level in _LEVEL_RANK else "INFO"
        self._stream = stream

    def _should_emit(self, level: str) -> bool:
        return _LEVEL_RANK.get(level, 20) >= _LEVEL_RANK.get(self.level, 20)

    def _write(self, payload: Dict[str, Any]) -> str:
        line = json.dumps(payload, default=str, separators=(",", ":"))
        target = self._stream if self._stream is not None else sys.stdout
        target.write(line + "\n")
        return line

    def log_event(
        self,
        level: str,
        event: str,
        *,
        status: str = "ok",
        request_id: Optional[str] = None,
        timestamp: Optional[str] = None,
        **metadata: Any,
    ) -> Optional[Dict[str, Any]]:
        """Emit a structured JSON log record matching logging-config.json."""
        norm_level = level.strip().upper()
        if norm_level == "WARNING":
            norm_level = "WARN"
        if not self._should_emit(norm_level):
            return None

        record: Dict[str, Any] = {
            "timestamp": timestamp or _utc_now_iso(),
            "level": norm_level,
            "service": self.service,
            "request_id": request_id or "none",
            "event": event,
            "status": status,
        }
        if metadata:
            sanitized_meta = redact_log_record(metadata)
            record.update(sanitized_meta)

        # Final safety pass ensures required keys cannot be overwritten by secrets
        safe_record = redact_log_record(record)
        self._write(safe_record)
        return safe_record

    def log_error(
        self,
        event: str,
        exc: Exception,
        *,
        status: str = "error",
        request_id: Optional[str] = None,
        timestamp: Optional[str] = None,
        **metadata: Any,
    ) -> Optional[Dict[str, Any]]:
        """Emit a safe ERROR record containing exception class and sanitized message."""
        return self.log_event(
            "ERROR",
            event,
            status=status,
            request_id=request_id,
            timestamp=timestamp,
            error_type=type(exc).__name__,
            error_message=sanitize_message(str(exc)),
            **metadata,
        )
