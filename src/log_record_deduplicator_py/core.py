import logging
import time
from typing import Callable, Dict, Optional


class DeduplicatingHandler(logging.Handler):
    """A logging handler that drops repeated identical messages.

    When the same log record (level, logger name, and formatted message) is
    emitted repeatedly within ``window`` seconds, only the first record is
    passed to the wrapped handler. Once no duplicate has arrived for
    ``window`` seconds, a summary record is emitted stating how many
    duplicates were suppressed.

    The handler uses a monotonic clock by default to avoid issues with
    system clock adjustments. Tests can inject a deterministic clock via
    the ``clock`` argument.

    Args:
        wrapped: The handler that ultimately receives the deduplicated
            records. If ``None``, records are discarded (useful for
            testing or for counting only).
        window: Seconds of quiet time after which a summary is emitted.
            Must be positive.
        clock: A callable returning the current time in seconds. Defaults
            to ``time.monotonic``.
    """

    def __init__(
        self,
        wrapped: Optional[logging.Handler] = None,
        window: float = 5.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        super().__init__()
        if window <= 0:
            raise ValueError("window must be positive")
        self._wrapped = wrapped
        self._window = window
        self._clock = clock
        # Maps key -> (count, last_seen_time)
        self._pending: Dict[str, tuple] = {}

    def emit(self, record: logging.LogRecord) -> None:
        """Process a log record, suppressing duplicates.

        This method is called by the logging framework. It never raises;
        formatting errors are handled by ``handleError``.
        """
        try:
            self._expire_pending()
            key = self._make_key(record)
            now = self._clock()
            if key in self._pending:
                count, _ = self._pending[key]
                self._pending[key] = (count + 1, now)
            else:
                self._pending[key] = (0, now)
                self._pass_through(record)
        except Exception:
            self.handleError(record)

    def _make_key(self, record: logging.LogRecord) -> str:
        """Return a string that uniquely identifies the logical message.

        The key includes the level, logger name, and formatted message so
        that two records with the same text but different levels or
        loggers are not considered duplicates.
        """
        return f"{record.levelno}\x00{record.name}\x00{self.format(record)}"

    def _pass_through(self, record: logging.LogRecord) -> None:
        """Send a record to the wrapped handler, if any."""
        if self._wrapped is not None:
            self._wrapped.handle(record)

    def _expire_pending(self) -> None:
        """Emit summaries for any keys whose quiet window has elapsed."""
        now = self._clock()
        expired = [
            key
            for key, (_, last_seen) in self._pending.items()
            if now - last_seen >= self._window
        ]
        for key in expired:
            count, _ = self._pending.pop(key)
            if count > 0:
                self._emit_summary(key, count)

    def _emit_summary(self, key: str, count: int) -> None:
        """Create and forward a summary record for a suppressed group."""
        levelno_str, name, message = key.split("\x00", 2)
        levelno = int(levelno_str)
        summary = logging.LogRecord(
            name=name,
            level=levelno,
            pathname="",
            lineno=0,
            msg=f"[{count} similar messages suppressed] {message}",
            args=(),
            exc_info=None,
        )
        self._pass_through(summary)

    def flush(self) -> None:
        """Flush the wrapped handler and emit any remaining summaries."""
        for key in list(self._pending):
            count, _ = self._pending.pop(key)
            if count > 0:
                self._emit_summary(key, count)
        if self._wrapped is not None:
            self._wrapped.flush()

    def close(self) -> None:
        """Flush pending summaries and close the wrapped handler."""
        self.flush()
        if self._wrapped is not None:
            self._wrapped.close()
        super().close()
