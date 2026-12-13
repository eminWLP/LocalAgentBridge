"""Non-blocking QThread controller for local inference and inspection tasks."""

from __future__ import annotations

from collections.abc import Callable
from threading import Event
from typing import Any


class TaskRunController:
    """Manages a single background QThread task with safe cancellation and shutdown."""

    def __init__(self, parent: Any = None) -> None:
        self._parent = parent
        self._thread: Any = None
        self._worker: Any = None
        self._cancel_event: Event | None = None

    @property
    def is_running(self) -> bool:
        return self._thread is not None and bool(self._thread.isRunning())

    def cancel(self) -> None:
        """Signal the active worker to abort via its cancel_event."""
        if self._cancel_event is not None:
            self._cancel_event.set()

    def start(
        self,
        fn: Callable[[Event], Any],
        *,
        on_result: Callable[[Any], None],
        on_error: Callable[[str], None],
        on_finished: Callable[[], None] | None = None,
    ) -> None:
        """Execute *fn(cancel_event)* on a dedicated QThread without blocking the UI."""
        if self.is_running:
            return

        from PySide6 import QtCore

        cancel_event = Event()
        self._cancel_event = cancel_event

        class _Worker(QtCore.QObject):
            succeeded = QtCore.Signal(object)
            failed = QtCore.Signal(str)
            done = QtCore.Signal()

            @QtCore.Slot()
            def run(self) -> None:
                try:
                    result = fn(cancel_event)
                    self.succeeded.emit(result)
                except Exception as exc:
                    self.failed.emit(str(exc))
                finally:
                    self.done.emit()

        thread = QtCore.QThread(self._parent)
        worker = _Worker()
        worker.moveToThread(thread)

        self._thread = thread
        self._worker = worker

        def _cleanup() -> None:
            if self._thread is thread:
                self._thread = None
                self._worker = None
                self._cancel_event = None
            worker.deleteLater()
            thread.deleteLater()
            if on_finished is not None:
                on_finished()

        thread.started.connect(worker.run)
        worker.succeeded.connect(on_result)
        worker.failed.connect(on_error)
        worker.done.connect(thread.quit)
        thread.finished.connect(_cleanup)
        thread.start()

    def shutdown(self, timeout_ms: int = 3000) -> None:
        """Cancel any active worker and wait cleanly for thread exit on window close."""
        self.cancel()
        if self._thread is not None and bool(self._thread.isRunning()):
            self._thread.quit()
            self._thread.wait(timeout_ms)
