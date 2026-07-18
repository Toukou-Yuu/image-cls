from __future__ import annotations

import time

from image_index.application.worker_protocol import WorkProgress, WorkRequest, WorkResult
from image_index.worker.gateway import SpawnWorkerGateway


def test_spawn_worker_completes_fake_lifecycle() -> None:
    gateway = SpawnWorkerGateway(capacity=32)
    events: list[object] = []
    gateway.start()
    try:
        gateway.submit(WorkRequest(job_id="worker-test", scenario="success"))
        deadline = time.monotonic() + 6
        while time.monotonic() < deadline and not any(isinstance(e, WorkResult) for e in events):
            gateway.drain(events.append)
            time.sleep(0.03)
        assert any(isinstance(event, WorkProgress) for event in events)
        assert any(isinstance(event, WorkResult) for event in events)
    finally:
        gateway.shutdown()
