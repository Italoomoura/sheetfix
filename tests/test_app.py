"""Tests for the Streamlit demo (skipped when streamlit is not installed)."""

import io
import zipfile
from pathlib import Path

import pytest

pytest.importorskip("streamlit")

from streamlit.testing.v1 import AppTest

import streamlit_app as app
from sheetfix.errors import ConfigError

ROOT = Path(__file__).parent.parent
APP = str(ROOT / "streamlit_app.py")
EXAMPLES = tuple((p.name, p.read_bytes()) for p in sorted((ROOT / "examples" / "messy").iterdir()))


def _start() -> AppTest:
    return AppTest.from_file(APP, default_timeout=60).run()


def _button(at: AppTest, label: str):
    return next(b for b in at.button if label in b.label)


def test_parse_rules():
    assert app.parse_rules("   ").fuzzy.enabled is False
    assert app.parse_rules("dayfirst: false").dayfirst is False
    with pytest.raises(ConfigError, match="not valid YAML"):
        app.parse_rules("columns: [oops")
    with pytest.raises(ConfigError, match="Unknown key"):
        app.parse_rules("colour: red")


def test_process_examples_and_zip():
    rules = (ROOT / "examples" / "sheetfix.yaml").read_text(encoding="utf-8")
    output = app.process(EXAMPLES, rules, app.Overrides(sheets="all"))
    assert output.result.log.rows_out == 13
    assert len(output.result.fuzzy) == 2
    assert len(output.result.issues) == 4
    assert set(output.raw) == {
        "sales_january.csv",
        "sales_q1.xlsx [February]",
        "sales_q1.xlsx [March]",
    }
    assert output.chart and output.chart.startswith(b"\x89PNG")
    names = zipfile.ZipFile(io.BytesIO(app.zip_outputs(output.files))).namelist()
    assert {"clean.xlsx", "report.html", "issues.csv"} <= set(names)
    assert len(app.source_rows(output.result, "sales_q1.xlsx [March]")) == 3


def test_overrides_win_over_rules():
    output = app.process(EXAMPLES, "fuzzy: {enabled: true}", app.Overrides(fuzzy=False))
    assert output.result.fuzzy == []
    dropped = app.process(EXAMPLES, "", app.Overrides(sheets="all", action="drop"))
    assert dropped.result.log.fuzzy_dropped == len(dropped.result.fuzzy) > 0


def test_uploaded_names_cannot_escape_the_temp_folder():
    output = app.process((("../../evil.csv", b"a,b\n1,2\n"),), "", app.Overrides())
    assert output.result.log.files == ["evil.csv"]


def test_landing_page():
    at = _start()
    assert not at.exception
    assert any("example files" in b.label for b in at.button)
    assert not at.metric


def test_example_run_shows_results():
    at = _start()
    _button(at, "example files").click().run()
    assert not at.exception
    metrics = {m.label: m.value for m in at.metric}
    assert metrics["Rows read"] == "17"
    assert metrics["Rows kept"] == "13"
    assert metrics["Validation issues"] == "4"
    assert metrics["Near-duplicates"] == "2"
    assert [t.label for t in at.tabs][:4] == [
        "Clean data",
        "Before / after",
        "Near-duplicates (2)",
        "Issues (4)",
    ]

    _button(at, "Start over").click().run()
    assert not at.metric


def test_bad_rules_show_an_error():
    at = _start()
    _button(at, "example files").click().run()
    at.text_area(key="rules").input("fuzzy: {threshold: 500}").run()
    assert not at.exception
    assert "between 0 and 100" in at.error[0].value
