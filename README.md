# Sales report tool

A command line tool that reads sales CSV exports, cleans them up, converts the
amounts to one currency using a public exchange-rate API, and prints a revenue
report. It can also write the report as CSV or JSON.

I wrote it because I was doing the same thing by hand in a spreadsheet: three
exports, slightly different column names in each, some amounts with a comma as
the decimal separator, and a handful of rows that were simply wrong.

```text
$ python -m salesreport samples/ --no-convert
Sales report
========================================
  february.csv: 6 row(s) accepted, 0 skipped
  january.csv: 6 row(s) accepted, 0 skipped
  march-messy.csv: 2 row(s) accepted, 6 skipped
  period: 2024-01-03 to 2024-03-10

Orders                    14
Units                     57
Revenue             5,006.80 EUR
Average order         357.63 EUR

Top products
  Monitor 27 QHD         2,988.00 EUR  (4 units)
  Mechanical Keyboard      629.30 EUR  (7 units)

Skipped 6 row(s):
  line 3: missing order_id
  line 4: unrecognised date 'not-a-date'
  line 5: quantity 'many' is not a whole number
  line 8: duplicate order_id C-3001
```

## Features

- Reads one `.csv` file or every `.csv` in a folder
- Tolerant header handling: `Order ID`, `orderid`, `Qty`, `Unit Price`, `Item`
  and friends are mapped to the same fields, and the Excel BOM is stripped
- Tolerant amounts: `12,90`, `1.234,56`, `1,234.56`, `89.90 EUR`, `$15`
- Several date formats: `2024-01-03`, `03/01/2024`, `03.01.2024`, ...
- A bad row is reported with its line number and the reason, and the run
  continues; `--strict` turns skipped rows into exit code 1
- Duplicate `order_id` values are skipped so a re-exported file cannot double the
  revenue
