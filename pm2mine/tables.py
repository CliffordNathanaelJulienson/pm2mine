"""Read whatever the user exported, without guessing at its contents.

Everything is read as text. Deciding what a column means is the profiler's job,
and doing it here would hide the decision inside a file reader.
"""

from __future__ import annotations

import glob
from pathlib import Path

import pandas as pd

SPREADSHEET_SUFFIXES = (".xlsx", ".xlsm", ".xls")


def resolve_paths(pattern: str | Path) -> list[Path]:
    """Expand a path or glob into the files it matches, oldest name first."""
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


def read_table(
    pattern: str | Path,
    sheet: str | None = None,
    encoding: str = "utf-8",
) -> pd.DataFrame:
    """Read one file, or every file a glob matches, stacked into one frame."""
    frames = []
    for path in resolve_paths(pattern):
        if format_for(path) == "xlsx":
            frames.append(pd.read_excel(path, sheet_name=sheet or 0, dtype=str))
        else:
            frames.append(
                pd.read_csv(path, dtype=str, encoding=encoding, skipinitialspace=True)
            )

    frame = pd.concat(frames, ignore_index=True) if len(frames) > 1 else frames[0]
    frame.columns = [str(name).strip() for name in frame.columns]
    return frame
