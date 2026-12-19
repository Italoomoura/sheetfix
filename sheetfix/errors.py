"""Exceptions raised by sheetfix. All of them derive from :class:`SheetFixError`."""

from __future__ import annotations


class SheetFixError(Exception):
    """Base class for every error sheetfix reports to the user."""


class ConfigError(SheetFixError):
    """The configuration file is missing, malformed or has invalid values."""


class InputError(SheetFixError):
    """An input path does not exist or contains no supported files."""


class UnreadableFileError(SheetFixError):
    """A file exists but cannot be parsed as CSV or Excel."""

    def __init__(self, path: object, reason: str) -> None:
        self.path = str(path)
        self.reason = reason
        super().__init__(f"Cannot read {self.path}: {reason}")
