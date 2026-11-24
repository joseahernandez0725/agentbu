"""The business's transactions: validation of what a client sends, and replace-not-add storage (business-data, task 8).

A client (an app's module on the owner's computer) sends the rows the owner chose: for each, the date, the direction, the share that counts
for the business as a signed integer number of cents, the cleaned description and the Row_Key. The Row_Key identifies the BANK row, not
the share: sending the same row again with a new share replaces the stored share, so the same bank row never counts twice.

**Nothing here logs or prints.** A description is what the owner's bank wrote and an amount is the owner's money: there is no logging
call in this module, a row hides them from ``repr``, and a failure of the database is re-raised as a plain ``TransactionStoreError`` that
carries no parameter (a driver error prints the values it was given). A test reads this module's syntax tree and fails if it ever uses
``logging`` or ``print``, or ``float`` on money.
"""
from __future__ import annotations

import datetime as dt
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.sql import func

from agentbu.models import Transaction
from agentbu.privacy import contains_private_item
from agentbu.repository import NotFoundError

MAX_ROWS = 500
MAX_DESCRIPTION = 120
#: The absolute share is below 10,000,000.00 (a thousand million cents).
MAX_SHARE_CENTS = 999_999_999
EARLIEST = dt.date(2000, 1, 1)
DIRECTIONS = ("in", "out")
_ROW_KEY = re.compile(r"[0-9a-f]{64}")
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


class InvalidTransactionError(ValueError):
    """A row is not acceptable. The message is generic and holds no value, no row and no index."""


class PrivateDataInDescription(InvalidTransactionError):
    """A description still holds something the code layer removes (a card, a number, an email, a phone, an account)."""


class DuplicateRowKey(InvalidTransactionError):
    """Two rows of one request have the same Row_Key."""


class TransactionStoreError(RuntimeError):
    """The database refused the operation. The message never carries a value."""


@dataclass(frozen=True)
class TransactionRow:
    """One row to store. ``repr`` shows the Row_Key and the direction; never the description or the amount."""

    row_key: str
    date: dt.date
    direction: str
    share_cents: int = field(repr=False)
    description: str = field(repr=False)


@dataclass(frozen=True)
class UpsertCounts:
    stored: int
    replaced: int
    unchanged: int


def validate_row(row: TransactionRow, *, today: dt.date | None = None) -> None:
    """The base's own checks of one row. Raises ``InvalidTransactionError``; the message never names a value."""
    latest = (today or dt.datetime.now(dt.UTC).date()) + dt.timedelta(days=1)
    if not _ROW_KEY.fullmatch(row.row_key):
        raise InvalidTransactionError("A row key is not valid.")
    if not (EARLIEST <= row.date <= latest):
        raise InvalidTransactionError("A date is out of range.")
    if row.direction not in DIRECTIONS:
        raise InvalidTransactionError("A direction is not valid.")
    if isinstance(row.share_cents, bool) or not isinstance(row.share_cents, int) or abs(row.share_cents) > MAX_SHARE_CENTS:
        raise InvalidTransactionError("An amount is not valid.")
    if not (1 <= len(row.description) <= MAX_DESCRIPTION) or _CONTROL.search(row.description):
        raise InvalidTransactionError("A description is not valid.")
    if contains_private_item(row.description):
        raise PrivateDataInDescription("A description holds private data.")


def validate_rows(rows: Sequence[TransactionRow], *, today: dt.date | None = None) -> None:
    """Validates a whole request: size, duplicates, and every row. One bad row refuses everything."""
    if not 1 <= len(rows) <= MAX_ROWS:
        raise InvalidTransactionError("The number of rows is not valid.")
    if len({r.row_key for r in rows}) != len(rows):
        raise DuplicateRowKey("A row key is repeated.")
    for row in rows:
        validate_row(row, today=today)


async def upsert_transactions(session: AsyncSession, business_id: UUID, rows: Sequence[TransactionRow]) -> UpsertCounts:
    """Stores the rows of one business: all or none, replace-not-add by Row_Key.

    * a new Row_Key is stored (``stored``);
    * an existing Row_Key with the same date, direction, share and description changes nothing (``unchanged``);
    * an existing Row_Key with any other value replaces the row (``replaced``): the share the owner set with a new percentage, for example.

    The counts come from a ``SELECT`` of the existing keys in the same transaction, then ``INSERT ... ON CONFLICT (business_id, row_key)
    DO UPDATE``. A concurrent request for the same keys can only replace, never duplicate, because the unique constraint backs it (the
    counts of the slower request may then be off by that race; the table is right).
    """
    validate_rows(rows)
    try:
        keys = [r.row_key for r in rows]
        existing = {
            t.row_key: (t.date, t.direction, t.share_cents, t.description)
            for t in (await session.execute(select(Transaction).where(Transaction.business_id == business_id, Transaction.row_key.in_(keys)))).scalars()
        }
        stored = replaced = unchanged = 0
        todo: list[dict[str, object]] = []
        for r in rows:
            values = (r.date, r.direction, r.share_cents, r.description)
            if r.row_key not in existing:
                stored += 1
            elif existing[r.row_key] == values:
                unchanged += 1
                continue
            else:
                replaced += 1
            todo.append(
                {"business_id": business_id, "row_key": r.row_key, "date": r.date, "direction": r.direction, "share_cents": r.share_cents, "description": r.description}
            )
        if todo:
            stmt = pg_insert(Transaction).values(todo)
            stmt = stmt.on_conflict_do_update(
                index_elements=[Transaction.business_id, Transaction.row_key],
                set_={
                    "date": stmt.excluded.date,
                    "direction": stmt.excluded.direction,
                    "share_cents": stmt.excluded.share_cents,
                    "description": stmt.excluded.description,
                    "updated_at": func.now(),
                },
            )
            await session.execute(stmt)
        await session.commit()
        return UpsertCounts(stored, replaced, unchanged)
    except IntegrityError:
        await session.rollback()
        # The only foreign key is the business: it is gone (or never existed).
        raise NotFoundError("business not found") from None
    except SQLAlchemyError:
        await session.rollback()
        raise TransactionStoreError("The transactions could not be stored.") from None


async def list_transactions(session: AsyncSession, business_id: UUID) -> list[TransactionRow]:
    """The stored rows of one business, oldest date first. (For tests and, later, for the money facts.)"""
    result = await session.execute(
        select(Transaction).where(Transaction.business_id == business_id).order_by(Transaction.date, Transaction.row_key)
    )
    return [TransactionRow(t.row_key, t.date, t.direction, t.share_cents, t.description) for t in result.scalars()]


__all__ = [
    "DuplicateRowKey",
    "InvalidTransactionError",
    "MAX_ROWS",
    "PrivateDataInDescription",
    "TransactionRow",
    "TransactionStoreError",
    "UpsertCounts",
    "list_transactions",
    "upsert_transactions",
    "validate_row",
    "validate_rows",
]
