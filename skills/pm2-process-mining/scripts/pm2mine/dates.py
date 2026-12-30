"""Turn the text in a date column into timestamps, without guessing quietly.

03/02/2026 is 3 February in most countries and March 2 in the US. The order is
worked out from the whole column when one date settles it, and reported when
none does.
"""

from __future__ import annotations

import warnings

import pandas as pd

from pm2mine.tables import DataError

DAY_FIRST = "day_first"
MONTH_FIRST = "month_first"
NAMED_FORMATS = ("auto", DAY_FIRST, MONTH_FIRST)

# 03/02/2026, 3.2.26 and 03-02-2026, with or without a time after it.
NUMERIC_DATE = r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](?:\d{4}|\d{2})(?!\d)"
# An offset only counts after a time, or the year in 03-02-2026 would match.
OFFSET = r"\d{1,2}:\d{2}.*?(Z|UTC|GMT|[+\-]\d{2}:?\d{2})$"

AMBIGUOUS_NOTE = (
    "Every date in this export could be read day first or month first, such as "
    "{example}. They were read month first. If that is wrong, set "
    "timestamps.format to day_first and run it again, because the order of the "
    "steps depends on it."
)


def _to_datetime(values: pd.Series, **options) -> pd.Series:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return pd.to_datetime(values, errors="coerce", **options)


def _day_first(parts: pd.DataFrame, text: pd.Series, requested: str):
    """Decide the order for numeric dates. Returns (day first?, note)."""
    if requested != "auto":
        return requested == DAY_FIRST, None

    first, second = parts[0].astype(int), parts[1].astype(int)
    must_be_day = first > 12
    must_be_month = second > 12
    if must_be_day.any() and must_be_month.any():
        raise DataError(
            "This export mixes two date orders: "
            f"'{text[must_be_day[must_be_day].index[0]]}' can only be day first and "
            f"'{text[must_be_month[must_be_month].index[0]]}' can only be month "
            "first. Set timestamps.format to day_first or month_first. Dates that "
            "do not fit will be dropped and counted."
        )
    if must_be_day.any():
        return True, None
    if must_be_month.any() or (first == second).all():
        return False, None
    example = text[(first != second)[lambda same: same].index[0]]
    return False, AMBIGUOUS_NOTE.format(example=f"'{example}'")


def parse_timestamps(
    values: pd.Series,
    date_format: str = "auto",
    timezone: str | None = None,
) -> tuple[pd.Series, str | None]:
    """Read a column of dates. Returns local times, and a note when unsure.

    Anything unreadable comes back empty, for the caller to count.
    """
    text = values.astype("string").str.strip()
    text = text[text.notna() & (text != "")]
    parsed = pd.Series(pd.NaT, index=values.index, dtype="datetime64[ns]")
    if text.empty:
        return parsed, None

    has_offset = text.str.extract(OFFSET)[0].notna()
    zoned, plain = text[has_offset], text[~has_offset]
    note = None

    if date_format not in NAMED_FORMATS:
        read = _to_datetime(text, format=date_format, utc="%z" in date_format)
        if "%z" in date_format:
            read = read.dt.tz_convert(timezone or "UTC").dt.tz_localize(None)
        parsed.loc[text.index] = read.astype("datetime64[ns]")
        return parsed, None

    parts = text.str.extract(NUMERIC_DATE).dropna()
    day_first = False
    if len(parts):
        day_first, note = _day_first(parts, text, date_format)

    if len(plain):
        parsed.loc[plain.index] = _to_datetime(
            plain, format="mixed", dayfirst=day_first
        ).astype("datetime64[ns]")

    if len(zoned):
        offsets = zoned.str.extract(OFFSET)[0]
        offsets = offsets.replace({"Z": "+0000", "UTC": "+0000", "GMT": "+0000"})
        offsets = offsets.str.replace(":", "", regex=False)
        if timezone:
            read = _to_datetime(zoned, format="mixed", dayfirst=day_first, utc=True)
            read = read.dt.tz_convert(timezone).dt.tz_localize(None)
        elif offsets.nunique() == 1:
            # One offset throughout, so the times as written are local already.
            shift = pd.to_timedelta(
                int(offsets.iloc[0][:3]) * 60
                + int(offsets.iloc[0][0] + offsets.iloc[0][3:]),
                unit="min",
            )
            read = _to_datetime(zoned, format="mixed", dayfirst=day_first, utc=True)
            read = read.dt.tz_localize(None) + shift
        else:
            raise DataError(
                "The times in this export carry different UTC offsets "
                f"({', '.join(sorted(offsets.unique())[:3])}), which happens when "
                "clocks change. Set timestamps.timezone, for example "
                "'America/Toronto', so they can be put on one clock."
            )
        parsed.loc[zoned.index] = read.astype("datetime64[ns]")

    if len(parts):
        # pandas swaps day and month when a date does not fit the order it was
        # told to use. Those rows are dropped and counted instead.
        month = parts[1] if day_first else parts[0]
        parsed.loc[month[month.astype(int) > 12].index] = pd.NaT
    return parsed, note
