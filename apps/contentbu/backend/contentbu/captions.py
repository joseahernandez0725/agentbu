"""The Caption: the one definition of the text a post publishes. (Moved from the base by the lean-base spec.)"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

CAPTION_SEPARATOR = "\n\n"


def compose_caption(texts: Mapping[str, str], languages: Sequence[str]) -> str:
    """Join ``texts[lang]`` for ``lang`` in ``languages`` with one blank line.

    For one language the Caption is that text, unchanged.
    """
    return CAPTION_SEPARATOR.join(texts[lang] for lang in languages)
