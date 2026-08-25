"""Reads the sales CSV files.

The exports I was given are messy in a few consistent ways: the column names
change case and spacing between files, amounts sometimes use a comma as the
decimal separator and sometimes carry a currency symbol, and a few rows are
simply broken. A broken row should not kill the whole run, so bad rows are
collected and reported at the end.
"""

import csv
from datetime import datetime
from pathlib import Path

from .errors import InputFileError, RowError
from .models import ParseResult, Sale

REQUIRED_COLUMNS = ("order_id", "date", "product", "region", "quantity", "unit_price")

# The same thing is spelled differently in different exports.
COLUMN_ALIASES = {
    "order": "order_id",
    "order id": "order_id",
    "orderid": "order_id",
    "sold_on": "date",
    "sale date": "date",
    "item": "product",
    "product name": "product",
    "qty": "quantity",
    "units": "quantity",
    "price": "unit_price",
    "unit price": "unit_price",
    "amount": "unit_price",
    "ccy": "currency",
}

DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%d.%m.%Y")


def normalise_header(name: str) -> str:
    cleaned = (name or "").strip().lower().replace("﻿", "")
    cleaned = " ".join(cleaned.split())
    cleaned = COLUMN_ALIASES.get(cleaned, cleaned)
    return cleaned.replace(" ", "_")


def parse_amount(raw: str) -> float:
    """'1.234,56 EUR' and '1234.56' both have to work."""
    if raw is None:
        raise ValueError("empty amount")

    text = str(raw).strip().upper()
    for symbol in ("EUR", "USD", "GBP", "€", "$", "£", " "):
        text = text.replace(symbol, "")

    if not text:
        raise ValueError("empty amount")

    # 1.234,56 -> 1234.56 ; 1,234.56 -> 1234.56
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")

    value = float(text)
    if value < 0:
        raise ValueError("negative amount")
    return round(value, 2)


def parse_date(raw: str):
    text = (raw or "").strip()
    for pattern in DATE_FORMATS:
        try:
            return datetime.strptime(text, pattern).date()
        except ValueError:
            continue
    raise ValueError(f"unrecognised date '{raw}'")


def detect_currency(row: dict, default: str) -> str:
    value = (row.get("currency") or "").strip().upper()
    return value if len(value) == 3 else default


def parse_row(row: dict, line_number: int, default_currency: str) -> Sale:
    order_id = (row.get("order_id") or "").strip()
    if not order_id:
        raise RowError(line_number, "missing order_id", row)

    product = (row.get("product") or "").strip()
    if not product:
        raise RowError(line_number, "missing product", row)

    try:
        sold_on = parse_date(row.get("date"))
    except ValueError as exc:
        raise RowError(line_number, str(exc), row)

    try:
        quantity = int(str(row.get("quantity", "")).strip())
    except (TypeError, ValueError):
        raise RowError(line_number, f"quantity '{row.get('quantity')}' is not a whole number", row)
    if quantity <= 0:
        raise RowError(line_number, f"quantity must be positive, got {quantity}", row)

    try:
        unit_price = parse_amount(row.get("unit_price"))
    except ValueError as exc:
        raise RowError(line_number, f"unit_price: {exc}", row)

    return Sale(
        order_id=order_id,
        sold_on=sold_on,
        product=product,
        region=(row.get("region") or "unknown").strip() or "unknown",
        quantity=quantity,
        unit_price=unit_price,
        currency=detect_currency(row, default_currency),
    )


def read_file(path, default_currency="EUR") -> ParseResult:
    file_path = Path(path)
    if not file_path.exists():
        raise InputFileError(f"File not found: {file_path}")
    if file_path.suffix.lower() != ".csv":
        raise InputFileError(f"Expected a .csv file, got '{file_path.suffix or 'no extension'}'")
    if file_path.stat().st_size == 0:
        raise InputFileError(f"{file_path.name} is empty")

    sales, skipped = [], []
    seen_order_ids = set()

    # utf-8-sig strips the BOM that Excel exports like to add
    with file_path.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            raise InputFileError(f"{file_path.name} has no header row")

        reader.fieldnames = [normalise_header(name) for name in reader.fieldnames]
        missing = [column for column in REQUIRED_COLUMNS if column not in reader.fieldnames]
        if missing:
            raise InputFileError(
                f"{file_path.name} is missing the column(s): {', '.join(missing)}"
            )

        for line_number, row in enumerate(reader, start=2):  # line 1 is the header
            if not any((value or "").strip() for value in row.values()):
                continue  # blank line
            try:
                sale = parse_row(row, line_number, default_currency)
            except RowError as error:
                skipped.append(error)
                continue

            if sale.order_id in seen_order_ids:
                skipped.append(RowError(line_number, f"duplicate order_id {sale.order_id}", row))
                continue

            seen_order_ids.add(sale.order_id)
            sales.append(sale)

    return ParseResult(sales=sales, skipped=skipped, source=file_path.name)


def read_folder(folder, default_currency="EUR") -> list:
    """Every .csv in a folder, sorted so the output is reproducible."""
    directory = Path(folder)
    if not directory.is_dir():
        raise InputFileError(f"Not a folder: {directory}")

    files = sorted(directory.glob("*.csv"))
    if not files:
        raise InputFileError(f"No .csv files in {directory}")

    return [read_file(path, default_currency) for path in files]
