"""Bank-agnostic orchestration for supported statement document formats."""

from __future__ import annotations

from collections import defaultdict

from app.services.import_adapters import CsvImportAdapter, ImportRow, StatementImportAdapter
from app.services.pdf_imports import parse_statement_document, parse_statement_image
from app.services.statement_extraction.document_intelligence import (
    PDFContentKind,
    inspect_pdf_document,
)
from app.services.statement_extraction.models import (
    ExtractedTransaction,
    ExtractionMethod,
    ExtractionResult,
    ExtractionStatus,
    StatementAccountSection,
    StatementMetadata,
    StatementSummary,
    TransactionDirection,
    ValidationIssue,
)
from app.services.statement_extraction.pdf_layout import (
    extract_pdf_layout_transactions,
    extract_pdf_statement_summary,
)
from app.services.statement_extraction.validation import validate_extraction
from app.services.statement_ocr import extract_pdf_ocr_text, parse_ocr_statement


def _candidate_from_import_row(row: ImportRow, *, source_row: int) -> ExtractedTransaction:
    direction = (
        TransactionDirection.CREDIT if row.type == "income"
        else TransactionDirection.DEBIT if row.type == "expense"
        else TransactionDirection.UNKNOWN
    )
    return ExtractedTransaction(
        transaction_date=row.date,
        amount=row.amount,
        direction=direction,
        description=row.description,
        reference=row.external_id,
        currency=row.currency,
        source_row=source_row,
        original_text=row.description,
    )


def _sections(
    transactions: tuple[ExtractedTransaction, ...],
) -> tuple[StatementAccountSection, ...]:
    grouped: dict[str | None, list[ExtractedTransaction]] = defaultdict(list)
    for transaction in transactions:
        grouped[transaction.account_section].append(transaction)
    return tuple(
        StatementAccountSection(
            label=label,
            transactions=tuple(rows),
            source_page_start=min(
                (row.source_page for row in rows if row.source_page is not None),
                default=None,
            ),
            source_page_end=max(
                (row.source_page for row in rows if row.source_page is not None),
                default=None,
            ),
        )
        for label, rows in grouped.items()
    )


def _result(
    method: ExtractionMethod,
    transactions: tuple[ExtractedTransaction, ...],
    metadata: StatementMetadata,
    *,
    summary: StatementSummary | None = None,
    extra_issues: tuple[ValidationIssue, ...] = (),
) -> ExtractionResult:
    statement_summary = summary or StatementSummary()
    report = validate_extraction(transactions, statement_summary)
    reconciliation_issues = list(extra_issues)
    if (
        method in {ExtractionMethod.PDF_TEXT, ExtractionMethod.PDF_TABLE, ExtractionMethod.PDF_OCR}
        and transactions
        and (
            statement_summary.total_credits is None
            or statement_summary.total_debits is None
        )
    ):
        reconciliation_issues.append(ValidationIssue(
            code="statement_totals_unavailable",
            message=(
                "The statement's Money In and Money Out totals could not both be "
                "read reliably. Transactions are not verified until the statement "
                "totals can be reconciled."
            ),
            severity="warning",
        ))
    issues = (*report.issues, *reconciliation_issues)
    status = report.status
    if not transactions and any(issue.code == "no_transaction_activity" for issue in extra_issues):
        status = ExtractionStatus.NEEDS_REVIEW
    elif any(issue.severity == "error" for issue in reconciliation_issues):
        status = ExtractionStatus.INCOMPLETE
    elif reconciliation_issues and status == ExtractionStatus.VERIFIED:
        status = ExtractionStatus.NEEDS_REVIEW
    return ExtractionResult(
        method=method,
        transactions=transactions,
        sections=_sections(transactions),
        metadata=metadata,
        summary=statement_summary,
        status=status,
        issues=tuple(issues),
    )


