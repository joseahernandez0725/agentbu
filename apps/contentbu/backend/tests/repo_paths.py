"""Where the repository's folders are, for tests that read the real industries and packs."""
from pathlib import Path

REPO = Path(__file__).resolve().parents[4]
INDUSTRIES = REPO / "agentbu" / "industries"  # industry.py and businesses/ (the base)
PACKS = REPO / "apps" / "contentbu" / "industries"  # pack.py and prompts/ (ContentBu)
