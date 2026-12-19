# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [0.3.0] - 2026-12-19

### Added
- Web app (`streamlit_app.py`): upload files or try the examples, change settings and YAML
  rules in the sidebar, see the clean table with problem rows highlighted, before/after per
  input table, near-duplicates, issues and a summary, and download every output or a `.zip`.
- `web` extra (`pip install ".[web]"`); `requirements.txt` now installs it for Streamlit
  Community Cloud.
- Dockerfile (non-root, health check) running the web app by default and the CLI on demand.
- CI job that builds the image and checks the CLI and the web app inside it.
- Web app tests with Streamlit's `AppTest`.
- `scripts/record_demo.py` and `docs/demo.gif` for the README.
- Live demo on Streamlit Community Cloud: https://sheetfix-demo.streamlit.app

## [0.2.0] - 2026-12-19

### Added
- Installable package (`pyproject.toml`) with a `sheetfix` console command.
- `sheetfix init` writes a commented `sheetfix.yaml` config template.
- YAML configuration: renaming and dropping columns, forced column types, custom null values,
  day-first or month-first dates, and Excel sheet selection. Unknown keys and bad values are
  rejected with a clear message.
- Reading every sheet of a workbook (`--sheets all` or a list in the config), with a
  `source_sheet` column.
- Near-duplicate detection (`--fuzzy`), tolerant of initials, word order and typos
  ("Anna Weber" vs "A. Weber", "Tom Klein" vs "Tom Kline"). Rows are flagged with
  `possible_duplicate_of`, or removed with `--drop-fuzzy`.
- Validation rules per column: `required`, `min`, `max`, `allowed`, `pattern`, `not_future`
  and `email`. Columns named like `email` are checked by default. Results go to `issues.csv`,
  the reports, and an `issues` sheet in the workbook.
- Self-contained HTML report with summary cards, column overview, chart, issues and a preview.
- Styled Excel output: bold header, frozen first row, filters, fitted column widths.
- Rich terminal output: progress bar, summary table, first issues.
- `--strict` exits with code 3 when validation issues are found (useful in pipelines);
  `--format`, `--us-dates`, `--threshold`, `-v/-vv` and `--quiet` options.
- Clear errors for missing paths, empty or damaged files, unknown sheets and bad configs;
  automatic fallback to cp1252 / latin-1 for CSV files that are not UTF-8.
- Accounting-style negatives `(12,50)` and `R$` / `BRL` amounts are parsed.
- CI on GitHub Actions (Linux on Python 3.10-3.13, plus Windows and macOS), ruff, mypy,
  coverage threshold, package build check and pre-commit hooks.

### Changed
- ISO dates (`2026-03-07`) are always read as year-month-day, whatever `dayfirst` says.
  Before, `2026-03-07` could be read as 3 July.
- Columns that only hold whole numbers are stored as integers (`3`, not `3.0`).
- CSV separator detection only considers `,` `;` tab and `|`, and one-column files work.
- `source_file` (and `source_sheet`) are now the last columns of the output.

## [0.1.0]

### Added
- First version: clean, merge and summarise CSV and Excel files into `clean.xlsx`,
  `clean.csv`, `report.md` and `chart.png`.
