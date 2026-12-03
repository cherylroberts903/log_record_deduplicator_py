import logging
import unittest

from log_record_deduplicator_py import DeduplicatingHandler


class FakeClock:
    """A deterministic clock for testing."""

    def __init__(self, start: float = 0.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeHandler(logging.Handler):
    """Captures records that pass through."""

    def __init__(self) -> None:
        super().__init__()
        self.records = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


class DeduplicatingHandlerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.clock = FakeClock()
        self.sink = FakeHandler()
        self.handler = DeduplicatingHandler(
            wrapped=self.sink, window=5.0, clock=self.clock
        )
        self.logger = logging.getLogger("test_dedup")
        self.logger.handlers = [self.handler]
        self.logger.setLevel(logging.DEBUG)
        self.logger.propagate = False

    def test_first_message_passes_through(self) -> None:
        self.logger.info("hello")
        self.assertEqual(len(self.sink.records), 1)
        self.assertEqual(self.sink.records[0].getMessage(), "hello")

    def test_duplicate_messages_are_suppressed(self) -> None:
        self.logger.info("hello")
        self.logger.info("hello")
        self.logger.info("hello")
        # Only the first should have passed through immediately.
        self.assertEqual(len(self.sink.records), 1)

    def test_summary_emitted_after_quiet_window(self) -> None:
        self.logger.info("hello")
        self.logger.info("hello")
        self.logger.info("hello")
        self.clock.advance(6.0)
        self.logger.info("other")
        # The summary for "hello" should have been emitted before "other".
        messages = [r.getMessage() for r in self.sink.records]
        self.assertEqual(
            messages,
            ["hello", "[2 similar messages suppressed] hello", "other"],
        )

    def test_no_summary_when_no_duplicates(self) -> None:
        self.logger.info("hello")
        self.clock.advance(6.0)
        self.logger.info("other")
        messages = [r.getMessage() for r in self.sink.records]
        self.assertEqual(messages, ["hello", "other"])

    def test_different_levels_are_not_duplicates(self) -> None:
        self.logger.info("hello")
        self.logger.warning("hello")
        self.assertEqual(len(self.sink.records), 2)

    def test_different_loggers_are_not_duplicates(self) -> None:
        other_logger = logging.getLogger("test_dedup_other")
        other_logger.handlers = [self.handler]
        other_logger.setLevel(logging.DEBUG)
        other_logger.propagate = False
        self.logger.info("hello")
        other_logger.info("hello")
        self.assertEqual(len(self.sink.records), 2)

    def test_flush_emits_pending_summaries(self) -> None:
        self.logger.info("hello")
        self.logger.info("hello")
        self.handler.flush()
        messages = [r.getMessage() for r in self.sink.records]
        self.assertEqual(
            messages, ["hello", "[1 similar messages suppressed] hello"]
        )

    def test_flush_is_idempotent(self) -> None:
        self.logger.info("hello")
        self.logger.info("hello")
        self.handler.flush()
        self.handler.flush()
        messages = [r.getMessage() for r in self.sink.records]
        self.assertEqual(
            messages, ["hello", "[1 similar messages suppressed] hello"]
        )

    def test_window_must_be_positive(self) -> None:
        with self.assertRaises(ValueError):
            DeduplicatingHandler(window=0)

    def test_no_wrapped_handler_discards_records(self) -> None:
        handler = DeduplicatingHandler(wrapped=None, clock=self.clock)
        logger = logging.getLogger("test_no_wrapped")
        logger.handlers = [handler]
        logger.setLevel(logging.DEBUG)
        logger.propagate = False
        logger.info("hello")
        logger.info("hello")
        self.clock.advance(6.0)
        logger.info("other")
        # No exception; nothing to assert about output.

    def test_close_flushes_and_closes_wrapped(self) -> None:
        self.logger.info("hello")
        self.logger.info("hello")
        self.handler.close()
        messages = [r.getMessage() for r in self.sink.records]
        self.assertEqual(
            messages, ["hello", "[1 similar messages suppressed] hello"]
        )


if __name__ == "__main__":
    unittest.main()
