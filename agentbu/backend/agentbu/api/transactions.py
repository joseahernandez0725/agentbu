"""``POST /api/transactions``: the rows of a business that its owner chose to send (business-data, task 8, minimal version).

* Authenticated with the business's ``extension`` token: the token alone decides the business (no id in the path, as the capture route).
* Rate-limited with the existing ``capture`` budget.
* At most 500 rows per request, no batches. Each row has exactly five fields (the date, the direction, the share as a signed integer
  number of cents, the cleaned description, the Row_Key); any other field is a 422.
* The base checks again, with its own privacy check, that no description holds a private item. One bad row refuses the whole request
  with a generic 422 that names no value, no row and no index, and nothing is stored.
* Replace, never add, by Row_Key: the answer is ``{stored, replaced, unchanged}``.

Check order of the base: 401, 403, 429, then 422. **Nothing here logs or returns a description or an amount.**
"""
from __future__ import annotations

import datetime as dt
from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator

from agentbu.api.deps import SessionDep
from agentbu.auth.deps import EXTENSION_AUTH, EXTENSION_CAPTURE_LIMIT, AuthContext
from agentbu.transactions import (
    MAX_DESCRIPTION,
    MAX_ROWS,
    MAX_SHARE_CENTS,
    TransactionRow,
    upsert_transactions,
)

router = APIRouter(prefix="/api")


class TransactionIn(BaseModel):
    """One row. ``extra="forbid"``: a category, a percentage or an original amount is a 422."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=False)

    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    direction: Literal["in", "out"]
    # A JSON integer only: never a float, a string or a boolean.
    share_cents: StrictInt = Field(ge=-MAX_SHARE_CENTS, le=MAX_SHARE_CENTS)
    description: str = Field(min_length=1, max_length=MAX_DESCRIPTION)
    row_key: str = Field(pattern=r"^[0-9a-f]{64}$")

    @field_validator("date")
    @classmethod
    def _real_date(cls, value: str) -> str:
        try:
            dt.date.fromisoformat(value)
        except ValueError:
            raise ValueError("not a date") from None
        return value


class TransactionsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rows: list[TransactionIn] = Field(min_length=1, max_length=MAX_ROWS)


class TransactionsOut(BaseModel):
    stored: int
    replaced: int
    unchanged: int


ExtensionAuthDep = Annotated[AuthContext, Depends(EXTENSION_AUTH)]


@router.post("/transactions", response_model=TransactionsOut, dependencies=[Depends(EXTENSION_CAPTURE_LIMIT)])
async def post_transactions(body: TransactionsIn, session: SessionDep, auth: ExtensionAuthDep) -> TransactionsOut:
    rows = [
        TransactionRow(r.row_key, dt.date.fromisoformat(r.date), r.direction, r.share_cents, r.description)
        for r in body.rows
    ]
    # The date range, the duplicates and the privacy check are the base's own (`InvalidTransactionError` -> a generic 422);
    # `upsert_transactions` runs them before it touches the database.
    counts = await upsert_transactions(session, auth.business_id, rows)
    return TransactionsOut(stored=counts.stored, replaced=counts.replaced, unchanged=counts.unchanged)


__all__ = ["TransactionIn", "TransactionsIn", "TransactionsOut", "post_transactions", "router"]
