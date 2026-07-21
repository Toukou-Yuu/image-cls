from __future__ import annotations

from dataclasses import dataclass

from image_index.domain.ingestion import FileObservation, StabilityState


@dataclass(slots=True)
class _PendingFile:
    signature: tuple[int, int]
    first_seen: float
    last_change: float
    samples: int


class StabilityTracker:
    def __init__(self, *, stable_seconds: float, max_wait_seconds: float) -> None:
        self._stable_seconds = stable_seconds
        self._max_wait_seconds = max_wait_seconds
        self._pending: dict[str, _PendingFile] = {}

    @staticmethod
    def _key(observation: FileObservation) -> str:
        return str(observation.absolute_path).casefold()

    def observe(self, observation: FileObservation, *, now: float) -> StabilityState:
        key = self._key(observation)
        signature = (observation.byte_size, observation.modified_ns)
        pending = self._pending.get(key)
        if pending is None:
            self._pending[key] = _PendingFile(signature, now, now, 1)
            return StabilityState.WAITING
        if now - pending.first_seen >= self._max_wait_seconds:
            self._pending.pop(key, None)
            return StabilityState.TIMED_OUT
        if pending.signature != signature:
            pending.signature = signature
            pending.last_change = now
            pending.samples = 1
            return StabilityState.WAITING
        pending.samples += 1
        if pending.samples >= 2 and now - pending.last_change >= self._stable_seconds:
            self._pending.pop(key, None)
            return StabilityState.STABLE
        return StabilityState.WAITING

    def missing(self, path: str) -> StabilityState:
        self._pending.pop(path.casefold(), None)
        return StabilityState.MISSING

    @property
    def pending_count(self) -> int:
        return len(self._pending)
