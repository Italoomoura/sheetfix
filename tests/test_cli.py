import pytest

from sheetfix import __version__
from sheetfix.cli import EXIT_ERROR, EXIT_ISSUES, EXIT_OK, main


def test_version(capsys):
    assert main(["--version"]) == EXIT_OK
    assert __version__ in capsys.readouterr().out


def test_clean_writes_outputs(messy_dir, tmp_path, capsys):
    out = tmp_path / "out"
    code = main(["clean", str(messy_dir), "-o", str(out), "--fuzzy", "--sheets", "all"])
    assert code == EXIT_OK
    assert (out / "clean.xlsx").exists() and (out / "report.html").exists()
    text = capsys.readouterr().out
    assert "Near-duplicates flagged" in text
    assert "Validation issues" in text


def test_inputs_without_command_mean_clean(messy_dir, tmp_path):
    out = tmp_path / "out"
    assert main([str(messy_dir / "jan.csv"), "-o", str(out), "-f", "csv", "-q"]) == EXIT_OK
    assert [p.name for p in out.iterdir()] == ["clean.csv"]


def test_strict_mode_and_drop(messy_dir, tmp_path):
    out = tmp_path / "out"
    args = ["clean", str(messy_dir), "-o", str(out), "-q", "--sheets", "all", "--drop-fuzzy"]
    assert main([*args, "--strict"]) == EXIT_ISSUES
    assert main(args) == EXIT_OK


@pytest.mark.parametrize(
    "args",
    [
        ["clean", "does-not-exist.csv"],
        ["clean", ".", "-f", "pdf"],
    ],
)
def test_errors_return_non_zero(args, capsys, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "a.csv").write_text("x\n1\n", encoding="utf-8")
    assert main(args) != EXIT_OK


def test_bad_config_is_reported(messy_dir, tmp_path, capsys):
    cfg = tmp_path / "bad.yaml"
    cfg.write_text("fuzzy: {threshold: 500}\n", encoding="utf-8")
    assert main(["clean", str(messy_dir), "-c", str(cfg), "-o", str(tmp_path / "o")]) == EXIT_ERROR
    assert "between 0 and 100" in capsys.readouterr().err


def test_init_writes_template_once(tmp_path):
    target = tmp_path / "sheetfix.yaml"
    assert main(["init", str(target)]) == EXIT_OK
    assert "fuzzy:" in target.read_text(encoding="utf-8")
    assert main(["init", str(target)]) == EXIT_ERROR
    assert main(["init", str(target), "--force"]) == EXIT_OK


def test_us_dates_and_threshold_flags(tmp_path):
    src = tmp_path / "us.csv"
    src.write_text(
        "order date,name\n03/07/2026,Tom Klein\n03/07/2026,Tom Kline\n", encoding="utf-8"
    )
    out = tmp_path / "out"
    assert (
        main([str(src), "-o", str(out), "-f", "csv", "-q", "--us-dates", "--threshold", "99"])
        == EXIT_OK
    )
    lines = (out / "clean.csv").read_text(encoding="utf-8").splitlines()
    assert lines[1].startswith("2026-03-07,Tom Klein")
    # threshold 99: "Tom Kline" is not flagged, so no flag column is added either
    assert len(lines) == 3
