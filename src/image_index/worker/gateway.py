from __future__ import annotations

import multiprocessing
import queue
import time
from collections.abc import Callable
from contextlib import suppress
from multiprocessing.context import SpawnContext
from multiprocessing.queues import Queue
from typing import Any

from image_index.application.worker_protocol import (
    PreprocessFailure,
    PreprocessRequest,
    PreprocessResult,
    PreprocessStarted,
    WorkControl,
    WorkFailure,
    WorkRequest,
    WorkResult,
    WorkSubmissionStatus,
)
from image_index.worker.process import fake_worker_main


class SpawnWorkerGateway:
    def __init__(self, capacity: int) -> None:
        self._context: SpawnContext = multiprocessing.get_context("spawn")
        self._requests: Queue[Any] = self._context.Queue(maxsize=capacity)
        self._events: Queue[Any] = self._context.Queue(maxsize=capacity)
        self._controls: Queue[Any] = self._context.Queue(maxsize=capacity)
        self._process: Any = None
        self._active_job_id: str | None = None
        self._active_started_at: float | None = None
        self._active_timeout: int | None = None
        self._timeouts: dict[str, int] = {}

    def start(self) -> None:
        if self._process is not None and self._process.is_alive():
            return
        self._process = self._context.Process(
            target=fake_worker_main,
            args=(self._requests, self._events, self._controls),
            name="image-index-fake-worker",
            daemon=True,
        )
        self._process.start()

    def submit(self, request: object) -> WorkSubmissionStatus:
        if not isinstance(request, (WorkRequest, PreprocessRequest)):
            raise TypeError("SpawnWorkerGateway accepts typed work requests only")
        try:
            self._requests.put_nowait(request)
        except queue.Full:
            return WorkSubmissionStatus.BACKPRESSURE
        if isinstance(request, PreprocessRequest):
            self._timeouts[request.job_id] = request.options.timeout_seconds
        return WorkSubmissionStatus.ACCEPTED

    def cancel(self, job_id: str) -> None:
        self._controls.put_nowait(WorkControl(job_id=job_id, action="cancel"))

    def drain(self, callback: Callable[[object], None]) -> int:
        count = 0
        while True:
            try:
                event = self._events.get_nowait()
            except queue.Empty:
                break
            if isinstance(event, PreprocessStarted):
                self._active_job_id = event.job_id
                self._active_started_at = time.monotonic()
                self._active_timeout = self._timeouts.get(event.job_id)
            elif isinstance(event, (PreprocessResult, PreprocessFailure, WorkResult, WorkFailure)):
                if getattr(event, "job_id", None) == self._active_job_id:
                    active_job_id = self._active_job_id
                    if active_job_id is not None:
                        self._timeouts.pop(active_job_id, None)
                    self._active_job_id = None
                    self._active_started_at = None
                    self._active_timeout = None
            callback(event)
            count += 1
        process = self._process
        if process is not None and not process.is_alive():
            if self._active_job_id is not None:
                callback(
                    PreprocessFailure(
                        self._active_job_id,
                        "WORKER_CRASH",
                        "preprocessing worker exited unexpectedly",
                        True,
                    )
                )
            self._active_job_id = None
            self._active_started_at = None
            self._active_timeout = None
            self._process = None
            self.start()
            count += 1
        if (
            self._active_job_id is not None
            and self._active_started_at is not None
            and self._active_timeout is not None
            and time.monotonic() - self._active_started_at > self._active_timeout
        ):
            timed_out = self._active_job_id
            if process is not None and process.is_alive():
                process.terminate()
                process.join(timeout=1.0)
            self._process = None
            self._timeouts.pop(timed_out, None)
            self._active_job_id = None
            self._active_started_at = None
            self._active_timeout = None
            callback(
                PreprocessFailure(
                    timed_out,
                    "DECODE_TIMEOUT",
                    "preprocessing exceeded its configured timeout",
                    True,
                )
            )
            self.start()
            count += 1
        return count

    def shutdown(self) -> None:
        process = self._process
        if process is None:
            return
        if process.is_alive():
            with suppress(queue.Full):
                self._requests.put_nowait(None)
            process.join(timeout=2.0)
        if process.is_alive():
            process.terminate()
            process.join(timeout=1.0)
        self._process = None
