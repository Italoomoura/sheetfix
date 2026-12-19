"""sheetfix web demo.

Upload messy CSV/Excel files (or use the examples), tune the rules, and see the clean table,
near-duplicates and validation issues side by side. Run locally with:

    streamlit run streamlit_app.py
"""

from __future__ import annotations

import io
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st
import yaml

from sheetfix import __version__, config_from_dict, run
from sheetfix.config import CONFIG_TEMPLATE, Config
from sheetfix.errors import ConfigError, SheetFixError
from sheetfix.loader import SUPPORTED_SUFFIXES, load_sheets
from sheetfix.pipeline import DUPLICATE_OF_COLUMN, SIMILARITY_COLUMN, Result
from sheetfix.report import missing_values, numeric_summary, render_chart, write_outputs

ROOT = Path(__file__).parent
EXAMPLE_DIR = ROOT / "examples" / "messy"
EXAMPLE_CONFIG = ROOT / "examples" / "sheetfix.yaml"
REPO_URL = "https://github.com/Italoomoura/sheetfix"
MAX_STYLED_ROWS = 5_000
ISSUE_COLOR = "background-color: rgba(214, 83, 40, 0.16)"
DUPLICATE_COLOR = "background-color: rgba(233, 176, 32, 0.22)"


@dataclass
class Overrides:
    """Settings controlled by the sidebar widgets; they win over the YAML rules."""

    sheets: str = "first"
    dayfirst: bool = True
    fuzzy: bool = True
    threshold: float = 88.0
    action: str = "flag"

    def apply(self, config: Config) -> Config:
        config.sheets = self.sheets  # type: ignore[assignment]
        config.dayfirst = self.dayfirst
        config.fuzzy.enabled = self.fuzzy
        config.fuzzy.threshold = self.threshold
        config.fuzzy.action = self.action  # type: ignore[assignment]
        return config


@dataclass
class Output:
    """Everything the page shows, computed once per input and cached."""

    result: Result
    raw: dict[str, pd.DataFrame]
    files: dict[str, bytes]
    chart: bytes | None


# --------------------------------------------------------------------------- logic


def parse_rules(text: str) -> Config:
    """YAML text -> Config. Empty text means defaults. Raises ConfigError on any problem."""
    if not text.strip():
        return Config()
    try:
        data = yaml.safe_load(text)
    except yaml.YAMLError as exc:
        raise ConfigError(f"The rules are not valid YAML: {exc}") from exc
    return config_from_dict(data)


def process(files: tuple[tuple[str, bytes], ...], rules: str, overrides: Overrides) -> Output:
    """Run sheetfix on in-memory files and collect every output as bytes."""
    config = overrides.apply(parse_rules(rules))
    with tempfile.TemporaryDirectory(prefix="sheetfix-") as tmp:
        folder = Path(tmp)
        paths = []
        for name, data in files:
            path = folder / Path(name).name  # never trust a client path
            path.write_bytes(data)
            paths.append(path)

        raw = {sheet.label: sheet.frame for p in paths for sheet in load_sheets(p, config.sheets)}
        result = run(paths, config)
        out = folder / "out"
        written = write_outputs(result, out)
        outputs = {p.name: p.read_bytes() for p in written}

    chart = render_chart(result.data, result.log)
    return Output(result, raw, outputs, chart[1] if chart else None)


@st.cache_data(show_spinner="Cleaning your files…", max_entries=8, ttl=600)
def cached_process(
    files: tuple[tuple[str, bytes], ...], rules: str, overrides: Overrides
) -> Output:
    return process(files, rules, overrides)


def zip_outputs(files: dict[str, bytes]) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in files.items():
            archive.writestr(name, data)
    return buffer.getvalue()


def highlight(result: Result) -> pd.io.formats.style.Styler | pd.DataFrame:
    """Colour rows with validation issues and rows flagged as near-duplicates."""
    df = result.data
    if len(df) > MAX_STYLED_ROWS:
        return df
    issue_rows = {i.row - 1 for i in result.issues if i.row > 0}
    dup_rows = (
        set(df.index[df[DUPLICATE_OF_COLUMN].notna()]) if DUPLICATE_OF_COLUMN in df else set()
    )

    def colour(row: pd.Series) -> list[str]:
        style = (
            ISSUE_COLOR
            if row.name in issue_rows
            else DUPLICATE_COLOR
            if row.name in dup_rows
            else ""
        )
        return [style] * len(row)

    # blank instead of "None" for missing text; only for display
    text_cols = [c for c in df.columns if pd.api.types.is_string_dtype(df[c])]
    shown = df.astype(dict.fromkeys(text_cols, object)).fillna(dict.fromkeys(text_cols, ""))
    styler = shown.style.apply(colour, axis=1).format(precision=2, na_rep="", thousands=",")
    for col in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[col]):
            styler = styler.format("{:%Y-%m-%d}", subset=[col], na_rep="")
        elif pd.api.types.is_integer_dtype(df[col]):
            styler = styler.format("{:d}", subset=[col], na_rep="")
    return styler


