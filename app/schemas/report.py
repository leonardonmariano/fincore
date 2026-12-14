from datetime import date
from typing import Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator,
)

from app.schemas.transaction import IsoDate, Text


class FinancialPeriodQuery(BaseModel):
    """Query parameters shared by /cash-flow and /reports."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    start_date: IsoDate = Field(
        description="First day of the period (inclusive)",
    )

    end_date: IsoDate = Field(
        description="Last day of the period (inclusive)",
    )

    category: Text | None = Field(
        default=None,
        min_length=1,
        max_length=100,
        description="Exact category name (optional filter)",
    )

    @model_validator(mode="after")
    def validate_period(self) -> Self:
        if self.end_date < self.start_date:
            raise ValueError(
                "End date cannot be earlier than start date."
            )

        return self


class FinancialSummary(BaseModel):
    """Financial totals in integer cents.

    Realized values come from settled transactions whose settlement
    date is in the period. Pending values come from pending
    transactions whose due date is in the period. Cancelled
    transactions are never counted. Balances may be negative.
    """

    realized_income_cents: int = Field(ge=0)

    realized_expense_cents: int = Field(ge=0)

    realized_balance_cents: int

    pending_income_cents: int = Field(ge=0)

    pending_expense_cents: int = Field(ge=0)

    projected_balance_cents: int


class CashFlowResponse(FinancialSummary):
    """Consolidated cash flow for a period."""

    start_date: date

    end_date: date

    category: str | None


class CategorySummary(FinancialSummary):
    """Financial totals of one category."""

    category: str


class FinancialReportResponse(BaseModel):
    """Financial report grouped by category."""

    start_date: date

    end_date: date

    category: str | None

    categories: list[CategorySummary]

    totals: FinancialSummary
