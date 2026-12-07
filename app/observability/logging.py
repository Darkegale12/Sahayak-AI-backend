"""
Citizen AI Engine — Core Structured & Terminal Logging using Loguru.

Layer:
    Observability & Auditing

Responsibility:
    Configures Loguru colored terminal output with timestamp, module name, and sensitive data redaction.
    Agent execution logs stream to the terminal without polluting the citizen MongoDB database.
"""

from __future__ import annotations

import logging
import re
import sys
from typing import Any

from loguru import logger

# ── Sensitive Data Redaction ──────────────────────────────────

REDACTED_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"(api[_-]?key|password|secret|token|authorization|x-client-secret)\s*[:=]\s*\S+", re.IGNORECASE), r"\1=***REDACTED***"),
    (re.compile(r"(X-Amz-Signature|X-Amz-Credential|Signature|AWSAccessKeyId)=[^&\s]+", re.IGNORECASE), r"\1=***REDACTED***"),
    (re.compile(r"Bearer\s+[A-Za-z0-9\-_\.]+", re.IGNORECASE), "Bearer ***REDACTED***"),
    (re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}\b"), "***AADHAAR_REDACTED***"),
    (re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), "***PAN_REDACTED***"),
    (re.compile(r"\b\d{4,8}\b(?=.*otp)", re.IGNORECASE), "***OTP_REDACTED***"),
]


def redact_message(message: str) -> str:
    """Scrub sensitive patterns from log messages."""
    for pattern, replacement in REDACTED_PATTERNS:
        message = pattern.sub(replacement, message)
    return message


def redact_value(key: str, value: Any) -> str:
    """Redact sensitive key-value pairs before logging."""
    sensitive_keys = {
        "aadhaar",
        "aadhaar_number",
        "account_number",
        "raw_text",
        "token",
        "access_token",
        "auth_token",
        "secret",
        "password",
        "presigned_url",
        "signed_url",
    }
    if key.lower() in sensitive_keys:
        return "***REDACTED***"
    return redact_message(str(value))


class InterceptHandler(logging.Handler):
    """Intercept standard logging messages and route them into Loguru."""

    def emit(self, record: logging.LogRecord) -> None:
        level: str | int
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        frame: Any = logging.currentframe()
        depth = 2
        while frame is not None and frame.f_code.co_filename == logging.__file__:
            frame = frame.f_back
            depth += 1

        logger.opt(depth=depth, exception=record.exc_info).log(
            level, record.getMessage()
        )


def setup_logging(log_level: str = "INFO", json_format: bool = False) -> None:
    """Configure Loguru colored terminal logging."""
    logger.remove()

    log_format = (
        "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
        "<level>{level: <8}</level> | "
        "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
        "<level>{message}</level>"
    )

    logger.add(
        sys.stderr,
        format=log_format,
        level=log_level.upper(),
        colorize=True,
    )

    # Intercept standard library logging
    logging.basicConfig(handlers=[InterceptHandler()], level=0, force=True)

    # Quiet external noisy libraries
    for name in ("httpx", "httpcore", "urllib3", "asyncio", "watchfiles"):
        logging.getLogger(name).setLevel(logging.WARNING)


class StructuredLoggerAdapter:
    """Adapter wrapping Loguru to support both positional and keyword contextual logging with PII redaction."""

    def __init__(self, name: str) -> None:
        self._logger = logger.bind(name=name)

    def _format(self, message: str, kwargs: dict[str, Any]) -> str:
        safe_msg = redact_message(message)
        if not kwargs:
            return safe_msg
        extra = " ".join(f"{k}={redact_value(k, v)}" for k, v in kwargs.items())
        return f"{safe_msg} | {extra}"

    def info(self, event: str, /, **kwargs: Any) -> None:
        self._logger.info(self._format(event, kwargs))

    def warning(self, event: str, /, **kwargs: Any) -> None:
        self._logger.warning(self._format(event, kwargs))

    def error(self, event: str, /, **kwargs: Any) -> None:
        self._logger.error(self._format(event, kwargs))

    def debug(self, event: str, /, **kwargs: Any) -> None:
        self._logger.debug(self._format(event, kwargs))


def get_logger(name: str | None = None) -> StructuredLoggerAdapter:
    """Get a named structured logger."""
    return StructuredLoggerAdapter(name or "citizen_engine")
