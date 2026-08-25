from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class Sale:
    order_id: str
    sold_on: date
    product: str
    region: str
    quantity: int
    unit_price: float
    currency: str

    @property
    def total(self) -> float:
        return round(self.quantity * self.unit_price, 2)


@dataclass
class ParseResult:
    """What came out of one file: the good rows and the reasons for the rest."""

    sales: list
    skipped: list          # list[RowError]
    source: str

    @property
    def total_rows(self) -> int:
        return len(self.sales) + len(self.skipped)

    def summary_line(self) -> str:
        return (f"{self.source}: {len(self.sales)} row(s) accepted, "
                f"{len(self.skipped)} skipped")
