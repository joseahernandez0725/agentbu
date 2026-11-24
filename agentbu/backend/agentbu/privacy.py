"""The base's own privacy check for text that clients send (business-data, task 8).

A Python copy of the code layer of a client's private-capture module (``src/transactions/codeLayer.ts`` there). The client removes
private numbers from a bank description on the owner's computer BEFORE anything is sent; the base does not trust that: it runs the same
rule again on receipt, so a client that skipped the layer cannot store a card number, an account, a phone or an address. A drift test
(in the suite of the app that ships the client, which can read both) compares the two on the client's shared examples file.

Deliberately blunt, like the module's: any run of nine or more digits (with the separators a person writes between groups), any text
with an ``@`` and a part after it, a phone shape, and an account label followed by four or more digits. A reference number lost costs
nothing; a card number kept costs the product its promise.

The base is stricter than the module in one way, on purpose: a digit of any script (``Nd``) counts as a digit, where the module's
pattern reads ASCII digits after the NFKC normalization (which already turns full-width digits into ASCII).

This module never logs and never prints: a description can hold what the owner's bank wrote.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

MARKER = "[removed]"
#: Longer text is cut before cleaning (a description is one line of a statement).
MAX_DESCRIPTION_CHARS = 2000

# Every pattern also matches an item that TOUCHES another one (no ``\b`` next to a letter or digit that may belong to the item before),
# and ``clean`` repeats the steps until nothing changes, so an item that only shows once its neighbour is gone is removed too.
_EMAIL = re.compile(r"[^\s@]*@[^\s@]+")
_DIGIT_RUN = re.compile(r"\+?\(?[0-9](?:[ .()+-]{0,3}[0-9])*\)?")
_PHONE_TEN = re.compile(r"(?:\+[0-9]{1,3}[ .-]?)?(?:\([0-9]{3}\)|(?<![0-9])[0-9]{3})[ .-]?[0-9]{3}[ .-]?[0-9]{4}(?![0-9])")
_PHONE_SEVEN = re.compile(r"(?<![0-9])[0-9]{3}[-.][0-9]{4}(?![0-9])")
_ACCOUNT_TOKEN = re.compile(r"(?<![a-z])(?:acct|account|acc|routing|rtn|iban|cuenta|ruta)(?![a-z])[\s#:.-]*[0-9]{4,}", re.IGNORECASE)
_MAX_PASSES = MAX_DESCRIPTION_CHARS + 1


@dataclass(frozen=True)
class RemovedCounts:
    email: int = 0
    card: int = 0
    number: int = 0
    phone: int = 0
    account: int = 0

    @property
    def total(self) -> int:
        return self.email + self.card + self.number + self.phone + self.account


@dataclass(frozen=True)
class CleanResult:
    cleaned: str
    removed: RemovedCounts


def _ascii_digits(text: str) -> str:
    """Any decimal digit of any script becomes its ASCII digit, so that it cannot hide a number."""
    return "".join(str(unicodedata.digit(c)) if c.isdigit() and unicodedata.category(c) == "Nd" else c for c in text)


def _count_digits(text: str) -> int:
    return sum(1 for c in text if "0" <= c <= "9")


def clean(raw: str) -> CleanResult:
    """Removes the private items of a description, the way the module's ``clean`` does. Total: any string gives a result."""
    counts = {"email": 0, "card": 0, "number": 0, "phone": 0, "account": 0}
    text = _ascii_digits(unicodedata.normalize("NFKC", str(raw)[:MAX_DESCRIPTION_CHARS]))
    text = re.sub(r"\s+", " ", text).strip()

    def hit(kind: str):
        def replace(_: re.Match[str]) -> str:
            counts[kind] += 1
            return f" {MARKER} "

        return replace

    def digit_run(match: re.Match[str]) -> str:
        digits = _count_digits(match.group(0))
        if digits < 9:
            return match.group(0)
        counts["card" if 13 <= digits <= 19 else "number"] += 1
        return f" {MARKER} "

    for _ in range(_MAX_PASSES):
        before = text
        text = _EMAIL.sub(hit("email"), text)
        text = _DIGIT_RUN.sub(digit_run, text)
        text = _PHONE_TEN.sub(hit("phone"), text)
        text = _PHONE_SEVEN.sub(hit("phone"), text)
        text = _ACCOUNT_TOKEN.sub(hit("account"), text)
        if text == before:
            break
    text = re.sub(r"\s+", " ", text).strip()
    return CleanResult(text, RemovedCounts(**counts))


def contains_private_item(text: str) -> bool:
    """True when the text still holds something the code layer removes.

    The module's own marker (``[removed]``) is what a cleaned description holds where an item was, so it is not an item; it is taken out
    first, so that it cannot be used to hide one.
    """
    return clean(str(text).replace(MARKER, " ")).removed.total > 0


__all__ = ["CleanResult", "MARKER", "MAX_DESCRIPTION_CHARS", "RemovedCounts", "clean", "contains_private_item"]
