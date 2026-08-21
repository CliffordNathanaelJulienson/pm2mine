# When a finding is the logging, not the process

The most common process mining mistake is measuring the recording system and
calling it the process. Read this before stating a conclusion out loud.

## A bottleneck that is a data-entry habit

**Looks like:** a long, consistent wait between two steps.

**Might be:** nobody updates the system until the end of the day, or Friday
afternoon, or when the paperwork comes back to the office.

**Check:** look at the distribution of the *time of day* and *day of week* of the
later step. Real work spreads out. Data entry clusters — at 17:00, or on
Mondays, or in one weekly batch.

**Ask:** "When that field gets filled in, has the work just happened, or does
someone update it later?"

## Rework that is a duplicate row

**Looks like:** a step happening twice in the same case.

**Might be:** the same event recorded twice, a synchronisation running twice, or
somebody saving the form again.

**Check:** the report counts exact duplicates it collapsed. If that number is
high, the rework figure is suspect. Look at whether the repeats sit minutes apart
or days apart. Minutes is usually a system artefact; days is usually real.

## A deviation that is a gap in the recording

**Looks like:** a mandatory step missing from many cases.

**Might be:** the step happens but is not recorded, or is recorded somewhere this
export does not reach.

**Check:** if a step is missing from nearly every case, it is almost certainly a
logging gap rather than a process everyone skips. Ask whether that step has a
field at all.

## A fast case that never finished

**Looks like:** unusually short end-to-end durations.

**Might be:** cases that were cancelled, merged, or abandoned, and stopped moving
rather than completing.

**Check:** `cases.incomplete` keeps unfinished cases out of the timings, but only
catches cases that never reached an end state. A cancelled case that got marked
"Closed" looks finished. Ask whether there is a cancellation status, and consider
excluding it.

## A process that changed halfway through

**Looks like:** high variant counts, or conformance that is bad for no clear
reason.

**Might be:** a system change, a new procedure, or a new person mid-period.

**Check:** split the window in half and compare. If the two halves differ
sharply, report them separately. One average across a change describes a process
that never existed.

## A bottleneck outside their control

**Looks like:** a long wait at a step involving a supplier, a customer, or
another department.

**Might be:** exactly what it appears to be, and still worth reporting — but as
information, not as something to fix. Waiting for a customer to approve a quote
is not inefficiency. Not knowing it takes eleven days is.

## The stated flow is the problem

**Looks like:** very low conformance.

**Almost always is:** an incomplete or slightly wrong description. The report
sets `model_suspect` and prints the most common real path next to the stated one.
Compare them before saying anything about the process.

Fix the model and rerun. If conformance stays bad against a flow the user is sure
about, then it is a finding.

## Two questions worth asking every time

**"Would you have guessed that?"** If they would, it is not a finding, however
large the number.

**"What would you do if it were true?"** If the answer is nothing, it does not
belong near the top of the report.
