# PM² Process Mining Skill

A Claude Skill that looks at how a process really runs, using data you already have.

**Status: working.** The skill runs end to end — intake, profiling, event log,
analysis, report, and the generated skill at the end. 173 tests, including
synthetic logs with a known bottleneck and a known rework rate that the analysis
has to recover.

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
the general version, written from scratch for anyone who has an export sitting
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

## Try it

A worked example ships with the repo. The export is synthetic, generated with a
known slow step and a known amount of rework, so you can check the report finds
what was put there.

```bash
pip install -e ".[dev]"
python -m pm2mine analyse examples/bike-repair/process_config.yaml --out findings.md
```

Look at any export the same way:

```bash
python -m pm2mine profile path/to/your-export.csv
```

That prints every column, what it reads as, and whether there is anything worth
mining. It is also where a snapshot gets refused.

## Commands

| Command | What it does |
| --- | --- |
| `python -m pm2mine profile FILE` | describe an export and rule on it |
| `python -m pm2mine validate CONFIG` | check a config before running anything |
| `python -m pm2mine analyse CONFIG --out REPORT.md` | run everything, write the report |
| `python -m pm2mine generate CONFIG --out DIR` | write the tailored skill |

## What is in here

```
skills/pm2-process-mining/   the skill: SKILL.md plus eight reference files
pm2mine/                     the analysis package
  profile.py                   what shape is this file, and can it be mined
  eventlog.py                  export to event log, counting everything dropped
  worktime.py                  business-calendar duration maths
  discovery.py                 variants and the directly-follows graph
  performance.py               durations and bottleneck ranking
  rework.py                    what gets done twice
  conformance.py               two backends, one interface
  report.py                    the markdown write-up
  generate.py                  emits a skill built for one process
templates/generated-skill/   what that emitted skill is made from
examples/bike-repair/        a config and a synthetic export to run it on
tests/                       including logs with planted ground truth
resources/                   the PM2 paper
```

## The config

One file, `process_config.yaml`, decides everything. It is YAML rather than JSON
because the person it belongs to is meant to open it and change it.

Four settings in it carry real judgement, and each produces confident nonsense
when it is wrong:

- **what a timestamp means** — start, finish, or when somebody typed it in. It
  decides whether a gap is work or waiting.
- **business time or wall clock** — wall clock on a weekday operation inflates
  every duration and reports the weekend as a delay nobody can fix.
- **what to do with unfinished cases** — every export catches work mid-flight.
  Counted separately by default, never mixed into the timings.
- **the smallest sample worth a claim** — below it the report says so instead of
  quoting a median over four jobs.

`skills/pm2-process-mining/references/stage-3-data-processing.md` goes through
every field.

## Running the tests

```bash
pip install -e ".[dev]"
pytest
```

`pm4py` is not needed to run them. The alignment tests skip themselves when it
is missing.
