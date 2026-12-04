"""Private, bounded OCR and conservative transaction parsing for statements."""

from __future__ import annotations

import gc
import re
from io import BytesIO

import pypdfium2 as pdfium
import pytesseract
from PIL import Image, ImageOps

from app.services.import_adapters import ImportRow, _make_row, _parse_amount

MAX_OCR_PAGES = 12
MAX_IMAGE_PIXELS = 16_000_000
OCR_DPI_SCALE = 2.2
OCR_PAGE_TIMEOUT_SECONDS = 12
DATE_PATTERN = re.compile(
    r"^\s*(\d{1,2}[/-][A-Za-z]{3,9}[/-]\d{2,4}|"
    r"\d{1,2}[/-]\d{1,2}[/-]\d{2,4}|\d{4}[/-]\d{1,2}[/-]\d{1,2}|"
    r"\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})\b", re.I,
)
NUMBER_PATTERN = re.compile(
    r"(?<![A-Za-z])(?:₦|NGN\s*|USD\s*|US\$|\$|£|€)?\(?-?\d[\d,]*(?:\.\d{1,4})?\)?(?:\s*(?:CR|DR))?",
    re.I,
)


def _ocr_image(image: Image.Image) -> str:
    if image.width < 1 or image.height < 1 or image.width * image.height > MAX_IMAGE_PIXELS:
        raise ValueError("This statement image is too large to process safely.")
    grayscale = ImageOps.grayscale(image)
    try:
        prepared = ImageOps.autocontrast(grayscale)
        try:
            # Bank statements are tables: compare segmentation strategies and retain
            # the OCR pass with the richest readable text rather than assuming PSM 6.
            candidates = []
            for psm in (6, 4, 11):
                try:
                    value = pytesseract.image_to_string(
                        prepared, config=f"--oem 3 --psm {psm}",
                        timeout=OCR_PAGE_TIMEOUT_SECONDS,
                    )
                    candidates.append(value)
                except RuntimeError:
                    continue
            if not candidates:
                raise ValueError(
                    "Scanning took too long on one page. Try a clearer or smaller PDF."
                )
            return max(
                candidates,
                key=lambda value: (
                    len(value.strip()), sum(ch.isdigit() for ch in value)
                ),
            )
        finally:
            prepared.close()
    finally:
        grayscale.close()


def extract_pdf_ocr_text(content: bytes, page_numbers: set[int] | None = None) -> str:
    try:
        document = pdfium.PdfDocument(content)
    except Exception as exc:
        raise ValueError("This PDF could not be opened. Please upload a valid PDF.") from exc
    selected_pages = page_numbers or set(range(1, len(document) + 1))
    if any(number < 1 or number > len(document) for number in selected_pages):
        document.close()
        raise ValueError("A scanned PDF page reference is invalid.")
    if len(selected_pages) > MAX_OCR_PAGES:
        document.close()
        raise ValueError(f"Scanned statements are limited to {MAX_OCR_PAGES} pages per upload.")
    pages = []
    try:
        for page_number in sorted(selected_pages):
            page = document[page_number - 1]
            bitmap = image = None
            try:
                width, height = page.get_size()
                if width * height * OCR_DPI_SCALE * OCR_DPI_SCALE > MAX_IMAGE_PIXELS:
                    raise ValueError("A scanned PDF page is too large to process safely.")
                bitmap = page.render(scale=OCR_DPI_SCALE)
                image = bitmap.to_pil()
                pages.append(_ocr_image(image))
            finally:
                if image is not None:
                    image.close()
                if bitmap is not None:
                    bitmap.close()
                page.close()
                gc.collect()
    finally:
        document.close()
    return "\n".join(pages).strip()


def extract_image_ocr_text(content: bytes) -> str:
    prepared = None
    try:
        with Image.open(BytesIO(content)) as image:
            image.load()
            prepared = ImageOps.exif_transpose(image)
            return _ocr_image(prepared)
    except ValueError:
        raise
    except Exception as exc:
        raise ValueError(
            "This image could not be opened. Please upload a clear PNG, JPEG or WebP."
        ) from exc
    finally:
        if prepared is not None:
            prepared.close()


def _parse_date(raw_date: str):
    from datetime import datetime
    for fmt in ("%d/%m/%Y", "%d-%m-%Y", "%d/%m/%y", "%d-%m-%y",
                "%d-%b-%Y", "%d-%B-%Y", "%d %b %Y", "%d %B %Y",
                "%Y-%m-%d", "%Y/%m/%d"):
        try:
            return datetime.strptime(raw_date.strip(), fmt).date()
        except ValueError:
            continue
    return None


