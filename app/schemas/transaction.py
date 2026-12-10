
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


TransactionType = Literal["income", "expense"]

TransactionStatus = Literal[
    "pending",
    "settled",
    "cancelled",
]

MAX_AMOUNT_CENTS = 2**63 - 1


class TransactionBase(BaseModel):
    """Common fields for financial transactions."""

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )

    description: str = Field(
        min_length=1,
        max_length=255,
        description="Financial transaction description",
    )

    category: str = Field(
        min_length=1,
        max_length=100,
        description="Financial transaction category",
    )

    type: TransactionType = Field(
        description="Transaction type: income or expense",
    )

    amount_cents: int = Field(
        gt=0,
        le=MAX_AMOUNT_CENTS,
        strict=True,
        description="Financial amount in integer cents",
    )

    due_date: date = Field(
        description="Transaction due date",
    )


class TransactionCreate(TransactionBase):
    """Schema for creating financial transactions."""

    pass


class TransactionUpdate(TransactionBase):
    """Schema for replacing editable transaction fields."""

    pass


class TransactionResponse(TransactionBase):
    """Schema for financial transaction responses."""

    id: int = Field(gt=0)

    status: TransactionStatus

    settlement_date: date | None = None

    recurring_transaction_id: int | None = Field(
        default=None,
        gt=0,
    )

    occurrence_month: date | None = None
