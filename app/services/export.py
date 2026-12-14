"""Financial report exports (CSV and PDF).

Both functions receive the finished result of ReportService.report():
they never query the database nor recompute any amount. The executable
contract is tests/test_exports_api.py.
"""
import csv
from datetime import date
from io import BytesIO, StringIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.schemas.report import FinancialReportResponse

FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

CSV_HEADERS = [
    "Categoria",
    "Receitas recebidas (R$)",
    "Despesas pagas (R$)",
    "Saldo realizado (R$)",
    "A receber (R$)",
    "A pagar (R$)",
    "Saldo projetado (R$)",
]

PDF_HEADERS = [
    "Categoria",
    "Receitas recebidas",
    "Despesas pagas",
    "Saldo realizado",
    "A receber",
    "A pagar",
    "Saldo projetado",
]

BASE_AMOUNT_FONT_SIZE = 8.5
MIN_AMOUNT_FONT_SIZE = 3.5


def format_cents(amount_cents: int) -> str:
    """Format integer cents to Brazilian decimal string without float."""
    sign = "-" if amount_cents < 0 else ""
    reais, centavos = divmod(abs(amount_cents), 100)
    reais_str = f"{reais:,}".replace(",", ".")
    return f"{sign}{reais_str},{centavos:02d}"


def _format_brl(amount_cents: int) -> str:
    """Format integer cents as BRL currency string (e.g. -R$ 1.800,00)."""
    sign = "-" if amount_cents < 0 else ""
    return f"{sign}R$ {format_cents(abs(amount_cents))}"


def _sanitize_csv_cell(value: str) -> str:
    """Prefix dangerous leading characters with an apostrophe (CSV injection)."""
    if value and value[0] in FORMULA_PREFIXES:
        return f"'{value}"
    return value


def _format_date_br(value: date) -> str:
    """Format civil date as DD/MM/YYYY with 4-digit zero-padded year across platforms."""
    return f"{value.day:02d}/{value.month:02d}/{value.year:04d}"


def _build_amount_paragraph(
    amount_cents: int,
    *,
    bold: bool,
    max_width: float,
    style_cache: dict[tuple[bool, float], ParagraphStyle],
) -> Paragraph:
    """Render a right-aligned monetary cell, shrinking font size if needed to avoid wrapping."""
    text = _format_brl(amount_cents)
    font_name = "Helvetica-Bold" if bold else "Helvetica"
    font_size = BASE_AMOUNT_FONT_SIZE

    while (
        font_size > MIN_AMOUNT_FONT_SIZE
        and stringWidth(text, font_name, font_size) > max_width
    ):
        font_size = round(font_size - 0.25, 2)

    cache_key = (bold, font_size)
    style = style_cache.get(cache_key)
    if style is None:
        style = ParagraphStyle(
            name=f"AmountCell{'Bold' if bold else 'Regular'}_{font_size}",
            fontName=font_name,
            fontSize=font_size,
            leading=max(font_size * 1.25, 6.0),
            alignment=TA_RIGHT,
            textColor=colors.HexColor("#111827"),
        )
        style_cache[cache_key] = style

    return Paragraph(escape(text), style)


def report_to_csv(report: FinancialReportResponse) -> bytes:
    """Return the report as a CSV file for Excel in Portuguese."""
    buffer = StringIO()
    writer = csv.writer(
        buffer,
        delimiter=";",
        lineterminator="\r\n",
        quoting=csv.QUOTE_MINIMAL,
    )

    writer.writerow(CSV_HEADERS)

    for item in report.categories:
        writer.writerow(
            [
                _sanitize_csv_cell(item.category),
                format_cents(item.realized_income_cents),
                format_cents(item.realized_expense_cents),
                format_cents(item.realized_balance_cents),
                format_cents(item.pending_income_cents),
                format_cents(item.pending_expense_cents),
                format_cents(item.projected_balance_cents),
            ]
        )

    totals = report.totals
    writer.writerow(
        [
            _sanitize_csv_cell("Total do período"),
            format_cents(totals.realized_income_cents),
            format_cents(totals.realized_expense_cents),
            format_cents(totals.realized_balance_cents),
            format_cents(totals.pending_income_cents),
            format_cents(totals.pending_expense_cents),
            format_cents(totals.projected_balance_cents),
        ]
    )

    return buffer.getvalue().encode("utf-8-sig")


class _NumberedCanvas(canvas.Canvas):
    """Canvas that draws repeating page headers and 'Página N de M' footers."""

    def __init__(self, *args, margin_x: float = 36, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict] = []
        self._margin_x = margin_x

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total_pages = len(self._saved_page_states)
        for page_num, state in enumerate(self._saved_page_states, start=1):
            self.__dict__.update(state)
            self._draw_chrome(page_num, total_pages)
            super().showPage()
        super().save()

    def _draw_chrome(self, page_num: int, total_pages: int) -> None:
        page_width, page_height = self._pagesize
        self.saveState()

        # Top header on every page
        self.setFont("Helvetica-Bold", 13)
        self.setFillColor(colors.HexColor("#111827"))
        self.drawString(self._margin_x, page_height - 34, "FinCore")

        self.setFont("Helvetica", 10)
        self.setFillColor(colors.HexColor("#374151"))
        self.drawRightString(
            page_width - self._margin_x,
            page_height - 34,
            "Relatório financeiro",
        )

        self.setStrokeColor(colors.HexColor("#D1D5DB"))
        self.setLineWidth(0.6)
        self.line(
            self._margin_x,
            page_height - 42,
            page_width - self._margin_x,
            page_height - 42,
        )

        # Footer on every page
        self.setFont("Helvetica", 8.5)
        self.setFillColor(colors.HexColor("#4B5563"))
        self.drawRightString(
            page_width - self._margin_x,
            24,
            f"Página {page_num} de {total_pages}",
        )

        self.restoreState()


