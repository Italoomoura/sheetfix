"""Reading CSV and Excel files into DataFrames, with clear errors when that fails."""

from __future__ import annotations

import csv
import logging
import zipfile
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import pandas as pd

from .errors import InputError, UnreadableFileError

log = logging.getLogger(__name__)

EXCEL_SUFFIXES = {".xlsx", ".xlsm", ".xls"}
TEXT_SUFFIXES = {".csv", ".tsv", ".txt"}
SUPPORTED_SUFFIXES = EXCEL_SUFFIXES | TEXT_SUFFIXES

# Tried in order. latin-1 accepts any byte sequence, so it is the last resort.
ENCODINGS = ("utf-8-sig", "cp1252", "latin-1")
CSV_SEPARATORS = ",;\t|"


@dataclass
class Sheet:
    """One table read from a file: a CSV file or one sheet of a workbook."""

    file: str
    sheet: str | None
    frame: pd.DataFrame

    @property
    def label(self) -> str:
        return f"{self.file} [{self.sheet}]" if self.sheet else self.file


def collect_inputs(items: Iterable[str | Path]) -> list[Path]:
    """Expand folders into the supported files they contain (sorted, non-recursive)."""
    paths: list[Path] = []
    for item in items:
        p = Path(item)
        if p.is_dir():
            found = sorted(
                f
                for f in p.iterdir()
                if f.suffix.lower() in SUPPORTED_SUFFIXES and not f.name.startswith("~$")
            )
            log.debug("%s: %d supported file(s)", p, len(found))
            paths += found
        elif p.is_file():
            if p.suffix.lower() not in SUPPORTED_SUFFIXES:
                raise InputError(
                    f"Unsupported file type: {p.name} "
                    f"(supported: {', '.join(sorted(SUPPORTED_SUFFIXES))})"
                )
            paths.append(p)
        else:
            raise InputError(f"Not found: {item}")
    if not paths:
        raise InputError("No CSV/Excel files found in the given inputs.")
    return paths


def detect_separator(sample: str) -> str:
    """Pick the CSV separator among , ; tab and |. Falls back to ',' (e.g. one-column files)."""
    try:
        return csv.Sniffer().sniff(sample, delimiters=CSV_SEPARATORS).delimiter
    except csv.Error:
        return ","


def _read_csv_with(path: Path, encoding: str) -> pd.DataFrame:
    with path.open(encoding=encoding, newline="") as handle:
        sample = handle.read(64 * 1024)
    sep = detect_separator(sample)
    log.debug("%s: separator %r, encoding %s", path.name, sep, encoding)
    return pd.read_csv(path, sep=sep, dtype=object, encoding=encoding)


def _read_csv(path: Path) -> pd.DataFrame:
    if path.stat().st_size == 0:
        raise UnreadableFileError(path, "the file is empty")
    last_error: Exception | None = None
    for encoding in ENCODINGS:
        try:
            frame = _read_csv_with(path, encoding)
        except UnicodeDecodeError as exc:
            last_error = exc
            continue
        except pd.errors.EmptyDataError as exc:
            raise UnreadableFileError(path, "the file is empty") from exc
        except (pd.errors.ParserError, csv.Error, ValueError) as exc:
            raise UnreadableFileError(path, f"not a valid CSV file ({exc})") from exc
        if encoding != ENCODINGS[0]:
            log.warning("%s is not UTF-8; read it as %s", path.name, encoding)
        return frame
    raise UnreadableFileError(path, f"unknown text encoding ({last_error})")  # pragma: no cover


def _read_excel(path: Path, sheets: str | list[str]) -> dict[str, pd.DataFrame]:
    engine: Literal["xlrd", "openpyxl"] = "xlrd" if path.suffix.lower() == ".xls" else "openpyxl"
    try:
        with pd.ExcelFile(path, engine=engine) as book:
            names = [str(n) for n in book.sheet_names]
            if sheets == "first":
                wanted = names[:1]
            elif sheets == "all":
                wanted = names
            else:
                missing = [s for s in sheets if s not in names]
                if missing:
                    raise UnreadableFileError(
                        path,
                        f"Worksheet(s) not found: {', '.join(missing)} "
                        f"(available: {', '.join(names)})",
                    )
                wanted = list(sheets)
            return {name: pd.read_excel(book, sheet_name=name, dtype=object) for name in wanted}
    except ImportError as exc:
        raise UnreadableFileError(
            path,
            f"a missing package is needed for this format ({exc}); "
            "for .xls files run: pip install xlrd",
        ) from exc
    except (zipfile.BadZipFile, OSError) as exc:
        raise UnreadableFileError(
            path, "the workbook is damaged or not really an Excel file"
        ) from exc
    except ValueError as exc:  # wrong format, broken content, ...
        raise UnreadableFileError(path, str(exc)) from exc


def load_sheets(path: str | Path, sheets: str | list[str] = "first") -> list[Sheet]:
    """Read a file into one :class:`Sheet` per table it contains."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in EXCEL_SUFFIXES:
        tables = _read_excel(path, sheets)
        multi = sheets != "first"
        return [Sheet(path.name, name if multi else None, frame) for name, frame in tables.items()]
    if suffix in TEXT_SUFFIXES:
        return [Sheet(path.name, None, _read_csv(path))]
    raise UnreadableFileError(path, f"unsupported file type {suffix or '(none)'}")


def load_file(path: str | Path) -> pd.DataFrame:
    """Read a CSV file, or the first sheet of a workbook, as raw text values."""
    return load_sheets(path, "first")[0].frame
