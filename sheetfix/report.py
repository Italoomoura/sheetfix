"""Outputs: styled Excel workbook, CSV, chart, Markdown report and a self-contained HTML report."""

from __future__ import annotations

import base64
import html
import io
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import TYPE_CHECKING

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from . import __version__
from .cleaner import CleanLog

if TYPE_CHECKING:
    from .pipeline import Result

FORMATS = ("xlsx", "csv", "html", "md")
ACCENT = "#3b6ea5"
MAX_ISSUES_IN_REPORT = 200
PREVIEW_ROWS = 15


# --------------------------------------------------------------------------- chart


def _pick_chart_columns(df: pd.DataFrame, log: CleanLog) -> tuple[str, str] | None:
    """Pick a text column with few distinct values and a numeric column to sum."""
    text_cols = [
        c
        for c in df.columns
        if c not in ("source_file", "source_sheet")
        and (pd.api.types.is_string_dtype(df[c]) or pd.api.types.is_object_dtype(df[c]))
        and 2 <= df[c].nunique() <= 20
    ]
    num_cols = [c for c in log.numeric_columns if c in df.columns]
    if not text_cols or not num_cols:
        return None
    text_cols.sort(key=lambda c: df[c].nunique())
    best_num = max(num_cols, key=lambda c: abs(df[c].sum()))
    return text_cols[0], best_num


def render_chart(df: pd.DataFrame, log: CleanLog) -> tuple[str, bytes] | None:
    """Bar chart of the biggest numeric column by the smallest category column, as PNG."""
    cols = _pick_chart_columns(df, log)
    if cols is None:
        return None
    group, value = cols
    totals = df.groupby(group)[value].sum().sort_values(ascending=False)
    fig, ax = plt.subplots(figsize=(7, 4))
    totals.plot.bar(ax=ax, color=ACCENT)
    ax.set_title(f"Total {value} by {group}")
    ax.set_xlabel("")
    ax.tick_params(axis="x", labelrotation=0)
    ax.spines[["top", "right"]].set_visible(False)
    for container in ax.containers:
        ax.bar_label(container, fmt="{:,.0f}", fontsize=8)  # type: ignore[arg-type]
    fig.tight_layout()
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=130)
    plt.close(fig)
    return f"Total `{value}` by `{group}`", buffer.getvalue()


def write_chart(df: pd.DataFrame, log: CleanLog, path: Path) -> str | None:
    chart = render_chart(df, log)
    if chart is None:
        return None
    path.write_bytes(chart[1])
    return chart[0]


# --------------------------------------------------------------------------- tables


def _fmt(value: object) -> str:
    if value is None or value is pd.NA or (isinstance(value, float) and pd.isna(value)):
        return ""
    if isinstance(value, pd.Timestamp):
        return value.strftime("%Y-%m-%d") if value == value.normalize() else str(value)
    if isinstance(value, float):
        return f"{value:,.2f}"
    return str(value)


def _column_kind(series: pd.Series) -> str:
    if pd.api.types.is_datetime64_any_dtype(series):
        return "date"
    if pd.api.types.is_numeric_dtype(series):
        return "number"
    return "text"


def missing_values(df: pd.DataFrame) -> pd.Series:
    from .pipeline import DUPLICATE_OF_COLUMN, SIMILARITY_COLUMN

    missing = (
        df.drop(columns=[DUPLICATE_OF_COLUMN, SIMILARITY_COLUMN], errors="ignore").isna().sum()
    )
    return missing[missing > 0].sort_values(ascending=False)


def numeric_summary(df: pd.DataFrame, log: CleanLog) -> pd.DataFrame:
    cols = [c for c in log.numeric_columns if c in df.columns]
    if not cols:
        return pd.DataFrame()
    return df[cols].agg(["count", "sum", "mean", "min", "max"]).T


# --------------------------------------------------------------------------- markdown


