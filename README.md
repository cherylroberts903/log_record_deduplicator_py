# log_record_deduplicator_py

A `logging.Handler` that drops repeated identical messages and emits a count summary after a quiet period.

## Usage

```python
import logging
from log_record_deduplicator_py import DeduplicatingHandler

sink = logging.StreamHandler()
handler = DeduplicatingHandler(wrapped=sink, window=5.0)
logger = logging.getLogger("app")
logger.addHandler(handler)
logger.setLevel(logging.INFO)

logger.info("disk full")  # passes through
logger.info("disk full")  # suppressed
logger.info("disk full")  # suppressed
# ... 5 seconds of quiet ...
logger.info("still running")  # triggers summary: "[2 similar messages suppressed] disk full"
```

## Why this exists

Log storms — a single failure repeating thousands of times per second — can
flood storage, drown out unrelated messages, and make incident response
harder. This handler collapses identical consecutive messages into one
initial line plus a later count, trading a small delay in reporting the
exact repetition count for a drastically smaller log volume.

The trade-off: the summary is only emitted when a *different* message
arrives or when the handler is flushed/closed. If the process crashes
before that, the suppressed count is lost. That is acceptable for log
hygiene but not for auditing.

## Edge case to know about

The deduplication key includes the log level, logger name, and the
formatted message. Two records with the same text but different levels or
logger names are treated as distinct and both pass through. This is
deliberate: a warning and an error with the same text usually mean
different things.

## API

- `DeduplicatingHandler(wrapped=None, window=5.0, clock=time.monotonic)`
  - `wrapped`: handler to forward records to, or `None` to discard.
  - `window`: seconds of quiet before a summary is emitted. Must be > 0.
  - `clock`: callable returning seconds; defaults to `time.monotonic`.
    Pass a fake clock in tests for determinism.

## Design notes

The window stores values eagerly rather than keeping running aggregates. Running
sums drift with floating point over long streams, and recomputing from a small
buffer is cheap enough that the drift is not worth the speed.

