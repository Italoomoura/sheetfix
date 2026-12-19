"""sheetfix: clean, merge, validate and summarise messy CSV and Excel files."""

__version__ = "0.2.0"

from .cleaner import CleanLog, clean_files, clean_frame, normalise_column, parse_number
from .config import ColumnRule, Config, FuzzyConfig, config_from_dict, load_config
from .dedupe import FuzzyMatch, find_fuzzy_duplicates, similarity
from .errors import ConfigError, InputError, SheetFixError, UnreadableFileError
from .loader import Sheet, load_file, load_sheets
from .pipeline import Result, run, run_sheets
from .validate import Issue, validate

__all__ = [
    "CleanLog",
    "ColumnRule",
    "Config",
    "ConfigError",
    "FuzzyConfig",
    "FuzzyMatch",
    "InputError",
    "Issue",
    "Result",
    "Sheet",
    "SheetFixError",
    "UnreadableFileError",
    "__version__",
    "clean_files",
    "clean_frame",
    "config_from_dict",
    "find_fuzzy_duplicates",
    "load_config",
    "load_file",
    "load_sheets",
    "normalise_column",
    "parse_number",
    "run",
    "run_sheets",
    "similarity",
    "validate",
]
