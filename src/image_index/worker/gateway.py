from __future__ import annotations

import multiprocessing
import queue
from collections.abc import Callable
from contextlib import suppress
from multiprocessing.context import SpawnContext
from multiprocessing.queues import Queue
from typing import Any

from image_index.application.worker_protocol import WorkControl, WorkRequest
from image_index.worker.process import fake_worker_main


class SpawnWorkerGateway:
    def __init__(self, capacity: int) -> None:
        self._context: SpawnContext = multiprocessing.get_context("spawn")
        self._requests: Queue[Any] = self._context.Queue(maxsize=capacity)
        self._events: Queue[Any] = self._context.Queue(maxsize=capacity)
        self._controls: Queue[Any] = self._context.Queue(maxsize=capacity)
        self._process: Any = None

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

    def submit(self, request: object) -> None:
        if not isinstance(request, WorkRequest):
            raise TypeError("SpawnWorkerGateway accepts WorkRequest only")
        self._requests.put_nowait(request)

    def cancel(self, job_id: str) -> None:
        self._controls.put_nowait(WorkControl(job_id=job_id, action="cancel"))

    def drain(self, callback: Callable[[object], None]) -> int:
        count = 0
        while True:
            try:
                event = self._events.get_nowait()
            except queue.Empty:
                break
            callback(event)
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