- Multi-currency: amounts are converted with rates from
  [frankfurter.app](https://frankfurter.app) (free, no API key)
- The rate call retries on network errors and 5xx with a small backoff, caches
  the result for 12 hours, and falls back to unconverted amounts with a warning
  instead of crashing
- `--offline` uses only the cache, `--no-convert` skips the API completely
- Output: text on the terminal, `--csv` and `--json` files
- Grouping: by product, by region, by month, by currency
- 74 pytest tests, none of which touch the network

## Technologies

Python 3.10+ · `csv` · `pathlib` · `argparse` · `dataclasses` · `requests` ·
pytest (with an injected fake session for the HTTP tests)

## Installation

```bash
git clone https://github.com/<your-username>/csv-sales-report-tool.git
cd csv-sales-report-tool

python3 -m venv .venv
source .venv/bin/activate       # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

## Usage

```bash
# one file, everything already in EUR
python -m salesreport samples/january.csv --no-convert

# a whole folder, converted to EUR via the API
python -m salesreport samples/

# report in dollars, and save the output
python -m salesreport samples/ --base USD --csv out/report.csv --json out/report.json

# use the cached rates only (no network), fail if any row was bad
python -m salesreport samples/ --offline --strict

# show 10 products instead of 5
python -m salesreport samples/ --top 10
```

Options:

| Option | Effect |
| --- | --- |
| `--base CCY` | report currency, default `EUR` |
| `--no-convert` | treat every amount as already in the base currency |
| `--offline` | use the cached rates, never call the API |
| `--csv PATH` | write the product/region breakdown as CSV |
| `--json PATH` | write the whole report as JSON |
| `--top N` | how many products to show (the CSV always has all of them) |
| `--strict` | exit `1` if any row was skipped |

Exit codes: `0` success, `1` a fatal problem (file missing, wrong columns) or
skipped rows under `--strict`.

The expected columns are `order_id`, `date`, `product`, `region`, `quantity`,
`unit_price`, and an optional `currency`. Missing columns are reported by name:

```text
$ python -m salesreport broken.csv
Error: broken.csv is missing the column(s): region, quantity, unit_price
```

## Project structure

```text
csv-sales-report-tool/
├── salesreport/
│   ├── cli.py        # argparse, wiring, exit codes
│   ├── parser.py     # csv reading, header aliases, amount/date parsing
│   ├── rates.py      # RateProvider (http + cache + retry), FixedRateProvider
│   ├── report.py     # aggregation: totals, per product/region/month
│   ├── output.py     # text, csv and json writers
│   ├── models.py     # Sale and ParseResult dataclasses
│   ├── errors.py     # InputFileError, RowError, RateApiError
│   └── __main__.py   # `python -m salesreport`
├── samples/          # three example exports, one deliberately messy
├── tests/
│   ├── test_parser.py   # 26 tests on the messy-input handling
│   ├── test_rates.py    # HTTP behaviour with a fake session
│   ├── test_report.py   # the numbers
│   └── test_cli.py      # arguments, exit codes, files written
├── requirements.txt
└── pytest.ini
```

`RateProvider` takes its `session` as an argument. That one decision is what
makes the whole HTTP layer testable - the tests pass a fake session that returns
queued responses, so retries, timeouts and broken JSON are all covered without a
network connection.

## Error handling

| Situation | What happens |
| --- | --- |
| File does not exist / is not `.csv` / is empty | `InputFileError`, exit 1 |
| Header missing required columns | error naming the missing columns, exit 1 |
| Row with no `order_id`, no product, bad date, bad or zero quantity | row skipped, reason printed with its line number |
| Duplicate `order_id` | row skipped |
| Blank lines | ignored silently |
| Rate API times out or returns 5xx | retried 3 times with backoff |
| Rate API returns 404/400 | not retried, error reported |
| Rate API returns HTML or JSON without `rates` | `RateApiError` |
| One broken rate value in an otherwise good response | that currency is dropped |
| Cache file corrupt or from another base currency | ignored, rates refetched |
| Everything about the API fails | warning on stderr, report printed unconverted |
| Cannot write the output file | `PermissionError` caught, message + exit 1 |

## Testing

```bash
pytest                        # 74 tests
pytest -v tests/test_rates.py
```

Highlights of what is tested:

- **success**: a clean file parses into the right totals; a folder is read in a
  stable order
- **invalid input**: every kind of bad row, with the exact line numbers asserted
- **edge cases**: an empty file with only a header (no division by zero when
  computing the average order), blank lines, a missing `region`, a BOM in the
  header, `1.234,56` versus `1,234.56`
- **failure**: missing file, wrong extension, missing columns, folder with no
  CSVs, and a folder path that is actually a file
- **HTTP**: retry then success, give up after 3 tries, 404 not retried,
  connection error and timeout, non-JSON response, empty `rates`, cache written,
  cache reused (asserting the API was *not* called again), stale cache,
  wrong-base cache, corrupt cache, `--offline` with no cache
- **CLI**: exit codes, `--strict`, stderr versus stdout, CSV/JSON contents

## What I learned

- `csv.DictReader` lets you overwrite `reader.fieldnames`, which turned out to be
  the simplest way to normalise inconsistent headers in one place.
- `utf-8-sig` instead of `utf-8`: the first column of an Excel export was coming
  through as `﻿Order ID` and never matched.
- Telling apart `1.234,56` and `1,234.56` comes down to which separator appears
  last. That is four lines of code and it removed a whole class of wrong totals.
- Collecting row errors instead of raising on the first one. The tool is far more
  useful when it tells you about all six bad rows at once.
- Passing the `requests.Session` in as an argument. Before that my "API tests"
  were actually hitting the internet, and they failed on the train.
- Retrying 5xx and network errors but not 4xx - retrying a 404 just wastes time.
- A report that silently used unconverted amounts was worse than no report, so
  the fallback now prints a warning to stderr and the output says the amounts
  were not converted.

## Possible improvements

- Read `.xlsx` directly with `openpyxl` instead of asking for a CSV export
- Historical rates (the rate on the sale date, not today's rate)
- A `--since`/`--until` date filter
- Write the parsed sales into SQLite so several months can be compared
- Optional chart output with matplotlib
- Parallel reading for very large folders; right now files are read one by one
