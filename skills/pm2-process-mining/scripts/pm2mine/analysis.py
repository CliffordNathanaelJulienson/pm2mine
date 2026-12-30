"""Run the whole analysis in one call, in the order PM² puts the stages.

The check on the file comes first, and nothing below it runs when it fails.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import pandas as pd

from pm2mine import conformance as conformance_module
from pm2mine import discovery as discovery_module
from pm2mine import performance as performance_module
from pm2mine import rework as rework_module
from pm2mine.eventlog import EventLog, build_event_log, check_columns
from pm2mine.profile import (
    FileProfile,
    Readiness,
    assess_readiness,
    profile_for_config,
    profile_frame,
)
from pm2mine.tables import DataError, read_table
from pm2mine.worktime import WorkCalendar


@dataclass
class Analysis:
    """Everything one run produced, ready to be written up."""

    config: object
    readiness: Readiness
    profile: FileProfile | None = None
    log: EventLog | None = None
    calendar: WorkCalendar | None = None
    discovery: object | None = None
    performance: object | None = None
    rework: object | None = None
    conformance: object | None = None
    generated_at: datetime = None

    @property
    def usable(self) -> bool:
        return self.readiness.ok and self.log is not None


def run(config, frame: pd.DataFrame | None = None) -> Analysis:
    """Profile, gate, build the log, then mine it."""
    profile = None
    if frame is None:
        frame = read_table(
            config.source.path,
            sheet=config.source.sheet,
            encoding=config.source.encoding,
        )
        try:
            check_columns(config, frame.columns)
        except DataError:
            # If the file could never be used, say that before arguing about
            # column names.
            profile = profile_frame(frame, config.source.path)
            readiness = assess_readiness(profile)
            if readiness.ok:
                raise
        else:
            profile = profile_for_config(frame, config)
            readiness = assess_readiness(profile)
        if not readiness.ok:
            return Analysis(
                config=config,
                readiness=readiness,
                profile=profile,
                generated_at=datetime.now(),
            )
    else:
        readiness = Readiness(verdict="ready", layout=config.shape.layout)

    log = build_event_log(config, frame)
    calendar = WorkCalendar.from_config(config)
    include_open = config.cases.incomplete == "include"

    return Analysis(
        config=config,
        readiness=readiness,
        profile=profile,
        log=log,
        calendar=calendar,
        discovery=discovery_module.discover(log),
        performance=performance_module.measure(
            log, calendar, min_sample=config.analysis.min_sample_for_claim,
            include_open=include_open,
        ),
        rework=rework_module.find_rework(
            log,
            repeatable=config.normative.repeatable if config.normative else (),
        ),
        conformance=conformance_module.check(
            log,
            config.normative,
            backend=config.analysis.conformance_backend,
            max_cases_for_alignment=config.analysis.max_cases_for_alignment,
            include_open=include_open,
        ),
        generated_at=datetime.now(),
    )
