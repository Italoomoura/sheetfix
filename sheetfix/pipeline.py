"""The full run: load -> clean -> merge -> near-duplicates -> validate -> write outputs."""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .cleaner import SOURCE_COLUMNS, CleanLog, clean_sheets
from .config import Config
from .dedupe import FuzzyMatch, find_fuzzy_duplicates
from .loader import Sheet, load_sheets
from .validate import Issue, default_rules, issues_frame, validate

log = logging.getLogger(__name__)

DUPLICATE_OF_COLUMN = "possible_duplicate_of"
SIMILARITY_COLUMN = "duplicate_similarity"


@dataclass
class Result:
    """Everything a run produced."""

    data: pd.DataFrame
    log: CleanLog
    config: Config
    issues: list[Issue] = field(default_factory=list)
    fuzzy: list[FuzzyMatch] = field(default_factory=list)
    fuzzy_pairs: pd.DataFrame = field(default_factory=pd.DataFrame)

    @property
    def issues_table(self) -> pd.DataFrame:
        return issues_frame(self.issues)


def _describe(row: pd.Series, columns: Sequence[str]) -> str:
    parts = []
    for c in columns:
        value = row[c]
        if pd.isna(value):
            continue
        parts.append(value.strftime("%Y-%m-%d") if isinstance(value, pd.Timestamp) else str(value))
    return " | ".join(parts)


def _apply_fuzzy(
    df: pd.DataFrame, config: Config, clean_log: CleanLog
) -> tuple[pd.DataFrame, list[FuzzyMatch], pd.DataFrame]:
    fuzzy = config.fuzzy
    matches = find_fuzzy_duplicates(df, fuzzy.columns, fuzzy.threshold)
    shown = [
        c for c in (fuzzy.columns or df.columns) if c in df.columns and c not in SOURCE_COLUMNS
    ]
    pairs = pd.DataFrame(
        [
            {
                "row": m.row + 1,
                "duplicate_of": m.duplicate_of + 1,
                "similarity": m.score,
                "row_values": _describe(df.iloc[m.row], shown),
                "original_values": _describe(df.iloc[m.duplicate_of], shown),
            }
            for m in matches
        ],
        columns=["row", "duplicate_of", "similarity", "row_values", "original_values"],
    )
    log.info("Near-duplicate rows found: %d", len(matches))

    if fuzzy.action == "drop":
        df = df.drop(index=[m.row for m in matches]).reset_index(drop=True)
        clean_log.fuzzy_dropped = len(matches)
        clean_log.rows_out = len(df)
    else:
        df = df.copy()
        df[DUPLICATE_OF_COLUMN] = pd.array([pd.NA] * len(df), dtype="Int64")
        df[SIMILARITY_COLUMN] = pd.array([pd.NA] * len(df), dtype="Float64")
        for m in matches:
            df.loc[m.row, DUPLICATE_OF_COLUMN] = m.duplicate_of + 1
            df.loc[m.row, SIMILARITY_COLUMN] = m.score
    return df, matches, pairs


def run_sheets(sheets: Sequence[Sheet], config: Config | None = None) -> Result:
    """Run the whole pipeline on tables that are already loaded."""
    config = config or Config()
    df, clean_log = clean_sheets(sheets, config)
    result = Result(df, clean_log, config)

    if config.fuzzy.enabled and not df.empty:
        result.data, result.fuzzy, result.fuzzy_pairs = _apply_fuzzy(df, config, clean_log)

    rules = {**default_rules(result.data), **config.columns}
    result.issues = validate(result.data, rules)
    log.info("Validation issues: %d", len(result.issues))
    return result


def run(
    paths: Sequence[str | Path],
    config: Config | None = None,
    on_file: Callable[[Path], None] | None = None,
) -> Result:
    """Load the files and run the whole pipeline. ``on_file`` is called after each file."""
    config = config or Config()
    sheets: list[Sheet] = []
    for path in paths:
        loaded = load_sheets(path, config.sheets)
        log.debug(
            "Loaded %s: %s", path, ", ".join(f"{s.label} ({len(s.frame)} rows)" for s in loaded)
        )
        sheets += loaded
        if on_file:
            on_file(Path(path))
    return run_sheets(sheets, config)
