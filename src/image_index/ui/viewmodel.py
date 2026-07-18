from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Any

from PySide6.QtCore import (
    Property,
    QFileSystemWatcher,
    QObject,
    QTimer,
    Signal,
    Slot,
)

from image_index.application.config import AppConfig
from image_index.application.ports import (
    ConfigRepository,
    JobRepository,
    SystemMetrics,
    WorkerGateway,
)
from image_index.application.services import JobService
from image_index.domain.jobs import JobSnapshot, JobState
from image_index.domain.models import SystemStatus
from image_index.infrastructure.config import ConfigLoadError
from image_index.infrastructure.metrics import windows_reduced_motion
from image_index.ui.models import GalleryListModel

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


class AppViewModel(QObject):
    currentPageChanged = Signal()
    selectedChanged = Signal()
    statusChanged = Signal()
    jobsChanged = Signal()
    configChanged = Signal()
    configIssuesChanged = Signal()
    toastChanged = Signal()

    def __init__(
        self,
        *,
        config_repository: ConfigRepository,
        job_repository: JobRepository,
        job_service: JobService,
        worker: WorkerGateway,
        metrics: SystemMetrics,
        config_path: Path,
        font_diagnostic: str = "",
    ) -> None:
        super().__init__()
        self._config_repository = config_repository
        self._job_repository = job_repository
        self._job_service = job_service
        self._worker = worker
        self._config_path = config_path
        self._font_diagnostic = font_diagnostic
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
        self._toast = "系统已就绪 / DEMO MODE"
        self._gallery_records = self._build_gallery_records()
        self._gallery_model = GalleryListModel(self._gallery_records)
        self._content_groups = self._build_content_groups()
        self._style_cards = self._build_style_cards()
        self._cluster_cards = self._build_cluster_cards()
        self._review_items: list[dict[str, Any]] = []
        self._select_record(self._gallery_records[0])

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

    def _build_gallery_records(self) -> list[dict[str, Any]]:
        themes = ["雨夜街景", "群像与舞台", "远山与湖面", "平面构成", "室内光影", "机械细节"]
        records: list[dict[str, Any]] = []
        for index in range(1000):
            theme = themes[index % len(themes)]
            similarity = 0.72 + ((index * 37) % 270) / 1000
            records.append(
                {
                    "id": f"mock-{index:04d}",
                    "title": f"样本 {index + 1:04d}",
                    "subtitle": theme,
                    "imageUrl": f"image://mock/{index % 24}",
                    "group": theme,
                    "similarity": min(similarity, 0.99),
                    "tags": [theme, "模拟数据", f"构图-{index % 5 + 1}"],
                }
            )
        return records

    def _build_content_groups(self) -> list[dict[str, Any]]:
        titles = ["雨夜与霓虹", "多人场景", "自然远景", "图形设计", "室内叙事", "机械主题"]
        groups: list[dict[str, Any]] = []
        for group_index, title in enumerate(titles):
            items = [
                self._gallery_records[group_index + offset * len(titles)] for offset in range(18)
            ]
            groups.append(
                {
                    "id": f"group-{group_index}",
                    "title": title,
                    "count": 120 + group_index * 37,
                    "items": items,
                }
            )
        return groups

    def _build_style_cards(self) -> list[dict[str, Any]]:
        names = [
            "硬边赛璐珞",
            "颗粒厚涂",
            "低饱和水彩",
            "复古网点",
            "几何平涂",
            "高反差摄影",
            "铅笔速写",
            "柔光插画",
            "黑色电影",
            "版画肌理",
            "霓虹像素",
            "极简留白",
        ]
        return [
            {
                "id": f"style-{index}",
                "title": name,
                "count": 42 + index * 17,
                "imageUrl": f"image://mock/{index + 6}",
                "traits": ["笔触", "色彩", "材质"],
            }
            for index, name in enumerate(names)
        ]

    def _build_cluster_cards(self) -> list[dict[str, Any]]:
        return [
            {
                "id": f"cluster-{index:02d}",
                "title": "噪声池" if index == 15 else f"簇 // {index + 1:02d}",
                "count": 19 + (index * 31) % 184,
                "density": 0.54 + (index % 7) * 0.06,
                "imageUrls": [f"image://mock/{(index * 3 + offset) % 24}" for offset in range(4)],
            }
            for index in range(16)
        ]

    def _select_record(self, record: dict[str, Any]) -> None:
        self._selected = {
            "id": record["id"],
            "title": record["title"],
            "summary": f"{record['group']}；强调场景与主题表达，不绑定具体人物。",
            "imageUrl": record["imageUrl"],
            "tags": record.get("tags", [record["group"], "模拟数据"]),
            "similarity": record.get("similarity", 0.88),
            "source": "DEMO DATA / NO FILE IO",
        }

    @Property(int, notify=currentPageChanged)
    def currentPage(self) -> int:
        return self._current_page

    @Property(QObject, constant=True)
    def galleryModel(self) -> QObject:
        return self._gallery_model

    @Property(list, constant=True)
    def contentGroups(self) -> list[dict[str, Any]]:
        return self._content_groups

    @Property(list, constant=True)
    def styleCards(self) -> list[dict[str, Any]]:
        return self._style_cards

    @Property(list, constant=True)
    def clusterCards(self) -> list[dict[str, Any]]:
        return self._cluster_cards

    @Property(list, notify=jobsChanged)
    def reviewItems(self) -> list[dict[str, Any]]:
        return self._review_items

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

    @Property(str, notify=configChanged)
    def visionBaseUrl(self) -> str:
        group = self._config.providers.vision
        return group.profiles[group.active_profile].base_url

    @Property(str, notify=configChanged)
    def embeddingBaseUrl(self) -> str:
        group = self._config.providers.embedding
        return group.profiles[group.active_profile].base_url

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
    def selectMockItem(self, item_id: str) -> None:
        selected_id = item_id
        record = next((item for item in self._gallery_records if item["id"] == item_id), None)
        if record is None and item_id.startswith("style-"):
            index = int(item_id.split("-")[1])
            record = self._gallery_records[index]
            style = self._style_cards[index]
            self._select_record(record)
            self._selected.update(
                {
                    "id": selected_id,
                    "title": style["title"],
                    "summary": "独立于人物与场景的画法、笔触、材质与明暗关系。",
                    "tags": style["traits"] + ["风格家族"],
                    "similarity": 0.91 - index * 0.013,
                }
            )
            self.selectedChanged.emit()
            return
        if record is None and item_id.startswith("cluster-"):
            index = int(item_id.split("-")[1])
            record = self._gallery_records[index]
            cluster = self._cluster_cards[index]
            self._select_record(record)
            self._selected.update(
                {
                    "id": selected_id,
                    "title": cluster["title"],
                    "summary": (
                        f"{cluster['count']} 个样本；簇内密度 "
                        f"{cluster['density']:.2f}，由特征空间自动形成。"
                    ),
                    "tags": ["自动簇", "无监督", f"密度-{cluster['density']:.2f}"],
                    "similarity": cluster["density"],
                }
            )
            self.selectedChanged.emit()
            return
        if record is not None:
            self._select_record(record)
            self._selected["id"] = selected_id
            self.selectedChanged.emit()

    @Slot(str)
    def startDemoJob(self, scenario: str = "success") -> None:
        try:
            job = self._job_service.start_demo(scenario)
        except Exception:
            LOGGER.exception("Unable to start demo job")
            self._set_toast("队列已满或 Worker 不可用")
            return
        self._set_toast(f"模拟任务已入队 // {str(job.id)[:8]}")
        self._refresh_jobs()

    @Slot(str)
    def cancelJob(self, job_id: str) -> None:
        self._job_service.cancel(job_id)
        self._set_toast("已请求取消任务")

    @Slot(str)
    def retryJob(self, job_id: str) -> None:
        try:
            self._job_service.retry(job_id)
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

    @Slot(str, bool, bool, str, str, str, str, result=bool)
    def saveSettings(
        self,
        locale: str,
        reduced_motion: bool,
        remote_paused: bool,
        vision_url: str,
        embedding_url: str,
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
        embedding_profile.base_url = embedding_url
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
        self._config = updated
        self._status["remotePaused"] = updated.providers.pause_all_remote
        self._metrics_monitor.set_context(
            queue_depth=len(self._review_items),
            remote_paused=updated.providers.pause_all_remote,
        )
        self.configChanged.emit()
        self.statusChanged.emit()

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
        if self._worker.drain(self._handle_worker_event):
            self._refresh_jobs()

    def _handle_worker_event(self, event: object) -> None:
        try:
            job = self._job_service.handle_worker_event(event)
        except (KeyError, ValueError):
            LOGGER.exception("Rejected worker event")
            return
        if job is not None:
            self._set_toast(f"任务 {str(job.id)[:8]} // {job.state.value}")

    def _refresh_jobs(self) -> None:
        jobs = self._job_repository.list_recent(20)
        self._review_items = [self._job_map(job) for job in jobs]
        if not self._review_items:
            self._review_items = [
                {
                    "id": "demo-empty",
                    "title": "等待模拟任务",
                    "state": "EMPTY",
                    "progress": 0,
                    "error": "使用本页任务实验台创建模拟任务",
                    "retryable": False,
                }
            ]
        self._metrics_monitor.set_context(
            queue_depth=len(jobs),
            remote_paused=self._config.providers.pause_all_remote,
        )
        self.jobsChanged.emit()

    @staticmethod
    def _job_map(job: JobSnapshot) -> dict[str, Any]:
        return {
            "id": str(job.id),
            "title": f"DEMO // {str(job.id)[:8]}",
            "state": job.state.value,
            "progress": round(job.progress * 100),
            "error": job.error_message or "状态流正常",
            "retryable": job.state in {JobState.FAILED, JobState.RETRY_PENDING},
        }

    def _set_toast(self, message: str) -> None:
        self._toast = message
        self.toastChanged.emit()

    @Slot()
    def shutdown(self) -> None:
        self._worker_timer.stop()
        self._metrics_monitor.stop()
        self._worker.shutdown()
