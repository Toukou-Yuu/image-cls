from __future__ import annotations

import queue
import time
from multiprocessing.queues import Queue
from typing import Any

from image_index.application.worker_protocol import (
    PreprocessFailure,
    PreprocessRequest,
    PreprocessResult,
    PreprocessStarted,
    WorkControl,
    WorkFailure,
    WorkProgress,
    WorkRequest,
    WorkResult,
)
from image_index.domain.jobs import HAPPY_PATH, JobState
from image_index.infrastructure.filesystem.preprocessing import PreprocessError, preprocess_image


def _cancelled(control_queue: Queue[Any], job_id: str) -> bool:
    cancelled = False
    while True:
        try:
            control = control_queue.get_nowait()
        except queue.Empty:
            break
        if isinstance(control, WorkControl) and control.job_id == job_id:
            cancelled = control.action == "cancel"
    return cancelled


def fake_worker_main(
    request_queue: Queue[Any],
    event_queue: Queue[Any],
    control_queue: Queue[Any],
) -> None:
    while True:
        request = request_queue.get()
        if request is None:
            return
        if isinstance(request, PreprocessRequest):
            event_queue.put(PreprocessStarted(request.job_id))
            try:
                result = preprocess_image(request.observation.absolute_path, request.options)
            except PreprocessError as error:
                event_queue.put(
                    PreprocessFailure(
                        request.job_id,
                        error.error_type,
                        str(error),
                        error.retryable,
                    )
                )
            except OSError as error:
                event_queue.put(PreprocessFailure(request.job_id, "FILE_IO", str(error), True))
            else:
                event_queue.put(PreprocessResult(request.job_id, request.observation, result))
            continue
        if not isinstance(request, WorkRequest):
            continue
        for index, state in enumerate(HAPPY_PATH[1:], start=1):
            time.sleep(0.09)
            if _cancelled(control_queue, request.job_id):
                event_queue.put(WorkProgress(request.job_id, JobState.CANCELLED, index / 8))
                break
            if request.scenario == "failure" and state == JobState.EMBEDDING:
                event_queue.put(
                    WorkFailure(
                        request.job_id,
                        "DEMO_PROVIDER_TIMEOUT",
                        "模拟 Provider 超时",
                        True,
                    )
                )
                break
            event_queue.put(WorkProgress(request.job_id, state, index / 7))
        else:
            event_queue.put(WorkResult(request.job_id))
