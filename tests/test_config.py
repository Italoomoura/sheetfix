import pytest
import yaml

from sheetfix.config import CONFIG_TEMPLATE, Config, config_from_dict, load_config
from sheetfix.errors import ConfigError


def test_defaults_without_file():
    cfg = load_config(None)
    assert cfg == Config()
    assert cfg.dayfirst is True
    assert cfg.fuzzy.enabled is False


def test_template_is_valid():
    cfg = config_from_dict(yaml.safe_load(CONFIG_TEMPLATE))
    assert cfg.rename == {"amount_eur": "amount"}
    assert cfg.columns["order_date"].type == "date"
    assert cfg.columns["qty"].max == 1000
    assert cfg.fuzzy.enabled and cfg.fuzzy.action == "flag"


def test_names_are_normalised():
    cfg = config_from_dict(
        {
            "rename": {"Amount (EUR)": "Total Amount"},
            "drop_columns": [" Internal ID "],
            "columns": {"Order Date": {"type": "date"}},
            "fuzzy": {"columns": ["Customer Name"]},
        }
    )
    assert cfg.rename == {"amount_eur": "total_amount"}
    assert cfg.drop_columns == ["internal_id"]
    assert "order_date" in cfg.columns
    assert cfg.fuzzy.columns == ["customer_name"]


def test_load_from_file(tmp_path):
    path = tmp_path / "cfg.yaml"
    path.write_text("dayfirst: false\nsheets: [Jan, Feb]\n", encoding="utf-8")
    cfg = load_config(path)
    assert cfg.dayfirst is False
    assert cfg.sheets == ["Jan", "Feb"]
    assert cfg.multi_sheet


@pytest.mark.parametrize(
    "data, message",
    [
        ({"dayfirts": True}, "Unknown key"),
        ({"dayfirst": "yes"}, "true or false"),
        ({"sheets": "some"}, "sheets must be"),
        ({"columns": {"a": {"type": "money"}}}, "type must be one of"),
        ({"columns": {"a": {"min": 5, "max": 1}}}, "greater than max"),
        ({"columns": {"a": {"min": True}}}, "must be a number"),
        ({"columns": {"a": {"pattern": "("}}}, "not a valid regex"),
        ({"columns": {"a": {"colour": "red"}}}, "Unknown key"),
        ({"fuzzy": {"threshold": 150}}, "between 0 and 100"),
        ({"fuzzy": {"action": "delete"}}, "'flag' or 'drop'"),
        ({"numeric_threshold": 2}, "between 0 and 1"),
        (["not", "a", "mapping"], "must be a mapping"),
    ],
)
def test_invalid_config(data, message):
    with pytest.raises(ConfigError, match=message):
        config_from_dict(data)


def test_missing_and_broken_files(tmp_path):
    with pytest.raises(ConfigError, match="not found"):
        load_config(tmp_path / "nope.yaml")
    broken = tmp_path / "broken.yaml"
    broken.write_text("columns: [unclosed\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="not valid YAML"):
        load_config(broken)


def test_empty_file_gives_defaults(tmp_path):
    empty = tmp_path / "empty.yaml"
    empty.write_text("", encoding="utf-8")
    assert load_config(empty) == Config()
