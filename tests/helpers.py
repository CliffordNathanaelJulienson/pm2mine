"""Build small event logs with known contents, for tests to check against."""

from datetime import datetime, timedelta

import pandas as pd

from pm2mine.config import build_config
from pm2mine.eventlog import build_event_log

CANONICAL = [
    "Bike dropped off", "Estimate given", "Parts ordered", "Repair done",
    "Customer picked up",
]
START = datetime(2026, 3, 2, 9, 0)


def make_config(**overrides):
    import copy

    raw = copy.deepcopy({
        "process": {"name": "Bike repair jobs"},
        "source": {"path": "exports/repairs.csv"},
        "shape": {"layout": "long", "case_column": "ticket_id",
                  "activity_column": "event", "timestamp_column": "event_time"},
        "activities": {"canonical": CANONICAL},
        "cases": {"end_states": ["Customer picked up"]},
        "timestamps": {"granularity": "minute"},
    })
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(raw.get(key), dict):
            raw[key] = {**raw[key], **value}
        else:
            raw[key] = value
    return build_config(raw)


def log_from_traces(traces, gap_hours=4, config=None):
    """One case per entry. `traces` maps a case id to its activities in order.

    Every step lands `gap_hours` after the one before it, so any timing a test
    asserts on is a timing the test put there.
    """
    rows = []
    for offset, (case_id, activities) in enumerate(traces.items()):
        moment = START + timedelta(days=offset)
        for activity in activities:
            rows.append({
                "ticket_id": case_id,
                "event": activity,
                "event_time": moment.strftime("%Y-%m-%d %H:%M"),
            })
            moment += timedelta(hours=gap_hours)
    frame = pd.DataFrame(rows, columns=["ticket_id", "event", "event_time"])
    return build_event_log(config or make_config(), frame)


def log_from_timed_traces(traces, config=None):
    """`traces` maps a case id to a list of (activity, timestamp string)."""
    rows = [
        {"ticket_id": case_id, "event": activity, "event_time": moment}
        for case_id, steps in traces.items()
        for activity, moment in steps
    ]
    frame = pd.DataFrame(rows, columns=["ticket_id", "event", "event_time"])
    return build_event_log(config or make_config(), frame)
