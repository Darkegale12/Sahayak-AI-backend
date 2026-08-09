"""
Citizen AI Engine — Metrics Extension Point.

Layer:
    Core → Observability → Metrics

Responsibility:
    Provides a lightweight metrics interface that can be backed
    by Prometheus, OpenTelemetry, or a no-op implementation.
    This is an extension point — not fully implemented in the
    initial skeleton.

Future:
    - OpenTelemetry metrics SDK integration
    - Prometheus exposition via /metrics endpoint
    - Custom counters: agent_invocations, llm_tokens_used, workflow_completions
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


class MetricsBackend(Protocol):
    """Protocol for pluggable metrics backends."""

    def increment(self, name: str, value: float = 1.0, tags: dict[str, str] | None = None) -> None:
        """Increment a counter metric."""
        ...

    def gauge(self, name: str, value: float, tags: dict[str, str] | None = None) -> None:
        """Set a gauge metric."""
        ...

    def histogram(self, name: str, value: float, tags: dict[str, str] | None = None) -> None:
        """Record a histogram observation."""
        ...


@dataclass
class NoOpMetrics:
    """No-op metrics backend used when no observability stack is configured."""

    _counts: dict[str, float] = field(default_factory=dict)

    def increment(self, name: str, value: float = 1.0, tags: dict[str, str] | None = None) -> None:
        self._counts[name] = self._counts.get(name, 0) + value

    def gauge(self, name: str, value: float, tags: dict[str, str] | None = None) -> None:
        self._counts[name] = value

    def histogram(self, name: str, value: float, tags: dict[str, str] | None = None) -> None:
        pass  # No-op for skeleton


# Singleton — replace with a real backend during production setup
_metrics: MetricsBackend = NoOpMetrics()


def get_metrics() -> MetricsBackend:
    """Return the current metrics backend instance."""
    return _metrics


def set_metrics(backend: MetricsBackend) -> None:
    """Replace the global metrics backend."""
    global _metrics
    _metrics = backend
