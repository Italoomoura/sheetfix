"""Command line interface.

sheetfix clean examples/messy -o output --fuzzy
sheetfix init                # write a commented sheetfix.yaml
sheetfix examples/messy      # shorthand for "clean"
"""

from __future__ import annotations

import logging
import sys
from enum import Enum
from pathlib import Path

import typer
from rich.console import Console
from rich.logging import RichHandler
from rich.progress import BarColumn, MofNCompleteColumn, Progress, TextColumn
from rich.table import Table

from . import __version__
from .config import CONFIG_TEMPLATE, Config, load_config
from .errors import SheetFixError
from .loader import collect_inputs
from .pipeline import Result, run
from .report import FORMATS, write_outputs

EXIT_OK, EXIT_ERROR, EXIT_ISSUES = 0, 1, 3

app = typer.Typer(
    name="sheetfix",
    help="Clean, merge, validate and summarise messy CSV and Excel files.",
    add_completion=False,
    no_args_is_help=True,
    rich_markup_mode="rich",
)
console = Console(stderr=False)
err_console = Console(stderr=True)


class Sheets(str, Enum):
    first = "first"
    all = "all"


def _version(value: bool) -> None:
    if value:
        console.print(f"sheetfix {__version__}")
        raise typer.Exit()


def _setup_logging(verbose: int, quiet: bool) -> None:
    level = logging.WARNING
    if quiet:
        level = logging.ERROR
    elif verbose == 1:
        level = logging.INFO
    elif verbose >= 2:
        level = logging.DEBUG
    logging.basicConfig(
        level=level,
        format="%(message)s",
        handlers=[RichHandler(console=err_console, show_time=False, show_path=verbose >= 2)],
        force=True,
    )


@app.callback()
def _main(
    version: bool = typer.Option(
        False,
        "--version",
        "-V",
        callback=_version,
        is_eager=True,
        help="Show the version and exit.",
    ),
) -> None:
    """Clean, merge, validate and summarise messy CSV and Excel files."""


def _summary(result: Result, written: list[Path]) -> None:
    log = result.log
    table = Table(title="sheetfix summary", show_header=False, title_justify="left", box=None)
    table.add_column(style="dim")
    table.add_column(justify="right", style="bold")
    table.add_row("Files / tables read", f"{len(log.files)} / {len(log.sheets)}")
    table.add_row("Rows read", str(log.rows_in))
    table.add_row("Empty rows removed", str(log.empty_rows_dropped))
    table.add_row("Exact duplicates removed", str(log.duplicates_dropped))
    if result.config.fuzzy.enabled:
        verb = "removed" if result.config.fuzzy.action == "drop" else "flagged"
        style = "yellow" if result.fuzzy else "bold"
        table.add_row(f"Near-duplicates {verb}", f"[{style}]{len(result.fuzzy)}[/]")
    table.add_row("Rows kept", f"[green]{log.rows_out}[/]")
    style = "red" if result.issues else "green"
    table.add_row("Validation issues", f"[{style}]{len(result.issues)}[/]")
    console.print(table)

    if result.issues:
        issues = Table(title="First issues", title_justify="left", header_style="bold")
        for header in ("Row", "Column", "Rule", "Problem"):
            issues.add_column(header)
        for issue in result.issues[:10]:
            issues.add_row(str(issue.row), issue.column, issue.rule, issue.message)
        console.print(issues)
        if len(result.issues) > 10:
            console.print(f"[dim]…and {len(result.issues) - 10} more in the report.[/]")

    console.print("[dim]Wrote:[/] " + ", ".join(str(p) for p in written))


