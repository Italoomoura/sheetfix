import logging

import pytest

from sheetfix.errors import InputError, UnreadableFileError
from sheetfix.loader import collect_inputs, detect_separator, load_file, load_sheets


def test_collect_inputs_expands_folders_and_skips_lock_files(messy_dir):
    (messy_dir / "notes.md").write_text("ignore me", encoding="utf-8")
    (messy_dir / "~$q1.xlsx").write_bytes(b"excel lock file")
    names = [p.name for p in collect_inputs([messy_dir])]
    assert names == ["jan.csv", "q1.xlsx"]


def test_collect_inputs_errors(tmp_path):
    with pytest.raises(InputError, match="Not found"):
        collect_inputs([tmp_path / "missing.csv"])
    with pytest.raises(InputError, match="No CSV/Excel"):
        collect_inputs([tmp_path])
    other = tmp_path / "data.json"
    other.write_text("{}", encoding="utf-8")
    with pytest.raises(InputError, match="Unsupported file type"):
        collect_inputs([other])


def test_sheet_selection(messy_dir):
    book = messy_dir / "q1.xlsx"
    first = load_sheets(book, "first")
    assert [s.sheet for s in first] == [None]
    assert len(first[0].frame) == 2

    every = load_sheets(book, "all")
    assert [s.label for s in every] == ["q1.xlsx [Feb]", "q1.xlsx [Mar]"]

    named = load_sheets(book, ["Mar"])
    assert [s.sheet for s in named] == ["Mar"]

    with pytest.raises(UnreadableFileError, match="Worksheet"):
        load_sheets(book, ["Nope"])


def test_csv_encoding_fallback(tmp_path, caplog):
    path = tmp_path / "latin.csv"
    path.write_bytes("Cidade;Valor\nSão Paulo;1,5\n".encode("cp1252"))
    with caplog.at_level(logging.WARNING, logger="sheetfix"):
        df = load_file(path)
    assert df.iloc[0, 0] == "São Paulo"
    assert "cp1252" in caplog.text


@pytest.mark.parametrize(
    "name, content, message",
    [
        ("empty.csv", b"", "empty"),
        ("fake.xlsx", b"this is not a zip file", "damaged"),
    ],
)
def test_unreadable_files(tmp_path, name, content, message):
    path = tmp_path / name
    path.write_bytes(content)
    with pytest.raises(UnreadableFileError, match=message):
        load_file(path)


@pytest.mark.parametrize(
    "sample, expected",
    [
        ("a,b\n1,2\n", ","),
        ("a;b\n1,5;2,5\n", ";"),
        ("a\tb\n1\t2\n", "\t"),
        ("a|b\n1|2\n", "|"),
        ("name\nAnna\n", ","),
    ],
)
def test_detect_separator(sample, expected):
    assert detect_separator(sample) == expected


def test_single_column_csv(tmp_path):
    path = tmp_path / "one.csv"
    path.write_text("name\nAnna\nMax\n", encoding="utf-8")
    assert load_file(path)["name"].tolist() == ["Anna", "Max"]


def test_unsupported_suffix(tmp_path):
    path = tmp_path / "data.json"
    path.write_text("{}", encoding="utf-8")
    with pytest.raises(UnreadableFileError, match="unsupported"):
        load_file(path)
