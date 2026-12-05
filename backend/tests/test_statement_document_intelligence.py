from decimal import Decimal

from app.services.statement_extraction.field_mapping import ColumnField
from app.services.statement_extraction.pdf_layout import (
    _find_header,
    _parse_cell_amount,
    _parse_date_time,
)


def test_pdf_date_and_time_parsing_supports_common_locales() -> None:
    parsed_date, parsed_datetime = _parse_date_time("01 Jan 2026 20:35:26")
    assert parsed_date.isoformat() == "2026-01-01"
    assert parsed_datetime.isoformat() == "2026-01-01T20:35:26"


def test_amount_parser_handles_grouping_and_empty_cells() -> None:
    assert str(_parse_cell_amount("62,455,727.93")) == "62455727.93"
    assert _parse_cell_amount("--") is None
    assert str(_parse_cell_amount("(1,250.50)")) == "1250.50"


def test_pdf_header_detection_uses_header_geometry_not_bank_name() -> None:
    words = [
        {"text": "Trans.", "x0": 10, "x1": 30, "top": 100},
        {"text": "Time", "x0": 31, "x1": 45, "top": 100},
        {"text": "Description", "x0": 70, "x1": 110, "top": 100},
        {"text": "Debit(₦)", "x0": 150, "x1": 185, "top": 100},
        {"text": "Credit(₦)", "x0": 210, "x1": 250, "top": 100},
        {"text": "Transaction", "x0": 260, "x1": 300, "top": 100},
        {"text": "Reference", "x0": 301, "x1": 330, "top": 100},
    ]
    found = _find_header(words)
    assert found is not None
    _, columns = found
    assert ColumnField.TRANSACTION_TIME in columns
    assert ColumnField.DESCRIPTION in columns
    assert ColumnField.DEBIT in columns
    assert ColumnField.CREDIT in columns
    assert ColumnField.REFERENCE in columns



def test_pdf_layout_reconstructs_wrapped_descriptions_and_repeated_pages(monkeypatch) -> None:
    from app.services.statement_extraction import pdf_layout
    from app.services.statement_extraction.models import TransactionDirection

    def word(text, x0, x1, top):
        return {"text": text, "x0": x0, "x1": x1, "top": top}

    header = [
        word("Trans.", 10, 28, 10), word("Time", 29, 43, 10),
        word("Description", 70, 110, 10), word("Debit(₦)", 150, 185, 10),
        word("Credit(₦)", 210, 250, 10),
        word("Transaction", 270, 310, 10), word("Reference", 311, 340, 10),
    ]
    first_page_words = header + [
        word("Transfer", 70, 105, 20), word("from", 106, 125, 20),
        word("ALPHA", 126, 145, 20),
        word("01", 10, 18, 25), word("Jan", 19, 30, 25),
        word("2026", 31, 45, 25), word("09:15:00", 46, 65, 25),
        word("--", 150, 160, 25), word("1,250.00", 210, 250, 25),
        word("REF-001", 270, 320, 25),
        word("LIMITED", 70, 110, 30),
        word("02", 10, 18, 50), word("Jan", 19, 30, 50),
        word("2026", 31, 45, 50), word("10:00:00", 46, 65, 50),
        word("SHOP", 70, 100, 50),
        word("500.00", 150, 185, 50), word("--", 210, 220, 50),
        word("REF-002", 270, 320, 50),
    ]

    class FakePage:
        height = 100
        images = []

        def __init__(self, words, section_text=""):
            self.words = words
            self.section_text = section_text

        def extract_words(self, **_kwargs):
            return self.words

        def extract_text(self):
            return self.section_text

    class FakeDocument:
        pages = [
            FakePage(first_page_words, "Wallet Account Period: 01 Jan 2026 - 25 Nov 2026"),
            FakePage(
                [
                    word("03", 10, 18, 10), word("Jan", 19, 30, 10),
                    word("2026", 31, 45, 10), word("11:00:00", 46, 65, 10),
                    word("SECOND", 70, 110, 10), word("--", 150, 160, 10),
                    word("900.00", 210, 250, 10), word("REF-003", 270, 320, 10),
                ],
                "Savings Account Period: 01 Jan 2026 - 25 Nov 2026",
            ),
        ]

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

    monkeypatch.setattr(pdf_layout.pdfplumber, "open", lambda _content: FakeDocument())
    rows = pdf_layout.extract_pdf_layout_transactions(b"synthetic-pdf")
    assert len(rows) == 3
    assert rows[0].description == "Transfer from ALPHA LIMITED"
    assert rows[0].direction == TransactionDirection.CREDIT
    assert rows[0].amount == Decimal("1250.00")
    assert rows[0].reference == "REF-001"
    assert rows[1].direction == TransactionDirection.DEBIT
    assert rows[2].source_page == 2
    assert rows[0].account_section == "Wallet Account"
    assert rows[2].account_section == "Savings Account"



