
import calendar

from datetime import date

from app.repositories.recurring import RecurringRepository
from app.schemas.recurring import (
    RecurringTransactionCreate,
    RecurringTransactionUpdate,
    RecurringTransactionResponse,
    RecurringGenerationRequest,
    RecurringGenerationResponse,
)
from app.schemas.transaction import TransactionResponse


class RecurringNotFoundError(Exception):
    """Raised when a recurring transaction does not exist."""


class RecurringService:
    """Coordinate recurring transaction operations."""

    def __init__(self, repository: RecurringRepository):
        self.repository = repository

    def create(
        self,
        data: RecurringTransactionCreate,
    ) -> RecurringTransactionResponse:
        """Create a monthly recurring transaction rule."""

        recurring = self.repository.create(data)

        return RecurringTransactionResponse.model_validate(
            dict(recurring)
        )

    def find_all(self) -> list[RecurringTransactionResponse]:
        """Retrieve all recurring transaction rules."""

        recurring_transactions = self.repository.find_all()

        return [
            RecurringTransactionResponse.model_validate(
                dict(recurring)
            )
            for recurring in recurring_transactions
        ]

    def find_by_id(
        self,
        recurring_id: int,
    ) -> RecurringTransactionResponse:
        """Retrieve a recurring transaction rule by ID."""

        recurring = self.repository.find_by_id(recurring_id)

        if recurring is None:
            raise RecurringNotFoundError(
                f"Recurring transaction {recurring_id} not found."
            )

        return RecurringTransactionResponse.model_validate(
            dict(recurring)
        )

    def update(
        self,
        recurring_id: int,
        data: RecurringTransactionUpdate,
    ) -> RecurringTransactionResponse:
        """Update an existing recurring transaction rule."""

        recurring = self.repository.update(
            recurring_id,
            data,
        )

        if recurring is None:
            raise RecurringNotFoundError(
                f"Recurring transaction {recurring_id} not found."
            )

        return RecurringTransactionResponse.model_validate(
            dict(recurring)
        )

    def deactivate(
        self,
        recurring_id: int,
    ) -> RecurringTransactionResponse:
        """Deactivate a recurring transaction rule."""

        recurring = self.repository.deactivate(recurring_id)

        if recurring is None:
            raise RecurringNotFoundError(
                f"Recurring transaction {recurring_id} not found."
            )

        return RecurringTransactionResponse.model_validate(
            dict(recurring)
        )

    def generate(
        self,
        data: RecurringGenerationRequest,
    ) -> RecurringGenerationResponse:
        """Generate monthly recurring transactions."""

        # Reserve the writer before reading to avoid a lock upgrade mid-batch.
        self.repository.reserve_write()

        recurring_transactions = self.repository.find_active()

        generated_transactions: list[TransactionResponse] = []
        skipped_count = 0

        for recurring in recurring_transactions:
            rule_start_date = date.fromisoformat(
                recurring["start_date"]
            )

            rule_end_date = (
                date.fromisoformat(recurring["end_date"])
                if recurring["end_date"] is not None
                else data.end_date
            )

            effective_start = max(
                data.start_date,
                rule_start_date,
            )

            effective_end = min(
                data.end_date,
                rule_end_date,
            )

            if effective_start > effective_end:
                continue

            year = effective_start.year
            month = effective_start.month

            final_month = (
                effective_end.year,
                effective_end.month,
            )

            while (year, month) <= final_month:
                # Short months must not change the configured day for later months.
                last_day = calendar.monthrange(
                    year,
                    month,
                )[1]

                due_day = min(
                    recurring["due_day"],
                    last_day,
                )

                due_date = date(
                    year,
                    month,
                    due_day,
                )

                occurrence_month = date(
                    year,
                    month,
                    1,
                )

                if effective_start <= due_date <= effective_end:
                    transaction = self.repository.create_occurrence(
                        recurring,
                        due_date,
                        occurrence_month,
                    )

                    if transaction is None:
                        skipped_count += 1
                    else:
                        generated_transactions.append(
                            TransactionResponse.model_validate(
                                dict(transaction)
                            )
                        )

                # December 9999 has no representable successor.
                if (year, month) == final_month:
                    break

                if month == 12:
                    year += 1
                    month = 1
                else:
                    month += 1

        return RecurringGenerationResponse(
            generated_count=len(generated_transactions),
            skipped_count=skipped_count,
            transactions=generated_transactions,
        )
