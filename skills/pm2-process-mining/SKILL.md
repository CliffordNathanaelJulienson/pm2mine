---
name: pm2-process-mining
description: Runs a process mining engagement on a process the user describes, following the PM2 methodology. Use when someone wants to find out how a real process actually runs from an export they already have, such as a CSV or Excel file out of a CRM, job tracker, ticket system, or spreadsheet, and asks where work gets stuck, how long things take, what gets redone, how many different paths the work takes, or whether it follows the steps it is meant to. Also use when someone asks for process mining, an event log, a directly-follows graph, variant analysis, conformance checking, throughput or bottleneck analysis. Interviews the user about the process, builds an event log, writes a findings report in markdown, then generates a second skill tailored to that one process for reuse on later exports.
---

# PM² process mining

Take a process somebody can describe and an export they already have, and work
out what actually happens. Finish by writing them a smaller skill built for
their process, so next month's export takes one command instead of a
conversation.

The user is often not technical. They may not know what shape their data is in,
and they may be wrong about what their own timestamps mean. Both are normal.
The work is in asking, not in the algorithms.

## The one rule

**Never produce an analysis from a file that cannot support one.** Some exports
have had their history overwritten and hold only where each case stands today.
The right output there is a refusal and a list of what to start recording.

The readiness check in the `profile` command decides this. Run it, and do not
overrule it. The one thing it can get wrong is which column identifies a case,
and step 2 says how to correct that.

## The second rule

Anything load-bearing runs through the bundled package, never through pandas
written at the keyboard. Building the event log, doing the date maths, counting
variants, measuring waits, checking conformance and assembling the report all
live in `scripts/pm2mine/`, because the answer has to come out the same way next
month.

Writing code live is for questions nobody knew to ask in advance, such as
comparing two customer types, checking whether one team takes longer, or testing
a hunch the user raised in conversation. Those findings go into the report as
writing. Never as generated code the user is expected to rerun.

## Setup

The code comes with this skill, in `scripts/`. It needs Python 3.10 or newer and
three libraries:

```bash
pip install pandas pyyaml openpyxl
```

Run every command as `python scripts/mine.py`, using the full path to this
skill's folder when you are working somewhere else.

`pm4py` is optional and turns on alignment-based conformance. Do not make the
user install it to get an answer.

## The engagement

Six steps. The first five are PM² stages 1 to 5. Stage 6, actually changing the
process, is the user's and this skill stops before it.

Work through them in order, even when the data looks obvious. A question skipped
here turns into a wrong number later.

### 1. Planning: find out what is being asked

Before touching a file, get three things: what the process is, what one case is,
and what the user actually wants to know. A question like "where do we lose
time?" leads somewhere. "Show me insights" does not, and needs pushing on.

Read `references/stage-1-planning.md` for the question sequence, including what
to do when the user is vague about what they have.

Write down the answers. They become the config.

### 2. Extraction: get the file and look at it

Ask for the export. If they do not know how to produce one,
`references/export-guides.md` covers what to look for in common kinds of tools.

Then profile it:

```bash
python scripts/mine.py profile path/to/export.csv
```

This prints every column, what it reads as, how full it is, and a verdict. Three
shapes matter, and `references/data-shapes.md` explains them:

- **long**: one row per event. Ready as it is.
- **wide**: one row per case with a dated column per milestone. Reshapes
  mechanically. Most common for small operations.
- **snapshot**: one row per case with a status and a last-updated date. Refuse.
  A created date beside them does not change that.

If the verdict is `unusable`, stop. Give the user the reasons and the guidance
it printed, in their own terms. Offer to look at a different export.

If it picked the wrong case column, which can happen when a log numbers its own
rows, name the right one. Ask the user which column identifies one case first:

```bash
python scripts/mine.py profile path/to/export.csv --case-column ticket_no
```

### 3. Data processing: write the config

`process_config.yaml` is the whole interface. It is the only artifact this
conversation produces, and the only thing that makes one generated skill differ
from another. Write it with the user, out loud, field by field.

Five fields need the user's judgement, and the numbers come out wrong when one
of them is wrong. Ask about all five:

