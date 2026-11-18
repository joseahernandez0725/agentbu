"""Tools every app can use on day one: answers that never state a price, public versus private facts, the owner hand-off
and public access with limits.

Each tool is a module with a short, documented surface. This package imports nothing at load time, so a check can import
``agentbu.tools.prices`` without pulling in the database or the model client.
"""