@app.command()
def clean(
    inputs: list[Path] = typer.Argument(..., help="CSV/Excel files and/or folders to process."),
    output: Path = typer.Option(Path("sheetfix_output"), "--output", "-o", help="Output folder."),
    config_path: Path | None = typer.Option(
        None, "--config", "-c", help="YAML config file (see 'sheetfix init').", dir_okay=False
    ),
    sheets: Sheets | None = typer.Option(
        None, "--sheets", help="Excel sheets to read (overrides config)."
    ),
    fuzzy: bool | None = typer.Option(
        None, "--fuzzy/--no-fuzzy", help="Detect near-duplicate rows (overrides config)."
    ),
    threshold: float | None = typer.Option(
        None, "--threshold", min=1, max=100, help="Near-duplicate similarity threshold, 1-100."
    ),
    drop_fuzzy: bool = typer.Option(
        False, "--drop-fuzzy", help="Remove near-duplicates instead of flagging them."
    ),
    us_dates: bool = typer.Option(False, "--us-dates", help="Read dates as month/day/year."),
    formats: str = typer.Option(
        ",".join(FORMATS), "--format", "-f", help=f"Comma-separated outputs: {', '.join(FORMATS)}."
    ),
    strict: bool = typer.Option(
        False, "--strict", help=f"Exit with code {EXIT_ISSUES} if validation issues are found."
    ),
    verbose: int = typer.Option(
        0, "--verbose", "-v", count=True, help="More logging (-vv for debug)."
    ),
    quiet: bool = typer.Option(False, "--quiet", "-q", help="Only print errors."),
) -> None:
    """Clean and merge the given files and write clean data plus reports."""
    _setup_logging(verbose, quiet)
    try:
        config: Config = load_config(config_path)
        if sheets is not None:
            config.sheets = sheets.value
        if fuzzy is not None:
            config.fuzzy.enabled = fuzzy
        if threshold is not None:
            config.fuzzy.threshold = threshold
        if drop_fuzzy:
            config.fuzzy.enabled = True
            config.fuzzy.action = "drop"
        if us_dates:
            config.dayfirst = False
        wanted = [f.strip().lower() for f in formats.split(",") if f.strip()]
        if not set(wanted) <= set(FORMATS):
            raise typer.BadParameter(f"choose from {', '.join(FORMATS)}", param_hint="--format")

        paths = collect_inputs(inputs)
        with Progress(
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            MofNCompleteColumn(),
            console=err_console,
            transient=True,
            disable=quiet,
        ) as progress:
            task = progress.add_task("Reading files", total=len(paths))
            result = run(paths, config, on_file=lambda _p: progress.advance(task))

        written = write_outputs(result, output, wanted)
    except SheetFixError as exc:
        err_console.print(f"[bold red]Error:[/] {exc}")
        raise typer.Exit(EXIT_ERROR) from exc

    if not quiet:
        _summary(result, written)
    if strict and result.issues:
        raise typer.Exit(EXIT_ISSUES)


@app.command()
def init(
    path: Path = typer.Argument(Path("sheetfix.yaml"), help="Where to write the config file."),
    force: bool = typer.Option(False, "--force", help="Overwrite an existing file."),
) -> None:
    """Write a commented example config file to start from."""
    if path.exists() and not force:
        err_console.print(f"[bold red]Error:[/] {path} already exists (use --force to overwrite).")
        raise typer.Exit(EXIT_ERROR)
    path.write_text(CONFIG_TEMPLATE, encoding="utf-8")
    console.print(f"Wrote {path}. Edit it, then run: sheetfix clean <files> -c {path}")


COMMANDS = {"clean", "init"}


def main(argv: list[str] | None = None) -> int:
    """Entry point. A first argument that is not a command is treated as ``clean <inputs>``."""
    args = list(sys.argv[1:] if argv is None else argv)
    if args and not args[0].startswith("-") and args[0] not in COMMANDS:
        args.insert(0, "clean")
    try:
        app(args=args, prog_name="sheetfix")
    except SystemExit as exc:  # typer always ends with SystemExit in standalone mode
        return exc.code if isinstance(exc.code, int) else EXIT_ERROR if exc.code else EXIT_OK
    return EXIT_OK  # pragma: no cover


if __name__ == "__main__":
    sys.exit(main())
