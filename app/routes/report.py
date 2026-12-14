
from typing import Annotated

from fastapi import APIRouter, Query
from fastapi.responses import Response

from app.database.connection import get_connection
from app.repositories.report import ReportRepository
from app.schemas.report import (
    CashFlowResponse,
    FinancialPeriodQuery,
    FinancialReportResponse,
)
from app.services.export import report_to_csv, report_to_pdf
from app.services.report import ReportService


router = APIRouter(tags=["Financial Reports"])


PeriodQuery = Annotated[FinancialPeriodQuery, Query()]


@router.get(
    "/cash-flow",
    response_model=CashFlowResponse,
    summary="Cash flow",
    description=(
        "Realized, pending and projected totals for a period. "
        "Settled transactions count by settlement date, pending "
        "transactions by due date; cancelled ones are ignored."
    ),
)
def get_cash_flow(query: PeriodQuery) -> CashFlowResponse:
    with get_connection() as connection:
        service = ReportService(ReportRepository(connection))

        return service.cash_flow(query)


@router.get(
    "/reports",
    response_model=FinancialReportResponse,
    summary="Financial report by category",
    description=(
        "Cash flow totals of a period grouped by category, "
        "with the overall totals."
    ),
)
def get_financial_report(query: PeriodQuery) -> FinancialReportResponse:
    with get_connection() as connection:
        service = ReportService(ReportRepository(connection))

        return service.report(query)


# Exports reuse ReportService.report() unchanged. The connection is
# closed before the file is built, so rendering never holds the database.

def _load_report(query: FinancialPeriodQuery) -> FinancialReportResponse:
    with get_connection() as connection:
        service = ReportService(ReportRepository(connection))

        return service.report(query)


def _download(
    content: bytes,
    media_type: str,
    query: FinancialPeriodQuery,
    extension: str,
) -> Response:
    # Dates only: user text never reaches the header.
    filename = (
        f"fincore-relatorio_{query.start_date.isoformat()}"
        f"_{query.end_date.isoformat()}.{extension}"
    )

    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@router.get(
    "/reports/export/csv",
    response_class=Response,
    summary="Export financial report as CSV",
    description=(
        "The /reports result for the same filters as a CSV file "
        "for Excel (UTF-8 with BOM, semicolon separator)."
    ),
    responses={200: {"content": {"text/csv": {}}}},
)
def export_report_csv(query: PeriodQuery) -> Response:
    report = _load_report(query)

    return _download(
        report_to_csv(report),
        "text/csv; charset=utf-8",
        query,
        "csv",
    )


@router.get(
    "/reports/export/pdf",
    response_class=Response,
    summary="Export financial report as PDF",
    description="The /reports result for the same filters as a PDF file.",
    responses={200: {"content": {"application/pdf": {}}}},
)
def export_report_pdf(query: PeriodQuery) -> Response:
    report = _load_report(query)

    return _download(
        report_to_pdf(report),
        "application/pdf",
        query,
        "pdf",
    )
