"""Text normalization shared by the public-answer tools.

Folds a text so that the same word written with or without accents, in other letter case, or with full-width digits
compares equal. Pure, no I/O.
"""
from __future__ import annotations

import re
import unicodedata

_SPACES = re.compile(r"\s+")


def normalize(text: str) -> str:
    """NFKC (full-width digits and signs become plain), lower case, accents removed, spaces collapsed."""
    folded = unicodedata.normalize("NFKC", text).lower()
    stripped = "".join(ch for ch in unicodedata.normalize("NFD", folded) if unicodedata.category(ch) != "Mn")
    return _SPACES.sub(" ", stripped).strip()


__all__ = ["normalize"]