def report_to_pdf(report: FinancialReportResponse) -> bytes:
    """Return the report as a PDF document with the FinCore identity."""
    buffer = BytesIO()
    page_size = landscape(A4)
    margin_x = 36
    usable_width = page_size[0] - (2 * margin_x)

    cell_padding_x = 6
    amount_col_width = 98
    category_col_width = usable_width - (6 * amount_col_width)
    col_widths = [category_col_width] + [amount_col_width] * 6
    max_amount_text_width = amount_col_width - (2 * cell_padding_x) - 1

    doc = SimpleDocTemplate(
        buffer,
        pagesize=page_size,
        leftMargin=margin_x,
        rightMargin=margin_x,
        topMargin=54,
        bottomMargin=42,
    )

    base_styles = getSampleStyleSheet()
    meta_style = ParagraphStyle(
        "ReportMeta",
        parent=base_styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#1F2937"),
        wordWrap="CJK",
    )
    header_left_style = ParagraphStyle(
        "TableHeaderLeft",
        parent=base_styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=11,
        alignment=TA_LEFT,
        textColor=colors.white,
    )
    header_right_style = ParagraphStyle(
        "TableHeaderRight",
        parent=base_styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=11,
        alignment=TA_RIGHT,
        textColor=colors.white,
    )
    category_style = ParagraphStyle(
        "CategoryCell",
        parent=base_styles["Normal"],
        fontName="Helvetica",
        fontSize=8.5,
        leading=11,
        alignment=TA_LEFT,
        textColor=colors.HexColor("#111827"),
        wordWrap="CJK",
    )
    total_left_style = ParagraphStyle(
        "TotalLeft",
        parent=category_style,
        fontName="Helvetica-Bold",
    )

    period_text = (
        f"Período: {_format_date_br(report.start_date)} "
        f"a {_format_date_br(report.end_date)}"
    )
    category_filter = report.category if report.category else "Todas"
    category_text = f"Categoria: {category_filter}"

    story = [
        Paragraph(escape(period_text), meta_style),
        Paragraph(escape(category_text), meta_style),
        Spacer(1, 10),
    ]

    amount_style_cache: dict[tuple[bool, float], ParagraphStyle] = {}

    table_rows: list[list[Paragraph]] = [
        [
            Paragraph(escape(PDF_HEADERS[0]), header_left_style),
            *[Paragraph(escape(h), header_right_style) for h in PDF_HEADERS[1:]],
        ]
    ]

    for item in report.categories:
        table_rows.append(
            [
                Paragraph(escape(item.category), category_style),
                _build_amount_paragraph(
                    item.realized_income_cents,
                    bold=False,
                    max_width=max_amount_text_width,
                    style_cache=amount_style_cache,
                ),
                _build_amount_paragraph(
                    item.realized_expense_cents,
                    bold=False,
                    max_width=max_amount_text_width,
                    style_cache=amount_style_cache,
                ),
                _build_amount_paragraph(
                    item.realized_balance_cents,
                    bold=False,
                    max_width=max_amount_text_width,
                    style_cache=amount_style_cache,
                ),
                _build_amount_paragraph(
                    item.pending_income_cents,
                    bold=False,
                    max_width=max_amount_text_width,
                    style_cache=amount_style_cache,
                ),
                _build_amount_paragraph(
                    item.pending_expense_cents,
                    bold=False,
                    max_width=max_amount_text_width,
                    style_cache=amount_style_cache,
                ),
                _build_amount_paragraph(
                    item.projected_balance_cents,
                    bold=False,
                    max_width=max_amount_text_width,
                    style_cache=amount_style_cache,
                ),
            ]
        )

    totals = report.totals
    table_rows.append(
        [
            Paragraph(escape("Total do período"), total_left_style),
            _build_amount_paragraph(
                totals.realized_income_cents,
                bold=True,
                max_width=max_amount_text_width,
                style_cache=amount_style_cache,
            ),
            _build_amount_paragraph(
                totals.realized_expense_cents,
                bold=True,
                max_width=max_amount_text_width,
                style_cache=amount_style_cache,
            ),
            _build_amount_paragraph(
                totals.realized_balance_cents,
                bold=True,
                max_width=max_amount_text_width,
                style_cache=amount_style_cache,
            ),
            _build_amount_paragraph(
                totals.pending_income_cents,
                bold=True,
                max_width=max_amount_text_width,
                style_cache=amount_style_cache,
            ),
            _build_amount_paragraph(
                totals.pending_expense_cents,
                bold=True,
                max_width=max_amount_text_width,
                style_cache=amount_style_cache,
            ),
            _build_amount_paragraph(
                totals.projected_balance_cents,
                bold=True,
                max_width=max_amount_text_width,
                style_cache=amount_style_cache,
            ),
        ]
    )

    table = Table(table_rows, colWidths=col_widths, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F2937")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -2), [colors.white, colors.HexColor("#F9FAFB")]),
                ("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#E5E7EB")),
                ("LINEABOVE", (0, -1), (-1, -1), 1.0, colors.HexColor("#374151")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#D1D5DB")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                ("LEFTPADDING", (0, 0), (-1, -1), cell_padding_x),
                ("RIGHTPADDING", (0, 0), (-1, -1), cell_padding_x),
            ]
        )
    )

    story.append(table)
    doc.build(
        story,
        canvasmaker=lambda *args, **kwargs: _NumberedCanvas(
            *args, margin_x=margin_x, **kwargs
        ),
    )
    return buffer.getvalue()
