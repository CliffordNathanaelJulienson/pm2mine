# Getting the data out

Tools change their menus, so this describes what to look for rather than exact
click paths. When in doubt, have the user look for the word **export** and take
whatever CSV or Excel it offers.

## What to ask for

- **Everything, not a filtered view.** Filters applied on the way out are
  invisible afterwards, and they change every count.
- **The raw list, not a summary.** Not a pivot table, not a chart, not a report
  built for a meeting.
- **Untidied.** Cleaning up before exporting removes the irregularities worth
  finding.
- **CSV or Excel.** Both are fine.

## Ticket systems, CRMs, and job trackers

Look for two different exports, and prefer the second:

1. **The list view export.** Whatever the main table shows, one row per case.
   Usually a wide or snapshot shape. Fine if it has dated milestone columns;
   useless if it has only a current status.

2. **The history export.** Often called history, audit log, activity, timeline,
   status changes, or events. One row per change, which is exactly the long shape
   wanted. Always ask whether one exists, because many users do not know it does.

If only the list view exists and it holds a single status column, that is a
snapshot and cannot be mined. See `data-shapes.md`.

## Spreadsheets

Usually the easiest case. A hand-kept sheet with a row per job and dated columns
per step is wide-shaped and reshapes cleanly.

Watch for:

- **Header rows that are not the first row.** Title rows and blank rows above the
  header confuse the reader. Ask them to delete anything above the header.
- **Several tabs.** Name the right one with `--sheet`, or ask which holds the
  main list.
- **Merged cells and colour-coding.** Colour carries meaning that does not
  export. Ask what the colours mean, and whether that meaning exists in a column.
- **Dates stored as text**, in mixed formats. The profiler will say if a column
  did not read as dates.

## Accounting and invoicing tools

Usually good for the money end of a process (quoted, invoiced, paid) and blind
to everything before it. Fine as a partial view, but say so: a process mined from
invoicing data is a picture of the billing process, not the work.

## Databases

If the user has query access, ask for one row per status change:

```sql
SELECT case_id, status AS activity, changed_at AS timestamp
FROM case_history
ORDER BY case_id, changed_at;
```

Table names differ; the shape is what matters. If there is no history table, the
history is not being kept, and the answer is the same as for a snapshot.

## When there is nothing to export

Real, and worth handling well. Tell them plainly what to start recording:

- an identifier per case
- a row each time a case changes state, rather than an edit in place
- the date, and the time if steps happen more than once a day

Three months of that is enough to run a real analysis. Offer to come back to it.
