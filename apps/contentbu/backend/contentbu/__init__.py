"""ContentBu: an AI ghostwriter for small businesses.

Turns what the owner researches and photographs into educational posts for the owner's customers, in the owner's
voice, every claim linked to its source. This package is the app's backend module. It registers on the AgentBu base
(``agentbu``) through :mod:`contentbu.plugin`; the base never imports it.

Sub-packages
------------
- ``contentbu.api``         routes, dependencies and the application
- ``contentbu.components``  classifier, generator, idea generator, reviewer, photo describer
- ``contentbu.services``    pipeline orchestration (capture, ideas, generation, edits, status)
- ``contentbu.mcp_server``  the MCP connector
- ``contentbu.pack``        the style pack contract and loader
"""
__version__ = "0.1.0"
