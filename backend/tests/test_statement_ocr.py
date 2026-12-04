from datetime import date
from decimal import Decimal

import pytest

from app.services.statement_ocr import parse_ocr_statement


def test_ocr_parser_extracts_debit_and_credit_columns() -> None:
    text = """
    DATE DESCRIPTION DEBIT CREDIT BALANCE
    26/11/2026 POS PURCHASE 2,500.00 0.00 15,000.00
    27/11/2026 SALARY PAYMENT 0.00 85,000.00 100,000.00
    """
    rows = parse_ocr_statement(text)
    assert len(rows) == 2
    assert rows[0].date == date(2026, 11, 26)
    assert rows[0].amount == Decimal("2500.00")
    assert rows[0].type == "expense"
    assert rows[1].amount == Decimal("85000.00")
    assert rows[1].type == "income"


def test_ocr_parser_requires_clear_transaction_direction() -> None:
    with pytest.raises(ValueError, match="could not confidently identify"):
        parse_ocr_statement("26/11/2026 TRANSFER 5,000.00 20,000.00")


def test_ocr_parser_ignores_non_transaction_lines() -> None:
    rows = parse_ocr_statement(
        "IPILE BANK STATEMENT\n"
        "Opening balance 50,000.00\n"
        "26 Nov 2026 ATM WITHDRAWAL 1,000.00 DR 49,000.00"
    )
    assert len(rows) == 1
    assert rows[0].date == date(2026, 11, 26)
    assert rows[0].type == "expense"
    assert rows[0].amount == Decimal("1000.00")



def test_scanned_pdf_falls_back_to_local_ocr(monkeypatch) -> None:
    from app.services import pdf_imports

    monkeypatch.setattr(
        pdf_imports,
        "extract_pdf_statement",
        lambda _content: (_ for _ in ()).throw(ValueError("No selectable text")),
    )
    monkeypatch.setattr(
        pdf_imports,
        "extract_pdf_ocr_text",
        lambda _content: "26/11/2026 ATM WITHDRAWAL 1,000.00 DR 49,000.00",
    )
    rows, method = pdf_imports.parse_statement_document(b"scanned-pdf", "pdf")
    assert method == "pdf_ocr"
    assert len(rows) == 1
    assert rows[0].type == "expense"


def test_statement_image_runs_local_ocr(monkeypatch) -> None:
    from io import BytesIO

    from PIL import Image

    from app.services import pdf_imports

    image = Image.new("RGB", (32, 32), "white")
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    monkeypatch.setattr(
        "app.services.statement_ocr.pytesseract.image_to_string",
        lambda *_args, **_kwargs: "26/11/2026 BANK DEPOSIT 5,000.00 CR 55,000.00",
    )
    rows, method = pdf_imports.parse_statement_document(buffer.getvalue(), "png")
    assert method == "image_ocr"
    assert len(rows) == 1
    assert rows[0].type == "income"



def test_pdf_ocr_releases_page_resources_between_pages(monkeypatch) -> None:
    from app.services import statement_ocr

    released = {"images": 0, "bitmaps": 0, "pages": 0, "document": 0}

    class FakeImage:
        width = 100
        height = 100

        def close(self):
            released["images"] += 1

    class FakeBitmap:
        def to_pil(self):
            return FakeImage()

        def close(self):
            released["bitmaps"] += 1

    class FakePage:
        def get_size(self):
            return 100, 100

        def render(self, *, scale):
            assert scale == statement_ocr.OCR_DPI_SCALE
            return FakeBitmap()

        def close(self):
            released["pages"] += 1

    class FakeDocument:
        def __len__(self):
            return 2

        def __getitem__(self, index):
            return FakePage()

        def close(self):
            released["document"] += 1

    monkeypatch.setattr(statement_ocr.pdfium, "PdfDocument", lambda _content: FakeDocument())
    monkeypatch.setattr(statement_ocr, "_ocr_image", lambda _image: "page text")
    assert statement_ocr.extract_pdf_ocr_text(b"pdf") == "page text\npage text"
    assert released == {"images": 2, "bitmaps": 2, "pages": 2, "document": 1}


def test_ocr_page_timeout_returns_actionable_message(monkeypatch) -> None:
    from PIL import Image

    from app.services import statement_ocr

    monkeypatch.setattr(
        statement_ocr.pytesseract,
        "image_to_string",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(RuntimeError("timeout")),
    )
    image = Image.new("RGB", (20, 20), "white")
    try:
        with pytest.raises(ValueError, match="Scanning took too long"):
            statement_ocr._ocr_image(image)
    finally:
        image.close()



def test_ocr_parser_preserves_explicit_statement_currency() -> None:
    rows = parse_ocr_statement(
        "26/11/2026 BANK DEPOSIT 5,000.00 CR 55,000.00 NGN"
    )
    assert rows[0].currency == "NGN"



