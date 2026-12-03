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

# The modules an app may import from the base: its public tools. An app imports nothing else, and no name that starts with an
# underscore. ``agentbu.testing.app_shape`` and the all-apps test read this list; a module is added here on purpose, never by
# accident. (Modules that belong to one app, and that the lean-base move takes out of the base, are not on it.)
PUBLIC_MODULES: tuple[str, ...] = (
    "agentbu",
    "agentbu.api.app",
    "agentbu.api.deps",
    "agentbu.api.uploads",
    "agentbu.auth.deps",
    "agentbu.auth.errors",
    "agentbu.auth.ratelimit",
    "agentbu.auth.tokens",
    "agentbu.checks",
    "agentbu.components.fakes",
    "agentbu.components.nebius",
    "agentbu.config",
    "agentbu.limits",
    "agentbu.logging_redaction",
    "agentbu.media.images",
    "agentbu.media.store",
    "agentbu.models",
    "agentbu.origin",
    "agentbu.plugin",
    "agentbu.privacy",
    "agentbu.profile_rules",
    "agentbu.repository",
    "agentbu.schemas",
    "agentbu.style",
    "agentbu.style.capabilities",
    "agentbu.style.loader",
    "agentbu.style.types",
    "agentbu.testing.app_shape",
    "agentbu.testing.fixtures",
    "agentbu.testing.images",
    "agentbu.testing.nebius_support",
    "agentbu.testing.number_oracle",
    "agentbu.timeutil",
    "agentbu.tools.app_check",
    "agentbu.tools.facts",
    "agentbu.tools.guard",
    "agentbu.tools.handoff",
    "agentbu.tools.normalize",
    "agentbu.tools.prices",
    "agentbu.tools.public",
    "agentbu.tools.untrusted",
)
