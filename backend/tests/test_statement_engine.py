from datetime import date
from decimal import Decimal

from app.services.statement_intelligence.engine import extract_statement


def test_universal_engine_dispatches_opay_style_csv_to_canonical_rows() -> None:
    content = (
        "Trans. Time,Value Date,Description,Debit(₦),Credit(₦),"
        "Balance After(₦),Channel,Transaction Reference\n"
        "01 Jan 2026 20:35:26,01 Jan 2026,Transfer to Merchant,5000.00,--,"
        "1492.35,Mobile,ref-1\n"
    ).encode()
    result = extract_statement(content, "csv")
    assert result.extraction_method == "csv_structured"
    assert len(result.rows) == 1
    assert result.rows[0].amount == Decimal("5000.00")
    assert result.rows[0].type == "expense"
    assert result.rows[0].currency == "NGN"


def test_universal_engine_dispatches_pdf_to_document_extractor(monkeypatch) -> None:
    from app.services.statement_extraction import extractor
    from app.services.statement_extraction.models import (
        ExtractedTransaction,
        ExtractionMethod,
        ExtractionResult,
        StatementMetadata,
        TransactionDirection,
    )

    expected = ExtractionResult(
        method=ExtractionMethod.PDF_TABLE,
        transactions=(
            ExtractedTransaction(
                transaction_date=date(2026, 1, 1),
                amount=Decimal("10.00"),
                direction=TransactionDirection.DEBIT,
                description="Test",
                reference="pdf-1",
            ),
        ),
        metadata=StatementMetadata(currency="NGN"),
    )
    monkeypatch.setattr(
        extractor, "extract_statement_document", lambda *_args: expected
    )
    result = extract_statement(b"pdf", "pdf")
    assert result.extraction_method == "pdf_table"
    assert len(result.rows) == 1
    assert result.rows[0].amount == Decimal("10.00")
    assert result.rows[0].cash_direction == "debit"
    assert result.rows[0].type == "expense"
    assert result.rows[0].external_id == "pdf-1"
