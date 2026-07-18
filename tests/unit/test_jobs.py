from __future__ import annotations

import pytest

from image_index.domain.jobs import (
    InvalidJobTransition,
    JobSnapshot,
    JobState,
    make_idempotency_key,
    retry_delay_seconds,
)


def test_happy_path_transition_updates_progress() -> None:
    job = JobSnapshot(idempotency_key="demo")
    updated = job.transition(JobState.STABILIZING, progress=0.25)
    assert updated.state is JobState.STABILIZING
    assert updated.progress == 0.25
    assert job.state is JobState.DISCOVERED


def test_invalid_transition_is_rejected() -> None:
    job = JobSnapshot(idempotency_key="demo")
    with pytest.raises(InvalidJobTransition):
        job.transition(JobState.COMPLETED)


def test_progress_is_clamped() -> None:
    job = JobSnapshot(idempotency_key="demo")
    assert job.transition(JobState.STABILIZING, progress=4.0).progress == 1.0


def test_idempotency_key_contains_all_versions() -> None:
    assert make_idempotency_key("image", "content", "clip-v1") == "image:content:clip-v1"


def test_retry_delay_uses_last_value_after_schedule_is_exhausted() -> None:
    delays = (1, 5, 30)
    assert retry_delay_seconds(1, delays) == 1
    assert retry_delay_seconds(2, delays) == 5
    assert retry_delay_seconds(9, delays) == 30
