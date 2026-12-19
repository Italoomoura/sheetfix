"""Row-level validation of a cleaned table against :class:`~sheetfix.config.ColumnRule` rules."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from datetime import datetime

import pandas as pd

from .config import ColumnRule

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")


@dataclass(frozen=True)
class Issue:
    """One problem in one cell. ``row`` is the 1-based row number in the clean output."""

    row: int
    column: str
    rule: str
    value: str
    message: str

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


def default_rules(df: pd.DataFrame) -> dict[str, ColumnRule]:
    """Rules applied without any config: columns named like ``email`` must hold e-mails."""
    return {c: ColumnRule(type="email") for c in df.columns if "email" in c or "e_mail" in c}


def _fmt(value: object) -> str:
    if isinstance(value, pd.Timestamp):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def validate(
    df: pd.DataFrame,
    rules: Mapping[str, ColumnRule],
    today: datetime | None = None,
) -> list[Issue]:
    """Check every rule for every row and return the issues found, in row order."""
    now = pd.Timestamp(today or datetime.now())
    df = df.reset_index(drop=True)
    issues: list[Issue] = []

    def add(mask: pd.Series, col: str, rule: str, message: str) -> None:
        for pos in mask[mask.fillna(False).astype(bool)].index:
            value = df.at[pos, col]
            text = "" if pd.isna(value) else _fmt(value)
            issues.append(Issue(int(pos) + 1, col, rule, text, message.replace("{value}", text)))

    for col, rule in rules.items():
        if col not in df.columns:
            if rule.required:
                issues.append(Issue(0, col, "required", "", f"column '{col}' is missing"))
            continue
        series = df[col]
        present = series.notna()

        if rule.required:
            add(~present, col, "required", "value is missing")

        if rule.type == "email":
            ok = series.astype("string").str.match(EMAIL_RE.pattern)
            add(
                present & ~ok.fillna(False).astype(bool),
                col,
                "email",
                "'{value}' is not a valid e-mail",
            )

        numeric = pd.api.types.is_numeric_dtype(series)
        if rule.min is not None and numeric:
            add(series < rule.min, col, "min", f"{{value}} is below the minimum {_fmt(rule.min)}")
        if rule.max is not None and numeric:
            add(series > rule.max, col, "max", f"{{value}} is above the maximum {_fmt(rule.max)}")

        if rule.allowed is not None:
            allowed = {a.lower() for a in rule.allowed}
            ok = series.astype("string").str.lower().isin(allowed)
            add(
                present & ~ok.fillna(False).astype(bool),
                col,
                "allowed",
                f"'{{value}}' is not one of: {', '.join(rule.allowed)}",
            )

        if rule.pattern is not None:
            ok = series.astype("string").str.fullmatch(rule.pattern)
            add(
                present & ~ok.fillna(False).astype(bool),
                col,
                "pattern",
                f"'{{value}}' does not match {rule.pattern}",
            )

        if rule.not_future and pd.api.types.is_datetime64_any_dtype(series):
            add(series > now, col, "not_future", "{value} is in the future")

    return sorted(issues, key=lambda i: (i.row, i.column, i.rule))


def issues_frame(issues: list[Issue]) -> pd.DataFrame:
    columns = ["row", "column", "rule", "value", "message"]
    return pd.DataFrame([i.as_dict() for i in issues], columns=columns)
