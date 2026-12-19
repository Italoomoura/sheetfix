from datetime import datetime

import pandas as pd

from sheetfix.config import ColumnRule
from sheetfix.validate import default_rules, issues_frame, validate

TODAY = datetime(2026, 6, 1)


def _frame():
    return pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-01-01", "2027-01-01", None]),
            "email": pd.array(["a@b.com", "nope", None], dtype="string"),
            "qty": pd.array([1, -2, 500], dtype="Int64"),
            "category": pd.array(["Books", "toys", "BOOKS"], dtype="string"),
            "code": pd.array(["AB-1", "AB-2", "X"], dtype="string"),
        }
    )


def test_all_rules():
    rules = {
        "date": ColumnRule(required=True, not_future=True),
        "email": ColumnRule(type="email"),
        "qty": ColumnRule(min=1, max=100),
        "category": ColumnRule(allowed=["Books", "Games"]),
        "code": ColumnRule(pattern=r"[A-Z]{2}-\d"),
        "missing_col": ColumnRule(required=True),
        "optional_col": ColumnRule(min=0),
    }
    issues = validate(_frame(), rules, today=TODAY)
    found = {(i.row, i.column, i.rule) for i in issues}
    assert found == {
        (0, "missing_col", "required"),
        (2, "date", "not_future"),
        (2, "email", "email"),
        (2, "qty", "min"),
        (2, "category", "allowed"),
        (3, "date", "required"),
        (3, "qty", "max"),
        (3, "code", "pattern"),
    }
    by_rule = {i.rule: i for i in issues}
    assert by_rule["min"].message == "-2 is below the minimum 1"
    assert by_rule["not_future"].value == "2027-01-01"
    assert issues == sorted(issues, key=lambda i: (i.row, i.column, i.rule))


def test_default_rules_check_email_columns():
    rules = default_rules(_frame())
    assert list(rules) == ["email"]
    assert len(validate(_frame(), rules)) == 1


def test_issues_frame_shape():
    assert list(issues_frame([]).columns) == ["row", "column", "rule", "value", "message"]
    table = issues_frame(validate(_frame(), {"qty": ColumnRule(min=1)}))
    assert table.to_dict("records") == [
        {
            "row": 2,
            "column": "qty",
            "rule": "min",
            "value": "-2",
            "message": "-2 is below the minimum 1",
        }
    ]
