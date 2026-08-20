# PM² Process Mining Skill

A Claude Skill that looks at how a process really runs, using data you already have.

**Status: early.** Only the config piece is built and tested so far. The rest is
being written. Treat this as a project in progress, not a finished tool.

## What it does

You bring an export from whatever you use to track work. A CRM, a job tracker, or
a spreadsheet someone has kept by hand for three years. CSV or Excel, both fine.

The skill asks you questions about your process, turns the export into something
it can analyse, and then tells you what actually happens:

- the different paths jobs take, and how many take each one
- where jobs sit and wait
- what gets done twice
- where the real process differs from the way you said it works

At the end it writes you a second, smaller skill built just for your process.
You install that one, drop next month's export on it, and get the same numbers
calculated the same way.

## Why I built this

I spent an internship on a process mining project for a real operation. What
surprised me was where the time went. Almost none of it went to the analysis
itself. It went to working out what the data actually was, which column counted
as one job, and whether a timestamp meant when the work happened or just when
somebody typed it in.

The tools I wrote there belong to that company and stay with them. This repo is
the general version, written from scratch, for anyone who has an export sitting
around and a process they are curious about. A lot of the questions it asks are
questions I only learned to ask because I got them wrong the first time.

## What process mining needs

Three things, and that is genuinely all:

| | What it means | Example |
|---|---|---|
| **Case** | The thing moving through the process | Order number, job ID, ticket number |
| **Activity** | A step that happened | "Quote sent", "Parts ordered", "Delivered" |
| **Timestamp** | When that step happened | A date, or a date and time |

If you can point at those three in your data, there is something to analyse.
They do not have to be neatly laid out. Many exports have one row per job with
a few date columns, and the skill can reshape that on its own.

## When it will not work

Some exports cannot be used, and it is better to hear that early.

If your data has one row per job, a `status` column saying where it is now, and a
`last_updated` column, then the history has been written over every time the status
changed. There is no record of the earlier steps, so there is nothing to reconstruct.

The skill checks for this and says so plainly, along with what you would need to
start recording to make it work later. It does not guess an analysis out of a
snapshot. A confident wrong answer is worse than no answer.

## How it is built

Two layers, kept apart on purpose.

**Bundled code, always the same.** Reading the file, building the event log, doing
the date maths, finding the paths and the rework, checking against your stated
process, writing the report. Anything where a wrong answer would be quiet, or where
getting a different answer next month would be a bug.

**Written fresh each time.** One off questions nobody knew to ask in advance, like
comparing two customer types or checking whether Tuesdays run longer. These go into
the report as writing, not as code.

The skill it generates for you only inherits the first layer. That is what makes
its numbers repeatable.

## Why PM²

PM² is a process mining method from van Eck, Lu, Leemans, and van der Aalst
(CAiSE 2015). It splits a project into six stages: planning, extraction, data
processing, mining and analysis, evaluation, and process improvement.

I used it because it takes the parts people skip seriously. Deciding what you are
actually asking before you touch the data, and checking afterwards whether a finding
is real, get as much attention as the algorithms do.

This skill follows stages 1 to 5. Stage 6 is left to you: it writes recommendations
down, it does not carry them out. A copy of the paper is in `resources/`.

## Requirements

Python 3.10 or newer, plus pandas and PyYAML.

`pm4py` is optional. With it, conformance checking uses alignments and reports a
fitness score. Without it, a simpler rules based check runs instead and sorts each
case into plain categories like "step missing" or "steps out of order". The report
always says which one was used.

## Running the tests

```bash
pip install -e ".[dev]"
pytest
```
