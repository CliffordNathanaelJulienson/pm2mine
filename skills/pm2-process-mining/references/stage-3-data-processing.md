# Stage 3: writing the config

`process_config.yaml` is the interface. Write it with the user rather than for
them: it is meant to be read and hand-edited by somebody who does not write code,
and it is the only thing that makes their generated skill theirs.

Go field by field. The ones that need the user's judgement are marked. The examples
use a repair shop, and `data-shapes.md` has an office one.

## process

```yaml
process:
  name: "Bike repair jobs"
  description: "Drop-off through customer pickup"
  config_version: 1
```

The name titles the report and becomes the generated skill's name.

## source

```yaml
source:
  path: "exports/repairs_*.csv"
  format: csv          # csv | xlsx
  sheet: null          # xlsx only
  encoding: utf-8
```

Use a glob, so next month's export works without editing the config. A relative
path is looked for in the current folder first, then beside the config.

CSV files can use commas, semicolons, tabs or `|`. If the file does not open as
`utf-8`, try `cp1252`, which older Excel files often use.

## shape

See `data-shapes.md`. Long needs `activity_column` and `timestamp_column`; wide
needs `milestone_columns`. Setting both is an error, not a preference.

## timestamps (judgement)

```yaml
timestamps:
  format: auto           # auto | day_first | month_first | '%d/%m/%Y %H:%M'
  timezone: "America/Toronto"
  granularity: day       # day | minute | second
  semantics: completion  # start | completion | recorded
  tie_break: normative_order
```

**`format` decides whether 03/02/2026 is 3 February or March 2.** `auto` looks
through the whole column for a date that can only be read one way, such as
13/02/2026. If there is none, it reads month first and says so in the report. Ask
the user and set it by hand. Dates that do not fit the order are dropped and
counted.

**`timezone` is needed when the times carry UTC offsets that change**, which
happens in any export that crosses a clock change. Everything is moved to that
zone's local time.

**`semantics` is the field most often wrong.** Ask directly: *"When the date next
to 'Repair done' is filled in, is that when the repair started, when it finished,
or when somebody got round to typing it in?"*

- `completion`: the gap runs from the end of one step to the end of the next, so it
  holds the waiting and the next step's own work.
- `start`: the gap holds this step's own work and the waiting after it.
- `recorded`: the gap measures the admin habit as much as the process. Say so
  in the report rather than hiding it.

Mixed semantics across steps are common and worth writing into
`process.description` so the report carries the caveat.

`tie_break` matters whenever `granularity: day`, because same-day steps then
share a timestamp. `normative_order` needs a stated flow.

## activities

```yaml
activities:
  canonical: ["Bike dropped off", "Estimate given", "Repair done"]
  aliases:
    "dropped off": "Bike dropped off"
    "DROPPED OFF": "Bike dropped off"
  drop: ["Note added"]
```

`canonical` is the vocabulary everything else refers to. Use the user's words,
not the column names.

Anything in the data but not listed is kept and reported as
unrecognised. Ask the user about each one: is it a real step, a spelling of one
already listed, or noise?

Drop only what is not part of the process. A step that complicates the picture
still belongs in the report.

## calendar (judgement)

```yaml
calendar:
  duration_basis: business
  working_days: [mon, tue, wed, thu, fri]
  working_hours: ["09:00", "17:00"]
  holidays: ["2026-07-01"]
```

Default to `business`. On a weekday operation, wall clock counts 168 hours a week
where a nine-to-five office works 40, so nights and weekends show up as delay.

Use `wall_clock` only when the process runs around the clock, or when the
user cares about calendar time as the customer experiences it. If it is the
latter, say which one the report is measuring.

Hours that end before they start, such as `["22:00", "06:00"]`, are a night shift.
The whole shift belongs to the day it starts on. There is one set of hours for
every working day, so a business with different hours on Saturdays has to pick the
closest fit and say so.

Ask for real working days. A shop open Tuesday to Saturday gets wrong numbers
from the Monday-to-Friday default.

## normative_flow (ask, never infer)

```yaml
normative_flow:
  - "Bike dropped off"
  - "Estimate given"
  - optional: "Parts ordered"
  - "Repair done"
  - "Customer picked up"
repeatable: ["Parts ordered"]
```

Three forms:

- a plain name: happens, in this position
- `optional: Name`: may not happen
- `parallel: [A, B]`: both happen, in no fixed order

`repeatable` lists steps that may happen more than once without it counting as
rework.

Leave `normative_flow` out entirely if the user cannot state the order. Discovery,
timing and rework all still run, and the report says conformance was skipped and
why. That is much better than inventing a model.

Never build this from the data. Discovering a model from the log and checking the
log against it proves nothing.

## cases (judgement)

```yaml
cases:
  window: ["2026-01-01", "2026-06-30"]
  incomplete: flag
  incomplete_rule: last_activity_not_in_end_states
  end_states: ["Customer picked up"]
```

Every export catches work mid-flight. A job quoted last week and not yet invoiced
looks like a deviation with a missing final step, and drags throughput toward
zero.

- `flag`: counted separately, kept out of the timings and the flow check, and
  still shown in the list of paths. The default, and right
  almost always.
- `exclude`: dropped entirely. Use when the user only wants finished work.
- `include`: mixed into the timings and the flow check. Only when there is a specific reason.

`end_states` is what makes any of this work. Without it nothing can be called
finished, and the report says so.

`window` filters on when a case *started*, so cases are never half-included.

## analysis

```yaml
analysis:
  min_sample_for_claim: 20
  variant_coverage: 0.80
  conformance_backend: auto
  max_cases_for_alignment: 50000
```

`min_sample_for_claim` is the guard on small logs. Below it the report says "not
enough" rather than quoting a median over four observations. Lower it only with
the user's agreement and only with the consequence stated.

`conformance_backend: auto` uses pm4py when it is installed and the rules backend
otherwise. The report names which one ran.

## privacy

```yaml
privacy:
  hash_case_ids: false
  hash_key: null         # a private phrase, needed when hashing
  carry_attributes: ["bike_type", "mechanic"]
```

`carry_attributes` keeps extra columns on each event so they can be used in
exploratory comparisons. Keep the list short.

Turn on `hash_case_ids` when the report will be shared beyond the people who
already see the raw data. It needs a `hash_key`, because without one
anybody could hash T-0001, T-0002 and so on until they found a match. Keep the same
phrase every month so each case keeps its code, and leave the config out of what
you share. The report itself never prints case ids.

## Then check it

```bash
python scripts/mine.py validate process_config.yaml
```

Errors block. Warnings are questions, so ask the user before changing
anything.
