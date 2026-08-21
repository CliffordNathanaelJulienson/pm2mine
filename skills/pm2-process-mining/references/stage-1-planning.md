# Stage 1 — planning

Get three things before opening a file. Everything downstream is built on them,
and each one is cheap to ask and expensive to assume.

## What one case is

A case is the thing that moves through the process. A job, an order, a ticket, a
patient visit, a claim. Every number in the report is per case, so getting this
wrong makes the whole report answer a different question.

Ask it plainly: **"If I asked how many of these you did last month, what would
you be counting?"**

Watch for two traps.

A user who says "customers" usually means orders. One customer with forty orders
is forty cases, not one, and mining at the customer level measures a
relationship rather than a process.

A user whose process nests — an order containing several line items, each
shipped separately — has to pick a level. Ask which one they can act on. The
level they can change is the level worth mining.

## What the steps are

Get the user to talk through one case from beginning to end, in their own words.
Do not offer a list for them to agree with; people agree with lists.

Write down what they say verbatim first, then reconcile it with the column names
later. The gap between the two is often the most interesting thing in the
engagement.

Ask what starts a case and what finishes one. "Finished" is needed for the
config's `end_states` and decides which cases are counted as still in flight.

## What they actually want to know

Push until the question is answerable. Vague requests produce vague reports that
nobody acts on.

| They say | Ask |
| --- | --- |
| "Show me insights" | "If the report told you one thing, what would make it worth reading?" |
| "We're too slow" | "Slow compared to what? What would fast look like?" |
| "Things fall through the cracks" | "When one does, how do you find out?" |
| "I want to see the process" | "Is there a step you already suspect?" |

A suspicion is a gift. It gives the analysis something to confirm or refute, and
a refuted suspicion is a real finding.

## When they are vague about the data

Common, and not a problem. Do not ask what shape their data is in — they will
not know, and the profiler answers it in seconds.

Ask instead:

- "What do you use to keep track of these?"
- "Can you get anything out of it as a spreadsheet?"
- "Roughly how far back does it go?"

If they cannot answer the first, ask what they look at when they want to know
where a job stands. That is the system, whatever they call it.

If nothing exists but a shared spreadsheet, that is often fine. Hand-kept
spreadsheets are usually wide-shaped, which reshapes cleanly.

## What to write down

By the end of this stage you should have:

- one sentence naming the process
- what one case is, in the user's words
- the steps, in the user's words
- what counts as finished
- the question the report has to answer
- what tool the data comes out of

That is the raw material for `process_config.yaml`. Nothing here needs the file.
