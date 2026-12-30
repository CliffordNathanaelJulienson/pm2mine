# The three shapes an export comes in

Only the first two can be mined. Telling them apart is the first real decision.

## Long: one row per event

```
ticket_id,event,event_time
T-1,Bike dropped off,2026-03-02 09:15
T-1,Estimate given,2026-03-02 14:40
T-1,Repair done,2026-03-04 11:05
T-2,Bike dropped off,2026-03-03 10:00
```

The natural shape for an event log, and what audit logs and history tables
produce. Ready as it is.

```yaml
shape:
  layout: long
  case_column: "ticket_id"
  activity_column: "event"
  timestamp_column: "event_time"
```

The giveaway: the case id repeats down the column.

## Wide: one row per case, a dated column per milestone

```
ticket_id,dropped_at,estimated_at,repaired_at,picked_up_at
T-1,2026-03-02,2026-03-02,2026-03-04,2026-03-04
T-2,2026-03-03,2026-03-03,,
```

The most common shape in small operations, and what a hand-kept spreadsheet
almost always looks like. Every dated column is a step; the date is when it
happened; a blank means it has not happened.

```yaml
shape:
  layout: wide
  case_column: "ticket_id"
  milestone_columns:
    dropped_at: "Bike dropped off"
    estimated_at: "Estimate given"
    repaired_at: "Repair done"
    picked_up_at: "Customer picked up"
```

Unpivoting is mechanical, but two things need attention.

**Blanks are not missing data.** A blank means the step has not happened. Those
cases are in flight, which is what `cases.incomplete` is for.

**Same-day ties are the norm.** Dates without times mean several steps often
share a timestamp, and something has to order them. That is
`timestamps.tie_break`, and on a wide export it decides real numbers rather than
edge cases. With a stated flow, `normative_order` is usually right. Say out loud
that it is an assumption.

### The same shape in an office

```
invoice_no,received_on,checked_on,approved_on,paid_on
INV-001,05/01/2026,06/01/2026,12/01/2026,14/01/2026
INV-002,06/01/2026,07/01/2026,13/01/2026,
```

Nothing changes except the names. These dates are day first, which is
`timestamps.format: day_first`.

## Snapshot: one row per case, a status, a last-updated date

```
ticket_id,status,last_updated
T-1,Repair done,2026-03-04
T-2,Estimate given,2026-03-03
```

**Cannot be mined.** Every time a case moved on, the status was overwritten. The
file holds where each case stands today and nothing about how it got there. The
`last_updated` column dates the most recent change only. A `created_at` or a
`due_date` beside it does not help, because neither one is a step in between.

There is no clever reconstruction. Two cases that took wildly different routes to
"Repair done" are identical rows here. Anything reported from this would be
invented.

What to tell the user:

- Keep the history instead of replacing it, with a new row per status change.
- Or add a dated column per step to the same table, which turns it wide.
- Or look for an audit log, activity feed, or status-change export elsewhere in
  the tool. That is often exactly the long-shaped file needed.
- Starting to record from today still works. Come back in a few months.

## Shapes that need work first

**One row per case with several statuses in one text field**
("Quoted; Approved; Installed"). Split into columns first, then treat as wide.

**Several files that each hold part of the process.** Joining them is a data
task before this one. Do it in the source system if possible, so the join is
repeatable next month.

**A row per case with start and end but nothing between.** Two events per case.
It will mine, but only tells you total duration. Say so plainly rather than
producing a two-node diagram and calling it a process model.