def _md_table(headers: Iterable[str], rows: Iterable[Iterable[object]]) -> list[str]:
    headers = list(headers)
    lines = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    lines += ["| " + " | ".join(_fmt(v).replace("|", "\\|") for v in row) + " |" for row in rows]
    return lines


def build_markdown(result: Result, chart_title: str | None) -> str:
    df, log = result.data, result.log
    lines = [
        "# Data cleaning report",
        "",
        f"- Files merged: {len(log.files)} ({', '.join(log.files)})",
        f"- Tables read: {len(log.sheets)}",
        f"- Rows read: {log.rows_in}",
        f"- Empty rows removed: {log.empty_rows_dropped}",
        f"- Duplicate rows removed: {log.duplicates_dropped}",
    ]
    if result.config.fuzzy.enabled:
        verb = "removed" if result.config.fuzzy.action == "drop" else "flagged"
        lines.append(f"- Near-duplicate rows {verb}: {len(result.fuzzy)}")
    lines += [
        f"- Rows in clean file: {log.rows_out}",
        f"- Validation issues: {len(result.issues)}",
        f"- Numeric columns detected: {', '.join(log.numeric_columns) or 'none'}",
        f"- Date columns detected: {', '.join(log.date_columns) or 'none'}",
        "",
        "## Missing values (after cleaning)",
        "",
    ]
    missing = missing_values(df)
    lines += ["None."] if missing.empty else _md_table(["Column", "Missing"], missing.items())

    if log.unparsed:
        lines += ["", "## Values that could not be converted", ""]
        lines += _md_table(["Column", "Values set to empty"], log.unparsed.items())

    summary = numeric_summary(df, log)
    if not summary.empty:
        lines += ["", "## Numeric summary", ""]
        lines += _md_table(
            ["Column", "Count", "Sum", "Mean", "Min", "Max"],
            (
                [col, int(r["count"]), r["sum"], r["mean"], r["min"], r["max"]]
                for col, r in summary.iterrows()
            ),
        )

    if not result.fuzzy_pairs.empty:
        lines += ["", "## Near-duplicates", ""]
        lines += _md_table(
            ["Row", "Looks like row", "Similarity", "Row values", "Original values"],
            result.fuzzy_pairs.itertuples(index=False),
        )

    if result.issues:
        lines += ["", "## Validation issues", ""]
        shown = result.issues[:MAX_ISSUES_IN_REPORT]
        lines += _md_table(
            ["Row", "Column", "Rule", "Problem"],
            ((i.row, i.column, i.rule, i.message) for i in shown),
        )
        if len(result.issues) > len(shown):
            lines.append(f"\n…and {len(result.issues) - len(shown)} more (see issues.csv).")

    if chart_title:
        lines += ["", "## Chart", "", f"![{chart_title}](chart.png)"]
    return "\n".join(lines) + "\n"


def write_report(result: Result, out_dir: Path, chart_title: str | None) -> Path:
    path = out_dir / "report.md"
    path.write_text(build_markdown(result, chart_title), encoding="utf-8")
    return path


# --------------------------------------------------------------------------- html

_CSS = """
:root{--accent:#3b6ea5;--bg:#f6f7f9;--card:#fff;--text:#1d2430;--muted:#5c6675;--warn:#b5541b;--line:#e3e6ea}
*{box-sizing:border-box}body{margin:0;font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
background:var(--bg);color:var(--text)}main{max-width:1100px;margin:0 auto;padding:32px 20px 60px}
h1{margin:0 0 4px;font-size:26px}h2{margin:36px 0 12px;font-size:18px}.muted{color:var(--muted)}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px;margin-top:24px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.card b{display:block;font-size:26px;font-variant-numeric:tabular-nums}.card span{color:var(--muted);font-size:13px}
.card.warn b{color:var(--warn)}.wrap{overflow-x:auto;background:var(--card);border:1px solid var(--line);border-radius:10px}
table{border-collapse:collapse;width:100%;font-size:13.5px}th,td{padding:7px 12px;text-align:left;
border-bottom:1px solid var(--line);white-space:nowrap}th{background:#eef1f5;font-weight:600;position:sticky;top:0}
td.num{text-align:right;font-variant-numeric:tabular-nums}tr:last-child td{border-bottom:0}
.tag{display:inline-block;padding:1px 8px;border-radius:99px;background:#eef1f5;font-size:12px;margin:2px}
img{max-width:100%;background:#fff;border:1px solid var(--line);border-radius:10px}
footer{margin-top:48px;font-size:12px;color:var(--muted)}
"""


