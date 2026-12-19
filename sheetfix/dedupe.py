"""Near-duplicate detection.

Two rows are near duplicates when every *non-text* compared column is equal (dates, numbers)
and every *text* column is similar enough, e.g. ``Anna Weber`` vs ``A. Weber`` or
``Tom Klein`` vs ``Tom Kline``.

Rows are first grouped ("blocked") by the exact non-text values, so only rows that could match
are compared. Within a block the cost is quadratic, which is fine for the typical exported
spreadsheet (thousands of rows), not for millions.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

import pandas as pd
from rapidfuzz import fuzz

from .cleaner import SOURCE_COLUMNS

_TOKEN_RE = re.compile(r"[^\w]+")


@dataclass(frozen=True)
class FuzzyMatch:
    """``row`` looks like a duplicate of ``duplicate_of`` (both 0-based positions)."""

    row: int
    duplicate_of: int
    score: float


def _tokens(value: object) -> list[str]:
    return [t for t in _TOKEN_RE.split(str(value).lower()) if t]


def _expand_initials(a: list[str], b: list[str]) -> list[str]:
    """Replace single-letter tokens in ``a`` by the token of ``b`` they abbreviate."""
    out = []
    for token in a:
        if len(token) == 1:
            full = next((t for t in b if len(t) > 1 and t[0] == token), None)
            out.append(full or token)
        else:
            out.append(token)
    return out


def similarity(left: object, right: object) -> float:
    """0-100 similarity of two text values, tolerant of initials, word order and case."""
    a, b = _tokens(left), _tokens(right)
    if not a and not b:
        return 100.0
    a, b = _expand_initials(a, b), _expand_initials(b, a)
    return float(fuzz.token_sort_ratio(" ".join(a), " ".join(b)))


def _key_part(value: object) -> str:
    """Exact-match key for a non-text cell; missing values compare equal to each other."""
    return "" if pd.isna(value) else str(value)


def _is_text(series: pd.Series) -> bool:
    return not (
        pd.api.types.is_numeric_dtype(series)
        or pd.api.types.is_datetime64_any_dtype(series)
        or pd.api.types.is_bool_dtype(series)
    )


def find_fuzzy_duplicates(
    df: pd.DataFrame, columns: Sequence[str] = (), threshold: float = 88.0
) -> list[FuzzyMatch]:
    """Return rows that nearly duplicate an earlier row.

    ``columns`` limits the comparison (default: every column except the source columns).
    A row is matched to the *first* earlier row it resembles, and rows that are already
    duplicates are not used as originals, so chains do not form.
    """
    if df.empty:
        return []
    cols = [c for c in (columns or df.columns) if c in df.columns and c not in SOURCE_COLUMNS]
    text_cols = [c for c in cols if _is_text(df[c])]
    exact_cols = [c for c in cols if c not in text_cols]
    if not text_cols:
        return []  # nothing fuzzy to compare; exact duplicates are already removed

    frame = df.reset_index(drop=True)
    if exact_cols:
        keys = frame[exact_cols].apply(lambda col: col.map(_key_part)).agg("\x1f".join, axis=1)
        blocks = list(frame.groupby(keys, sort=False).indices.values())
    else:
        blocks = [list(range(len(frame)))]

    texts = {c: frame[c].fillna("").astype(str).tolist() for c in text_cols}
    matches: list[FuzzyMatch] = []
    for block in blocks:
        originals: list[int] = []
        for row in sorted(block):
            best: FuzzyMatch | None = None
            for orig in originals:
                score = min(similarity(texts[c][orig], texts[c][row]) for c in text_cols)
                if score >= threshold and (best is None or score > best.score):
                    best = FuzzyMatch(int(row), int(orig), round(score, 1))
            if best is None:
                originals.append(row)
            else:
                matches.append(best)
    return sorted(matches, key=lambda m: m.row)
