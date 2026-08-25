"""Command line entry point.

  python -m salesreport samples/                     # folder of csv files
  python -m salesreport samples/january.csv --csv out/report.csv
"""

import argparse
import sys
from pathlib import Path

from . import output, parser, report
from .errors import RateApiError, ReportError
from .rates import FixedRateProvider, RateProvider


def build_arg_parser() -> argparse.ArgumentParser:
    arguments = argparse.ArgumentParser(
        prog="salesreport",
        description="Read sales CSV exports and print a revenue report.",
    )
    arguments.add_argument("source", help="a .csv file or a folder containing .csv files")
    arguments.add_argument("--base", default="EUR", help="report currency (default: EUR)")
    arguments.add_argument("--no-convert", action="store_true",
                           help="treat every amount as already being in the base currency")
    arguments.add_argument("--offline", action="store_true",
                           help="use cached rates only, never call the API")
    arguments.add_argument("--csv", dest="csv_path", help="also write the report as CSV")
    arguments.add_argument("--json", dest="json_path", help="also write the report as JSON")
    arguments.add_argument("--top", type=int, default=5, help="how many products to list")
    arguments.add_argument("--strict", action="store_true",
                           help="exit with an error if any row was skipped")
    return arguments


def choose_provider(args):
    if args.no_convert:
        return FixedRateProvider(args.base)
    return RateProvider(base=args.base, offline=args.offline)


def run(args) -> tuple[str, int]:
    source = Path(args.source)
    results = (parser.read_folder(source, args.base) if source.is_dir()
               else [parser.read_file(source, args.base)])

    provider = choose_provider(args)
    try:
        data = report.build(results, provider, top_n=args.top)
    except RateApiError as error:
        # Falling back is better than printing nothing, but say so clearly.
        print(f"Warning: {error} Amounts are shown unconverted.", file=sys.stderr)
        data = report.build(results, FixedRateProvider(args.base), top_n=args.top)

    text = output.as_text(data)

    if args.csv_path:
        text += f"\n\nCSV written to {output.write_csv(data, args.csv_path)}"
    if args.json_path:
        text += f"\nJSON written to {output.write_json(data, args.json_path)}"

    exit_code = 1 if (args.strict and data["skipped"]) else 0
    return text, exit_code


def main(argv=None) -> int:
    args = build_arg_parser().parse_args(argv)
    try:
        text, exit_code = run(args)
    except ReportError as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    except PermissionError as error:
        print(f"Error: cannot read or write that path ({error.filename}).", file=sys.stderr)
        return 1

    print(text)
    if exit_code:
        print("Some rows were skipped and --strict was used.", file=sys.stderr)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
