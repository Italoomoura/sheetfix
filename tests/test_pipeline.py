import pandas as pd
import pytest

from sheetfix import config_from_dict, run
from sheetfix.cleaner import clean_frame
from sheetfix.config import Config
from sheetfix.pipeline import DUPLICATE_OF_COLUMN
from sheetfix.report import FORMATS, build_html, write_outputs

CONFIG = {
    "sheets": "all",
    "rename": {"amount_eur": "amount", "e_mail": "email"},
    "columns": {
        "amount": {"type": "number", "min": 0},
        "category": {"allowed": ["Books", "Games", "Music"]},
    },
    "fuzzy": {"enabled": True, "columns": ["order_date", "customer", "amount"]},
}


def test_iso_dates_ignore_dayfirst():
    df = pd.DataFrame({"order_date": ["2026-03-07", "07/03/2026", "2026-03-07 10:30"]})
    out = clean_frame(df)
    assert out["order_date"].dt.strftime("%Y-%m-%d").tolist() == ["2026-03-07"] * 3


def test_us_dates_and_forced_types():
    cfg = config_from_dict(
        {"dayfirst": False, "columns": {"zip": {"type": "text"}, "ref": {"type": "number"}}}
    )
    df = pd.DataFrame({"date": ["03/07/2026"], "zip": ["01234"], "ref": ["abc"]})
    from sheetfix.cleaner import CleanLog

    log = CleanLog()
    out = clean_frame(df, log, cfg)
    assert out["date"].iloc[0] == pd.Timestamp("2026-03-07")
    assert out["zip"].iloc[0] == "01234"  # leading zero kept
    assert pd.isna(out["ref"].iloc[0])
    assert log.unparsed == {"ref": 1}


def test_integers_stay_integers_and_drop_columns():
    cfg = config_from_dict({"drop_columns": ["Secret"]})
    out = clean_frame(
        pd.DataFrame({"qty": ["1", "2", None], "secret": ["x", "y", "z"]}), config=cfg
    )
    assert str(out["qty"].dtype) == "Int64"
    assert "secret" not in out.columns


def test_full_run_flags_near_duplicates(messy_dir):
    result = run(sorted(messy_dir.iterdir()), config_from_dict(CONFIG))
    df, log = result.data, result.log
    assert log.files == ["jan.csv", "q1.xlsx"]
    assert log.sheets == ["jan.csv", "q1.xlsx [Feb]", "q1.xlsx [Mar]"]
    assert log.rows_in == 8
    assert log.empty_rows_dropped == 1
    assert log.duplicates_dropped == 1
    assert list(df.columns[-4:]) == [
        "source_file",
        "source_sheet",
        DUPLICATE_OF_COLUMN,
        "duplicate_similarity",
    ]
    assert [(m.row, m.duplicate_of) for m in result.fuzzy] == [(1, 0)]  # A. Weber -> Anna Weber
    assert df.loc[1, DUPLICATE_OF_COLUMN] == 1
    assert {(i.column, i.rule) for i in result.issues} == {
        ("email", "email"),
        ("category", "allowed"),
        ("amount", "min"),
    }


def test_full_run_can_drop_near_duplicates(messy_dir):
    cfg = config_from_dict({**CONFIG, "fuzzy": {**CONFIG["fuzzy"], "action": "drop"}})
    result = run(sorted(messy_dir.iterdir()), cfg)
    assert result.log.fuzzy_dropped == 1
    assert result.log.rows_out == len(result.data) == 5
    assert DUPLICATE_OF_COLUMN not in result.data.columns
    assert "A. Weber" not in set(result.data["customer"])


def test_outputs(messy_dir, tmp_path):
    result = run(sorted(messy_dir.iterdir()), config_from_dict(CONFIG))
    out = tmp_path / "out"
    written = {p.name for p in write_outputs(result, out)}
    assert written == {
        "clean.xlsx",
        "clean.csv",
        "issues.csv",
        "chart.png",
        "report.md",
        "report.html",
    }

    book = pd.ExcelFile(out / "clean.xlsx")
    assert book.sheet_names == ["clean", "issues", "near_duplicates"]

    md = (out / "report.md").read_text(encoding="utf-8")
    assert "## Near-duplicates" in md and "## Validation issues" in md
    page = (out / "report.html").read_text(encoding="utf-8")
    assert page.startswith("<!DOCTYPE html>")
    assert "data:image/png;base64," in page
    assert "tom(at)example" in page


def test_outputs_subset_and_unknown_format(messy_dir, tmp_path):
    result = run([messy_dir / "jan.csv"], Config())
    written = write_outputs(result, tmp_path, ["csv"])
    assert [p.name for p in written] == ["clean.csv"]
    with pytest.raises(ValueError, match="Unknown output format"):
        write_outputs(result, tmp_path, ["pdf"])
    assert set(FORMATS) == {"xlsx", "csv", "html", "md"}


def test_html_escapes_cell_values(tmp_path):
    path = tmp_path / "x.csv"
    path.write_text("name,amount\n<script>alert(1)</script>,1\n", encoding="utf-8")
    page = build_html(run([path]), None)
    assert "<script>alert" not in page
    assert "&lt;script&gt;" in page
