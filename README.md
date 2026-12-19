# sheetfix

[![Live demo](https://static.streamlit.io/badges/streamlit_badge_black_white.svg)](https://sheetfix-demo.streamlit.app)
[![CI](https://github.com/Italoomoura/sheetfix/actions/workflows/ci.yml/badge.svg)](https://github.com/Italoomoura/sheetfix/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-blue)
![Coverage](https://img.shields.io/badge/coverage-95%25-brightgreen)
[![Ruff](https://img.shields.io/badge/lint-ruff-261230)](https://github.com/astral-sh/ruff)
[![mypy](https://img.shields.io/badge/types-mypy-2a6db2)](https://mypy-lang.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-green)](LICENSE)

**Clean, merge, validate and summarise messy CSV and Excel files with one command.**

Small teams and students often get several exported files that do not match: different
separators, `1.234,56` next to `1,234.56`, stray spaces, `N/A` placeholders, duplicate rows,
"Anna Weber" in one file and "A. Weber" in the next. `sheetfix` turns them into one tidy table,
tells you which rows look wrong, and writes a report you can send to someone.

Use it from the **command line**, as a **Python library**, or in the **web app**: upload your
files, tune the rules in the sidebar and download the results.

**▶ Try it live: [sheetfix-demo.streamlit.app](https://sheetfix-demo.streamlit.app)** (no
install needed; click *Try it with example files*).

![sheetfix web app: example files cleaned, near-duplicates and validation issues highlighted](docs/demo.gif)

```text
$ sheetfix clean examples/messy -c examples/sheetfix.yaml -o output

 sheetfix summary
 Files / tables read       2 / 3
 Rows read                    17
 Empty rows removed            1
 Exact duplicates removed      3
 Near-duplicates flagged       2
 Rows kept                    13
 Validation issues             4
First issues
┏━━━━━┳━━━━━━━━━━━━┳━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Row ┃ Column     ┃ Rule       ┃ Problem                                   ┃
┡━━━━━╇━━━━━━━━━━━━╇━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ 9   │ email      │ email      │ 'nina(at)example' is not a valid e-mail   │
│ 11  │ category   │ allowed    │ 'Toys' is not one of: Books, Games, Music │
│ 12  │ qty        │ min        │ -2 is below the minimum 1                 │
│ 13  │ order_date │ not_future │ 2027-03-07 is in the future               │
└─────┴────────────┴────────────┴───────────────────────────────────────────┘
```

## Features

| | |
|---|---|
| **Reads anything exported** | `.csv` / `.tsv` (separator and encoding detected), `.xlsx`, `.xlsm`, `.xls`; one sheet or all of them |
| **Normalises** | column names (`" Amount (EUR) "` → `amount_eur`), whitespace, null placeholders (`N/A`, `-`, `null`, …) |
| **Parses types** | European and US numbers, currency symbols, accounting negatives `(12,50)`, mixed date formats, whole numbers kept as integers |
| **Removes junk** | empty rows and exact duplicates, also across files |
| **Finds near-duplicates** | `Anna Weber` ≈ `A. Weber`, `Tom Klein` ≈ `Tom Kline`; flag them or drop them |
| **Validates** | per-column rules: `required`, `min`, `max`, `allowed`, `pattern`, `not_future`, `email` |
| **Reports** | styled `clean.xlsx` (with `issues` and `near_duplicates` sheets), `clean.csv`, `issues.csv`, a self-contained `report.html`, `report.md` and `chart.png` |
| **Fits in pipelines** | `--strict` exits with code 3 when data has issues; `--quiet`, `--format`, library API |
| **Runs anywhere** | web app (Streamlit), Docker image, CLI on Windows, macOS and Linux |

## Install

```bash
git clone https://github.com/Italoomoura/sheetfix.git
cd sheetfix
pip install .                # command line + library
pip install ".[web]"         # + the web app
pip install -e ".[dev,web]"  # development
```

## Quick start

```bash
python examples/make_sample_data.py                         # create the messy example files
sheetfix clean examples/messy -o output                     # defaults, no config needed
sheetfix clean examples/messy -c examples/sheetfix.yaml -o output   # with rules + fuzzy matching
```

Open `output/report.html` in a browser, or see [`examples/output/`](examples/output/).

![Chart](examples/output/chart.png)

## Web app

```bash
pip install ".[web]"
streamlit run streamlit_app.py      # opens http://localhost:8501
```

Upload CSV/Excel files or click **Try it with example files**. The sidebar controls sheet
selection, date order and near-duplicate detection, and takes the same YAML rules as the CLI.
Results come in tabs: the clean table with problem rows highlighted, a before/after view per
input table, near-duplicates, validation issues, a summary, and downloads (`.xlsx`, `.csv`,
`report.html`, or everything as a `.zip`). Uploaded files are processed in a temporary folder
and deleted right after.

## Docker

```bash
docker build -t sheetfix .
docker run -p 8501:8501 sheetfix                                    # web app
docker run --rm -v "$PWD:/data" sheetfix sheetfix clean /data/in -o /data/out   # CLI
```

The image runs as a non-root user and has a health check on `/_stcore/health`.

## Command line

```text
sheetfix clean INPUTS... [options]     clean and merge files and/or folders
sheetfix init [sheetfix.yaml]          write a commented config template
sheetfix INPUTS...                     shorthand for "clean"
```

| Option | What it does |
|---|---|
| `-o, --output DIR` | Output folder (default `sheetfix_output`) |
| `-c, --config FILE` | YAML config with rules (see below) |
| `--sheets first\|all` | Which Excel sheets to read |
| `--fuzzy / --no-fuzzy` | Turn near-duplicate detection on or off |
| `--threshold N` | Similarity needed for a near-duplicate, 1-100 (default 88) |
| `--drop-fuzzy` | Remove near-duplicates instead of flagging them |
| `--us-dates` | Read `03/07/2026` as March 7 instead of July 3 |
| `-f, --format LIST` | Outputs to write, e.g. `xlsx,html` (default: all) |
| `--strict` | Exit with code 3 if any validation issue is found |
| `-v / -vv, -q` | More logging / debug logging, or only errors |

Exit codes: `0` success, `1` error (missing file, bad config, unreadable file), `2` wrong usage,
`3` validation issues with `--strict`.

## Configuration

Every key is optional. Run `sheetfix init` for a commented template. Column names are matched
after normalisation, so `Order Date` and `order_date` are the same column.

```yaml
dayfirst: true          # 03/01/2026 is 3 January; ISO dates (2026-01-03) are always year-first
sheets: all             # first | all | [January, February]

rename:
  amount_eur: amount
drop_columns: [internal_id]

columns:
  order_date: { type: date, required: true, not_future: true }
  amount:     { type: number, min: 0 }
  category:   { allowed: [Books, Games, Music] }
  sku:        { pattern: "[A-Z]{3}-\\d{4}" }
  zip_code:   { type: text }                 # keep leading zeros

fuzzy:
  enabled: true
  columns: [order_date, customer, amount]    # empty = all columns
  threshold: 88
  action: flag                               # or drop
```

Mistakes in the config are reported precisely, e.g.
`fuzzy.threshold must be between 0 and 100, got 150.0` or
`Unknown key(s) in columns.amount: maxx`.

## How near-duplicate detection works

1. Rows are grouped by the exact value of the compared **non-text** columns (dates, numbers), so
   "Anna Weber, 12.50, 3 Jan" is only compared with other rows from 3 Jan for 12.50.
2. Inside each group, **text** columns are compared with a token-based similarity
   ([RapidFuzz](https://github.com/rapidfuzz/RapidFuzz)) after lower-casing, removing punctuation,
   and expanding initials (`A. Weber` → `Anna Weber` when compared with `Anna Weber`).
3. A row is a near-duplicate when *every* text column reaches the threshold. It is linked to
   the first earlier row it resembles, never to another duplicate, so chains do not form.

The grouping keeps it fast for typical exports (thousands of rows). It is not meant for
deduplicating millions of records.

## Use as a library

```python
from pathlib import Path

from sheetfix import config_from_dict, run
from sheetfix.report import write_outputs

config = config_from_dict({"fuzzy": {"enabled": True}, "columns": {"amount": {"min": 0}}})
result = run(["jan.csv", "feb.xlsx"], config)

print(result.log.rows_in, result.log.rows_out, len(result.fuzzy), len(result.issues))
result.data  # the clean pandas DataFrame
result.issues_table  # one row per validation issue
write_outputs(result, Path("out"), ["xlsx", "html"])
```

## Project layout

```text
sheetfix/
  loader.py     reading CSV/Excel: separator + encoding detection, sheet selection, errors
  cleaner.py    header/value normalisation, number and date parsing, merging, exact dedupe
  dedupe.py     near-duplicate detection
  validate.py   per-column validation rules
  config.py     YAML config: defaults, parsing and validation
  pipeline.py   load -> clean -> dedupe -> validate
  report.py     Excel, CSV, Markdown, HTML and chart output
  cli.py        Typer + Rich command line
streamlit_app.py   web app
Dockerfile         image for the web app and the CLI
scripts/record_demo.py   regenerates docs/demo.gif with Playwright
tests/          pytest suite (95% branch coverage), including the web app via Streamlit AppTest
```

## Development

```bash
pip install -e ".[dev,web]"
pre-commit install          # ruff, ruff-format and mypy on every commit

pytest --cov                # tests + coverage (fails under 85%)
ruff check . && ruff format --check .
mypy
```

CI runs lint, type checks, the test suite on Python 3.10-3.13 (Linux, plus Windows and macOS),
a smoke test of the CLI on the examples, a package build, and a Docker build that checks both
the CLI and the web app's health endpoint inside the container. See [CHANGELOG.md](CHANGELOG.md).

## Limits

- Only the first row of each sheet is used as the header.
- Near-duplicate detection compares text within groups of equal dates/numbers; a typo in an
  amount is not caught.
- Validation reports problems but never changes values.

## Need something similar for your data?

I build small automations, reports and dashboards for teams and students: fixed price, fast delivery.
Contact: italomourasant9@gmail.com

License: [MIT](LICENSE)