def test_account_section_detection_is_institution_agnostic() -> None:
    from app.services.statement_extraction.pdf_layout import _detect_account_section

    assert _detect_account_section("Current Account Period: 01 Jan 2026") == "Current Account"
    assert _detect_account_section("Savings Account") == "Savings Account"
    assert _detect_account_section("Account Name Account Number") is None


def test_pdf_date_parser_supports_bank_month_hyphen_format() -> None:
    parsed_date, _ = _parse_date_time("30-Nov-2026")
    assert parsed_date.isoformat() == "2026-11-30"


def test_pdf_amount_parser_supports_currency_codes_and_symbols() -> None:
    assert _parse_cell_amount("NGN 1,250.50") == Decimal("1250.50")
    assert _parse_cell_amount("$2,500.00") == Decimal("2500.00")



def test_amount_parser_accepts_leading_decimal_bank_amounts() -> None:
    assert _parse_cell_amount(".01") == Decimal("0.01")
    assert _parse_cell_amount(".14") == Decimal("0.14")


def test_plural_debit_and_credit_headers_are_mapped() -> None:
    from app.services.statement_extraction.field_mapping import map_statement_columns

    mapping = map_statement_columns([
        "Trans. Date", "Value Date", "Reference", "Debits",
        "Credits", "Balance", "Originating Branch", "Remarks",
    ])
    assert mapping[ColumnField.TRANSACTION_DATE].column_index == 0
    assert mapping[ColumnField.DEBIT].column_index == 3
    assert mapping[ColumnField.CREDIT].column_index == 4
    assert mapping[ColumnField.DESCRIPTION].column_index == 7


def test_header_grid_mapping_does_not_assume_one_grid_cell_per_header_group() -> None:
    from app.services.statement_extraction.pdf_layout import _find_header

    words = [
        {"text": "Trans.", "x0": 20, "x1": 43, "top": 100},
        {"text": "Date", "x0": 45, "x1": 63, "top": 100},
        {"text": "Reference", "x0": 176, "x1": 214, "top": 100},
        {"text": "Debits", "x0": 274, "x1": 297, "top": 100},
        {"text": "Credits", "x0": 363, "x1": 389, "top": 100},
        {"text": "Balance", "x0": 452, "x1": 481, "top": 100},
        {"text": "Originating", "x0": 532, "x1": 571, "top": 100},
        {"text": "Branch", "x0": 573, "x1": 599, "top": 100},
        {"text": "Remarks", "x0": 712, "x1": 744, "top": 100},
    ]

    class Page:
        # More physical boundaries than semantic headers because adjacent
        # words such as "Trans. Date" and "Originating Branch" are grouped.
        edges = [
            {"orientation": "v", "x0": x, "top": 98, "bottom": 104}
            for x in (5, 77, 150, 240, 331, 421, 511, 620, 680, 750, 837)
        ]

    found = _find_header(words, page=Page())
    assert found is not None
    _, columns = found
    assert columns[ColumnField.TRANSACTION_DATE] == (5, 77)
    assert columns[ColumnField.DEBIT] == (240, 331)
    assert columns[ColumnField.CREDIT] == (331, 421)
    assert columns[ColumnField.BALANCE] == (421, 511)


