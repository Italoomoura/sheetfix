import pandas as pd
import pytest

from sheetfix.cleaner import clean_files, clean_frame, normalise_column, parse_number


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("12,50", 12.5),
        ("1.234,56", 1234.56),
        ("1,234.56", 1234.56),
        ("1,234", 1234.0),
        ("€ 59,90", 59.9),
        ("45", 45.0),
        ("N/A", None),
        ("", None),
        (None, None),
    ],
)
def test_parse_number(raw, expected):
    assert parse_number(raw) == expected


def test_normalise_column():
    assert normalise_column(" Amount (EUR) ") == "amount_eur"
    assert normalise_column("Order Date") == "order_date"


def test_clean_frame_parses_types_and_whitespace():
    df = pd.DataFrame(
        {
            "Order Date": ["03/01/2026", "04/01/2026", None],
            "Name": ["  Anna   Weber ", "Max", None],
            "Amount": ["12,50", "1.000,00", None],
        }
    )
    out = clean_frame(df)
    assert list(out.columns) == ["order_date", "name", "amount"]
    assert len(out) == 2  # fully empty row removed
    assert out["name"].iloc[0] == "Anna Weber"
    assert out["amount"].tolist() == [12.5, 1000.0]
    assert pd.api.types.is_datetime64_any_dtype(out["order_date"])


def test_clean_files_merges_and_removes_duplicates(tmp_path):
    a = tmp_path / "a.csv"
    b = tmp_path / "b.csv"
    a.write_text("Name,Amount\nAnna,10\nAnna,10\nMax,5\n", encoding="utf-8")
    b.write_text("name;amount\nLena;7,5\n", encoding="utf-8")
    df, log = clean_files([a, b])
    assert log.rows_in == 4
    assert log.duplicates_dropped == 1
    assert len(df) == 3
    assert df["amount"].sum() == 22.5
    assert set(df["source_file"]) == {"a.csv", "b.csv"}
