# Stage 4: mining and analysis

```bash
python scripts/mine.py analyse process_config.yaml --out findings.md
```

Read the report yourself before showing it.

## Read the data section first

If a large share of rows were dropped, that is the headline, and everything below
it describes a smaller process than the user believes they have. Check:

- **rows read against events kept.** A big gap needs explaining.
- **rows with no timestamp or no case id.** A few is normal. Many means the
  export or the recording has a hole in it.
- **unrecognised activities.** Real steps the config missed, or noise.
- **duplicate rows.** Collapsed and counted. At day granularity a real
  same-day repeat is indistinguishable from a double entry, so a high count is
  worth asking about.
- **cases still in flight.** Kept out of the timings and the flow check by default.

## Variants

Every distinct path, with how many cases took it and what share that is.

A handful of variants covering most cases means a process that runs consistently.
A long tail of one-case paths means either real one-off handling or
inconsistent recording, and knowing which is a finding worth chasing.

The most common variant is the working answer to "how does this actually run?"
Show it to the user early. If it surprises them, that surprise is the result.

## The directly-follows graph

Which step tends to follow which, counted by case. It is drawn as a mermaid
diagram in the report.

It is a count, not a model. It cannot express "these two happen in parallel" or
"this only happens for rush orders". Do not read causation into an edge.

## Where the time goes

Two rankings, answering different questions.

**By total time** is the default, and usually what is worth fixing. A two-hour
delay every case passes through outweighs a three-day wait that happens twice.

**By median** is the slowest step each time it happens.

Any claim below `min_sample_for_claim` is suppressed and labelled thin. Leave it
suppressed.

End-to-end case duration counts finished cases only.

## Rework

Cases repeating a step, split by activity, with the back-and-forth pairs.
Anything listed in `repeatable` is separated out as expected.

Rework is not automatically waste. Ask what a repeat means before calling it a
problem.

## Conformance

Runs only when a flow was stated. The report names which backend ran and what
that means.

If almost nothing conforms, suspect the model. The report flags this and puts the
most common real path beside the stated one. An incomplete description looks
exactly like a broken process, and the description is wrong far more often.

## Going beyond the report

Some questions cannot be known in advance: whether one customer type runs longer,
whether a step got slower after a change, whether one person's cases differ.

Write that code live. It is what the escape hatch is for. Load the event log the
same way the report does:

```python
import sys
sys.path.insert(0, "path/to/this/skill/scripts")

from pm2mine.config import load_config
from pm2mine.eventlog import build_event_log

config = load_config("process_config.yaml")
log = build_event_log(config)
frame = log.events        # case_id, activity, timestamp, carried attributes
```

Two rules.

**Use the built log, never a fresh read of the CSV.** The log has the aliases
folded, the drops applied, the duplicates collapsed and the incomplete cases
flagged. Reading the file again throws all of that away, and the numbers will not
match the report.

**Findings go into the report as writing.** Do not hand the user a script and
imply they can rerun it. The generated skill inherits the bundled modules only,
and that is what makes its numbers reproducible.