def test_gtbank_statement_layout_extracts_two_reconciled_rows(monkeypatch) -> None:
    from app.services.statement_extraction import pdf_layout
    from app.services.statement_extraction.models import TransactionDirection

    def word(text, x0, x1, top):
        return {"text": text, "x0": x0, "x1": x1, "top": top}

    header = [
        word("Trans.", 20.734, 43.406, 179.104),
        word("Date", 45.630, 62.526, 179.104),
        word("Value", 94.103, 114.559, 179.104),
        word("Date", 116.783, 133.679, 179.104),
        word("Reference", 176.733, 213.637, 179.104),
        word("Debits", 274.175, 296.847, 179.104),
        word("Credits", 363.169, 388.505, 179.104),
        word("Balance", 451.711, 480.615, 179.104),
        word("Originating", 532.398, 571.078, 179.104),
        word("Branch", 573.302, 598.646, 179.104),
        word("Remarks", 712.109, 744.109, 179.104),
    ]
    rows = [
        word("30-Nov-2026", 8.0, 54.24, 197.976),
        word("30-Nov-2026", 80.261, 126.501, 197.976),
        word("'", 152.522, 154.05, 197.976),
        word(".01", 282.88, 294.0, 197.976),
        word("23.67", 459.084, 479.1, 197.976),
        word("ABULE-EGBA", 513.826, 564.954, 197.976),
        word("WITHHOLDING", 622.217, 679.105, 193.352),
        word("TAX", 681.329, 696.889, 193.352),
        word("0210452720:WTax.Pd:01-11-2026to", 699.113, 828.521, 193.352),
        word("30-11-2026", 622.217, 663.129, 202.6),
        word("Interest", 665.353, 692.033, 202.6),
        word("run", 694.257, 705.817, 202.6),
        word("30-Nov-2026", 8.0, 54.24, 216.848),
        word("30-Nov-2026", 80.261, 126.501, 216.848),
        word("'", 152.522, 154.05, 216.848),
        word(".14", 373.206, 384.326, 216.848),
        word("23.81", 459.084, 479.1, 216.848),
        word("ABULE-EGBA", 513.826, 564.954, 216.848),
        word("INTEREST", 622.217, 661.777, 216.848),
        word("CAPITALISED", 664.001, 716.017, 216.848),
        word("0210452720:Int.Pd:01-11-2026", 718.241, 828.985, 216.848),
        word("to", 622.217, 628.889, 226.096),
        word("30-11-2026", 631.113, 672.025, 226.096),
        word("Interest", 674.249, 700.929, 226.096),
        word("run", 703.153, 714.713, 226.096),
    ]

    class FakePage:
        height = 595
        edges = [
            {"orientation": "v", "x0": x, "top": 175.5, "bottom": 189.7}
            for x in (5.5, 77.8, 150.0, 240.3, 330.7, 421.0, 511.3, 619.7, 836.5)
        ]

        def extract_words(self, **_kwargs):
            return header + rows

        def extract_text(self):
            return (
                "Currency NIGERIAN NAIRA\\n"
                "Trans. Date Value Date Reference Debits Credits Balance "
                "Originating Branch Remarks"
            )

    class FakeDocument:
        pages = [FakePage()]

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

    monkeypatch.setattr(pdf_layout.pdfplumber, "open", lambda _content: FakeDocument())
    extracted = pdf_layout.extract_pdf_layout_transactions(b"synthetic-gtbank-layout")

    assert len(extracted) == 2
    assert extracted[0].transaction_date.isoformat() == "2026-11-30"
    assert extracted[0].amount == Decimal("0.01")
    assert extracted[0].direction == TransactionDirection.DEBIT
    assert extracted[0].currency == "NGN"
    assert "WITHHOLDING TAX" in extracted[0].description
    assert extracted[1].amount == Decimal("0.14")
    assert extracted[1].direction == TransactionDirection.CREDIT
    assert extracted[1].currency == "NGN"
    assert "INTEREST CAPITALISED" in extracted[1].description
    assert extracted[0].running_balance == Decimal("23.67")
    assert extracted[1].running_balance == Decimal("23.81")


