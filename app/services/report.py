
import sqlite3

from collections.abc import Iterable
from itertools import groupby

from app.repositories.report import ReportRepository
from app.schemas.report import (
    CashFlowResponse,
    CategorySummary,
    FinancialPeriodQuery,
    FinancialReportResponse,
    FinancialSummary,
)


def summarize(
    movements: Iterable[sqlite3.Row],
) -> FinancialSummary:
    """Add up movements already selected by ReportRepository.

    Sums use Python integers to preserve monetary precision
    and avoid SQLite integer aggregation overflow.
    """

    realized_income = 0
    realized_expense = 0
    pending_income = 0
    pending_expense = 0

    for movement in movements:

        amount = movement["amount_cents"]
        transaction_type = movement["type"]
        status = movement["status"]

        if status == "settled":

            if transaction_type == "income":
                realized_income += amount

            elif transaction_type == "expense":
                realized_expense += amount

        elif status == "pending":

            if transaction_type == "income":
                pending_income += amount

            elif transaction_type == "expense":
                pending_expense += amount

    realized_balance = (
        realized_income - realized_expense
    )

    projected_balance = (
        realized_balance
        + pending_income
        - pending_expense
    )

    return FinancialSummary(
        realized_income_cents=realized_income,
        realized_expense_cents=realized_expense,
        realized_balance_cents=realized_balance,
        pending_income_cents=pending_income,
        pending_expense_cents=pending_expense,
        projected_balance_cents=projected_balance,
    )


class ReportService:
    """Coordinate cash flow and financial report queries."""

    def __init__(self, repository: ReportRepository):
        self.repository = repository

    def cash_flow(
        self,
        query: FinancialPeriodQuery,
    ) -> CashFlowResponse:
        """Consolidated totals of the period."""

        movements = self.repository.find_movements(
            query.start_date,
            query.end_date,
            query.category,
        )

        summary = summarize(movements)

        return CashFlowResponse(
            start_date=query.start_date,
            end_date=query.end_date,
            category=query.category,
            **summary.model_dump(),
        )

    def report(
        self,
        query: FinancialPeriodQuery,
    ) -> FinancialReportResponse:
        """Financial totals grouped by category."""

        movements = self.repository.find_movements(
            query.start_date,
            query.end_date,
            query.category,
        )

        categories: list[CategorySummary] = []

        # The repository returns movements ordered
        # by category, allowing safe grouping.
        grouped_movements = groupby(
            movements,
            key=lambda movement: movement["category"],
        )

        for category, category_movements in grouped_movements:

            category_summary = summarize(
                category_movements
            )

            categories.append(
                CategorySummary(
                    category=category,
                    **category_summary.model_dump(),
                )
            )

        totals = summarize(movements)

        return FinancialReportResponse(
            start_date=query.start_date,
            end_date=query.end_date,
            category=query.category,
            categories=categories,
            totals=totals,
        )
