
from datetime import date

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.transaction import TransactionResponse


class AccountSettlement(BaseModel):
    """Request data for settling a financial transaction."""

    model_config = ConfigDict(
        extra="forbid",
    )

    settlement_date: date = Field(
        description="Actual payment or receipt date",
    )


class AccountResponse(TransactionResponse):
    """Financial account with its overdue information."""

    is_overdue: bool = Field(
        description="Whether the account is currently overdue",
    )