def test_palmpay_transaction_detail_header_is_mapped_to_description() -> None:
    from app.services.statement_extraction.field_mapping import map_statement_columns

    mapping = map_statement_columns([
        "Transaction Date", "Transaction Detail", "Money In (NGN)",
        "Money Out (NGN)", "Transaction ID",
    ])
    assert mapping[ColumnField.TRANSACTION_DATE].column_index == 0
    assert mapping[ColumnField.DESCRIPTION].column_index == 1
    assert mapping[ColumnField.CREDIT].column_index == 2
    assert mapping[ColumnField.DEBIT].column_index == 3
    assert mapping[ColumnField.REFERENCE].column_index == 4


def test_statement_engine_routes_pdf_through_current_layout_extractor(monkeypatch) -> None:
    from datetime import date
    from decimal import Decimal

    from app.services.statement_extraction import extractor
    from app.services.statement_extraction.models import (
        ExtractedTransaction,
        ExtractionMethod,
        ExtractionResult,
        ExtractionStatus,
        StatementMetadata,
        StatementSummary,
        TransactionDirection,
    )
    from app.services.statement_intelligence.engine import extract_statement

    current_result = ExtractionResult(
        method=ExtractionMethod.PDF_TABLE,
        transactions=(
            ExtractedTransaction(
                transaction_date=date(2026, 11, 30),
                amount=Decimal("0.01"),
                direction=TransactionDirection.DEBIT,
                description="WITHHOLDING TAX",
                currency="NGN",
                running_balance=Decimal("23.67"),
            ),
            ExtractedTransaction(
                transaction_date=date(2026, 11, 30),
                amount=Decimal("0.14"),
                direction=TransactionDirection.CREDIT,
                description="INTEREST CAPITALISED",
                currency="NGN",
                running_balance=Decimal("23.81"),
            ),
        ),
        metadata=StatementMetadata(currency="NGN", source_page_count=1),
        summary=StatementSummary(currency="NGN"),
        status=ExtractionStatus.VERIFIED,
    )
    monkeypatch.setattr(
        extractor, "extract_statement_document", lambda _content, _suffix: current_result
    )

    result = extract_statement(b"pdf-bytes", "pdf")

    assert result.extraction_method == "pdf_table"
    assert len(result.rows) == 2
    assert [(row.type, row.amount, row.running_balance) for row in result.rows] == [
        ("expense", Decimal("0.01"), Decimal("23.67")),
        ("income", Decimal("0.14"), Decimal("23.81")),
    ]
    assert all(row.currency == "NGN" for row in result.rows)


def test_pdf_date_parser_supports_twelve_hour_am_pm_timestamps() -> None:
    from app.services.statement_extraction.pdf_layout import _parse_date_time

    morning_date, morning_datetime = _parse_date_time("11/19/2026 08:01:24 AM")
    afternoon_date, afternoon_datetime = _parse_date_time("11/17/2026 01:13:33 PM")

    assert morning_date.isoformat() == "2026-11-19"
    assert morning_datetime.isoformat() == "2026-11-19T08:01:24"
    assert afternoon_date.isoformat() == "2026-11-17"
    assert afternoon_datetime.isoformat() == "2026-11-17T13:13:33"


