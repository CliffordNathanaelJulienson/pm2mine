"""Run the whole analysis in one call, in the order PM² puts the stages.

The readiness gate comes first and is allowed to stop everything. Nothing below
it runs on a file that cannot support it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

import pandas as pd

from pm2mine import conformance as conformance_module
from pm2mine import discovery as discovery_module
from pm2mine import performance as performance_module
from pm2mine import rework as rework_module
from pm2mine.eventlog import EventLog, build_event_log
from pm2mine.profile import FileProfile, Readiness, assess_readiness, profile_file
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
        profile = profile_file(
            config.source.path,
            sheet=config.source.sheet,
            encoding=config.source.encoding,
        )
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

    return Analysis(
        config=config,
        readiness=readiness,
        profile=profile,
        log=log,
        calendar=calendar,
        discovery=discovery_module.discover(log),
        performance=performance_module.measure(
            log, calendar, min_sample=config.analysis.min_sample_for_claim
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
        ),
        generated_at=datetime.now(),
    )
