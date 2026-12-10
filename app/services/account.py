
import sqlite3
from datetime import date

from app.repositories.account import AccountRepository
from app.schemas.account import AccountResponse, AccountSettlement
from app.services.transaction import (
    TransactionNotFoundError,
    TransactionConflictError,
)


class AccountService:
    """Coordinate payable and receivable account operations."""

    def __init__(self, repository: AccountRepository):
        self.repository = repository

    def _to_response(
        self,
        account: sqlite3.Row,
        reference_date: date,
    ) -> AccountResponse:
        data = dict(account)

        return AccountResponse.model_validate({
            **data,
            "is_overdue": (
                data["status"] == "pending"
                and date.fromisoformat(data["due_date"])
                < reference_date
            ),
        })

    def _to_responses(
        self,
        accounts: list[sqlite3.Row],
        reference_date: date,
    ) -> list[AccountResponse]:
        """Convert database records into account responses."""

        return [
            self._to_response(account, reference_date)
            for account in accounts
        ]

    def find_payable(
        self,
        reference_date: date,
    ) -> list[AccountResponse]:
        """Retrieve accounts payable."""

        return self._to_responses(
            self.repository.find_payable(),
            reference_date,
        )

    def find_receivable(
        self,
        reference_date: date,
    ) -> list[AccountResponse]:
        """Retrieve accounts receivable."""

        return self._to_responses(
            self.repository.find_receivable(),
            reference_date,
        )

    def find_overdue(
        self,
        reference_date: date,
    ) -> list[AccountResponse]:
        """Retrieve overdue accounts."""

        return self._to_responses(
            self.repository.find_overdue(reference_date),
            reference_date,
        )

    def find_settled(
        self,
        reference_date: date,
    ) -> list[AccountResponse]:
        """Retrieve settled financial accounts."""

        return self._to_responses(
            self.repository.find_settled(),
            reference_date,
        )

    def settle(
        self,
        transaction_id: int,
        data: AccountSettlement,
    ) -> AccountResponse:
        """Settle a pending financial account."""

        account = self.repository.settle(
            transaction_id,
            data.settlement_date,
        )

        if account is None:
            existing = self.repository.find_by_id(
                transaction_id
            )

            if existing is None:
                raise TransactionNotFoundError(
                    f"Transaction {transaction_id} not found."
                )

            raise TransactionConflictError(
                "Only pending transactions can be settled."
            )

        return self._to_response(account, date.today())

    def cancel(
        self,
        transaction_id: int,
    ) -> AccountResponse:
        """Cancel a pending financial account."""

        account = self.repository.cancel(transaction_id)

        if account is None:
            existing = self.repository.find_by_id(
                transaction_id
            )

            if existing is None:
                raise TransactionNotFoundError(
                    f"Transaction {transaction_id} not found."
                )

            raise TransactionConflictError(
                "Only pending transactions can be cancelled."
            )

        return self._to_response(account, date.today())
