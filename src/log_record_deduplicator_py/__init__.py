"""Public API for log_record_deduplicator_py.

Exports:
    DeduplicatingHandler: A logging.Handler that suppresses duplicate log
        records and emits a summary when the duplicates stop arriving.
"""

from .core import DeduplicatingHandler

__all__ = ["DeduplicatingHandler"]
