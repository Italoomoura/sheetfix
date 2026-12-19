"""Core cleaning logic: normalise headers and values, infer types, merge tables."""

from __future__ import annotations

import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import pandas as pd

from .config import Config
from .loader import Sheet, load_sheets

log = logging.getLogger(__name__)

CURRENCY_RE = re.compile(r"[€$£R\s]|EUR|USD|GBP|BRL", re.IGNORECASE)
THOUSANDS_COMMA_RE = re.compile(r"^-?\d{1,3}(,\d{3})+$")
NUMBER_RE = re.compile(r"^-?\d+(\.\d+)?$")
WHITESPACE_RE = re.compile(r"\s+")
ISO_DATE_RE = re.compile(r"^\d{4}-\d{1,2}-\d{1,2}([ T]\d{1,2}:\d{2}(:\d{2})?)?$")

#: Columns sheetfix adds itself; they never take part in deduplication or validation.
SOURCE_COLUMNS = ("source_file", "source_sheet")


@dataclass
class CleanLog:
    """What the cleaner read and changed, used by the report and the CLI summary."""

    rows_in: int = 0
    rows_out: int = 0
    empty_rows_dropped: int = 0
    duplicates_dropped: int = 0
    fuzzy_dropped: int = 0
    numeric_columns: list[str] = field(default_factory=list)
    date_columns: list[str] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    sheets: list[str] = field(default_factory=list)
    unparsed: dict[str, int] = field(default_factory=dict)

    def add_unparsed(self, column: str, count: int) -> None:
        if count:
            self.unparsed[column] = self.unparsed.get(column, 0) + count


def normalise_column(name: object) -> str:
    """' Order Date ' -> 'order_date'."""
    text = re.sub(r"[^0-9a-zA-Z]+", "_", str(name).strip().lower())
    return text.strip("_") or "column"


def parse_number(value: object) -> float | None:
    """Parse '1.234,56', '1,234.56', '€ 12,5', 'R$ 7' or '7' into a float, else None."""
    if value is None or value is pd.NA or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = CURRENCY_RE.sub("", str(value))
    negative = text.startswith("(") and text.endswith(")")  # accounting style: (12,50)
    text = text.strip("()")
    if not text:
        return None
    if "," in text and "." in text:
        # the separator that appears last is the decimal one
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", "") if THOUSANDS_COMMA_RE.match(text) else text.replace(",", ".")
    if not NUMBER_RE.match(text):
        return None
    number = float(text)
    return -number if negative else number


def _tidy_text(series: pd.Series, null_values: set[str]) -> pd.Series:
    def tidy(value: object) -> object:
        if not isinstance(value, str):
            return value
        text = WHITESPACE_RE.sub(" ", value).strip()
        return pd.NA if text.lower() in null_values else text

    return series.map(tidy).astype(object)


def _share_parsed(series: pd.Series) -> float:
    values = series.dropna()
    if values.empty:
        return 0.0
    return float(values.map(parse_number).notna().mean())


def _to_dates(series: pd.Series, dayfirst: bool) -> pd.Series:
    """Parse dates. ISO values (2026-03-07) are always year-month-day, whatever ``dayfirst`` says."""
    if pd.api.types.is_datetime64_any_dtype(series):
        return series
    result = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    is_ts = series.map(lambda v: isinstance(v, (pd.Timestamp, datetime)))
    text = series.where(~is_ts).astype("string")
    iso = text.str.match(ISO_DATE_RE.pattern).fillna(False).astype(bool)
    if is_ts.any():
        result[is_ts] = pd.to_datetime(series[is_ts])
    if iso.any():
        result[iso] = pd.to_datetime(text[iso], errors="coerce", format="ISO8601")
    rest = ~is_ts & ~iso & series.notna()
    if rest.any():
        result[rest] = pd.to_datetime(
            text[rest], errors="coerce", dayfirst=dayfirst, format="mixed"
        )
    return result