def _html_table(
    headers: list[str], rows: Iterable[Iterable[object]], numeric: set[int] | None = None
) -> str:
    numeric = numeric or set()
    head = "".join(f"<th>{html.escape(h)}</th>" for h in headers)
    body = "".join(
        "<tr>"
        + "".join(
            f"<td{' class=num' if i in numeric else ''}>{html.escape(_fmt(v))}</td>"
            for i, v in enumerate(row)
        )
        + "</tr>"
        for row in rows
    )
    return f'<div class="wrap"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'


def build_html(result: Result, chart: tuple[str, bytes] | None) -> str:
    df, log, cfg = result.data, result.log, result.config
    cards = [
        (log.rows_in, "rows read", False),
        (log.rows_out, "rows kept", False),
        (log.duplicates_dropped, "exact duplicates removed", False),
        (log.empty_rows_dropped, "empty rows removed", False),
    ]
    if cfg.fuzzy.enabled:
        verb = "removed" if cfg.fuzzy.action == "drop" else "flagged"
        cards.append((len(result.fuzzy), f"near-duplicates {verb}", bool(result.fuzzy)))
    cards.append((len(result.issues), "validation issues", bool(result.issues)))

    parts = [
        "<!DOCTYPE html><html lang=en><head><meta charset=utf-8>",
        '<meta name=viewport content="width=device-width,initial-scale=1">',
        f"<title>sheetfix report</title><style>{_CSS}</style></head><body><main>",
        "<h1>Data cleaning report</h1>",
        f"<p class=muted>{len(log.files)} file(s), {len(log.sheets)} table(s) · "
        f"generated {datetime.now():%Y-%m-%d %H:%M} by sheetfix {__version__}</p>",
        "<div class=cards>"
        + "".join(
            f'<div class="card{" warn" if warn else ""}"><b>{value:,}</b><span>{html.escape(label)}</span></div>'
            for value, label, warn in cards
        )
        + "</div>",
        "<h2>Sources</h2><p>"
        + "".join(f"<span class=tag>{html.escape(s)}</span>" for s in log.sheets)
        + "</p>",
        "<h2>Columns</h2>",
    ]

    kinds = []
    for col in df.columns:
        kind = _column_kind(df[col])
        kinds.append(
            (
                col,
                kind,
                int(df[col].notna().sum()),
                int(df[col].isna().sum()),
                log.unparsed.get(col, 0),
            )
        )
    parts.append(
        _html_table(["Column", "Type", "Filled", "Missing", "Not convertible"], kinds, {2, 3, 4})
    )

    summary = numeric_summary(df, log)
    if not summary.empty:
        parts.append("<h2>Numeric summary</h2>")
        parts.append(
            _html_table(
                ["Column", "Count", "Sum", "Mean", "Min", "Max"],
                (
                    [c, int(r["count"]), r["sum"], r["mean"], r["min"], r["max"]]
                    for c, r in summary.iterrows()
                ),
                {1, 2, 3, 4, 5},
            )
        )

    if chart:
        title, png = chart
        data = base64.b64encode(png).decode("ascii")
        parts.append(f"<h2>{html.escape(title.replace('`', ''))}</h2>")
        parts.append(f'<img alt="{html.escape(title)}" src="data:image/png;base64,{data}">')

    if not result.fuzzy_pairs.empty:
        parts.append("<h2>Near-duplicates</h2>")
        parts.append(
            _html_table(
                ["Row", "Looks like row", "Similarity", "Row values", "Original values"],
                result.fuzzy_pairs.itertuples(index=False),
                {0, 1, 2},
            )
        )

    if result.issues:
        shown = result.issues[:MAX_ISSUES_IN_REPORT]
        parts.append(f"<h2>Validation issues ({len(result.issues)})</h2>")
        parts.append(
            _html_table(
                ["Row", "Column", "Rule", "Problem"],
                ((i.row, i.column, i.rule, i.message) for i in shown),
                {0},
            )
        )
        if len(result.issues) > len(shown):
            parts.append(
                f"<p class=muted>…and {len(result.issues) - len(shown)} more in issues.csv.</p>"
            )

    parts.append(f"<h2>Preview (first {min(PREVIEW_ROWS, len(df))} rows)</h2>")
    preview = df.head(PREVIEW_ROWS)
    num_idx = {
        i for i, c in enumerate(preview.columns) if pd.api.types.is_numeric_dtype(preview[c])
    }
    parts.append(
        _html_table([str(c) for c in preview.columns], preview.itertuples(index=False), num_idx)
    )
    parts.append(
        "<footer>Made with sheetfix · https://github.com/Italoomoura/sheetfix</footer></main></body></html>"
    )
    return "\n".join(parts)