- **`timestamps.format`**: whether 03/02/2026 is 3 February or March 2. The code
  works it out when it can. When it can't, the report says so, and the user has
  to decide.
- **`timestamps.semantics`**: start, completion, or when someone typed it in.
  Decides whether a measured gap is work or waiting. Only the user knows.
- **`calendar.duration_basis`**: business time by default. Wall clock on a
  weekday operation inflates every duration and reports the weekend as a delay.
- **`cases.incomplete`**: every export catches some work unfinished. The default,
  `flag`, counts it separately and keeps it out of the timings and the flow check.
- **`analysis.min_sample_for_claim`**: below it the report says so instead of
  quoting a median over four jobs.

`references/stage-3-data-processing.md` goes through every field. Then check it:

```bash
python scripts/mine.py validate process_config.yaml
```

Errors block. Warnings are questions for the user, so ask them in the
conversation before changing anything.

**The normative flow is asked for, never discovered.** Have the user say the
order the work is meant to go in, then write it down. Do not infer it from the
log: discovering a model from the data and then checking the data against it
proves nothing.

### 4. Mining and analysis: run it

```bash
python scripts/mine.py analyse process_config.yaml --out findings.md
```

That builds the event log, discovers variants and the directly-follows graph,
measures durations and bottlenecks, finds rework, checks conformance if a flow
was stated, and writes the report.

Read the report before showing it. Check the data-quality section first: if a
large share of rows were dropped, that is the finding, and the numbers below it
are about a smaller process than the user thinks they have.

`references/stage-4-analysis.md` covers what each output means, and the rules
for going beyond it with live code.

### 5. Evaluation: decide what is real

The report ends with a checklist. Walk it with the user out loud. It exists
because the most common process mining mistake is measuring the recording system
and calling it the process.

`references/interpreting.md` is the reference for this: when a bottleneck is a
data-entry lag, when rework is a duplicate row, when a deviation is a logging
gap. Read it before drawing a conclusion in front of the user.

If conformance came back terrible, suspect the stated flow first. The report
sets `model_suspect` and puts the most common real path beside the stated one
for exactly this reason. An incomplete description looks identical to a broken
process.

### 6. Generate their skill

```bash
python scripts/mine.py generate process_config.yaml --out ./generated
```

This writes a self-contained package: a SKILL.md written for their process,
their config copied over, a reference page explaining every judgement call, and
its own copy of the analysis modules. Tell them where it is and how to install
it, and that rerunning it next month gives numbers comparable to today's.

Regenerate rather than hand-edit when the process changes.

## What this skill does not do

- **Connect to anything.** The user brings a CSV or an Excel file.
- **Implement improvements.** Recommendations come out as writing. PM² stage 6
  belongs to the user.
- **Offer a menu of discovery algorithms.** It has one way of finding paths.
- **Mine resources or social networks.** Not in this version.
- **Simulate.** No what-if, no forecasting.
- **Guess a normative model.** It asks.

## Reference files

| File | Read it when |
| --- | --- |
| `references/stage-1-planning.md` | starting the intake conversation |
| `references/stage-2-extraction.md` | getting and profiling the export |
| `references/stage-3-data-processing.md` | writing the config, field by field |
| `references/stage-4-analysis.md` | reading the outputs, going beyond them |
| `references/stage-5-evaluation.md` | separating real findings from artefacts |
| `references/data-shapes.md` | deciding what shape the data is in |
| `references/export-guides.md` | the user does not know how to export |
| `references/interpreting.md` | before stating any conclusion out loud |

## Commands

| Command | What it does |
| --- | --- |
| `python scripts/mine.py profile FILE` | describe an export and rule on it |
| `python scripts/mine.py validate CONFIG` | check a config before running |
| `python scripts/mine.py analyse CONFIG --out REPORT.md` | run everything, write the report |
| `python scripts/mine.py generate CONFIG --out DIR` | write the tailored skill |

Add `--data FILE` to `analyse` to use a different export with the same config. All
four exit non-zero when something is wrong, including when a file is refused.