def _text_confirms_empty_activity(text: str) -> bool:
    """Recognize explicit no-activity summaries without confusing headers with rows."""
    import re
    from decimal import Decimal, InvalidOperation

    normalized = " ".join(text.lower().split())
    if re.search(
        r"\b(no transactions?|no account activity|no transaction activity|"
        r"no debit or credit transactions|nil transactions?)\b",
        normalized,
    ):
        return True

    # Some banks report an account summary even when the transaction table is
    # intentionally absent. Require the full four-column summary header and an
    # account-summary row whose debit and credit totals are both zero and whose
    # opening and closing balances agree. Period dates and column headings do
    # not count as transaction rows.
    has_summary_header = bool(re.search(
        r"opening balance\s+debits\s+credits\s+closing balance",
        normalized,
    ))
    if has_summary_header:
        amount_pattern = re.compile(r"(?<![A-Za-z])(?:-?\d[\d,]*\.\d{2})(?!\d)")
        for line in text.splitlines():
            if not re.search(r"\b(?:NGN|USD|GBP|EUR)\b", line, re.IGNORECASE):
                continue
            amounts = amount_pattern.findall(line)
            if len(amounts) < 4:
                continue
            try:
                opening, debits, credits, closing = (
                    Decimal(value.replace(",", "")) for value in amounts[-4:]
                )
            except InvalidOperation:
                continue
            if debits == 0 and credits == 0 and opening == closing:
                return True

    # A conservative fallback for statements that explicitly list opening and
    # closing balances but omit a transaction table and any activity summary.
    opening = re.search(r"opening balance\s*[: ]\s*([0-9,]+\.\d{2})", normalized)
    closing = re.search(r"closing balance\s*[: ]\s*([0-9,]+\.\d{2})", normalized)
    if opening and closing:
        try:
            if Decimal(opening.group(1).replace(",", "")) == Decimal(
                closing.group(1).replace(",", "")
            ) and not re.search(r"\b(?:transaction date|transaction details)\b", normalized):
                return True
        except InvalidOperation:
            pass
    return False


def _has_explicitly_empty_activity(content: bytes) -> bool:
    """Recognize affirmative no-activity statements without inventing rows."""
    from io import BytesIO

    import pdfplumber

    try:
        with pdfplumber.open(BytesIO(content)) as document:
            text = "\n".join(page.extract_text() or "" for page in document.pages)
    except Exception:
        # Empty-activity detection is a conservative pre-check, not the PDF
        # parser of record. If this optional text pass cannot read the file,
        # let the normal extraction/validation path decide its outcome.
        return False
    return _text_confirms_empty_activity(text)


