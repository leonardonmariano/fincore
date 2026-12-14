
from app.repositories.transaction import TransactionRepository
from app.schemas.transaction import (
    TransactionCreate,
    TransactionUpdate,
    TransactionResponse,
)


class TransactionNotFoundError(Exception):
    """Raised when a financial transaction does not exist."""


class TransactionConflictError(Exception):
    """Raised when an operation violates a transaction rule."""


class TransactionService:
    """Coordinate financial transaction operations."""

    def __init__(self, repository: TransactionRepository):
        self.repository = repository

    def create(
        self,
        data: TransactionCreate,
    ) -> TransactionResponse:
        """Create a new financial transaction."""

        transaction = self.repository.create(data)

        return TransactionResponse.model_validate(
            dict(transaction)
        )

    def find_all(self) -> list[TransactionResponse]:
        """Retrieve all financial transactions."""

        transactions = self.repository.find_all()

        return [
            TransactionResponse.model_validate(
                dict(transaction)
            )
            for transaction in transactions
        ]

    def find_by_id(
        self,
        transaction_id: int,
    ) -> TransactionResponse:
        """Retrieve a financial transaction by ID."""

        transaction = self.repository.find_by_id(
            transaction_id
        )

        if transaction is None:
            raise TransactionNotFoundError(
                f"Transaction {transaction_id} not found."
            )

        return TransactionResponse.model_validate(
            dict(transaction)
        )

    def update(
        self,
        transaction_id: int,
        data: TransactionUpdate,
    ) -> TransactionResponse:
        """Atomically update a pending financial transaction."""

        updated_transaction = self.repository.update(
            transaction_id,
            data,
        )

        if updated_transaction is None:
            existing_transaction = self.repository.find_by_id(
                transaction_id
            )

            if existing_transaction is None:
                raise TransactionNotFoundError(
                    f"Transaction {transaction_id} not found."
                )

            raise TransactionConflictError(
                "Only pending transactions can be updated."
            )

        return TransactionResponse.model_validate(
            dict(updated_transaction)
        )

    def delete(self, transaction_id: int) -> None:
        """Atomically delete a pending, non-recurring transaction."""

        deleted = self.repository.delete(transaction_id)

        if deleted:
            return

        transaction = self.find_by_id(transaction_id)

        if transaction.status != "pending":
            raise TransactionConflictError(
                "Only pending transactions can be deleted."
            )

        if transaction.recurring_transaction_id is not None:
            raise TransactionConflictError(
                "Recurring transactions cannot be deleted. "
                "Cancel the transaction instead."
            )

        raise TransactionConflictError(
            "Transaction could not be deleted."
        )
