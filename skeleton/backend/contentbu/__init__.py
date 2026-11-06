"""ContentBu — AI ghostwriter for small businesses.

The ``contentbu`` package is the skeleton-core backend.  It provides the
per-business data model, capture pipeline, and end-to-end content generation
loop built on FastAPI, SQLAlchemy 2, and the Nebius Token Factory.

Sub-packages
------------

- ``contentbu.config``      — application Settings (pydantic-settings)
- ``contentbu.models``      — SQLAlchemy 2 ORM models
- ``contentbu.repository`` — async, business-scoped data access layer
- ``contentbu.schemas``     — Pydantic v2 API request/response schemas
- ``contentbu.components``  — domain component protocols & implementations
- ``contentbu.services``    — pipeline orchestration / service layer
- ``contentbu.api``         — FastAPI routers
- ``contentbu.style``       — style pack loader and types
- ``contentbu.checks``      — deterministic rule checks
"""

__version__ = "0.1.0"