def extract_statement_document(
    content: bytes,
    suffix: str,
    *,
    filename: str | None = None,
) -> ExtractionResult:
    """Extract a document into canonical candidates without writing to the ledger.

    PDF layout extraction is preferred for selectable text. OCR is used for
    image-only PDFs and statement images. Mixed PDFs are explicitly marked
    incomplete until every scanned page can be processed and reconciled.
    """
    extension = suffix.lower().lstrip(".")
    if extension == "pdf":
        profile = inspect_pdf_document(content)
        summary = extract_pdf_statement_summary(content)
        metadata = StatementMetadata(
            currency=summary.currency,
            source_page_count=profile.page_count,
            source_filename=filename,
        )
        if profile.content_kind == PDFContentKind.EMPTY:
            raise ValueError("This PDF does not contain readable statement content.")
        # Detect machine-readable zero-activity summaries before choosing the
        # OCR path. Some bank PDFs have scanned transaction pages but a
        # selectable account-summary page.
        if _has_explicitly_empty_activity(content):
            return _result(
                ExtractionMethod.PDF_TEXT, (), metadata,
                summary=summary,
                extra_issues=(ValidationIssue(
                    code="no_transaction_activity",
                    message=(
                        "The statement appears valid but contains no transaction "
                        "activity for the selected period. No transactions were created."
                    ),
                    severity="info",
                ),),
            )
        if profile.content_kind == PDFContentKind.SCANNED:
            ocr_rows = parse_ocr_statement(extract_pdf_ocr_text(content))
            transactions = tuple(
                _candidate_from_import_row(row, source_row=index)
                for index, row in enumerate(ocr_rows, start=1)
            )
            return _result(ExtractionMethod.PDF_OCR, transactions, metadata, summary=summary)
        transactions = extract_pdf_layout_transactions(content)
        method = ExtractionMethod.PDF_TABLE
        if not transactions:
            # Do not OCR a PDF that already has selectable text. The generic OCR
            # fallback cannot preserve table geometry and can mistake phone or
            # account identifiers for money values. Fail closed instead.
            if profile.content_kind == PDFContentKind.TEXT:
                return _result(
                    ExtractionMethod.PDF_TEXT, (), metadata,
                    summary=summary,
                    extra_issues=(ValidationIssue(
                        code="no_recognized_transaction_table",
                        message=(
                            "Readable PDF text was found, but its transaction table "
                            "could not be identified reliably. No OCR fallback was used "
                            "because it could turn account identifiers into transactions."
                        ),
                        severity="error",
                    ),),
                )
            # Mixed/scanned documents may still use the legacy secondary strategy.
            try:
                legacy_rows, legacy_method = parse_statement_document(content, "pdf")
            except ValueError:
                legacy_rows, legacy_method = [], "pdf_text"
            transactions = tuple(
                _candidate_from_import_row(row, source_row=index)
                for index, row in enumerate(legacy_rows, start=1)
            )
            method = (
                ExtractionMethod.PDF_OCR if legacy_method == "pdf_ocr"
                else ExtractionMethod.PDF_TEXT
            )
        if not transactions:
            if _has_explicitly_empty_activity(content):
                return _result(
                    ExtractionMethod.PDF_TEXT, (), metadata,
                    summary=summary,
                    extra_issues=(ValidationIssue(
                        code="no_transaction_activity",
                        message=(
                            "The statement appears valid but contains no transaction "
                            "activity for the selected period. No transactions were created."
                        ),
                        severity="info",
                    ),),
                )
            return _result(
                ExtractionMethod.PDF_TEXT, (), metadata,
                summary=summary,
                extra_issues=(ValidationIssue(
                    code="no_recognized_transaction_table",
                    message=(
                        "Readable PDF text was found, but its transaction table "
                        "could not be identified reliably."
                    ),
                    severity="error",
                ),),
            )
        issues: tuple[ValidationIssue, ...] = ()
        if profile.content_kind == PDFContentKind.MIXED:
            issues = (ValidationIssue(
                code="mixed_text_and_scanned_pages",
                message=(
                    "This PDF contains both selectable-text and scanned pages. "
                    "Some pages still need OCR before the statement can be complete."
                ),
                severity="error",
            ),)
        return _result(method, transactions, metadata, summary=summary, extra_issues=issues)

    if extension in {"png", "jpg", "jpeg", "webp"}:
        rows = parse_statement_image(content)
        transactions = tuple(
            _candidate_from_import_row(row, source_row=index)
            for index, row in enumerate(rows, start=1)
        )
        return _result(
            ExtractionMethod.IMAGE_OCR,
            transactions,
            StatementMetadata(source_filename=filename),
        )

    if extension in {"csv", "txt"}:
        text = content.decode("utf-8-sig")
        rows = (
            CsvImportAdapter().parse(text)
            if extension == "csv"
            else StatementImportAdapter().parse(text)
        )
        transactions = tuple(
            _candidate_from_import_row(row, source_row=index)
            for index, row in enumerate(rows, start=1)
        )
        method = ExtractionMethod.CSV if extension == "csv" else ExtractionMethod.PASTED_TEXT
        return _result(
            method,
            transactions,
            StatementMetadata(source_filename=filename),
        )

    raise ValueError("Unsupported statement document type.")