def date_config(df: pd.DataFrame) -> dict[str, Any]:
    """Show datetime columns as plain dates."""
    return {
        str(c): st.column_config.DateColumn(format="YYYY-MM-DD")
        for c in df.columns
        if pd.api.types.is_datetime64_any_dtype(df[c])
    }


def clean_column_config() -> dict[str, Any]:
    return {
        DUPLICATE_OF_COLUMN: st.column_config.NumberColumn("duplicate of row"),
        SIMILARITY_COLUMN: st.column_config.ProgressColumn(
            "similarity", min_value=0, max_value=100, format="%.0f"
        ),
    }


def source_rows(result: Result, label: str) -> pd.DataFrame:
    """Rows of the clean table that came from one input table (by its label)."""
    df = result.data
    file, _, sheet = label.partition(" [")
    mask = df["source_file"] == file
    if sheet and "source_sheet" in df:
        mask &= df["source_sheet"] == sheet.rstrip("]")
    return df[mask]


# --------------------------------------------------------------------------- page


def load_examples() -> None:
    st.session_state.files = tuple(
        (p.name, p.read_bytes())
        for p in sorted(EXAMPLE_DIR.iterdir())
        if p.suffix.lower() in SUPPORTED_SUFFIXES
    )
    st.session_state.rules = EXAMPLE_CONFIG.read_text(encoding="utf-8")
    st.session_state.sheets = "all"
    st.session_state.fuzzy = True
    st.session_state.source = "examples"


def clear_files() -> None:
    for key in ("files", "source"):
        st.session_state.pop(key, None)
    st.session_state.uploader_key = st.session_state.get("uploader_key", 0) + 1


DEFAULTS = {
    "sheets": "first",
    "dayfirst": True,
    "fuzzy": True,
    "threshold": 88,
    "action": "flag",
    "rules": "",
}


def init_state() -> None:
    for key, value in DEFAULTS.items():
        st.session_state.setdefault(key, value)


def sidebar() -> Overrides:
    with st.sidebar:
        st.header("Settings")
        sheets = st.segmented_control(
            "Excel sheets",
            ["first", "all"],
            key="sheets",
            required=True,
            help="Read only the first sheet of each workbook, or all of them.",
        )
        dayfirst = st.toggle(
            "Dates are day/month/year",
            key="dayfirst",
            help="Turn off for US dates (month/day/year). ISO dates (2026-03-07) always work.",
        )
        st.divider()
        fuzzy = st.toggle(
            "Find near-duplicates",
            key="fuzzy",
            help='Rows that differ only slightly, like "Anna Weber" and "A. Weber".',
        )
        threshold = st.slider(
            "Similarity threshold",
            60,
            100,
            key="threshold",
            disabled=not fuzzy,
            help="Higher is stricter. 88 catches initials and small typos.",
        )
        action = st.segmented_control(
            "Near-duplicates",
            ["flag", "drop"],
            key="action",
            required=True,
            disabled=not fuzzy,
            help="Flag them with a column, or remove them.",
        )
        st.divider()
        st.text_area(
            "Rules (YAML)",
            key="rules",
            height=260,
            placeholder="Optional. Leave empty for defaults, or paste rules like the template below.",
            help="Rename and drop columns, force types and validate values. "
            "The controls above override the same keys here.",
        )
        with st.expander("Rules template"):
            st.code(CONFIG_TEMPLATE, language="yaml")
        st.caption(f"sheetfix {__version__} · [source code]({REPO_URL})")
    return Overrides(str(sheets), bool(dayfirst), bool(fuzzy), float(threshold), str(action))


def landing() -> None:
    st.markdown(
        "Upload the CSV and Excel exports you need to combine. sheetfix fixes headers, numbers "
        "and dates, removes duplicates, finds near-duplicates and checks your rules, then gives "
        "you a clean workbook and a report."
    )
    left, right = st.columns([3, 2], gap="large")
    with left:
        uploaded = st.file_uploader(
            "CSV or Excel files",
            type=[s.lstrip(".") for s in sorted(SUPPORTED_SUFFIXES)],
            accept_multiple_files=True,
            key=f"uploader_{st.session_state.get('uploader_key', 0)}",
        )
        if uploaded:
            st.session_state.files = tuple((f.name, f.getvalue()) for f in uploaded)
            st.session_state.source = "upload"
            st.rerun()
    with right:
        st.markdown("**No files at hand?**")
        st.button("Try it with example files", type="primary", icon="✨", on_click=load_examples)
        st.caption(
            "Two messy sales exports: semicolons, `€ 59,90` next to `1,299.00`, `N/A`, empty lines, "
            'duplicates, "A. Weber", an invalid e-mail and a date in the future.'
        )
    st.info(
        "Uploaded files are written to a temporary folder that is deleted as soon as they are "
        "processed. Results stay in memory for at most 10 minutes so the page stays fast.",
        icon="🔒",
    )


