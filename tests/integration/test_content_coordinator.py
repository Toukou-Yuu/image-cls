from __future__ import annotations

import threading
import time
from collections.abc import Callable
from pathlib import Path

from image_index.application.dto import (
    ContentAnnotation,
    EmbeddingRequest,
    EmbeddingResult,
    StoredFeature,
    VisionRequest,
)
from image_index.application.services.content_analysis import (
    ANNOTATION_KIND,
    EMBEDDING_KIND,
    ContentAnalysisService,
)
from image_index.domain.jobs import JobState
from image_index.infrastructure.config import ConfigFileRepository
from image_index.infrastructure.database import (
    SqlAlchemyCatalogRepository,
    SqlAlchemyFeatureRepository,
    SqlAlchemyJobRepository,
    initialize_database,
)
from image_index.infrastructure.database.models import ImageLocationRow, ImageRow


class CountingSource:
    def __init__(self) -> None:
        self.reads = 0
        self._lock = threading.Lock()

    def read_bytes(self, _path: Path) -> bytes:
        with self._lock:
            self.reads += 1
        return b"image"

    def read_range(self, _path: Path, _offset: int, _length: int) -> bytes:
        return b""

    def stat_size(self, _path: Path) -> int:
        return 5


class BlockingVision:
    def __init__(self, release: threading.Event) -> None:
        self.release = release

    def analyze(self, request: VisionRequest) -> ContentAnnotation:
        assert self.release.wait(5)
        return ContentAnnotation(
            themes=("测试",),
            scene="测试场景",
            activities=(),
            subject_categories=("对象",),
            description="测试",
            confidence=1.0,
            schema_version="content-schema-v1",
            provider_profile="local_qwen",
            model="vision",
            prompt_version=request.prompt_version,
        )


class BlockingEmbedding:
    def __init__(self, release: threading.Event) -> None:
        self.release = release

    def embed(self, request: EmbeddingRequest) -> EmbeddingResult:
        assert self.release.wait(5)
        if request.progress_callback is not None:
            request.progress_callback(1, 1)
        return EmbeddingResult(
            vector=(1.0,) + (0.0,) * 2047,
            dimension=2048,
            normalized=True,
            l2_norm=1.0,
            provider_profile="local_qwen_vl",
            model="embedding",
        )


class ImmediateVision:
    def __init__(self) -> None:
        self.calls = 0
        self.requests: list[VisionRequest] = []

    def analyze(self, request: VisionRequest) -> ContentAnnotation:
        self.calls += 1
        self.requests.append(request)
        return ContentAnnotation(
            themes=("新版",),
            scene="新版场景",
            activities=(),
            subject_categories=("对象",),
            description="一张用于验证新版提示词隔离的测试图片。",
            confidence=1.0,
            schema_version="content-schema-v1",
            provider_profile="local_qwen",
            model="vision",
            prompt_version=request.prompt_version,
        )


class CountingEmbedding:
    def __init__(self) -> None:
        self.calls = 0

    def embed(self, request: EmbeddingRequest) -> EmbeddingResult:
        self.calls += 1
        if request.progress_callback is not None:
            request.progress_callback(1, 1)
        return EmbeddingResult(
            vector=(1.0,) + (0.0,) * 2047,
            dimension=2048,
            normalized=True,
            l2_norm=1.0,
            provider_profile="local_qwen_vl",
            model="embedding",
        )


