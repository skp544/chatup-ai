"""A background worker that waits for a conversation to pause before working."""

from __future__ import annotations

import logging
import threading
import time
from collections.abc import Callable
from typing import Any

logger = logging.getLogger(__name__)


class DebouncedWorker:
    """Runs jobs one at a time on its own thread, after a delay.

    A new job for a key replaces that key's pending job and restarts its delay.
    """

    def __init__(self, name: str, run: Callable[[Any], None]) -> None:
        self.name = name
        self._run = run
        # Key -> (when to run, job).
        self._pending: dict[str, tuple[float, Any]] = {}
        self._changed = threading.Condition()
        self._closed = False
        self._thread = threading.Thread(target=self._work, name=name, daemon=True)
        self._thread.start()

    def submit(self, key: str, job: Any, delay: float) -> None:
        """Schedule the job, replacing any pending job with the same key."""
        with self._changed:
            if self._closed:
                logger.warning("%s is shut down; dropped a job", self.name)
                return
            self._pending[key] = (time.monotonic() + delay, job)
            self._changed.notify()

    def close(self) -> None:
        """Stop taking jobs and run the pending ones without further delay."""
        with self._changed:
            self._closed = True
            self._changed.notify()

    def join(self) -> None:
        """Wait for the pending jobs to finish. Call close() first."""
        self._thread.join()

    def _work(self) -> None:
        while (job := self._next_job()) is not None:
            try:
                self._run(job)
            except Exception:
                logger.exception("Background %s update failed", self.name)

    def _next_job(self) -> Any:
        """Block until a job is due. Returns None once closed with nothing left."""
        with self._changed:
            while True:
                if not self._pending:
                    if self._closed:
                        return None
                    self._changed.wait()
                    continue
                key = min(self._pending, key=lambda k: self._pending[k][0])
                remaining = self._pending[key][0] - time.monotonic()
                if remaining <= 0 or self._closed:
                    return self._pending.pop(key)[1]
                self._changed.wait(remaining)
