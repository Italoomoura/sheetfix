import pandas as pd
import pytest

from sheetfix.dedupe import find_fuzzy_duplicates, similarity


@pytest.mark.parametrize(
    "a, b, low, high",
    [
        ("Anna Weber", "A. Weber", 100, 100),  # initial expanded
        ("anna weber", "WEBER, Anna", 100, 100),  # order and case
        ("Tom Klein", "Tom Kline", 85, 95),  # typo
        ("Anna Weber", "Lena Weber", 0, 85),  # different person
        ("Books", "Games", 0, 40),
        ("", "", 100, 100),
    ],
)
def test_similarity(a, b, low, high):
    assert low <= similarity(a, b) <= high


def _frame():
    return pd.DataFrame(
        {
            "date": pd.to_datetime(
                ["2026-01-03", "2026-01-03", "2026-01-04", "2026-01-03", "2026-01-03"]
            ),
            "customer": pd.array(
                ["Anna Weber", "A. Weber", "A. Weber", "Lena Weber", "Anna  Weber"], dtype="string"
            ),
            "amount": [12.5, 12.5, 12.5, 12.5, 12.5],
            "source_file": ["a.csv", "b.csv", "b.csv", "b.csv", "c.csv"],
        }
    )


def test_finds_near_duplicates_within_exact_blocks():
    matches = find_fuzzy_duplicates(_frame(), threshold=88)
    # row 2 has another date and row 3 another person; row 4 matches row 0 (not the duplicate row 1)
    assert [(m.row, m.duplicate_of) for m in matches] == [(1, 0), (4, 0)]
    assert all(m.score == 100 for m in matches)


def test_columns_limit_the_comparison():
    # ignoring the date, row 2 is also a near duplicate of row 0
    matches = find_fuzzy_duplicates(_frame(), columns=["customer", "amount"], threshold=88)
    assert [m.row for m in matches] == [1, 2, 4]


def test_threshold_and_edge_cases():
    df = pd.DataFrame({"name": pd.array(["Tom Klein", "Tom Kline"], dtype="string")})
    assert find_fuzzy_duplicates(df, threshold=95) == []
    assert len(find_fuzzy_duplicates(df, threshold=85)) == 1
    assert find_fuzzy_duplicates(pd.DataFrame()) == []
    assert find_fuzzy_duplicates(pd.DataFrame({"n": [1.0, 1.0]})) == []  # no text columns
