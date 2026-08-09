"""
Citizen AI Engine — Distributed Tracing Extension Point.

Layer:
    Core → Observability → Tracing

Responsibility:
    Provides helpers for distributed tracing via OpenTelemetry.
    In the initial skeleton this is a stub that can be activated
    by installing the [observability] extras and setting
    OTEL_EXPORTER_OTLP_ENDPOINT.

Future:
    - Automatic FastAPI span creation
    - Agent execution spans
    - LLM call spans with token counts
    - Cross-service trace propagation to Core Backend
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Generator

from app.observability.logging import get_logger

logger = get_logger(__name__)


@contextmanager
def trace_span(name: str, attributes: dict[str, Any] | None = None) -> Generator[None, None, None]:
    """Context manager for creating a trace span.

    Currently a no-op stub. When OpenTelemetry is configured, this
    will create real spans with the provided name and attributes.

    Args:
        name: Span name (e.g., "agent.scheme.execute").
        attributes: Key-value attributes to attach to the span.
    """
    # TODO: Replace with OpenTelemetry span creation when observability extras are installed
    logger.debug("trace_span_start", span_name=name, attributes=attributes or {})
    try:
        yield
    finally:
        logger.debug("trace_span_end", span_name=name)


def setup_tracing(service_name: str, otel_endpoint: str | None = None) -> None:
    """Initialize OpenTelemetry tracing.

    Args:
        service_name: The service name for span identification.
        otel_endpoint: OTLP exporter endpoint. If None, tracing is disabled.
    """
    if not otel_endpoint:
        logger.info("tracing_disabled", reason="OTEL_EXPORTER_OTLP_ENDPOINT not configured")
        return

    try:
        # Lazy import — only available with [observability] extras
        from opentelemetry import trace
        from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor

        resource = Resource.create({"service.name": service_name})
        provider = TracerProvider(resource=resource)
        exporter = OTLPSpanExporter(endpoint=otel_endpoint)
        provider.add_span_processor(BatchSpanProcessor(exporter))
        trace.set_tracer_provider(provider)

        logger.info("tracing_enabled", endpoint=otel_endpoint, service=service_name)
    except ImportError:
        logger.warning(
            "tracing_import_error",
            msg="OpenTelemetry packages not installed. Run: pip install citizen-ai-engine[observability]",
        )
