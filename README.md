# PM² Process Mining Skill

A Claude Skill that runs a process mining engagement on a process you describe,
then writes you a second skill tailored to that process.

You bring a CSV or an Excel export — from a CRM, a job tracker, a spreadsheet
someone has kept by hand for three years. The skill interviews you about the
process, builds an event log from the export, and reports what actually happens:
the paths cases take, where they wait, what gets redone, and where reality departs
from the way you said the work is supposed to go.

The session ends by generating a small, self-contained skill for *your* process.
Install it, drop next month's export on it, and the same numbers come back the
same way.

## Why PM²

PM² is a process mining methodology from van Eck, Lu, Leemans, and van der Aalst
(CAiSE 2015). Six stages: planning, extraction, data processing, mining and
analysis, evaluation, process improvement. It exists because the hard part of
process mining is not the algorithms — it is asking the right questions before
the data, and knowing which findings are real after it.

This skill uses stages 1 through 5 as its backbone. Stage 6 it leaves to you:
recommendations get written down, not implemented.

The paper is in `resources/`.

## Status

Early. The config schema is the first piece.

## Design

Two tiers, on purpose.

**Fixed and bundled** — file profiling, event log construction, duration math,
variants, directly-follows graphs, rework, conformance, report assembly. Anything
where a wrong answer is silent, or where a different answer next month would be
a bug.

**Written live** — segment comparisons, cross-tabs, one-off questions nobody knew
to ask in advance. These land in the report as prose, never as generated code.

Generated skills inherit the fixed tier only. That is what makes them repeatable.

## Refusing to answer

Some exports cannot be mined. A table with one row per case, a `status` column,
and a `last_updated` column has already overwritten its own history — there are
no events in it. The skill says so and tells you what to start recording instead.
It does not produce an analysis from a snapshot.

## Requirements

Python 3.10+, pandas, PyYAML. `pm4py` is optional and unlocks alignment-based
conformance; without it, conformance runs a rules backend that classifies each
case directly. The report always names which one ran.
