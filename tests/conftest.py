import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from salesreport.rates import FixedRateProvider  # noqa: E402

HEADER = "order_id,date,product,region,quantity,unit_price,currency\n"


@pytest.fixture
def csv_file(tmp_path):
    """Writes a csv file and returns its path."""

    def write(content, name="sales.csv"):
        path = tmp_path / name
        path.write_text(content, encoding="utf-8")
        return path

    return write


@pytest.fixture
def good_csv(csv_file):
    return csv_file(
        HEADER
        + "A-1,2024-01-03,Keyboard,Lisbon,2,89.90,EUR\n"
          "A-2,2024-01-05,Monitor,Porto,1,249.00,EUR\n"
          "A-3,2024-02-05,Keyboard,Lisbon,1,89.90,EUR\n"
    )


@pytest.fixture
def rates():
    return FixedRateProvider("EUR")
