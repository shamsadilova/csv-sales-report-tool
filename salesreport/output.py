"""Writing the report out: text for the terminal, plus CSV and JSON files."""

import csv
import json
from pathlib import Path


def as_text(report) -> str:
    currency = report["base_currency"]
    lines = ["Sales report", "=" * 40]

    for line in report["files"]:
        lines.append(f"  {line}")

    if report["period"]:
        lines.append(f"  period: {report['period']['from']} to {report['period']['to']}")

    lines += [
        "",
        f"Orders          {report['orders']:>12}",
        f"Units           {report['units']:>12}",
        f"Revenue         {report['revenue']:>12,.2f} {currency}",
        f"Average order   {report['average_order']:>12,.2f} {currency}",
    ]

    if report["top_products"]:
        lines += ["", "Top products"]
        widest = max(len(row["product"]) for row in report["top_products"])
        for row in report["top_products"]:
            lines.append(
                f"  {row['product']:<{widest}}  {row['revenue']:>10,.2f} {currency}"
                f"  ({row['units']} units)"
            )

    if report["by_region"]:
        lines += ["", "By region"]
        for region, value in report["by_region"].items():
            share = value / report["revenue"] * 100 if report["revenue"] else 0
            lines.append(f"  {region:<12} {value:>10,.2f} {currency}  {share:>5.1f}%")

    if report["by_month"]:
        lines += ["", "By month"]
        for month, value in report["by_month"].items():
            lines.append(f"  {month}      {value:>10,.2f} {currency}")

    if len(report["by_currency"]) > 1:
        found = ", ".join(report["by_currency"])
        lines += ["", f"Converted from: {found}" if report.get("converted")
                  else f"Currencies in the files (not converted): {found}"]

    if report["skipped"]:
        lines += ["", f"Skipped {len(report['skipped'])} row(s):"]
        for row in report["skipped"][:10]:
            lines.append(f"  line {row['line']}: {row['reason']}")
        if len(report["skipped"]) > 10:
            lines.append(f"  ... and {len(report['skipped']) - 10} more")

    return "\n".join(lines)


def write_csv(report, path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)

    with target.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["product", "units", f"revenue_{report['base_currency'].lower()}"])
        for row in report["all_products"]:
            writer.writerow([row["product"], row["units"], f"{row['revenue']:.2f}"])
        writer.writerow([])
        writer.writerow(["region", "revenue"])
        for region, value in report["by_region"].items():
            writer.writerow([region, f"{value:.2f}"])

    return target


def write_json(report, path) -> Path:
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return target