def _wait_until(predicate: Callable[[], bool], timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError("condition was not reached")


def test_coordinator_never_reads_beyond_active_slots(project_root: Path, tmp_path: Path) -> None:
    config_repo = ConfigFileRepository(
        project_root / "config/default.yaml", tmp_path / "config.yaml"
    )
    config = config_repo.reload().model_copy(deep=True)
    config.providers.pause_all_remote = False
    config.providers.max_total_concurrency = 2
    config.content_analysis.prompt = "用于测试协调器背压行为的提示词。" * 8
    runtime = initialize_database(project_root, tmp_path / "coordinator.sqlite3")
    with runtime.session_factory.begin() as session:
        for index in range(300):
            image_id = f"image-{index:04d}"
            session.add(
                ImageRow(
                    id=image_id,
                    fingerprint=f"fingerprint-{index}",
                    media_type="image/png",
                    width=32,
                    height=32,
                    frame_count=1,
                    byte_size=5,
                )
            )
        session.flush()
        for index in range(300):
            image_id = f"image-{index:04d}"
            session.add(
                ImageLocationRow(
                    id=f"location-{index:04d}",
                    image_id=image_id,
                    root_path=str(tmp_path),
                    absolute_path=str(tmp_path / f"{index}.png"),
                    is_online=True,
                )
            )

    catalog = SqlAlchemyCatalogRepository(runtime.session_factory)
    features = SqlAlchemyFeatureRepository(runtime.session_factory)
    jobs = SqlAlchemyJobRepository(runtime.session_factory)
    release = threading.Event()
    source = CountingSource()
    service = ContentAnalysisService(
        config=config,
        catalog_repository=catalog,
        feature_repository=features,
        job_repository=jobs,
        image_source=source,
        cache_dir=tmp_path / "cache",
        vision_provider=BlockingVision(release),
        embedding_provider=BlockingEmbedding(release),
    )
    features.save(
        StoredFeature(
            image_id="image-0000",
            kind=ANNOTATION_KIND,
            space_key=service.annotation_space_key,
            payload={"themes": ["seed"]},
        )
    )
    service.start()
    try:
        _wait_until(lambda: source.reads == 2)
        time.sleep(0.2)
        assert source.reads == 2
        assert service.remote_activity().active_requests == 2
    finally:
        service.shutdown()
        release.set()
        runtime.engine.dispose()


def test_prompt_hot_swap_reuses_embedding_and_discards_old_inflight_result(
    project_root: Path,
    tmp_path: Path,
) -> None:
    config_repo = ConfigFileRepository(
        project_root / "config/default.yaml", tmp_path / "config.yaml"
    )
    config = config_repo.reload().model_copy(deep=True)
    config.providers.pause_all_remote = False
    config.providers.max_total_concurrency = 1
    config.content_analysis.prompt = (
        "旧版内容分析提示词，用于验证在途请求不会写入新的特征空间。" * 3
    )
    runtime = initialize_database(project_root, tmp_path / "prompt-swap.sqlite3")
    image_id = "image-prompt-swap"
    with runtime.session_factory.begin() as session:
        session.add(
            ImageRow(
                id=image_id,
                fingerprint="prompt-swap-fingerprint",
                media_type="image/png",
                width=32,
                height=32,
                frame_count=1,
                byte_size=5,
            )
        )
        session.flush()
        session.add(
            ImageLocationRow(
                id="location-prompt-swap",
                image_id=image_id,
                root_path=str(tmp_path),
                absolute_path=str(tmp_path / "prompt-swap.png"),
                is_online=True,
            )
        )

    catalog = SqlAlchemyCatalogRepository(runtime.session_factory)
    features = SqlAlchemyFeatureRepository(runtime.session_factory)
    jobs = SqlAlchemyJobRepository(runtime.session_factory)
    release = threading.Event()
    source = CountingSource()
    embedding = CountingEmbedding()
    service = ContentAnalysisService(
        config=config,
        catalog_repository=catalog,
        feature_repository=features,
        job_repository=jobs,
        image_source=source,
        cache_dir=tmp_path / "cache",
        vision_provider=BlockingVision(release),
        embedding_provider=embedding,
    )
    embedding_space = service.embedding_space_key
    old_annotation_space = service.annotation_space_key
    features.save(
        StoredFeature(
            image_id=image_id,
            kind=EMBEDDING_KIND,
            space_key=embedding_space,
            vector_blob=b"\0" * (2048 * 4),
            dimension=2048,
            dtype="float32",
            l2_norm=1.0,
        )
    )
    service.start()
    try:
        _wait_until(lambda: source.reads == 1)
        _wait_until(lambda: service.remote_activity().active_requests == 1)
        updated = config.model_copy(deep=True)
        updated.content_analysis.prompt = (
            "新版内容分析提示词，应创建独立标注空间并复用已有的向量特征。" * 3
        )
        new_vision = ImmediateVision()

        service.update_config(updated, new_vision, embedding)
        new_annotation_space = service.annotation_space_key
        assert new_annotation_space != old_annotation_space
        assert service.embedding_space_key == embedding_space
        release.set()

        _wait_until(
            lambda: features.get(image_id, ANNOTATION_KIND, new_annotation_space) is not None
        )
        _wait_until(
            lambda: any(
                job.feature_version
                == f"{new_annotation_space}:{embedding_space}"
                and job.state is JobState.COMPLETED
                for job in jobs.list_recent(10)
            )
        )
        assert features.get(image_id, ANNOTATION_KIND, old_annotation_space) is None
        assert new_vision.calls == 1
        assert new_vision.requests[0].prompt == updated.content_analysis.prompt
        assert new_vision.requests[0].prompt_version == service.effective_prompt_version
        assert embedding.calls == 0
    finally:
        release.set()
        service.shutdown()
        runtime.engine.dispose()