def _parse_columnar_money_in_out(text: str) -> list[ImportRow] | None:
    """Parse statements with explicit Money In / Money Out columns.

    These layouts place phone/account numbers and transaction IDs beside the
    monetary columns. Only signed decimal values on a dated transaction row
    are eligible; unsigned identifiers and continuation lines are never amounts.
    """
    header = re.search(
        r"(?i)money\s*in\s*\(\s*(?:NGN|N|₦)\s*\).*?money\s*out\s*\(\s*(?:NGN|N|₦)\s*\)",
        text,
    )
    if not header:
        return None

    lines = text.splitlines()
    currency = "NGN" if re.search(r"(?i)NGN|₦", text) else None
    rows: list[ImportRow] = []
    for line_number, line in enumerate(lines, start=1):
        match = DATE_PATTERN.match(line)
        if not match:
            continue
        remainder = line[match.end():]
        remainder = re.sub(
            r"^\\s*\\d{1,2}:\\d{2}(?::\\d{2})?\\s*(?:AM|PM)?\\s*",
            "",
            remainder,
            count=1,
            flags=re.I,
        )
        # PalmPay prints signed values in the Money In / Money Out columns.
        # Transaction IDs (including long numeric IDs) are unsigned and excluded.
        amounts = list(
            re.finditer(
                r"(?<![A-Za-z0-9])(?:[+\-]\s*)(?:₦\s*)?\d[\d,]*\.\d{2}(?!\d)",
                remainder,
            )
        )
        if len(amounts) != 1:
            continue
        amount_match = amounts[0]
        raw_amount = re.sub(r"\s+", "", amount_match.group(0)).replace("₦", "")
        try:
            amount = _parse_amount(raw_amount)
            if amount == 0:
                continue
            description = remainder[:amount_match.start()].strip(" |:-")
            if not description or re.search(
                r"(?i)^(?:total|opening|closing|balance)", description
            ):
                continue
            tx_type = "income" if amount > 0 else "expense"
            rows.append(_make_row(
                raw_date=match.group(1),
                amount=amount,
                tx_type=tx_type,
                description=description,
                external_id=None,
                merchant=description,
                row_index=line_number,
                currency=currency,
            ))
        except ValueError:
            continue

    if not rows:
        raise ValueError(
            "We could not confidently identify Money In / Money Out transaction rows. "
            "No phone numbers or transaction identifiers were imported as amounts."
        )
    return rows


def parse_ocr_statement(text: str) -> list[ImportRow]:
    """Reconstruct OCR continuation lines; direction is only accepted when explicit."""
    columnar_rows = _parse_columnar_money_in_out(text)
    if columnar_rows is not None:
        return columnar_rows
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    grouped: list[tuple[int, str, list[str]]] = []
    for line_number, line in enumerate(lines, start=1):
        match = DATE_PATTERN.match(line)
        if match:
            grouped.append(
                (line_number, match.group(1), [line[match.end():].strip()])
            )
        elif grouped and not re.search(
            r"(?i)^(?:opening|closing|total|balance brought|balance carried)", line
        ):
            grouped[-1][2].append(line)

    currency = (
        "NGN" if "₦" in text or "NGN" in text.upper()
        else "USD" if "USD" in text.upper() or "US$" in text.upper() or "$" in text
        else "EUR" if "€" in text or "EUR" in text.upper()
        else "GBP" if "£" in text or "GBP" in text.upper()
        else None
    )
    rows: list[ImportRow] = []
    rejected = 0
    for line_number, raw_date, fragments in grouped:
        remainder = " ".join(part for part in fragments if part).strip()
        values = list(NUMBER_PATTERN.finditer(remainder))
        if not values:
            rejected += 1
            continue
        tokens = [item.group(0).strip() for item in values]
        marker = remainder.upper()
        description = remainder[:values[0].start()].strip(" |:-")
        try:
            if len(tokens) >= 3:
                debit = _parse_amount(tokens[-3].replace("CR", "").replace("DR", ""))
                credit = _parse_amount(tokens[-2].replace("CR", "").replace("DR", ""))
                if debit and credit:
                    raise ValueError("Both debit and credit columns appear populated.")
                if debit:
                    amount, tx_type = -abs(debit), "expense"
                elif credit:
                    amount, tx_type = abs(credit), "income"
                else:
                    raise ValueError("No unambiguous debit or credit amount.")
            else:
                token = tokens[0]
                amount = _parse_amount(re.sub(r"(?i)\s*(?:CR|DR)$", "", token))
                if "DR" in token.upper() or re.search(r"(?i)\bDR\b", marker) or amount < 0:
                    amount, tx_type = -abs(amount), "expense"
                elif "CR" in token.upper() or re.search(r"(?i)\bCR\b", marker):
                    amount, tx_type = abs(amount), "income"
                else:
                    raise ValueError("Transaction direction is not explicit.")
            if not description:
                description = "Statement transaction"
            rows.append(_make_row(
                raw_date=raw_date, amount=amount, tx_type=tx_type,
                description=description, external_id=None, merchant=description,
                row_index=line_number, currency=currency,
            ))
        except ValueError:
            rejected += 1
    if not rows:
        raise ValueError(
            "We could not confidently identify transaction rows in this scanned statement. "
            "Try a clearer scan or upload the bank's CSV export."
        )
    return rows