def test_palmpay_pdf_layout_extracts_money_in_and_out_not_header_identifiers(monkeypatch) -> None:
    from app.services.statement_extraction import pdf_layout
    from app.services.statement_extraction.models import TransactionDirection

    def word(text, x0, x1, top):
        return {"text": text, "x0": x0, "x1": x1, "top": top}

    words = [
        # Header/account metadata must remain outside the transaction row bands.
        word("Phone", 10, 40, 2), word("08133088050", 45, 100, 2),
        word("Transaction", 10, 70, 10), word("Date", 72, 95, 10),
        word("Transaction", 120, 180, 10), word("Detail", 182, 220, 10),
        word("Money", 250, 280, 10), word("In", 282, 295, 10),
        word("(NGN)", 297, 325, 10),
        word("Money", 350, 380, 10), word("Out", 382, 400, 10),
        word("(NGN)", 402, 430, 10),
        word("Transaction", 450, 510, 10), word("ID", 512, 525, 10),
        word("11/19/2026", 10, 66, 20), word("08:01:24", 68, 99, 20),
        word("AM", 101, 114, 20),
        word("Top up Airtime", 120, 220, 20),
        word("-300.00", 350, 410, 20), word("7104", 450, 480, 20),
        word("11/17/2026", 10, 66, 40), word("01:12:44", 68, 99, 40),
        word("PM", 101, 114, 40),
        word("Received from customer", 120, 240, 40),
        word("+58000.00", 250, 320, 40), word("603e2cnt2b08", 450, 525, 40),
    ]

    class FakePage:
        height = 100
        edges = [
            {"orientation": "v", "x0": x, "top": 7.5, "bottom": 12.5}
            for x in (0, 10, 112, 240, 340, 440, 540, 560)
        ]

        def extract_words(self, **_kwargs):
            return words

        def extract_text(self):
            return (
                "Phone Number 08133088050\\n"
                "Transaction Date Transaction Detail Money In (NGN) "
                "Money Out (NGN) Transaction ID"
            )

    class FakeDocument:
        pages = [FakePage()]

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

    monkeypatch.setattr(pdf_layout.pdfplumber, "open", lambda _content: FakeDocument())
    extracted = pdf_layout.extract_pdf_layout_transactions(b"synthetic-palmpay-layout")

    assert len(extracted) == 2
    assert extracted[0].transaction_date.isoformat() == "2026-11-19"
    assert extracted[0].transaction_datetime.isoformat() == "2026-11-19T08:01:24"
    assert extracted[0].direction == TransactionDirection.DEBIT
    assert extracted[0].amount == Decimal("300.00")
    assert extracted[0].description == "Top up Airtime"
    assert extracted[0].reference == "7104"
    assert extracted[1].transaction_date.isoformat() == "2026-11-17"
    assert extracted[1].direction == TransactionDirection.CREDIT
    assert extracted[1].amount == Decimal("58000.00")
    assert extracted[1].description == "Received from customer"
    assert extracted[1].reference == "603e2cnt2b08"


def test_text_pdf_does_not_fall_back_to_ocr_when_table_layout_is_unrecognized(
    monkeypatch,
) -> None:
    import pytest

    from app.services.statement_extraction import extractor
    from app.services.statement_extraction.document_intelligence import (
        PDFContentKind,
        PDFDocumentProfile,
    )

    profile = PDFDocumentProfile(
        page_count=1,
        pages=(),
        content_kind=PDFContentKind.TEXT,
        has_selectable_text=True,
        has_tables=False,
        scanned_page_numbers=(),
    )
    monkeypatch.setattr(extractor, "inspect_pdf_document", lambda _content: profile)
    monkeypatch.setattr(extractor, "_has_explicitly_empty_activity", lambda _content: False)
    monkeypatch.setattr(extractor, "extract_pdf_layout_transactions", lambda _content: ())
    monkeypatch.setattr(
        extractor,
        "parse_statement_document",
        lambda *_args: pytest.fail("Selectable-text PDF must not be sent through OCR fallback"),
    )

    result = extractor.extract_statement_document(b"selectable-pdf", "pdf")

    assert result.method.value == "pdf_text"
    assert result.transactions == ()
    assert result.status.value == "incomplete"
    assert any(issue.code == "no_recognized_transaction_table" for issue in result.issues)


