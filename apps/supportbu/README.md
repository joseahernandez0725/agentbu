# SupportBu

**Status: placeholder.** The code arrives with the next spec. This folder holds no code on purpose.

SupportBu is the second app on the AgentBu base. It talks to one prospective customer of a small business, gathers what
the owner needs to prepare a quote, and hands it to the owner. **It never gives prices.**

It will be a folder like `../contentbu/`: a backend module that registers on the base through the entry-point group
`agentbu.apps` (see `../../agentbu/backend/agentbu/plugin.py`), its own front end, and its own prompts per industry. It
shares the base's industries (`../../agentbu/industries/`) and its honesty checks, so it, too, never invents or leaks
anything about the business.
