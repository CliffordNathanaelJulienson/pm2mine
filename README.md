# PM² Process Mining Skill

A Claude Skill that shows you how your process really runs, using an export you
already have.

It is for people who run some kind of process and want to know where the time
goes. It doesn't matter if the work is repairs, invoices, support tickets or
student applications, as long as each step has a date.

## What it does

You bring a CSV or Excel export from whatever you use to track work. Claude asks
you questions about your process, turns the export into something it can analyse,
and writes a report with:

- the different paths your cases take, and how many take each one
- where cases sit and wait
- which steps get done twice
- where the real process differs from the way you said it works

At the end it writes a second, smaller skill for your process only. You give that
one next month's export, and it calculates the same numbers the same way.

## Why I built this

I spent an internship on a process mining project for a real operation. What
surprised me was where the time went. Almost none of it went to the analysis
itself. It went to working out what the data actually was, which column counted
as one job, and whether a timestamp meant when the work happened or just when
somebody typed it in.

The tools I wrote there belong to that company and stay with them. This repo is
the general version, for anyone who has an export and a process they are curious
about. A lot of the questions it asks are questions I only learned to ask because
I got them wrong the first time.

## What your data needs

Your export needs three things:

| | What it means | Example |
|---|---|---|
| **Case** | The thing moving through the process | Order number, ticket number, invoice number |
| **Activity** | A step that happened | "Quote sent", "Payment approved", "Delivered" |
| **Timestamp** | When that step happened | A date, or a date and time |

It can have one row per step, or one row per case with a date column for each
step. The skill reshapes the second kind for you.

Some exports can't be used. If yours only has a `status` column and a
`last_updated` date, each change has written over the one before, so the earlier
steps are gone. The skill checks for this before it does anything else. If it has
to refuse your file, it tells you what to start recording.

## Install it

The skill is the folder `skills/pm2-process-mining`. Everything it needs is
inside, except Python 3.10 or newer and three libraries:

```bash
pip install pandas pyyaml openpyxl
```

**In Claude Code**, copy the folder into your skills folder:

```bash
git clone https://github.com/CliffordNathanaelJulienson/pm2mine.git
mkdir -p ~/.claude/skills
cp -r pm2mine/skills/pm2-process-mining ~/.claude/skills/
```

**In the Claude app**, zip the `pm2-process-mining` folder and upload it as a
skill. Claude's help page has
[the current steps](https://support.claude.com/en/articles/12512180-use-skills-in-claude).

Then tell Claude something like "I have an export of our invoices and I want to
know where they get stuck."

## Try it without Claude

The code also runs from the command line. From this repo:

```bash
pip install -e .
python -m pm2mine analyse examples/invoice-approval/process_config.yaml --out findings.md
```

There are two examples, both with made-up data. I put a slow step and some skipped
steps in each one, so you can check that the report finds them.

| Example | Shape of the export | The slow step |
|---|---|---|
| `examples/invoice-approval` | one row per invoice, dates only | approval takes 4 working days |
| `examples/bike-repair` | one row per step, with times | the repair takes 3 working days |

| Command | What it does |
| --- | --- |
| `python -m pm2mine profile FILE` | describes an export and says if it can be used |
| `python -m pm2mine validate CONFIG` | checks a config before you run it |
| `python -m pm2mine analyse CONFIG --out REPORT.md` | runs everything and writes the report |
| `python -m pm2mine generate CONFIG --out DIR` | writes the smaller skill for your process |

## Settings to get right

Everything about your process goes in one file, `process_config.yaml`. Claude
writes it with you, and you can open it and change it. The numbers come out wrong
if one of these is wrong:

- **Date order.** 03/02/2026 can be 3 February or March 2. If no date in the file
  settles it, the report tells you which one it used.
- **What a timestamp means.** It can be when the step started, when it finished,
  or when somebody typed it in.
- **Working hours.** Without them, every night and weekend counts as a delay.
  Night shifts work too.
- **Unfinished cases.** They are counted separately, so an invoice that is still
  waiting isn't reported as one that skipped a step.
- **The smallest sample.** With fewer than 20 cases, the report doesn't give a
  typical time. You can change the 20.

[The config guide](skills/pm2-process-mining/references/stage-3-data-processing.md)
explains every setting.

## What it can't do

- It has one set of working hours for the whole week, so shorter Saturdays can't
  be described exactly.
- It can't tell real waiting from late data entry. The report ends with questions
  that only you can answer.
- It suggests what to look at. It doesn't change your process.

## Why PM²

PM² is a method for process mining projects, from
[van Eck, Lu, Leemans and van der Aalst (2015)](https://doi.org/10.1007/978-3-319-19069-3_19).
It has six stages, and this skill covers the first five. The sixth is improving
the process, which is up to you.

I used it because it spends as much time on choosing the question and checking the
answer as it does on the algorithms.

## What is in here

```
skills/pm2-process-mining/   the skill, which works on its own
  SKILL.md                     what Claude follows
  references/                  eight guides it reads when it needs them
  scripts/mine.py              runs the code without installing it
  scripts/pm2mine/             the analysis code
examples/                    two configs with made-up exports
tests/
```

To run the tests:

```bash
pip install -e ".[dev]"
pytest
```

[pm4py](https://pypi.org/project/pm4py/) is optional. With it, the report also gives
a score for how closely the cases follow your flow. The tests that need it are
skipped when it isn't installed.

## Licence

MIT. You can use it, change it and share it.
