import re
from datetime import date
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
)


TransactionType = Literal["income", "expense"]

TransactionStatus = Literal[
    "pending",
    "settled",
    "cancelled",
]

MAX_AMOUNT_CENTS = 2**63 - 1

ISO = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def only_iso_text(value: object) -> object:
    """Allow only civil date objects or strict YYYY-MM-DD strings."""
    if type(value) is date:
        return value
    if isinstance(value, str) and ISO.fullmatch(value):
        return value
    raise ValueError("Date must be in ISO format (YYYY-MM-DD).")


def no_nul(value: str) -> str:
    """Reject strings containing NUL characters."""
    if "\x00" in value:
        raise ValueError("Text cannot contain NUL characters.")
    return value


IsoDate = Annotated[date, BeforeValidator(only_iso_text)]

Text = Annotated[str, AfterValidator(no_nul)]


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

    description: Text = Field(
        min_length=1,
        max_length=255,
        description="Financial transaction description",
    )

    category: Text = Field(
        min_length=1,
        max_length=100,
        description="Financial transaction category",
    )

    due_date: IsoDate = Field(
        description="Transaction due date",
    )


class TransactionUpdate(TransactionBase):
    """Schema for replacing editable transaction fields."""

    description: Text = Field(
        min_length=1,
        max_length=255,
        description="Financial transaction description",
    )

    category: Text = Field(
        min_length=1,
        max_length=100,
        description="Financial transaction category",
    )

    due_date: IsoDate = Field(
        description="Transaction due date",
    )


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
