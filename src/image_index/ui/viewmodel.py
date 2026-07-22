from __future__ import annotations

import hashlib
import logging
import mimetypes
import tempfile
import threading
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from time import perf_counter
from typing import Any, Literal, cast
from uuid import uuid4

from pydantic import ValidationError
from PySide6.QtCore import (
    Property,
    QFileSystemWatcher,
    QObject,
    QTimer,
    QUrl,
    Signal,
    Slot,
)

from image_index.application.config import (
    AppConfig,
    ContentAnalysisSettings,
    WatchedRootConfig,
)
from image_index.application.dto import ImagePayload, SearchHit
from image_index.application.ports import (
    ConfigRepository,
    DirectoryPicker,
    FeatureRepository,
    JobRepository,
    MultimodalEmbeddingProvider,
    SystemMetrics,
    VisionProvider,
    WorkerGateway,
)
from image_index.application.services import (
    PROMPT_VERSION,
    ContentAnalysisService,
    ExactImageSearchService,
    IngestionService,
)
from image_index.application.worker_protocol import PreprocessOptions
from image_index.domain.jobs import JobSnapshot, JobState
from image_index.domain.models import SystemStatus
from image_index.infrastructure.config import ConfigLoadError
from image_index.infrastructure.filesystem.preprocessing import preprocess_image
from image_index.infrastructure.metrics import windows_reduced_motion
from image_index.ui.models import GalleryListModel, ReviewListModel

LOGGER = logging.getLogger(__name__)


class MetricsMonitor(QObject):
    sampled = Signal(object)

    def __init__(self, metrics: SystemMetrics, refresh_ms: int) -> None:
        super().__init__()
        self._metrics = metrics
        self._refresh_seconds = refresh_ms / 1000.0
        self._stop = threading.Event()
        self._queue_depth = 0
        self._remote_paused = True
        self._thread = threading.Thread(target=self._run, name="metrics-monitor", daemon=True)

    def set_context(self, *, queue_depth: int, remote_paused: bool) -> None:
        self._queue_depth = queue_depth
        self._remote_paused = remote_paused

    def start(self) -> None:
        self._thread.start()

    def _run(self) -> None:
        while not self._stop.is_set():
            status = self._metrics.sample(
                queue_depth=self._queue_depth,
                remote_paused=self._remote_paused,
            )
            self.sampled.emit(status)
            self._stop.wait(self._refresh_seconds)

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2.0)


def _status_map(status: SystemStatus) -> dict[str, Any]:
    return {
        "cpu": round(status.cpu_percent),
        "ram": round(status.ram_percent),
        "gpu": None if status.gpu_percent is None else round(status.gpu_percent),
        "gpuMemory": (
            None if status.gpu_memory_percent is None else round(status.gpu_memory_percent)
        ),
        "database": status.database_state,
        "queueDepth": status.queue_depth,
        "remotePaused": status.remote_paused,
    }


def _model_name(value: str) -> str:
    return value.replace("\\", "/").rsplit("/", 1)[-1]


