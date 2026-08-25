import pytest

from salesreport import output, parser, report
from salesreport.rates import FixedRateProvider

HEADER = "order_id,date,product,region,quantity,unit_price,currency\n"


class TwoToOne:
    """Every non-EUR amount is worth half. Simple enough to check by hand."""

    base = "EUR"

    def convert(self, amount, currency):
        return round(amount if currency == "EUR" else amount / 2, 2)


@pytest.fixture
def results(csv_file):
    path = csv_file(
        HEADER
        + "A-1,2024-01-03,Keyboard,Lisbon,2,89.90,EUR\n"    # 179.80
          "A-2,2024-01-05,Monitor,Porto,1,249.00,EUR\n"     # 249.00
          "A-3,2024-02-05,Keyboard,Lisbon,1,89.90,EUR\n"    #  89.90
          "A-4,2024-02-08,Cable,Lisbon,10,12.90,EUR\n"      # 129.00
    )
    return [parser.read_file(path)]


def test_totals(results, rates):
    data = report.build(results, rates)

    assert data["orders"] == 4
    assert data["units"] == 14
    assert data["revenue"] == 647.70
    assert data["average_order"] == 161.93


def test_products_are_ranked_by_revenue(results, rates):
    products = report.build(results, rates)["top_products"]

    assert [row["product"] for row in products] == ["Keyboard", "Monitor", "Cable"]
    assert products[0]["revenue"] == 269.70
    assert products[0]["units"] == 3


def test_top_n_limits_the_list_but_not_the_csv(results, rates):
    data = report.build(results, rates, top_n=2)

    assert len(data["top_products"]) == 2
    assert len(data["all_products"]) == 3


def test_grouping_by_region_and_month(results, rates):
    data = report.build(results, rates)

    assert data["by_region"] == {"Lisbon": 398.70, "Porto": 249.00}
    assert list(data["by_month"]) == ["2024-01", "2024-02"]   # chronological
    assert data["by_month"]["2024-02"] == 218.90


def test_period_covers_first_and_last_sale(results, rates):
    assert report.build(results, rates)["period"] == {"from": "2024-01-03", "to": "2024-02-08"}


def test_currency_conversion_is_applied(csv_file):
    path = csv_file(
        HEADER
        + "A-1,2024-01-03,Keyboard,Lisbon,1,100.00,EUR\n"
          "A-2,2024-01-04,Monitor,London,1,100.00,GBP\n"
    )
    data = report.build([parser.read_file(path)], TwoToOne())

    assert data["revenue"] == 150.00
    assert data["by_currency"] == {"EUR": 100.00, "GBP": 50.00}


def test_empty_input_does_not_divide_by_zero(csv_file, rates):
    path = csv_file(HEADER)
    data = report.build([parser.read_file(path)], rates)

    assert data["orders"] == 0
    assert data["revenue"] == 0
    assert data["average_order"] == 0.0
    assert data["period"] is None
    assert data["top_products"] == []


def test_skipped_rows_are_reported_with_line_numbers(csv_file, rates):
    path = csv_file(HEADER + "A-1,2024-01-03,Keyboard,Lisbon,2,89.90,EUR\n"
                             ",2024-01-04,Monitor,Porto,1,249.00,EUR\n")
    data = report.build([parser.read_file(path)], rates)

    assert data["rows_read"] == 2
    assert data["skipped"] == [{"line": 3, "reason": "missing order_id"}]


def test_text_output_contains_the_key_numbers(results, rates):
    text = output.as_text(report.build(results, rates))

    assert "Orders" in text and "4" in text
    assert "647.70 EUR" in text
    assert "Keyboard" in text
    assert "Lisbon" in text


def test_text_output_on_empty_input(csv_file, rates):
    text = output.as_text(report.build([parser.read_file(csv_file(HEADER))], rates))

    assert "Revenue" in text
    assert "Top products" not in text  # nothing to list


def test_csv_output_has_products_and_regions(results, rates, tmp_path):
    target = output.write_csv(report.build(results, rates), tmp_path / "out" / "report.csv")
    lines = target.read_text(encoding="utf-8").splitlines()

    assert lines[0] == "product,units,revenue_eur"
    assert lines[1] == "Keyboard,3,269.70"
    assert "region,revenue" in lines
    assert "Porto,249.00" in lines


def test_json_output_can_be_read_back(results, rates, tmp_path):
    import json

    target = output.write_json(report.build(results, rates), tmp_path / "report.json")
    data = json.loads(target.read_text(encoding="utf-8"))

    assert data["revenue"] == 647.70
    assert data["by_region"]["Lisbon"] == 398.70


def test_no_convert_does_not_claim_a_conversion(csv_file, rates):
    path = csv_file(
        HEADER
        + "A-1,2024-01-03,Keyboard,Lisbon,1,100.00,EUR\n"
          "A-2,2024-01-04,Monitor,London,1,100.00,GBP\n"
    )
    text = output.as_text(report.build([parser.read_file(path)], rates))

    assert "not converted" in text
    assert "Converted from" not in text