def test_palmpay_statement_table_reconciles_all_eleven_money_in_out_rows(monkeypatch) -> None:
    from app.services.statement_extraction import pdf_layout
    from app.services.statement_extraction.models import TransactionDirection

    def word(text, x0, x1, top):
        return {"text": text, "x0": x0, "x1": x1, "top": top}

    words = [
        word("Phone", 10, 40, 2), word("Number", 42, 70, 2),
        word("08133088050", 72, 112, 2),
        word("Transaction", 10, 70, 10), word("Date", 72, 95, 10),
        word("Transaction", 120, 180, 10), word("Detail", 182, 220, 10),
        word("Money", 250, 280, 10), word("In", 282, 295, 10),
        word("(NGN)", 297, 325, 10),
        word("Money", 350, 380, 10), word("Out", 382, 400, 10),
        word("(NGN)", 402, 430, 10),
        word("Transaction", 450, 510, 10), word("ID", 512, 525, 10),
    ]
    statement_rows = [
        (
            "11/19/2026", "08:01:24 AM", "Top up Airtime",
            None, "-300.00", "133e5nky9c0511136406",
        ),
        (
            "11/17/2026", "01:13:33 PM", "Electronic Money Transfer Levy",
            None, "-50.00", "20261117109213335163",
        ),
        (
            "11/17/2026", "01:13:26 PM", "Send to OLAOLUWA EMMANUEL TUNMISE",
            None, "-608000.00", "033e2cp05d00",
        ),
        (
            "11/17/2026", "01:12:44 PM", "Received from OLUWAFEYIKEMI OLUWATOBILOBA",
            "+58000.00", None, "603e2cnt2b08",
        ),
        (
            "11/17/2026", "01:00:28 PM",
            "Received from OLUWATUNMISE OLUWAFEYIKEMI OLUWATOBILOBA",
            "+250000.00", None, "603e2c3d680a",
        ),
        (
            "11/17/2026", "12:56:13 PM", "Disbursement Installment loan",
            "+300000.00", None, "CAL3e2bw95a06",
        ),
        (
            "11/17/2026", "11:50:34 AM", "Repayment Installment loan",
            None, "-22400.00", "j73e28uw1102",
        ),
        (
            "11/17/2026", "11:50:15 AM",
            "Received from OLUWAFEYIKEMI OLUWATOBILOBA",
            "+23000.00", None, "603e28uc4c09",
        ),
        (
            "11/14/2026", "07:25:09 PM", "Stamp Duty",
            None, "-50.00", "20261114108825094238",
        ),
        (
            "11/14/2026", "07:25:00 PM",
            "Send to OLUWAFEYIKEMI OLUWATOBILOBA",
            None, "-20000.00", "033dx9wa4a08",
        ),
        (
            "11/14/2026", "07:24:17 PM", "Disbursement Installment loan",
            "+20000.00", None, "CAL3dx9v1aa00",
        ),
    ]
    for index, (
        date_text, time_text, description, money_in, money_out, reference
    ) in enumerate(statement_rows):
        top = 20 + index * 20
        date_part, meridiem = time_text.rsplit(" ", 1)
        words.extend([
            word(date_text, 10, 66, top),
            word(date_part, 68, 99, top),
            word(meridiem, 101, 114, top),
            word(description, 120, 240, top),
        ])
        if money_in:
            words.append(word(money_in, 252, 325, top))
        if money_out:
            words.append(word(money_out, 371, 434, top))
        words.append(word(reference, 476, 565, top))

    class FakePage:
        height = 250
        edges = [
            {"orientation": "v", "x0": x, "top": 7.5, "bottom": 12.5}
            for x in (0, 10, 112, 240, 340, 440, 540, 560)
        ]

        def extract_words(self, **_kwargs):
            return words

        def extract_text(self):
            return (
                "Phone Number 08133088050\\n"
                "Total Money In NGN 651000.00\\n"
                "Total Money Out NGN 650800.00\\n"
                "Transaction Date Transaction Detail Money In (NGN) "
                "Money Out (NGN) Transaction ID"
            )

    class FakeDocument:
        pages = [FakePage()]

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

    monkeypatch.setattr(pdf_layout.pdfplumber, "open", lambda _content: FakeDocument())
    extracted = pdf_layout.extract_pdf_layout_transactions(b"palmpay-eleven-row-fixture")

    assert len(extracted) == 11
    assert sum(
        (row.amount for row in extracted if row.direction == TransactionDirection.CREDIT),
        Decimal("0"),
    ) == Decimal("651000.00")
    assert sum(
        (row.amount for row in extracted if row.direction == TransactionDirection.DEBIT),
        Decimal("0"),
    ) == Decimal("650800.00")
    assert all(row.currency == "NGN" for row in extracted)
    assert all("08133088050" not in (row.description or "") for row in extracted)
    assert all(
        row.direction in {TransactionDirection.CREDIT, TransactionDirection.DEBIT}
        for row in extracted
    )