def results(output: Output) -> None:
    result, log = output.result, output.result.log
    verb = "removed" if result.config.fuzzy.action == "drop" else "flagged"
    metrics = [
        ("Rows read", log.rows_in, None),
        ("Rows kept", log.rows_out, None),
        ("Validation issues", len(result.issues), "Problems found by your rules"),
        ("Exact duplicates", log.duplicates_dropped, "Removed"),
        ("Empty rows", log.empty_rows_dropped, "Removed"),
        (
            "Near-duplicates",
            len(result.fuzzy) if result.config.fuzzy.enabled else "off",
            f"Rows {verb} because they differ only slightly from an earlier row",
        ),
    ]
    for row in (metrics[:3], metrics[3:]):
        for col, (label, value, help_text) in zip(st.columns(3), row, strict=True):
            col.metric(label, value, border=True, help=help_text)

    tabs = st.tabs(
        [
            "Clean data",
            "Before / after",
            f"Near-duplicates ({len(result.fuzzy)})",
            f"Issues ({len(result.issues)})",
            "Summary",
            "Download",
        ]
    )

    with tabs[0]:
        st.caption(
            "🟧 row with a validation issue · 🟨 near-duplicate of an earlier row"
            if len(result.data) <= MAX_STYLED_ROWS
            else "Large table: highlighting is off."
        )
        st.dataframe(
            highlight(result),
            hide_index=True,
            column_config=clean_column_config(),
        )

    with tabs[1]:
        table = st.selectbox("Input table", list(output.raw))
        if table:
            before, after = st.columns(2)
            before.markdown("**Before** (as read from the file)")
            before.dataframe(output.raw[table], hide_index=True)
            after.markdown("**After**")
            rows = source_rows(result, table)
            after.dataframe(rows, hide_index=True, column_config=date_config(rows))

    with tabs[2]:
        if not result.config.fuzzy.enabled:
            st.info("Near-duplicate detection is off. Turn it on in the sidebar.")
        elif result.fuzzy_pairs.empty:
            st.success("No near-duplicates found.")
        else:
            st.dataframe(
                result.fuzzy_pairs,
                hide_index=True,
                column_config={
                    "similarity": st.column_config.ProgressColumn(
                        min_value=0, max_value=100, format="%.0f"
                    ),
                },
            )

    with tabs[3]:
        if not result.issues:
            st.success("No validation issues. Add rules in the sidebar to check more.")
        else:
            st.caption("Row numbers refer to the clean table. Values are reported, never changed.")
            st.dataframe(
                result.issues_table,
                hide_index=True,
                column_order=["row", "column", "message", "rule"],
            )

    with tabs[4]:
        left, right = st.columns([3, 2], gap="large")
        with left:
            if output.chart:
                st.image(output.chart)
            summary = numeric_summary(result.data, log)
            if not summary.empty:
                st.markdown("**Numbers**")
                st.dataframe(summary.style.format(precision=2, thousands=","))
        with right:
            st.markdown("**Missing values after cleaning**")
            missing = missing_values(result.data)
            if missing.empty:
                st.write("None.")
            else:
                st.dataframe(missing.rename("missing"))
            if log.unparsed:
                st.markdown("**Values that could not be converted**")
                st.dataframe(pd.Series(log.unparsed, name="set to empty"))
            st.markdown("**Detected types**")
            st.write(f"Numbers: {', '.join(log.numeric_columns) or 'none'}")
            st.write(f"Dates: {', '.join(log.date_columns) or 'none'}")

    with tabs[5]:
        files = output.files
        st.download_button(
            "Download everything (.zip)",
            zip_outputs(files),
            "sheetfix_output.zip",
            "application/zip",
            type="primary",
            icon="📦",
        )
        described = {
            "clean.xlsx": "Styled workbook with clean, issues and near_duplicates sheets",
            "clean.csv": "Clean table as CSV",
            "report.html": "Self-contained report to share",
            "issues.csv": "One row per validation issue",
            "report.md": "Markdown report",
        }
        for name, text in described.items():
            if name in files:
                st.download_button(f"{name} · {text}", files[name], name, key=f"dl_{name}")


def main() -> None:
    st.set_page_config(
        page_title="sheetfix · clean messy spreadsheets", page_icon="🧹", layout="wide"
    )
    st.title("🧹 sheetfix")
    st.caption("Clean, merge, validate and summarise messy CSV and Excel files.")
    init_state()
    overrides = sidebar()

    files = st.session_state.get("files")
    if not files:
        landing()
        return

    names = ", ".join(name for name, _ in files)
    info, button = st.columns([3, 1], vertical_alignment="center")
    info.markdown(f"**Files:** {names}")
    button.button("Start over", on_click=clear_files, icon="↩️")

    try:
        output = cached_process(files, st.session_state.get("rules", ""), overrides)
    except ConfigError as exc:
        st.error(f"Check the rules in the sidebar: {exc}", icon="⚙️")
        return
    except SheetFixError as exc:
        st.error(str(exc), icon="📄")
        return
    results(output)


if __name__ == "__main__":
    main()
