"""Read an export without deciding what anything in it means.

Everything comes in as text. Working out which column is a date is the
profiler's job, because a guess made here would be hard to notice later.
"""

from __future__ import annotations

import glob
from pathlib import Path

import pandas as pd

SPREADSHEET_SUFFIXES = (".xlsx", ".xlsm", ".xls")
SEPARATORS = (",", ";", "\t", "|")


class DataError(ValueError):
    """The export cannot be read the way the config describes it."""


def resolve_paths(pattern: str | Path) -> list[Path]:
    """Expand a path or glob into the files it matches, in name order."""
    pattern = str(pattern)
    if any(character in pattern for character in "*?["):
        matches = sorted(Path(match) for match in glob.glob(pattern))
    else:
        candidate = Path(pattern)
        matches = [candidate] if candidate.exists() else []

    if not matches:
        raise FileNotFoundError(
            f"No file matches '{pattern}'. Check the path in source.path, and "
            "that the export is where you think it is."
        )
    return matches


def format_for(path: Path) -> str:
    return "xlsx" if path.suffix.lower() in SPREADSHEET_SUFFIXES else "csv"


def _separator_for(path: Path, encoding: str) -> str:
    """Pick the separator from the header line.

    Excel writes semicolons instead of commas in many countries, and the file
    is still called .csv.
    """
    if path.suffix.lower() == ".tsv":
        return "\t"
    with open(path, encoding=encoding) as handle:
        header = next((line for line in handle if line.strip()), "")
    # max() keeps the first of equal counts, so a one-column file gets a comma.
    return max(SEPARATORS, key=header.count)


def _read_one(path: Path, sheet: str | None, encoding: str) -> pd.DataFrame:
    if format_for(path) == "csv":
        try:
            return pd.read_csv(
                path,
                dtype=str,
                encoding=encoding,
                sep=_separator_for(path, encoding),
                skipinitialspace=True,
            )
        except pd.errors.EmptyDataError:
            raise DataError(f"'{path}' is empty.") from None
        except pd.errors.ParserError as problem:
            raise DataError(f"Could not read '{path}' as a table: {problem}") from None
        except UnicodeDecodeError:
            raise DataError(
                f"'{path}' is not saved as {encoding}. Older Excel files are often "
                "'cp1252', so try that as the encoding."
            ) from None

    try:
        return pd.read_excel(path, sheet_name=sheet or 0, dtype=str)
    except ImportError as missing:
        raise DataError(
            f"Reading '{path.name}' needs one more library. {missing} "
            "Saving the file as .xlsx or .csv also works."
        ) from None
    except Exception as problem:  # each Excel engine raises its own errors
        raise DataError(f"Could not read '{path}' as a spreadsheet: {problem}") from None


def read_table(
    pattern: str | Path,
    sheet: str | None = None,
    encoding: str = "utf-8",
) -> pd.DataFrame:
    """Read one file, or every file a glob matches, stacked into one frame."""
    frames = []
    for path in resolve_paths(pattern):
        frame = _read_one(path, sheet, encoding)
        frame.columns = [str(name).strip() for name in frame.columns]
        frames.append(frame)
    return pd.concat(frames, ignore_index=True) if len(frames) > 1 else frames[0]
