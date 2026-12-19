"""Configuration: defaults, YAML loading and validation.

Everything has a sensible default, so a config file is optional. A file only needs the keys
you want to change. See ``sheetfix init`` for a commented template.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any, Literal, get_args

import yaml

from .errors import ConfigError

ColumnType = Literal["number", "date", "text", "email"]
FuzzyAction = Literal["flag", "drop"]

DEFAULT_NULL_VALUES = ["", "n/a", "na", "null", "none", "-", "--", "?", "#n/a"]


@dataclass
class ColumnRule:
    """Type and validation rules for one column (keys use the *normalised* column name)."""

    type: ColumnType | None = None
    required: bool = False
    min: float | None = None
    max: float | None = None
    allowed: list[str] | None = None
    pattern: str | None = None
    not_future: bool = False


@dataclass
class FuzzyConfig:
    """Near-duplicate detection ("Anna Weber" vs "A. Weber")."""

    enabled: bool = False
    columns: list[str] = field(default_factory=list)  # empty: every column
    threshold: float = 88.0
    action: FuzzyAction = "flag"


@dataclass
class Config:
    """All settings that control a sheetfix run."""

    dayfirst: bool = True
    sheets: Literal["first", "all"] | list[str] = "first"
    null_values: list[str] = field(default_factory=lambda: list(DEFAULT_NULL_VALUES))
    rename: dict[str, str] = field(default_factory=dict)
    drop_columns: list[str] = field(default_factory=list)
    numeric_threshold: float = 0.8
    columns: dict[str, ColumnRule] = field(default_factory=dict)
    fuzzy: FuzzyConfig = field(default_factory=FuzzyConfig)

    @property
    def multi_sheet(self) -> bool:
        return self.sheets != "first"


# --------------------------------------------------------------------------- parsing helpers


def _check_keys(section: str, data: dict[str, Any], allowed: set[str]) -> None:
    unknown = sorted(set(data) - allowed)
    if unknown:
        raise ConfigError(
            f"Unknown key(s) in {section}: {', '.join(unknown)}. "
            f"Allowed: {', '.join(sorted(allowed))}"
        )


def _expect(section: str, value: Any, kind: type | tuple[type, ...], label: str) -> Any:
    if not isinstance(value, kind) or (
        kind in (int, float, (int, float)) and isinstance(value, bool)
    ):
        raise ConfigError(f"{section} must be {label}, got {value!r}")
    return value


def _str_list(section: str, value: Any) -> list[str]:
    _expect(section, value, list, "a list")
    return [str(v) for v in value]


def _parse_rule(name: str, data: Any) -> ColumnRule:
    section = f"columns.{name}"
    _expect(section, data, dict, "a mapping")
    _check_keys(section, data, {f.name for f in fields(ColumnRule)})
    rule = ColumnRule()
    if "type" in data:
        if data["type"] not in get_args(ColumnType):
            raise ConfigError(
                f"{section}.type must be one of {', '.join(get_args(ColumnType))}, "
                f"got {data['type']!r}"
            )
        rule.type = data["type"]
    if "required" in data:
        rule.required = _expect(f"{section}.required", data["required"], bool, "true or false")
    for bound in ("min", "max"):
        if bound in data:
            value = _expect(f"{section}.{bound}", data[bound], (int, float), "a number")
            setattr(rule, bound, float(value))
    if rule.min is not None and rule.max is not None and rule.min > rule.max:
        raise ConfigError(f"{section}: min ({rule.min}) is greater than max ({rule.max})")
    if "allowed" in data:
        rule.allowed = _str_list(f"{section}.allowed", data["allowed"])
    if "pattern" in data:
        pattern = _expect(f"{section}.pattern", data["pattern"], str, "a string")
        try:
            re.compile(pattern)
        except re.error as exc:
            raise ConfigError(f"{section}.pattern is not a valid regex: {exc}") from exc
        rule.pattern = pattern
    if "not_future" in data:
        rule.not_future = _expect(
            f"{section}.not_future", data["not_future"], bool, "true or false"
        )
    return rule


def _parse_fuzzy(data: Any) -> FuzzyConfig:
    _expect("fuzzy", data, dict, "a mapping")
    _check_keys("fuzzy", data, {f.name for f in fields(FuzzyConfig)})
    fuzzy = FuzzyConfig()
    if "enabled" in data:
        fuzzy.enabled = _expect("fuzzy.enabled", data["enabled"], bool, "true or false")
    if "columns" in data:
        fuzzy.columns = _str_list("fuzzy.columns", data["columns"])
    if "threshold" in data:
        value = float(_expect("fuzzy.threshold", data["threshold"], (int, float), "a number"))
        if not 0 < value <= 100:
            raise ConfigError(f"fuzzy.threshold must be between 0 and 100, got {value}")
        fuzzy.threshold = value
    if "action" in data:
        if data["action"] not in get_args(FuzzyAction):
            raise ConfigError(f"fuzzy.action must be 'flag' or 'drop', got {data['action']!r}")
        fuzzy.action = data["action"]
    return fuzzy


def config_from_dict(data: dict[str, Any] | None) -> Config:
    """Build a validated :class:`Config` from a plain mapping (e.g. parsed YAML)."""
    from .cleaner import normalise_column  # local import avoids a cycle

    data = data or {}
    _expect("config", data, dict, "a mapping")
    _check_keys("config", data, {f.name for f in fields(Config)})
    cfg = Config()

    if "dayfirst" in data:
        cfg.dayfirst = _expect("dayfirst", data["dayfirst"], bool, "true or false")
    if "sheets" in data:
        sheets = data["sheets"]
        if sheets in ("first", "all"):
            cfg.sheets = sheets
        elif isinstance(sheets, list) and sheets:
            cfg.sheets = [str(s) for s in sheets]
        else:
            raise ConfigError("sheets must be 'first', 'all' or a non-empty list of sheet names")
    if "null_values" in data:
        cfg.null_values = [v.lower() for v in _str_list("null_values", data["null_values"])]
    if "rename" in data:
        _expect("rename", data["rename"], dict, "a mapping of old_name: new_name")
        cfg.rename = {normalise_column(k): normalise_column(v) for k, v in data["rename"].items()}
    if "drop_columns" in data:
        cfg.drop_columns = [
            normalise_column(c) for c in _str_list("drop_columns", data["drop_columns"])
        ]
    if "numeric_threshold" in data:
        value = float(
            _expect("numeric_threshold", data["numeric_threshold"], (int, float), "a number")
        )
        if not 0 < value <= 1:
            raise ConfigError(f"numeric_threshold must be between 0 and 1, got {value}")
        cfg.numeric_threshold = value
    if "columns" in data:
        _expect("columns", data["columns"], dict, "a mapping of column: rules")
        cfg.columns = {
            normalise_column(name): _parse_rule(name, rule)
            for name, rule in data["columns"].items()
        }
    if "fuzzy" in data:
        cfg.fuzzy = _parse_fuzzy(data["fuzzy"])
        cfg.fuzzy.columns = [normalise_column(c) for c in cfg.fuzzy.columns]
    return cfg


def load_config(path: str | Path | None) -> Config:
    """Read a YAML config file. ``None`` returns the defaults."""
    if path is None:
        return Config()
    path = Path(path)
    if not path.is_file():
        raise ConfigError(f"Config file not found: {path}")
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ConfigError(f"{path} is not valid YAML: {exc}") from exc
    return config_from_dict(data)


CONFIG_TEMPLATE = """\
# sheetfix configuration. Every key is optional: delete what you don't need.
# Column names are matched after normalisation (" Amount (EUR) " -> amount_eur).

# Read dates as day/month/year (European). Set to false for US month/day/year.
dayfirst: true

# Which Excel sheets to read: first, all, or a list of names.
sheets: first

# Rename or drop columns after normalisation.
rename:
  amount_eur: amount
drop_columns: []

# Per-column types and validation rules.
#   type: number | date | text | email   (forces the type instead of guessing)
#   required, min, max, allowed, pattern (regex), not_future (dates)
columns:
  order_date:
    type: date
    required: true
    not_future: true
  amount:
    type: number
    min: 0
  category:
    allowed: [Books, Games, Music]
  qty:
    type: number
    min: 1
    max: 1000

# Near-duplicate detection: rows whose text differs only slightly
# ("Anna Weber" vs "A. Weber", "Max Braun" vs "Max Brown").
fuzzy:
  enabled: true
  columns: [order_date, customer, amount]  # empty = all columns
  threshold: 88                            # 0-100, higher = stricter
  action: flag                             # flag adds a column, drop removes the row
"""