def clean_frame(
    df: pd.DataFrame, log: CleanLog | None = None, config: Config | None = None
) -> pd.DataFrame:
    """Clean one table: tidy headers and text, parse numbers and dates, drop junk rows."""
    log = log if log is not None else CleanLog()
    config = config or Config()
    df = df.copy()

    df.columns = [normalise_column(c) for c in df.columns]
    df = df.rename(columns=config.rename)
    # merge columns that end up with the same name (keep the first non-null value)
    if df.columns.duplicated().any():
        df = df.T.groupby(level=0, sort=False).first().T
    df = df.drop(columns=[c for c in config.drop_columns if c in df.columns])

    null_values = {v.lower() for v in config.null_values}
    for col in df.columns:
        df[col] = _tidy_text(df[col], null_values)

    before = len(df)
    df = df.dropna(how="all")
    log.empty_rows_dropped += before - len(df)

    for col in df.columns:
        rule = config.columns.get(col)
        forced = rule.type if rule else None
        present = df[col].notna()

        if forced == "date" or (forced is None and "date" in col):
            parsed = _to_dates(df[col], config.dayfirst)
            if forced == "date" or parsed[present].notna().mean() >= config.numeric_threshold:
                log.add_unparsed(col, int((present & parsed.isna()).sum()))
                df[col] = parsed
                log.date_columns.append(col)
                continue

        if forced == "number" or (
            forced is None and _share_parsed(df[col]) >= config.numeric_threshold
        ):
            numbers = df[col].map(parse_number).astype("float64")
            log.add_unparsed(col, int((present & numbers.isna()).sum()))
            whole = numbers.dropna()
            if not whole.empty and (whole % 1 == 0).all() and whole.abs().max() < 2**53:
                df[col] = numbers.astype("Int64")  # keep 3 as 3, not 3.0
            else:
                df[col] = numbers
            log.numeric_columns.append(col)
            continue

        df[col] = df[col].astype("string")

    return df.reset_index(drop=True)


def clean_sheets(
    sheets: Sequence[Sheet], config: Config | None = None
) -> tuple[pd.DataFrame, CleanLog]:
    """Clean already-loaded tables and stack them, removing exact duplicates."""
    config = config or Config()
    log = CleanLog()
    frames = []
    for sheet in sheets:
        log.rows_in += len(sheet.frame)
        frame = clean_frame(sheet.frame, log, config)
        frame["source_file"] = sheet.file
        if config.multi_sheet:
            frame["source_sheet"] = sheet.sheet or ""
        frames.append(frame)
        if sheet.file not in log.files:
            log.files.append(sheet.file)
        log.sheets.append(sheet.label)
        logging.getLogger(__name__).debug("%s: %d rows after cleaning", sheet.label, len(frame))

    if not frames:
        return pd.DataFrame(), log

    merged = pd.concat(frames, ignore_index=True, sort=False)
    data_cols = [c for c in merged.columns if c not in SOURCE_COLUMNS]
    merged = merged[data_cols + [c for c in SOURCE_COLUMNS if c in merged.columns]]
    for col in merged.columns:  # a column absent from one file turns into object on concat
        if merged[col].dtype == object and merged[col].dropna().map(type).eq(str).all():
            merged[col] = merged[col].astype("string")
    before = len(merged)
    merged = merged.drop_duplicates(subset=data_cols)
    log.duplicates_dropped = before - len(merged)
    log.numeric_columns = sorted(set(log.numeric_columns))
    log.date_columns = sorted(set(log.date_columns))
    log.rows_out = len(merged)
    return merged.reset_index(drop=True), log


def clean_files(
    paths: Sequence[str | Path], config: Config | None = None
) -> tuple[pd.DataFrame, CleanLog]:
    """Load, clean and stack several files into one table with a ``source_file`` column."""
    config = config or Config()
    sheets: list[Sheet] = []
    for path in paths:
        sheets += load_sheets(path, config.sheets)
    return clean_sheets(sheets, config)
