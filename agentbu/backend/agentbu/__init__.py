"""AgentBu: the base for agents that know one small business and never invent or leak anything.

The ``agentbu`` package holds what every app shares: the per-business data model and repository, access tokens
and rate limits, the deterministic checks and the honesty validator, the industry and style-pack loaders,
profiles and business facts, media handling, log redaction and the FastAPI application factory that apps
register on. It imports no app.

Sub-packages
------------
- ``agentbu.config``      application Settings (pydantic-settings)
- ``agentbu.models``      SQLAlchemy 2 ORM models
- ``agentbu.repository``  async, business-scoped data access layer
- ``agentbu.schemas``     Pydantic v2 schemas
- ``agentbu.auth``        tokens, scopes and rate limits
- ``agentbu.checks``      deterministic rule checks
- ``agentbu.style``       industry and style-pack loading, shared types
- ``agentbu.media``       photo sanitizing and storage
- ``agentbu.api``         application factory, base dependencies and the plugin protocol
"""
__version__ = "0.1.0"
