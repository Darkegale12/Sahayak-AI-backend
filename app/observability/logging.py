"""
Citizen AI Engine — Structured Logging.

Layer:
    Core → Observability → Logging

Responsibility:
    Configures structlog for JSON-formatted structured logging with
    automatic sensitive-data redaction. Every log entry carries
    correlation IDs (request_id, workflow_id) when available.

Security:
    The REDACTED_PATTERNS list ensures that API keys, passwords,
    Aadhaar numbers, PAN numbers, and OTPs are never written to logs.
"""

from __future__ import annotations

import logging
import re
import sys
from typing import Any

import structlog


# ── Sensitive Data Redaction ──────────────────────────────────

REDACTED_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(api[_-]?key|password|secret|token|authorization)\s*[:=]\s*\S+", re.IGNORECASE), r"\1=***REDACTED***"),
    (re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b"), "***AADHAAR_REDACTED***"),           # Aadhaar
    (re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), "***PAN_REDACTED***"),                   # PAN
    (re.compile(r"\b\d{4,8}\b(?=.*otp)", re.IGNORECASE), "***OTP_REDACTED***"),                 # OTP-like
]


def _redact_sensitive_data(
    _logger: Any, _method: str, event_dict: dict[str, Any]
) -> dict[str, Any]:
    """Structlog processor that scrubs sensitive patterns from log messages."""
    for key, value in list(event_dict.items()):
        if isinstance(value, str):
            for pattern, replacement in REDACTED_PATTERNS:
                value = pattern.sub(replacement, value)
            event_dict[key] = value
    return event_dict


# ── Setup ─────────────────────────────────────────────────────


def setup_logging(log_level: str = "INFO", json_format: bool = True) -> None:
    """Configure structlog and standard logging for the application.

    Args:
        log_level: Minimum log level (DEBUG, INFO, WARNING, ERROR).
        json_format: If True, output JSON lines. If False, use colored console output.
    """
    shared_processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.stdlib.add_logger_name,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.StackInfoRenderer(),
        _redact_sensitive_data,
    ]

    if json_format:
        renderer: structlog.types.Processor = structlog.processors.JSONRenderer()
    else:
        renderer = structlog.dev.ConsoleRenderer(colors=True)

    structlog.configure(
        processors=[
            *shared_processors,
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        processors=[
            structlog.stdlib.ProcessorFormatter.remove_processors_meta,
            renderer,
        ],
    )

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    root_logger.handlers.clear()
    root_logger.addHandler(handler)
    root_logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))

    # Quiet noisy libraries
    for name in ("httpx", "httpcore", "urllib3", "asyncio"):
        logging.getLogger(name).setLevel(logging.WARNING)


def get_logger(name: str | None = None) -> structlog.stdlib.BoundLogger:
    """Get a named structlog logger.

    Args:
        name: Logger name, typically __name__ of the calling module.

    Returns:
        A bound structured logger.
    """
    return structlog.get_logger(name)
