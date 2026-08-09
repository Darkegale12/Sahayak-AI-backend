"""
Citizen AI Engine — Observability Package.

Layer:
    Core → Observability

Responsibility:
    Structured logging, metrics extension points, and distributed
    tracing stubs. All modules redact sensitive data before logging.
"""

from app.observability.logging import setup_logging, get_logger

__all__ = ["setup_logging", "get_logger"]