class AppViewModel(QObject):
    currentPageChanged = Signal()
    selectedChanged = Signal()
    statusChanged = Signal()
    configChanged = Signal()
    configIssuesChanged = Signal()
    toastChanged = Signal()
    catalogChanged = Signal()
    watchRootsChanged = Signal()
    ingestionStatusChanged = Signal()
    searchChanged = Signal()
    remoteActivityChanged = Signal()

    def __init__(
        self,
        *,
        config_repository: ConfigRepository,
        job_repository: JobRepository,
        worker: WorkerGateway,
        metrics: SystemMetrics,
        config_path: Path,
        font_diagnostic: str = "",
        ingestion_service: IngestionService | None = None,
        content_analysis_service: ContentAnalysisService | None = None,
        search_service: ExactImageSearchService | None = None,
        feature_repository: FeatureRepository | None = None,
        provider_factory: Callable[[AppConfig], tuple[VisionProvider, MultimodalEmbeddingProvider]]
        | None = None,
        directory_picker: DirectoryPicker | None = None,
    ) -> None:
        super().__init__()
        self._config_repository = config_repository
        self._job_repository = job_repository
        self._worker = worker
        self._config_path = config_path
        self._font_diagnostic = font_diagnostic
        self._ingestion_service = ingestion_service
        self._content_analysis_service = content_analysis_service
        self._search_service = search_service
        self._feature_repository = feature_repository
        self._provider_factory = provider_factory
        self._directory_picker = directory_picker
        self._config = config_repository.current
        self._current_page = 0
        self._selected: dict[str, Any] = {}
        self._status: dict[str, Any] = {
            "cpu": 0,
            "ram": 0,
            "gpu": None,
            "gpuMemory": None,
            "database": "WAL / READY",
            "queueDepth": 0,
            "remotePaused": self._config.providers.pause_all_remote,
        }
        self._issues: list[dict[str, str]] = []
        self._toast = (
            "本地图库已就绪 / READ ONLY"
            if self._config.paths.watched_roots
            else "系统已就绪 / 请添加图库目录"
        )
        self._gallery_records: list[dict[str, Any]] = []
        self._gallery_model = GalleryListModel(self._gallery_records)
        self._catalog_records: list[dict[str, Any]] = []
        self._catalog_query = ""
        self._catalog_target_count = self._config.ui.catalog_page_size
        self._search_records: list[dict[str, Any]] = []
        self._search_model = GalleryListModel([])
        self._search_status = "IDLE"
        self._search_generation = 0
        self._search_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="image-search")
        self._search_future: Future[list[SearchHit]] | None = None
        self._pending_search_image_id: str | None = None
        self._remote_activity_cache: dict[str, Any] = {
            "visible": False,
            "taskName": "",
            "isBatch": False,
            "total": 0,
            "completed": 0,
            "active": 0,
            "failed": 0,
            "progress": 0.0,
        }
        self._external_activity_lock = threading.Lock()
        self._external_activity: dict[str, Any] | None = None
        self._ingestion_status_cache: dict[str, Any] = {
            "roots": 0,
            "onlineRoots": 0,
            "discovered": 0,
            "stabilizing": 0,
            "preprocessing": 0,
            "retryPending": 0,
            "completed": 0,
            "failed": 0,
            "readyLocations": 0,
            "uniqueImages": 0,
            "duplicateLocations": 0,
        }
        self._review_model = ReviewListModel()
        self._selected: dict[str, Any] = {
            "id": "",
            "title": "未选择图片",
            "summary": "添加图库目录后，可在这里查看真实图片内容特征。",
            "imageUrl": "",
            "tags": [],
            "similarity": 0.0,
            "source": "",
        }
        self._pending_catalog_updates: set[str] = set()
        self._jobs_refresh_pending = False
        self._catalog_refresh_pending = False
        self._pending_content_event_count = 0
        self._last_coalesced_refresh = perf_counter()

        self._worker_timer = QTimer(self)
        self._worker_timer.setInterval(40)
        self._worker_timer.timeout.connect(self._drain_worker)
        self._worker_timer.start()

        self._watcher = QFileSystemWatcher([str(config_path)], self)
        self._watcher.fileChanged.connect(self._on_config_file_changed)

        self._metrics_monitor = MetricsMonitor(metrics, self._config.ui.metrics_refresh_ms)
        self._metrics_monitor.sampled.connect(self._receive_status)
        self._metrics_monitor.set_context(
            queue_depth=0,
            remote_paused=self._config.providers.pause_all_remote,
        )
        self._metrics_monitor.start()
        self._refresh_jobs()
        if self._ingestion_service is not None:
            self._ingestion_service.start()
            self._ingestion_service.start_coordinator()
            self._refresh_catalog()
        if self._content_analysis_service is not None:
            self._content_analysis_service.start()

    def _select_record(self, record: dict[str, Any]) -> None:
        local_path = record.get("absolutePath")
        self._selected = {
            "id": record["id"],
            "title": record["title"],
            "summary": record.get("summary")
            or f"{record['group']}；强调场景与主题表达，不绑定具体人物。",
            "imageUrl": record["imageUrl"],
            "tags": record.get("tags", [record["group"]]),
            "similarity": record.get("similarity", 0.0),
            "source": local_path or "",
        }

    @Property(int, notify=currentPageChanged)
    def currentPage(self) -> int:
        return self._current_page

    @Property(QObject, constant=True)
    def galleryModel(self) -> QObject:
        return self._gallery_model

    @Property(QObject, constant=True)
    def searchModel(self) -> QObject:
        return self._search_model

    @Property(str, notify=searchChanged)
    def searchStatus(self) -> str:
        return self._search_status

    @Property(bool, notify=searchChanged)
    def searchActive(self) -> bool:
        return self._search_status != "IDLE" or bool(self._search_records)

    @Property(int, notify=searchChanged)
    def searchResultCount(self) -> int:
        return len(self._search_records)

    @Property(float, notify=searchChanged)
    def searchTopSimilarity(self) -> float:
        return (
            float(self._search_records[0].get("similarity", 0.0))
            if self._search_records
            else 0.0
        )

    @Property(list, notify=catalogChanged)
    def contentGroups(self) -> list[dict[str, Any]]:
        return []

    @Property(str, notify=catalogChanged)
    def catalogMode(self) -> str:
        return "catalog" if self._config.paths.watched_roots else "empty"

    @Property(list, notify=watchRootsChanged)
    def watchRoots(self) -> list[dict[str, Any]]:
        statuses = (
            self._ingestion_service.root_statuses() if self._ingestion_service is not None else {}
        )
        return [
            {
                "id": root.id,
                "path": root.path,
                "enabled": root.enabled,
                "recursive": root.recursive,
                "followLinks": root.follow_links,
                "status": (
                    statuses[root.id].mode.value.upper()
                    if root.id in statuses
                    else ("ACTIVE" if root.enabled else "PAUSED")
                ),
                "statusMessage": statuses[root.id].message if root.id in statuses else "",
            }
            for root in self._config.paths.watched_roots
        ]

    @Property(dict, notify=ingestionStatusChanged)
    def ingestionStatus(self) -> dict[str, Any]:
        return self._ingestion_status_cache

    @Property(str, notify=configChanged)
    def galleryDensity(self) -> str:
        return self._config.ui.content_gallery_density

    @Property(list, constant=True)
    def styleCards(self) -> list[dict[str, Any]]:
        return []

    @Property(list, constant=True)
    def clusterCards(self) -> list[dict[str, Any]]:
        return []

    @Property(QObject, constant=True)
    def reviewModel(self) -> QObject:
        return self._review_model

    @Property(dict, notify=selectedChanged)
    def selected(self) -> dict[str, Any]:
        return self._selected

    @Property(dict, notify=statusChanged)
    def systemStatus(self) -> dict[str, Any]:
        return self._status

    @Property(list, notify=configIssuesChanged)
    def configIssues(self) -> list[dict[str, str]]:
        return self._issues

    @Property(str, notify=toastChanged)
    def toast(self) -> str:
        return self._toast

    @Property(str, constant=True)
    def fontDiagnostic(self) -> str:
        return self._font_diagnostic

    @Property(str, notify=configChanged)
    def configYaml(self) -> str:
        return self._config_repository.snapshot().redacted_yaml_text

    @Property(str, notify=configChanged)
    def locale(self) -> str:
        return self._config.app.locale

    @Property(bool, notify=configChanged)
    def reducedMotion(self) -> bool:
        return self._config.ui.reduced_motion or (
            self._config.ui.respect_os_reduced_motion and windows_reduced_motion()
        )

    @Property(bool, notify=configChanged)
    def remotePaused(self) -> bool:
        return self._config.providers.pause_all_remote

    @Property(dict, notify=remoteActivityChanged)
    def remoteActivity(self) -> dict[str, Any]:
        return self._remote_activity_cache

    @Property(str, notify=configChanged)
    def visionBaseUrl(self) -> str:
        group = self._config.providers.vision
        return group.profiles[group.active_profile].base_url

    @Property(str, notify=configChanged)
    def visionModel(self) -> str:
        group = self._config.providers.vision
        return _model_name(group.profiles[group.active_profile].model)

    @Property(str, notify=configChanged)
    def embeddingBaseUrl(self) -> str:
        group = self._config.providers.embedding
        return group.profiles[group.active_profile].base_url

    @Property(str, notify=configChanged)
    def embeddingModel(self) -> str:
        group = self._config.providers.embedding
        return group.profiles[group.active_profile].model

    @Property(str, notify=configChanged)
    def contentPrompt(self) -> str:
        return self._config.content_analysis.prompt

    @Property(str, notify=configChanged)
    def contentPromptVersion(self) -> str:
        return PROMPT_VERSION

    @Property(str, notify=configChanged)
    def contentPromptFingerprint(self) -> str:
        prompt = self._config.content_analysis.prompt
        return hashlib.sha256(prompt.encode("utf-8")).hexdigest()[:16]

    @Property(int, constant=True)
    def contentPromptMaxLength(self) -> int:
        return 32768

    @Property(int, constant=True)
    def initialWidth(self) -> int:
        return self._config.ui.window_width

    @Property(int, constant=True)
    def initialHeight(self) -> int:
        return self._config.ui.window_height

    @Property(int, constant=True)
    def minimumWindowWidth(self) -> int:
        return self._config.ui.minimum_width

    @Property(int, constant=True)
    def minimumWindowHeight(self) -> int:
        return self._config.ui.minimum_height

    @Slot(int)
    def switchPage(self, page: int) -> None:
        if page == self._current_page or not 0 <= page <= 4:
            return
        self._current_page = page
        self.currentPageChanged.emit()

    @Slot(str)
    def selectItem(self, item_id: str) -> None:
        record = next(
            (
                item
                for item in (*self._catalog_records, *self._search_records)
                if item["id"] == item_id
            ),
            None,
        )
        if record is not None:
            self._select_record(record)
            self.selectedChanged.emit()

    @Slot(str)
    def cancelJob(self, job_id: str) -> None:
        job = self._job_repository.get(job_id)
        if job is None:
            return
        try:
            if job.task_type == "content_analysis" and self._content_analysis_service is not None:
                self._content_analysis_service.cancel(job_id)
            elif self._ingestion_service is not None:
                self._ingestion_service.cancel(job_id)
            self._set_toast("已请求取消任务")
        except ValueError:
            self._set_toast("该任务当前不能取消")
        self._refresh_jobs()

    @Slot(str)
    def retryJob(self, job_id: str) -> None:
        try:
            job = self._job_repository.get(job_id)
            if (
                job is not None
                and job.task_type == "content_analysis"
                and self._content_analysis_service is not None
            ):
                self._content_analysis_service.retry(job_id)
            elif self._ingestion_service is not None:
                self._ingestion_service.retry(job_id)
        except (KeyError, ValueError):
            self._set_toast("该任务当前不能重试")
        self._refresh_jobs()

    @Slot()
    def toggleRemotePause(self) -> None:
        updated = self._config.model_copy(deep=True)
        updated.providers.pause_all_remote = not updated.providers.pause_all_remote
        result = self._config_repository.save_model(updated)
        if result.saved:
            self._apply_config(updated)
            message = "远程请求已暂停" if updated.providers.pause_all_remote else "远程请求已恢复"
            self._set_toast(message)

    @Slot(str, bool, bool, str, str, str, str, str, str, result=bool)
    def saveSettings(
        self,
        locale: str,
        reduced_motion: bool,
        remote_paused: bool,
        vision_url: str,
        vision_model: str,
        embedding_url: str,
        embedding_model: str,
        vision_key: str,
        embedding_key: str,
    ) -> bool:
        updated = self._config.model_copy(deep=True)
        updated.app.locale = locale
        updated.ui.reduced_motion = reduced_motion
        updated.providers.pause_all_remote = remote_paused
        vision_group = updated.providers.vision
        embedding_group = updated.providers.embedding
        vision_profile = vision_group.profiles[vision_group.active_profile]
        embedding_profile = embedding_group.profiles[embedding_group.active_profile]
        vision_profile.base_url = vision_url
        vision_profile.model = vision_model.strip()
        embedding_profile.base_url = embedding_url
        embedding_profile.model = embedding_model.strip()
        if vision_key and vision_key != "••••••":
            vision_profile.api_key = vision_key
        if embedding_key and embedding_key != "••••••":
            embedding_profile.api_key = embedding_key
        result = self._config_repository.save_model(updated)
        return self._finish_config_save(
            result.saved,
            result.issues,
            updated,
            result.restart_required,
        )

    @Slot(str, result=bool)
    def saveRawConfig(self, yaml_text: str) -> bool:
        result = self._config_repository.save_yaml(yaml_text)
        if result.saved:
            updated = self._config_repository.current
            return self._finish_config_save(True, (), updated, result.restart_required)
        return self._finish_config_save(False, result.issues, self._config, False)

    @Slot(str, result=bool)
    def saveContentPrompt(self, prompt: str) -> bool:
        try:
            content_analysis = ContentAnalysisSettings(prompt=prompt)
        except ValidationError as error:
            self._issues = [
                {
                    "field": "content_analysis.prompt",
                    "message": str(error.errors()[0]["msg"]),
                }
            ]
            self.configIssuesChanged.emit()
            self._set_toast("提示词校验失败；配置未修改")
            return False
        if content_analysis.prompt == self._config.content_analysis.prompt:
            self._set_toast("提示词未发生变化")
            return True
        updated = self._config.model_copy(deep=True)
        updated.content_analysis = content_analysis
        result = self._config_repository.save_model(updated)
        saved = self._finish_config_save(
            result.saved,
            result.issues,
            updated,
            result.restart_required,
        )
        if saved:
            self._set_toast("提示词已保存，内容重标注任务已创建")
        return saved

    @Slot()
    def reloadConfig(self) -> None:
        try:
            updated = self._config_repository.reload()
        except ConfigLoadError as error:
            self._issues = [
                {"field": issue.field, "message": issue.message} for issue in error.issues
            ]
            self.configIssuesChanged.emit()
            self._set_toast("配置无效；继续使用上一份有效配置")
            return
        self._apply_config(updated)
        self._set_toast("配置已重新加载")

    def _finish_config_save(
        self,
        saved: bool,
        issues: tuple[Any, ...],
        updated: AppConfig,
        restart_required: bool,
    ) -> bool:
        self._issues = [{"field": issue.field, "message": issue.message} for issue in issues]
        self.configIssuesChanged.emit()
        if not saved:
            self._set_toast("配置校验失败；原文件未修改")
            return False
        self._apply_config(updated)
        self._set_toast("配置已保存；需要重启" if restart_required else "配置已保存并生效")
        return True

    def _apply_config(self, updated: AppConfig) -> None:
        roots_changed = [root.id for root in self._config.paths.watched_roots] != [
            root.id for root in updated.paths.watched_roots
        ]
        self._config = updated
        if self._content_analysis_service is not None and self._provider_factory is not None:
            vision, embedding = self._provider_factory(updated)
            self._content_analysis_service.update_config(updated, vision, embedding)
            if self._search_service is not None:
                self._search_service.invalidate()
        if roots_changed:
            self._catalog_target_count = updated.ui.catalog_page_size
            self._catalog_records = []
            if self._ingestion_service is None:
                self._gallery_model.sync_records(
                    [] if updated.paths.watched_roots else self._gallery_records
                )
        self._status["remotePaused"] = updated.providers.pause_all_remote
        self._metrics_monitor.set_context(
            queue_depth=self._review_model.rowCount(),
            remote_paused=updated.providers.pause_all_remote,
        )
        self.configChanged.emit()
        self.watchRootsChanged.emit()
        if self._ingestion_service is not None:
            self._ingestion_service.update_config(updated)
            self._refresh_catalog()
        else:
            self.catalogChanged.emit()
        self.statusChanged.emit()

    @Slot()
    def chooseWatchRoot(self) -> None:
        if self._directory_picker is None:
            self._set_toast("目录选择器不可用")
            return
        selected = self._directory_picker.choose()
        if selected is None:
            return
        updated = self._config.model_copy(deep=True)
        updated.paths.watched_roots.append(
            WatchedRootConfig(
                id=str(uuid4()),
                path=selected,
                enabled=True,
                recursive=True,
                follow_links=False,
            )
        )
        try:
            validated = AppConfig.model_validate(updated.model_dump(mode="python"))
        except ValidationError as error:
            self._set_toast(error.errors()[0]["msg"])
            return
        result = self._config_repository.save_model(validated)
        if result.saved:
            self._apply_config(validated)
            self._set_toast("已添加图库目录并开始扫描")

    @Slot(str, bool)
    def setWatchRootEnabled(self, root_id: str, enabled: bool) -> None:
        updated = self._config.model_copy(deep=True)
        for root in updated.paths.watched_roots:
            if root.id == root_id:
                root.enabled = enabled
                break
        result = self._config_repository.save_model(updated)
        if result.saved:
            self._apply_config(updated)
            self._set_toast("监听已恢复" if enabled else "监听已暂停")

    @Slot(str)
    def removeWatchRoot(self, root_id: str) -> None:
        updated = self._config.model_copy(deep=True)
        updated.paths.watched_roots = [
            root for root in updated.paths.watched_roots if root.id != root_id
        ]
        result = self._config_repository.save_model(updated)
        if result.saved:
            self._apply_config(updated)
            self._set_toast("已停止监听；原图和历史记录未删除")

    @Slot(str)
    def rescanWatchRoot(self, root_id: str) -> None:
        if self._ingestion_service is not None:
            self._ingestion_service.rescan(root_id)
            self._set_toast("已请求重新扫描")

    @Slot(str)
    def setCatalogQuery(self, query: str) -> None:
        normalized = query.strip().casefold()
        if normalized == self._catalog_query:
            return
        self._catalog_query = normalized
        self._sync_catalog_model()

    def _search_hits(self, hits: list[SearchHit]) -> list[dict[str, Any]]:
        by_image = {str(record.get("imageId")): record for record in self._catalog_records}
        results: list[dict[str, Any]] = []
        for hit in hits:
            source = by_image.get(hit.image_id)
            if source is None:
                continue
            record = dict(source)
            record["similarity"] = hit.similarity
            record["subtitle"] = f"相似度 {hit.similarity:.4f}"
            results.append(record)
        return results

    def _start_search(self, operation: Callable[[], list[SearchHit]]) -> None:
        self._search_generation += 1
        if self._search_future is not None:
            self._search_future.cancel()
        self._search_status = "SEARCHING"
        self._search_records = []
        self._search_model.replace_records([])
        self._search_future = self._search_executor.submit(operation)
        self.searchChanged.emit()

    @Slot()
    def searchBySelected(self) -> None:
        if self._search_service is None or self._content_analysis_service is None:
            self._set_toast("搜索服务不可用")
            return
        selected_id = str(self._selected.get("id", ""))
        record = next(
            (record for record in self._catalog_records if record["id"] == selected_id), None
        )
        if record is None:
            self._set_toast("请先选择图库图片")
            return
        image_id = str(record["imageId"])
        space_key = self._content_analysis_service.embedding_space_key
        feature = (
            self._feature_repository.get(image_id, "content_embedding", space_key)
            if self._feature_repository is not None
            else None
        )
        if feature is None:
            self._pending_search_image_id = image_id
            self._search_status = (
                "PAUSED" if self._config.providers.pause_all_remote else "WAITING_FEATURE"
            )
            self.searchChanged.emit()
            self._set_toast("等待当前图片生成内容向量")
            return
        search_service = self._search_service
        self._start_search(lambda: search_service.search_image(image_id, space_key, top_k=50))

    def _external_search(self, path: Path) -> list[SearchHit]:
        if self._content_analysis_service is None or self._search_service is None:
            return []
        preprocessing = self._config.preprocessing
        with tempfile.TemporaryDirectory(prefix="image-index-query-") as temp_name:
            temp = Path(temp_name)
            result = preprocess_image(
                path,
                PreprocessOptions(
                    cache_dir=temp,
                    cache_version=preprocessing.cache_version,
                    thumbnail_edges=tuple(preprocessing.thumbnail_edges),
                    max_edge=preprocessing.max_edge,
                    jpeg_quality=preprocessing.jpeg_quality,
                    max_pixels=preprocessing.max_pixels,
                    allocation_limit_mb=preprocessing.allocation_limit_mb,
                    animated_frame_limit=preprocessing.animated_frame_limit,
                    long_image_slice_ratio=preprocessing.long_image_slice_ratio,
                    long_image_max_slices=preprocessing.long_image_max_slices,
                    long_image_slice_overlap=preprocessing.long_image_slice_overlap,
                    quick_hash_sample_bytes=self._config.ingestion.quick_hash_sample_bytes,
                    timeout_seconds=preprocessing.decode_timeout_seconds,
                ),
            )
            special = [
                artifact
                for artifact in result.artifacts
                if artifact.kind in {"animation_frame", "long_slice"}
            ]
            images = (
                tuple(
                    ImagePayload(
                        (temp / artifact.relative_path).read_bytes(),
                        mimetypes.guess_type(artifact.relative_path)[0] or "image/png",
                        artifact.kind,
                    )
                    for artifact in special
                )
                if special
                else (ImagePayload(path.read_bytes(), result.media_type),)
            )
            self._begin_external_activity(f"搜索 {path.name}", len(images))
            try:
                embedding = self._content_analysis_service.embed_images(
                    images, self._update_external_activity
                )
            except Exception:
                self._finish_external_activity(succeeded=False)
                raise
            self._finish_external_activity(succeeded=True)
            return self._search_service.search(
                embedding.vector,
                self._content_analysis_service.embedding_space_key,
                top_k=50,
            )

    @Slot(str)
    def searchExternalFile(self, value: str) -> None:
        path = Path(QUrl(value).toLocalFile() if value.startswith("file:") else value)
        if not path.is_file():
            self._set_toast("外部图片不存在")
            return
        self._start_search(lambda: self._external_search(path))

    @Slot()
    def cancelSearch(self) -> None:
        self._search_generation += 1
        if self._search_future is not None:
            self._search_future.cancel()
        self._search_future = None
        self._pending_search_image_id = None
        self._search_status = "CANCELLED"
        self.searchChanged.emit()

    @Slot()
    def clearSearch(self) -> None:
        self._search_future = None
        self._pending_search_image_id = None
        self._search_status = "IDLE"
        self._search_records = []
        self._search_model.replace_records([])
        self.searchChanged.emit()

    @Slot(str)
    def setGalleryDensity(self, density: str) -> None:
        if density not in {"compact", "comfortable"}:
            return
        if density == self._config.ui.content_gallery_density:
            return
        updated = self._config.model_copy(deep=True)
        updated.ui.content_gallery_density = cast(Literal["compact", "comfortable"], density)
        result = self._config_repository.save_model(updated)
        if result.saved:
            self._apply_config(updated)

    @Slot()
    def loadNextCatalogPage(self) -> None:
        total = int(self._ingestion_status_cache["readyLocations"])
        if self._catalog_target_count >= total:
            return
        self._catalog_target_count = min(
            total,
            self._catalog_target_count + self._config.ui.catalog_page_size,
        )
        self._refresh_catalog()

    @Slot(str)
    def _on_config_file_changed(self, _path: str) -> None:
        QTimer.singleShot(80, self._reload_after_external_change)

    def _reload_after_external_change(self) -> None:
        if self._config_path.exists() and str(self._config_path) not in self._watcher.files():
            self._watcher.addPath(str(self._config_path))
        self.reloadConfig()

    @Slot(object)
    def _receive_status(self, status: object) -> None:
        if isinstance(status, SystemStatus):
            self._status = _status_map(status)
            self.statusChanged.emit()

    def _drain_worker(self) -> None:
        if self._ingestion_service is not None and self._ingestion_service.drain_events(limit=64):
            self._catalog_refresh_pending = True
            self._jobs_refresh_pending = True
            if self._content_analysis_service is not None:
                self._content_analysis_service.request_rebuild()
        committed: set[str] = set()
        if self._content_analysis_service is not None:
            events = self._content_analysis_service.drain_events(limit=64)
            self._pending_content_event_count += len(events)
            for event in events:
                if event.kind == "feature_committed" and event.image_id is not None:
                    committed.add(event.image_id)
                    self._pending_catalog_updates.add(event.image_id)
                if event.kind in {"jobs_changed", "batch_rebuilt"}:
                    self._jobs_refresh_pending = True
            if committed and self._search_service is not None:
                self._search_service.invalidate()
        if self._pending_search_image_id in committed:
            self._resume_pending_search()
        elif (
            self._pending_search_image_id is not None
            and self._config.providers.pause_all_remote
            and self._search_status != "PAUSED"
        ):
            self._search_status = "PAUSED"
            self.searchChanged.emit()
        if self._search_future is not None and self._search_future.done():
            future = self._search_future
            self._search_future = None
            try:
                hits = future.result()
            except Exception:
                LOGGER.exception("Image search failed")
                self._search_status = "ERROR"
                self._set_toast("以图搜图失败；请检查 Provider 和特征状态")
            else:
                self._search_records = self._search_hits(hits)
                self._search_model.replace_records(self._search_records)
                self._search_status = "EMPTY" if not self._search_records else "READY"
            self.searchChanged.emit()
        now = perf_counter()
        if now - self._last_coalesced_refresh >= 0.25:
            if self._catalog_refresh_pending:
                self._refresh_catalog()
                self._catalog_refresh_pending = False
                self._pending_catalog_updates.clear()
            elif self._pending_catalog_updates:
                self._refresh_catalog_images(self._pending_catalog_updates)
                self._pending_catalog_updates.clear()
            if self._jobs_refresh_pending:
                self._refresh_jobs()
                self._jobs_refresh_pending = False
            if self._pending_content_event_count:
                LOGGER.debug(
                    "Coalesced content UI events",
                    extra={
                        "stage": "content_ui",
                        "event_count": self._pending_content_event_count,
                    },
                )
                self._pending_content_event_count = 0
            self._last_coalesced_refresh = now
        self._refresh_remote_activity()

    def _resume_pending_search(self) -> None:
        if (
            self._pending_search_image_id is None
            or self._content_analysis_service is None
            or self._feature_repository is None
            or self._search_service is None
        ):
            return
        image_id = self._pending_search_image_id
        space_key = self._content_analysis_service.embedding_space_key
        feature = self._feature_repository.get(image_id, "content_embedding", space_key)
        if feature is None:
            return
        self._pending_search_image_id = None
        search_service = self._search_service
        self._start_search(lambda: search_service.search_image(image_id, space_key, top_k=50))

    def _begin_external_activity(self, task_name: str, total: int) -> None:
        with self._external_activity_lock:
            self._external_activity = {
                "taskName": task_name,
                "total": max(total, 1),
                "completed": 0,
                "active": 1,
                "failed": 0,
                "finishedAt": None,
            }

    def _update_external_activity(self, completed: int, total: int) -> None:
        with self._external_activity_lock:
            if self._external_activity is None:
                return
            self._external_activity["total"] = max(total, 1)
            self._external_activity["completed"] = min(completed, max(total, 1))

    def _finish_external_activity(self, *, succeeded: bool) -> None:
        with self._external_activity_lock:
            if self._external_activity is None:
                return
            if succeeded:
                self._external_activity["completed"] = self._external_activity["total"]
            else:
                self._external_activity["failed"] = 1
            self._external_activity["active"] = 0
            self._external_activity["finishedAt"] = perf_counter()

    def _refresh_remote_activity(self) -> None:
        service_activity = (
            self._content_analysis_service.remote_activity()
            if self._content_analysis_service is not None
            else None
        )
        with self._external_activity_lock:
            if (
                self._external_activity is not None
                and self._external_activity["finishedAt"] is not None
                and perf_counter() - self._external_activity["finishedAt"] >= 1.2
            ):
                self._external_activity = None
            external = (
                dict(self._external_activity) if self._external_activity is not None else None
            )

        parts: list[dict[str, Any]] = []
        if service_activity is not None and service_activity.visible:
            parts.append(
                {
                    "taskName": service_activity.task_name,
                    "total": service_activity.total_requests,
                    "completed": service_activity.completed_requests,
                    "active": service_activity.active_requests,
                    "failed": service_activity.failed_requests,
                }
            )
        if external is not None:
            parts.append(external)
        total = sum(int(part["total"]) for part in parts)
        completed = sum(int(part["completed"]) for part in parts)
        activity = {
            "visible": bool(parts),
            "taskName": (parts[0]["taskName"] if len(parts) == 1 else "处理远程请求"),
            "isBatch": total > 1,
            "total": total,
            "completed": completed,
            "active": sum(int(part["active"]) for part in parts),
            "failed": sum(int(part["failed"]) for part in parts),
            "progress": 0.0 if total == 0 else min(1.0, completed / total),
        }
        if activity != self._remote_activity_cache:
            self._remote_activity_cache = activity
            self.remoteActivityChanged.emit()

    def _refresh_jobs(self) -> None:
        allowed = {"ingest", "artifact_repair", "content_analysis"}
        jobs = [job for job in self._job_repository.list_recent(100) if job.task_type in allowed][
            :20
        ]
        self._review_model.sync_records([self._job_map(job) for job in jobs])
        counts = self._job_repository.count_by_state(tuple(sorted(allowed)))
        queue_depth = sum(
            count
            for state, count in counts.items()
            if state not in {JobState.COMPLETED, JobState.CANCELLED, JobState.FAILED}
        )
        self._metrics_monitor.set_context(
            queue_depth=queue_depth,
            remote_paused=self._config.providers.pause_all_remote,
        )

    @staticmethod
    def _job_map(job: JobSnapshot) -> dict[str, Any]:
        labels = {
            "content_analysis": "内容分析",
            "ingest": "图片入库",
            "artifact_repair": "缓存修复",
        }
        label = labels.get(job.task_type, job.task_type)
        return {
            "id": str(job.id),
            "title": f"{label} // {str(job.id)[:8]}",
            "taskType": job.task_type,
            "state": job.state.value,
            "progress": round(job.progress * 100),
            "error": job.error_message or "状态流正常",
            "retryable": job.state in {JobState.FAILED, JobState.RETRY_PENDING},
        }

    def _set_toast(self, message: str) -> None:
        self._toast = message
        self.toastChanged.emit()

    def _refresh_catalog(self) -> None:
        if self._ingestion_service is None:
            return
        status = self._ingestion_service.status()
        self._ingestion_status_cache = {
            "roots": status.roots,
            "onlineRoots": status.online_roots,
            "discovered": status.discovered,
            "stabilizing": status.stabilizing,
            "preprocessing": status.preprocessing,
            "retryPending": status.retry_pending,
            "completed": status.completed,
            "failed": status.failed,
            "readyLocations": status.ready_locations,
            "uniqueImages": status.unique_images,
            "duplicateLocations": status.duplicate_locations,
        }
        if not self._config.paths.watched_roots:
            self._catalog_records = []
            self._gallery_model.sync_records([])
            self.catalogChanged.emit()
            self.ingestionStatusChanged.emit()
            return
        items = self._ingestion_service.catalog(limit=self._catalog_target_count)
        annotations = (
            self._feature_repository.get_many_preferred(
                [item.image_id for item in items],
                "content_annotation",
                self._content_analysis_service.annotation_space_key,
            )
            if self._feature_repository is not None and self._content_analysis_service is not None
            else {}
        )
        records: list[dict[str, Any]] = []
        for item in items:
            annotation = annotations.get(item.image_id)
            payload = annotation.payload if annotation is not None else None
            themes = list(payload.get("themes", [])) if payload else []
            scene = str(payload.get("scene", "")) if payload else ""
            subjects = list(payload.get("subject_categories", [])) if payload else []
            records.append(
                {
                    "id": item.location_id,
                    "imageId": item.image_id,
                    "title": item.title,
                    "subtitle": scene or "等待内容分析",
                    "imageUrl": item.thumbnail_url,
                    "group": themes[0] if themes else "等待内容分析",
                    "similarity": 0.0,
                    "tags": themes + subjects + [item.media_type, f"{item.width}x{item.height}"],
                    "summary": str(payload.get("description", "")) if payload else "",
                    "absolutePath": item.absolute_path,
                }
            )
        self._catalog_records = records
        self._sync_catalog_model()
        self.catalogChanged.emit()
        self.ingestionStatusChanged.emit()

    def _refresh_catalog_images(self, image_ids: set[str]) -> None:
        if (
            not image_ids
            or self._feature_repository is None
            or self._content_analysis_service is None
        ):
            return
        annotations = self._feature_repository.get_many_preferred(
            list(image_ids),
            "content_annotation",
            self._content_analysis_service.annotation_space_key,
        )
        for image_id, annotation in annotations.items():
            payload = annotation.payload or {}
            themes = list(payload.get("themes", []))
            subjects = list(payload.get("subject_categories", []))
            scene = str(payload.get("scene", ""))
            updates = {
                "subtitle": scene or "等待内容分析",
                "group": themes[0] if themes else "等待内容分析",
                "summary": str(payload.get("description", "")),
            }
            for record in self._catalog_records:
                if record.get("imageId") == image_id:
                    record.update(updates)
                    fixed_tags = list(record.get("tags", []))[-2:]
                    record["tags"] = themes + subjects + fixed_tags
            if not self._catalog_query:
                self._gallery_model.update_by_image_id(
                    image_id,
                    updates,
                    [GalleryListModel.SubtitleRole, GalleryListModel.GroupRole],
                )
        if self._catalog_query:
            self._sync_catalog_model()
        self.catalogChanged.emit()

    def _sync_catalog_model(self) -> None:
        records = self._catalog_records
        if self._catalog_query:
            records = [
                record
                for record in records
                if self._catalog_query
                in " ".join(
                    [
                        str(record["title"]),
                        str(record.get("subtitle", "")),
                        str(record.get("summary", "")),
                        *[str(tag) for tag in record.get("tags", [])],
                    ]
                ).casefold()
            ]
        self._gallery_model.sync_records(records)

    @Slot()
    def shutdown(self) -> None:
        self._worker_timer.stop()
        self._metrics_monitor.stop()
        if self._ingestion_service is not None:
            self._ingestion_service.shutdown()
        if self._content_analysis_service is not None:
            self._content_analysis_service.shutdown()
        self._search_executor.shutdown(wait=False, cancel_futures=True)
        self._worker.shutdown()
