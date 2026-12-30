# Stage 2: extraction

Get the export, look at it, and decide whether there is anything in it.

## Asking for the file

Ask for everything, not a sample. Filters applied on the way out are invisible
afterwards, and they change every count.

Two things worth saying out loud:

- **Do not tidy it first.** Cleaning up before exporting destroys the very
  irregularities worth finding. A messy export is a better input than a neat one.
- **Send the raw export**, not a summary, pivot table, or chart.

If they do not know how to produce one, `export-guides.md` covers what to look
for.

## Profiling

```bash
python scripts/mine.py profile path/to/export.csv
```

For a spreadsheet with several tabs, name the one to read:

```bash
python scripts/mine.py profile path/to/export.xlsx --sheet "Jobs"
```

The output gives every column, what it reads as, how full it is, how many
distinct values it holds, and which columns look like the case id, the activity
and the timestamps. Read it with the user's description in mind. Columns whose
names mean nothing to you often mean something obvious to them, so ask.

## The readiness gate

The verdict is `ready` or `unusable`. It is not advisory.

`unusable` comes with reasons and guidance written for a non-technical reader.
Pass both on in the user's own terms and stop. Do not look for a way around it,
do not offer a partial analysis, and do not fall back to describing the file as
though that were the deliverable.

Four things trigger a refusal:

- **A status snapshot.** One row per case, a status column, a last-updated date.
  A created date or a due date beside them does not make it minable.
  The history was overwritten every time a case moved. See `data-shapes.md`.
- **One date per case.** A single dated point is not a sequence.
- **No dates at all.** Nothing to put in order.
- **No case column.** Every row unique, or every row identical. Nothing to group.

The case column is a guess, and the guess can be wrong. A log that numbers its
own rows, or a column with an unusual name, can hide the real one. If the user
can point at the right column, profile again with it:

```bash
python scripts/mine.py profile path/to/export.csv --case-column ticket_no
```

Then set `shape.case_column` to the same name. The config decides from there. If
the file is still refused with the right case column, it cannot be used.

## When the file is refused

This is a real outcome, not a failure. Give them:

1. What the file holds, plainly. One row per case, showing where each stands now.
2. Why that cannot answer their question. The earlier steps are gone.
3. What to change. Usually: stop overwriting the status, write a new row instead.
4. That starting today works. A few months of history is enough to run this.

Then offer to check a different export. Systems that overwrite a status often
keep an audit log elsewhere, and that log is exactly what is needed.

## Several files

`source.path` takes a glob, so monthly exports stack:

```yaml
source:
  path: "exports/repairs_*.csv"
```

Every matching file is read and concatenated. This is why next month's export
works without editing anything, and why the file naming should stay consistent.
