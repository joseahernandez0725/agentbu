"""Post texts: turn a generator's output into one text per language, in the pack's order."""

from __future__ import annotations

from collections.abc import Sequence

from contentbu.components.nebius import NebiusParseError
from contentbu.schemas import RawPost


class GeneratorOutputError(NebiusParseError):
    """The generator did not return a usable text for every language.

    A ``NebiusParseError``, so the existing "answer unusable, try again" path applies (502) and nothing is written.
    """


def normalize_raw_post(raw: RawPost, languages: Sequence[str]) -> dict[str, str]:
    """The post's texts as ``{language: text}`` in ``languages`` order.

    * One language: ``post_text`` as given (``texts[language]`` when ``post_text`` is empty).
    * Several languages: every language must have a non-blank text in ``raw.texts``, otherwise
      :class:`GeneratorOutputError`. Extra languages the pack does not list are ignored.
    """
    if len(languages) == 1:
        (language,) = languages
        return {language: raw.post_text or raw.texts.get(language, "")}
    texts: dict[str, str] = {}
    for language in languages:
        text = raw.texts.get(language, "")
        if not text.strip():
            raise GeneratorOutputError()
        texts[language] = text
    return texts