def test_pdf_statement_summary_reads_only_explicit_money_in_out_totals(monkeypatch) -> None:
    from app.services.statement_extraction import pdf_layout

    class Page:
        def extract_text(self):
            return (
                "Phone Number 08133088050\\n"
                "Total Money In NGN 651,000.00\\n"
                "Total Money Out NGN 650,800.00\\n"
                "Transaction Date Transaction Detail Money In (NGN) Money Out (NGN)"
            )

    class Document:
        pages = [Page()]
        def __enter__(self):
            return self
        def __exit__(self, *_args):
            return None

    monkeypatch.setattr(pdf_layout.pdfplumber, "open", lambda _content: Document())
    summary = pdf_layout.extract_pdf_statement_summary(b"pdf")
    assert summary.total_credits == Decimal("651000.00")
    assert summary.total_debits == Decimal("650800.00")
    assert summary.currency == "NGN"


def test_pdf_extraction_passes_statement_totals_into_validation(monkeypatch) -> None:
    from datetime import date
    from app.services.statement_extraction import extractor
    from app.services.statement_extraction.document_intelligence import (
        PDFContentKind, PDFDocumentProfile,
    )
    from app.services.statement_extraction.models import (
        ExtractedTransaction, TransactionDirection, StatementSummary,
    )

    profile = PDFDocumentProfile(
        page_count=1, pages=(), content_kind=PDFContentKind.TEXT,
        has_selectable_text=True, has_tables=True, scanned_page_numbers=(),
    )
    rows = (
        ExtractedTransaction(
            transaction_date=date(2026, 11, 17), amount=Decimal("100.00"),
            direction=TransactionDirection.CREDIT,
        ),
    )
    summary = StatementSummary(
        total_credits=Decimal("101.00"), total_debits=Decimal("0.00"), currency="NGN",
    )
    monkeypatch.setattr(extractor, "inspect_pdf_document", lambda _content: profile)
    monkeypatch.setattr(extractor, "_has_explicitly_empty_activity", lambda _content: False)
    monkeypatch.setattr(extractor, "extract_pdf_statement_summary", lambda _content: summary)
    monkeypatch.setattr(extractor, "extract_pdf_layout_transactions", lambda _content: rows)

    result = extractor.extract_statement_document(b"pdf", "pdf")
    assert result.summary == summary
    assert result.status.value == "needs_review"
    assert any(issue.code == "credit_total_mismatch" for issue in result.issues)