def test_mixed_pdf_ocr_processes_only_scanned_pages(monkeypatch) -> None:
    from datetime import date
    from decimal import Decimal

    from app.services import pdf_imports
    from app.services.import_adapters import ImportRow
    from app.services.statement_intelligence.schema import (
        ExtractionIssue,
        ExtractionResult,
        StatementMetadata,
    )
    from app.services.statement_intelligence.validation import validate_statement

    text_row = ImportRow(
        date=date(2026, 11, 25),
        amount=Decimal("1200.00"),
        type="expense",
        description="TEXT PAGE PURCHASE",
        external_id="text-page-row",
        source_page=1,
        cash_direction="debit",
    )
    original = ExtractionResult(
        rows=[text_row],
        metadata=StatementMetadata(page_count=2, transaction_pages=(1,)),
        extraction_method="pdf_text_layout",
        issues=[
            ExtractionIssue(
                code="mixed_text_and_scanned_pages",
                message="Scanned page requires OCR.",
                severity="error",
                page=2,
            )
        ],
        validation=validate_statement([text_row]),
        confidence=0.8,
    )
    monkeypatch.setattr(pdf_imports, "extract_pdf_statement", lambda _content: original)

    def fake_ocr(_content, page_numbers=None):
        assert page_numbers == {2}
        return "26/11/2026 ATM WITHDRAWAL 1,000.00 DR 49,000.00"

    monkeypatch.setattr(pdf_imports, "extract_pdf_ocr_text", fake_ocr)
    result = pdf_imports.extract_statement_document(b"mixed-pdf", "pdf")

    assert result.extraction_method == "pdf_mixed_text_ocr"
    assert len(result.rows) == 2
    assert result.rows[0].external_id == "text-page-row"
    assert result.rows[1].source_page == 2
    assert result.rows[1].amount == Decimal("1000.00")
    assert result.rows[1].type == "expense"
    assert not any(
        issue.code == "mixed_text_and_scanned_pages" for issue in result.issues
    )


def test_ocr_parser_reconstructs_wrapped_transaction_description() -> None:
    rows = parse_ocr_statement(
        "DATE DESCRIPTION DEBIT CREDIT BALANCE\n"
        "26/11/2026 TRANSFER TO\n"
        "JOHN DOE 2,500.00 0.00 15,000.00"
    )
    assert len(rows) == 1
    assert rows[0].date == date(2026, 11, 26)
    assert "TRANSFER TO JOHN DOE" in rows[0].description


def test_ocr_parser_supports_month_name_date() -> None:
    rows = parse_ocr_statement("30-Nov-2026 ATM WITHDRAWAL 1,000.00 DR")
    assert rows[0].date == date(2026, 11, 30)
    assert rows[0].type == "expense"


def test_ocr_parser_uses_signed_money_columns_and_ignores_palmpay_identifiers() -> None:
    text = """
    Account Statement
    Phone Number 081 3308 8050
    Account Number 813 308 8050
    Total Money In ₦651,000.00
    Total Money Out ₦650,800.00
    Transaction Date Transaction Detail Money In (NGN) Money Out (NGN) Transaction ID
    11/19/2026 08:01:24 AM Top up Airtime -300.00 7104
    11/17/2026 01:13:33 PM Electronic Money Transfer -50.00 20261117109213335163
    Levy 8736228
    11/17/2026 01:13:26 PM Send to OLAOLUWA -608000.00 033e2cp05d00
    EMMANUEL TUNMISE
    11/17/2026 01:12:44 PM Received from +58000.00 603e2cnt2b08
    OLUWAFEYIKEMI OLUWATOBILOBA
    11/17/2026 01:00:28 PM Received from +250000.00 603e2c3d680a
    11/17/2026 12:56:13 PM Disbursement-Installment loan +300000.00 CAL3e2bw95a06
    11/17/2026 11:50:34 AM Repayment-Installment loan -22400.00 j73e28uw1102
    """
    rows = parse_ocr_statement(text)

    assert len(rows) == 7
    assert [row.amount for row in rows] == [
        Decimal("300.00"),
        Decimal("50.00"),
        Decimal("608000.00"),
        Decimal("58000.00"),
        Decimal("250000.00"),
        Decimal("300000.00"),
        Decimal("22400.00"),
    ]
    assert [row.type for row in rows] == [
        "expense", "expense", "expense", "income", "income", "income", "expense"
    ]
    assert all(row.currency == "NGN" for row in rows)
    assert rows[0].description == "Top up Airtime"
    assert all("081 3308 8050" not in (row.description or "") for row in rows)
    assert all("813 308 8050" not in (row.description or "") for row in rows)


def test_ocr_parser_rejects_palmpay_rows_without_signed_money_values() -> None:
    text = """
    Phone Number 081 3308 8050
    Transaction Date Transaction Detail Money In (NGN) Money Out (NGN) Transaction ID
    11/19/2026 08:01:24 AM Top up Airtime 08133088050 133e5nky9c0511136406
    """
    with pytest.raises(ValueError, match="No phone numbers or transaction identifiers"):
        parse_ocr_statement(text)
