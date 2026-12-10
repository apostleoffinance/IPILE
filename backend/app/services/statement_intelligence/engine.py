"""Single entry point for extracting bank statements into canonical rows."""

from __future__ import annotations

from app.services.import_adapters import ImportRow, _make_row, get_adapter
from app.services.statement_intelligence.schema import (
    ExtractionIssue as LegacyIssue,
    ExtractionResult as LegacyResult,
    StatementMetadata as LegacyMetadata,
    StatementSummary as LegacySummary,
)
from app.services.statement_intelligence.validation import validate_statement


def _adapt_document_extraction(result) -> LegacyResult:
    """Adapt the current layout/OCR extractor to the durable import-job contract."""
    rows: list[ImportRow] = []
    for index, transaction in enumerate(result.transactions, start=1):
        if transaction.transaction_date is None or transaction.amount is None:
            continue
        direction = str(getattr(transaction.direction, "value", transaction.direction)).lower()
        is_credit = direction.endswith("credit")
        is_debit = direction.endswith("debit")
        if not (is_credit or is_debit):
            continue
        amount = abs(transaction.amount)
        row = _make_row(
            raw_date=transaction.transaction_date.isoformat(),
            amount=amount if is_credit else -amount,
            tx_type="income" if is_credit else "expense",
            description=transaction.description,
            external_id=transaction.reference,
            merchant=transaction.description,
            row_index=index,
            currency=transaction.currency or result.metadata.currency,
            value_date=transaction.value_date,
            transaction_datetime=transaction.transaction_datetime,
            running_balance=transaction.running_balance,
            source_page=transaction.source_page,
            account_section=transaction.account_section,
            cash_direction="credit" if is_credit else "debit",
        )
        # ImportRow normally stores unsigned magnitudes. The document-engine
        # contract preserves cash-flow sign so debit rows remain negative.
        if is_debit:
            row = ImportRow(
                **{**row.__dict__, "amount": -amount}
            )
        rows.append(row)

    metadata = LegacyMetadata(
        institution=result.metadata.institution_name,
        account_mask=result.metadata.account_number_masked,
        currency=result.metadata.currency,
        page_count=result.metadata.source_page_count or 0,
        transaction_pages=tuple(sorted({
            row.source_page for row in rows if row.source_page is not None
        })),
    )
    summary = LegacySummary(
        opening_balance=result.metadata.opening_balance,
        closing_balance=result.metadata.closing_balance,
        total_debits=result.summary.total_debits,
        total_credits=result.summary.total_credits,
        debit_count=result.summary.debit_count,
        credit_count=result.summary.credit_count,
        currency=result.summary.currency or result.metadata.currency,
        period_start=result.metadata.period_start,
        period_end=result.metadata.period_end,
    )
    validation = validate_statement(rows, summary)
    issues = [
        LegacyIssue(
            code=issue.code,
            message=issue.message,
            severity=issue.severity,
            page=issue.source_page,
            row=issue.transaction_index,
        )
        for issue in result.issues
    ]
    for issue in validation.issues:
        if not any(existing.code == issue.code for existing in issues):
            issues.append(issue)
    return LegacyResult(
        rows=rows,
        metadata=metadata,
        summary=summary,
        extraction_method=str(result.method),
        issues=issues,
        validation=validation,
        confidence=1.0 if result.status.value == "verified" else 0.65,
        diagnostics={"source_extractor": "statement_extraction"},
    )


def extract_statement(content: bytes, suffix: str) -> LegacyResult:
    """Dispatch supported formats through one normalized extraction contract."""
    normalized_suffix = suffix.lower().lstrip(".")
    if normalized_suffix in {"pdf", "png", "jpg", "jpeg", "webp"}:
        from app.services.statement_extraction.extractor import (
            extract_statement_document,
        )

        return _adapt_document_extraction(
            extract_statement_document(content, normalized_suffix)
        )

    if normalized_suffix not in {"csv", "txt"}:
        raise ValueError("Unsupported statement format.")

    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("This statement is not valid UTF-8 text.") from exc

    source = "csv" if normalized_suffix == "csv" else "statement"
    rows = get_adapter(source).parse(text)
    validation = validate_statement(rows)
    return LegacyResult(
        rows=rows,
        extraction_method="csv_structured" if source == "csv" else "text_structured",
        issues=list(validation.issues),
        validation=validation,
        confidence=1.0,
        diagnostics={"status": validation.status},
    )
