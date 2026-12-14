from datetime import date
from typing import Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from app.schemas.transaction import (
    IsoDate,
    MAX_AMOUNT_CENTS,
    Text,
    TransactionResponse,
    TransactionType,
)


class RecurringTransactionBase(BaseModel):
    """Base schema for monthly recurring transactions."""

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="forbid",
    )

    description: str = Field(
        min_length=1,
        max_length=255,
    )

    category: str = Field(
        min_length=1,
        max_length=100,
    )

    type: TransactionType

    amount_cents: int = Field(
        gt=0,
        le=MAX_AMOUNT_CENTS,
        strict=True,
    )

    due_day: int = Field(
        ge=1,
        le=31,
        strict=True,
    )

    start_date: date

    end_date: date | None = None

    @model_validator(mode="after")
    def validate_date_range(self) -> Self:
        if (
            self.end_date is not None
            and self.end_date < self.start_date
        ):
            raise ValueError(
                "End date cannot be earlier than start date."
            )

        return self


class RecurringTransactionCreate(RecurringTransactionBase):
    """Request schema for creating recurring transactions."""

    description: Text = Field(
        min_length=1,
        max_length=255,
    )

    category: Text = Field(
        min_length=1,
        max_length=100,
    )

    start_date: IsoDate

    end_date: IsoDate | None = None


class RecurringTransactionUpdate(RecurringTransactionBase):
    """Request schema for updating recurring transactions."""

    description: Text = Field(
        min_length=1,
        max_length=255,
    )

    category: Text = Field(
        min_length=1,
        max_length=100,
    )

    start_date: IsoDate

    end_date: IsoDate | None = None

    active: bool = Field(strict=True)


class RecurringTransactionResponse(RecurringTransactionBase):
    """Response schema for recurring transactions."""

    id: int = Field(gt=0)

    active: bool


class RecurringGenerationRequest(BaseModel):
    """Request schema for generating recurring occurrences."""

    model_config = ConfigDict(extra="forbid")

    start_date: IsoDate

    end_date: IsoDate

    @model_validator(mode="after")
    def validate_period(self) -> Self:
        if self.end_date < self.start_date:
            raise ValueError(
                "End date cannot be earlier than start date."
            )

        return self


class RecurringGenerationResponse(BaseModel):
    """Result of recurring transaction generation."""

    generated_count: int = Field(ge=0)

    skipped_count: int = Field(ge=0)

    transactions: list[TransactionResponse]