# --------------------------------------------------------------------------- excel


def write_excel(result: Result, path: Path) -> None:
    """Write the clean table plus issue and duplicate sheets, with a styled header row."""
    from openpyxl.styles import Font, PatternFill
    from openpyxl.utils import get_column_letter

    tables: dict[str, pd.DataFrame] = {"clean": result.data}
    if result.issues:
        tables["issues"] = result.issues_table
    if not result.fuzzy_pairs.empty:
        tables["near_duplicates"] = result.fuzzy_pairs

    with pd.ExcelWriter(
        path, engine="openpyxl", datetime_format="yyyy-mm-dd", date_format="yyyy-mm-dd"
    ) as writer:
        for name, table in tables.items():
            table.to_excel(writer, sheet_name=name, index=False)
            sheet = writer.sheets[name]
            sheet.freeze_panes = "A2"
            if table.shape[1]:
                sheet.auto_filter.ref = sheet.dimensions
            for cell in sheet[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor=ACCENT.lstrip("#"))
            for idx, col in enumerate(table.columns, start=1):
                width = max([len(str(col))] + [len(_fmt(v)) for v in table[col].head(500)])
                sheet.column_dimensions[get_column_letter(idx)].width = min(max(width + 2, 8), 60)


# --------------------------------------------------------------------------- all outputs


def write_outputs(result: Result, out_dir: Path, formats: Iterable[str] = FORMATS) -> list[Path]:
    """Write the requested formats into ``out_dir`` and return the paths written."""
    formats = set(formats)
    unknown = formats - set(FORMATS)
    if unknown:
        raise ValueError(f"Unknown output format(s): {', '.join(sorted(unknown))}")
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    if "xlsx" in formats:
        write_excel(result, out_dir / "clean.xlsx")
        written.append(out_dir / "clean.xlsx")
    if "csv" in formats:
        result.data.to_csv(out_dir / "clean.csv", index=False, date_format="%Y-%m-%d")
        written.append(out_dir / "clean.csv")
        if result.issues:
            result.issues_table.to_csv(out_dir / "issues.csv", index=False)
            written.append(out_dir / "issues.csv")

    chart = render_chart(result.data, result.log) if {"md", "html"} & formats else None
    if "md" in formats:
        chart_title = None
        if chart:
            (out_dir / "chart.png").write_bytes(chart[1])
            written.append(out_dir / "chart.png")
            chart_title = chart[0]
        written.append(write_report(result, out_dir, chart_title))
    if "html" in formats:
        (out_dir / "report.html").write_text(build_html(result, chart), encoding="utf-8")
        written.append(out_dir / "report.html")
    return written
