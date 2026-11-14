"""An independent oracle for the number rules: found by scanning, never by the SUT's regex."""

from __future__ import annotations


def oracle_numbers(text: str) -> list[str]:
    """Maximal runs of decimal digits, found by scanning (independent of re / the SUT)."""
    runs, cur = [], []
    for ch in text:
        if ch.isdecimal():
            cur.append(ch)
        elif cur:
            runs.append("".join(cur))
            cur = []
    if cur:
        runs.append("".join(cur))
    return runs


def oracle_written(text: str) -> list[str]:
    """Numbers as written (optional currency sign, digit groups joined by . or , before a digit, optional %),
    in order, deduplicated; found by scanning, independent of the SUT's regex."""
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        j = i + 1 if text[i] in "$\u20ac\u00a3" else i
        if j < n and text[j].isdecimal():
            while j < n and text[j].isdecimal():
                j += 1
            while j + 1 < n and text[j] in ".," and text[j + 1].isdecimal():
                j += 1
                while j < n and text[j].isdecimal():
                    j += 1
            if j < n and text[j] == "%":
                j += 1
            out.append(text[i:j])
            i = j
        else:
            i += 1
    return list(dict.fromkeys(out))


def oracle_uncovered(post: str, claim_texts: list[str]) -> set[str]:
    """A written number is covered iff every one of its digit runs is a digit run of some claim."""
    claim_runs = {run for t in claim_texts for run in oracle_numbers(t)}
    return {n for n in oracle_written(post) if not all(r in claim_runs for r in oracle_numbers(n))}
