"""
Citizen AI Engine — Integrations Package.

Layer:
    Core → Integrations

Responsibility:
    Client wrappers for external infrastructure (databases, storage,
    message queues) and service integrations (Core Backend, government
    APIs). Each sub-package provides an async-compatible client that
    can be injected via FastAPI dependencies.
"""
