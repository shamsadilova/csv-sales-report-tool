import pytest

from salesreport import parser
from salesreport.errors import InputFileError

HEADER = "order_id,date,product,region,quantity,unit_price,currency\n"


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("12.90", 12.90),
        ("12,90", 12.90),
        ("1.234,56", 1234.56),
        ("1,234.56", 1234.56),
        ("  89.90 EUR ", 89.90),
        ("29,50 EUR", 29.50),
        ("$15", 15.0),
    ],
)
def test_amount_formats(raw, expected):
    assert parser.parse_amount(raw) == expected


@pytest.mark.parametrize("raw", ["", "   ", None, "abc", "-5"])
def test_amounts_that_fail(raw):
    with pytest.raises(ValueError):
        parser.parse_amount(raw)


@pytest.mark.parametrize(
    "raw", ["2024-01-03", "03/01/2024", "03-01-2024", "2024/01/03", "03.01.2024"]
)
def test_date_formats(raw):
    assert parser.parse_date(raw).isoformat() == "2024-01-03"


def test_unknown_date_format():
    with pytest.raises(ValueError):
        parser.parse_date("January 3rd")


@pytest.mark.parametrize(
    "header, expected",
    [
        ("Order ID", "order_id"),
        (" QTY ", "quantity"),
        ("Unit Price", "unit_price"),
        ("Sale Date", "date"),
        ("Item", "product"),
        ("region", "region"),
    ],
)
def test_header_aliases(header, expected):
    assert parser.normalise_header(header) == expected


def test_reads_a_clean_file(good_csv):
    result = parser.read_file(good_csv)

    assert len(result.sales) == 3
    assert result.skipped == []
    assert result.sales[0].total == 179.80
    assert result.sales[0].currency == "EUR"


def test_missing_file():
    with pytest.raises(InputFileError, match="not found"):
        parser.read_file("nope.csv")


def test_wrong_extension(tmp_path):
    path = tmp_path / "sales.txt"
    path.write_text("whatever", encoding="utf-8")
    with pytest.raises(InputFileError, match="Expected a .csv"):
        parser.read_file(path)


def test_empty_file(csv_file):
    with pytest.raises(InputFileError, match="empty"):
        parser.read_file(csv_file(""))


def test_missing_columns_are_named(csv_file):
    path = csv_file("order_id,date,product\nA-1,2024-01-01,Keyboard\n")
    with pytest.raises(InputFileError) as error:
        parser.read_file(path)

    message = str(error.value)
    assert "region" in message and "quantity" in message and "unit_price" in message


def test_bad_rows_are_collected_not_fatal(csv_file):
    path = csv_file(
        HEADER
        + "A-1,2024-01-03,Keyboard,Lisbon,2,89.90,EUR\n"
          ",2024-01-04,Monitor,Porto,1,249.00,EUR\n"
          "A-3,tomorrow,Cable,Lisbon,5,12.90,EUR\n"
          "A-4,2024-01-06,SSD,Faro,many,74.00,EUR\n"
          "A-5,2024-01-07,Mouse,Lisbon,0,29.50,EUR\n"
          "A-6,2024-01-08,,Lisbon,1,29.50,EUR\n"
    )
    result = parser.read_file(path)

    assert len(result.sales) == 1
    assert len(result.skipped) == 5
    reasons = " ".join(error.message for error in result.skipped)
    assert "missing order_id" in reasons
    assert "unrecognised date" in reasons
    assert "not a whole number" in reasons
    assert "must be positive" in reasons
    assert "missing product" in reasons
    # line numbers point at the file, header counted as line 1
    assert [error.line_number for error in result.skipped] == [3, 4, 5, 6, 7]


def test_duplicate_order_id_is_skipped(csv_file):
    path = csv_file(
        HEADER
        + "A-1,2024-01-03,Keyboard,Lisbon,2,89.90,EUR\n"
          "A-1,2024-01-04,Keyboard,Lisbon,2,89.90,EUR\n"
    )
    result = parser.read_file(path)

    assert len(result.sales) == 1
    assert "duplicate order_id A-1" in result.skipped[0].message


def test_blank_lines_are_ignored(csv_file):
    path = csv_file(HEADER + "A-1,2024-01-03,Keyboard,Lisbon,1,89.90,EUR\n\n\n")
    result = parser.read_file(path)

    assert len(result.sales) == 1
    assert result.skipped == []


def test_missing_region_becomes_unknown(csv_file):
    path = csv_file(HEADER + "A-1,2024-01-03,Keyboard,,1,89.90,EUR\n")
    assert parser.read_file(path).sales[0].region == "unknown"


def test_currency_falls_back_to_the_default(csv_file):
    path = csv_file(
        "order_id,date,product,region,quantity,unit_price\n"
        "A-1,2024-01-03,Keyboard,Lisbon,1,89.90\n"
    )
    assert parser.read_file(path, default_currency="USD").sales[0].currency == "USD"


def test_excel_style_headers_and_bom(csv_file):
    path = csv_file(
        "﻿Order ID,Sale Date,Item,Region,Qty,Unit Price\n"
        "A-1,03/01/2024,Keyboard,Lisbon,2,\"89,90\"\n"
    )
    result = parser.read_file(path)

    assert len(result.sales) == 1
    assert result.sales[0].order_id == "A-1"
    assert result.sales[0].unit_price == 89.90


def test_read_folder_sorts_and_reads_every_csv(tmp_path):
    (tmp_path / "b.csv").write_text(HEADER + "B-1,2024-02-01,Mouse,Porto,1,29.50,EUR\n")
    (tmp_path / "a.csv").write_text(HEADER + "A-1,2024-01-01,Keyboard,Lisbon,1,89.90,EUR\n")
    (tmp_path / "notes.txt").write_text("ignore me")

    results = parser.read_folder(tmp_path)

    assert [result.source for result in results] == ["a.csv", "b.csv"]


def test_folder_without_csv_files(tmp_path):
    with pytest.raises(InputFileError, match="No .csv files"):
        parser.read_folder(tmp_path)


def test_folder_that_is_a_file(good_csv):
    with pytest.raises(InputFileError, match="Not a folder"):
        parser.read_folder(good_csv)
