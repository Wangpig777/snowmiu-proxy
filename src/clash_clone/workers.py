"""QThread workers.

pyside6_desktop rule 9: never emit Qt signals from ThreadPoolExecutor
workers.  Here every background job runs inside a QThread subclass and
signals are emitted from that QThread's ``run()``; receivers live on the
GUI thread, so delivery is queued.  No thread pools are used at all.
"""
from __future__ import annotations

import subprocess
from typing import Any, Callable

from PySide6.QtCore import QThread, Signal


class FunctionWorker(QThread):
    """Run ``fn(*args, **kwargs)`` off the GUI thread."""

    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, fn: Callable[..., Any], *args: Any, parent=None, **kwargs: Any):
        super().__init__(parent)
        self._fn = fn
        self._args = args
        self._kwargs = kwargs

    def run(self) -> None:  # noqa: D102 - QThread entry point
        try:
            result = self._fn(*self._args, **self._kwargs)
        except Exception as exc:  # surfaced to the UI, never swallowed
            self.failed.emit(str(exc))
            return
        self.succeeded.emit(result)


class DelayWorker(QThread):
    """Measure node delays one by one, reporting progress per node."""

    progress = Signal(str, int)  # node name, delay ms (-1 = failed)
    finished_all = Signal(dict)
    failed = Signal(str)

    def __init__(self, measure: Callable[[str], int], nodes: list[str], parent=None):
        super().__init__(parent)
        self._measure = measure
        self._nodes = list(nodes)

    def run(self) -> None:
        results: dict[str, int] = {}
        for node in self._nodes:
            if self.isInterruptionRequested():
                break
            try:
                delay = int(self._measure(node))
            except Exception:
                delay = -1
            results[node] = delay
            self.progress.emit(node, delay)
        self.finished_all.emit(results)


class CoreLogReader(QThread):
    """Pump core stdout lines into the log page."""

    line_received = Signal(str)
    process_exited = Signal(int)

    def __init__(self, process: subprocess.Popen, parent=None):
        super().__init__(parent)
        self._process = process

    def run(self) -> None:
        stream = self._process.stdout
        if stream is not None:
            for line in stream:
                self.line_received.emit(line.rstrip("\r\n"))
        code = self._process.wait()
        self.process_exited.emit(code)
