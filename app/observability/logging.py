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
    (re.compile(r"(api[_-]?key|password|secret|token|authorization)\s*[:=]\s*\S+", re.IGNORECASE), r"\1=***REDACTED***"),
    (re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b"), "***AADHAAR_REDACTED***"),
    (re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), "***PAN_REDACTED***"),
    (re.compile(r"\b\d{4,8}\b(?=.*otp)", re.IGNORECASE), "***OTP_REDACTED***"),
]


def redact_message(message: str) -> str:
    """Scrub sensitive patterns from log messages."""
    for pattern, replacement in REDACTED_PATTERNS:
        message = pattern.sub(replacement, message)
    return message


class InterceptHandler(logging.Handler):
    """Intercept standard logging messages and route them into Loguru."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno

        frame, depth = logging.currentframe(), 2
        while frame and frame.f_code.co_filename == logging.__file__:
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
    """Adapter wrapping Loguru to support both positional and keyword contextual logging."""

    def __init__(self, name: str) -> None:
        self._logger = logger.bind(name=name)

    def info(self, message: str, **kwargs: Any) -> None:
        if kwargs:
            extra = " ".join(f"{k}={v}" for k, v in kwargs.items())
            self._logger.info(f"{message} | {extra}")
        else:
            self._logger.info(message)

    def warning(self, message: str, **kwargs: Any) -> None:
        if kwargs:
            extra = " ".join(f"{k}={v}" for k, v in kwargs.items())
            self._logger.warning(f"{message} | {extra}")
        else:
            self._logger.warning(message)

    def error(self, message: str, **kwargs: Any) -> None:
        if kwargs:
            extra = " ".join(f"{k}={v}" for k, v in kwargs.items())
            self._logger.error(f"{message} | {extra}")
        else:
            self._logger.error(message)

    def debug(self, message: str, **kwargs: Any) -> None:
        if kwargs:
            extra = " ".join(f"{k}={v}" for k, v in kwargs.items())
            self._logger.debug(f"{message} | {extra}")
        else:
            self._logger.debug(message)


def get_logger(name: str | None = None) -> StructuredLoggerAdapter:
    """Get a named structured logger."""
    return StructuredLoggerAdapter(name or "citizen_engine")
