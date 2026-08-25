"""Turns parsed sales into the numbers the report shows."""

from collections import defaultdict


def build(results, rates, top_n=5) -> dict:
    """`results` is a list of ParseResult, `rates` anything with .convert()."""
    sales = [sale for result in results for sale in result.sales]
    skipped = [error for result in results for error in result.skipped]

    per_product = defaultdict(lambda: {"units": 0, "revenue": 0.0})
    per_region = defaultdict(float)
    per_month = defaultdict(float)
    currencies = defaultdict(float)

    revenue = 0.0
    for sale in sales:
        converted = rates.convert(sale.total, sale.currency)
        revenue += converted

        per_product[sale.product]["units"] += sale.quantity
        per_product[sale.product]["revenue"] += converted
        per_region[sale.region] += converted
        per_month[sale.sold_on.strftime("%Y-%m")] += converted
        currencies[sale.currency] += converted

    products = sorted(
        (
            {"product": name, "units": data["units"], "revenue": round(data["revenue"], 2)}
            for name, data in per_product.items()
        ),
        key=lambda row: row["revenue"],
        reverse=True,
    )

    return {
        "files": [result.summary_line() for result in results],
        "rows_read": sum(result.total_rows for result in results),
        "orders": len(sales),
        "units": sum(sale.quantity for sale in sales),
        "revenue": round(revenue, 2),
        "average_order": round(revenue / len(sales), 2) if sales else 0.0,
        "base_currency": getattr(rates, "base", "EUR"),
        "converted": getattr(rates, "converts", True),
        "top_products": products[:top_n],
        "all_products": products,
        "by_region": _sorted_dict(per_region),
        "by_month": dict(sorted(per_month.items())),
        "by_currency": _sorted_dict(currencies),
        "skipped": [{"line": error.line_number, "reason": error.message} for error in skipped],
        "period": _period(sales),
    }


def _sorted_dict(values):
    return {
        key: round(value, 2)
        for key, value in sorted(values.items(), key=lambda item: item[1], reverse=True)
    }


def _period(sales):
    if not sales:
        return None
    dates = [sale.sold_on for sale in sales]
    return {"from": min(dates).isoformat(), "to": max(dates).isoformat()}
