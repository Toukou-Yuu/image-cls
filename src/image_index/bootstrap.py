from __future__ import annotations

import logging
import multiprocessing
import os
import sys
from importlib.resources import files
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QUrl
from PySide6.QtGui import QFont, QFontDatabase, QFontInfo
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtWidgets import QApplication

from image_index.application.config import AppConfig
from image_index.application.ports import MultimodalEmbeddingProvider, VisionProvider
from image_index.application.services import (
    ContentAnalysisService,
    ExactImageSearchService,
    IngestionService,
    JobService,
)
from image_index.infrastructure.config import ConfigFileRepository, ConfigLoadError
from image_index.infrastructure.database import (
    DatabaseStartupError,
    SqlAlchemyCatalogRepository,
    SqlAlchemyFeatureRepository,
    SqlAlchemyJobRepository,
    initialize_database,
)
from image_index.infrastructure.filesystem import (
    AtomicArtifactStore,
    LocalReadOnlyImageSource,
    RootWatcherService,
)
from image_index.infrastructure.logging_setup import configure_logging
from image_index.infrastructure.metrics import LocalSystemMetrics
from image_index.infrastructure.providers import (
    FakeEmbeddingProvider,
    FakeVisionProvider,
    OpenAICompatibleEmbeddingProvider,
    OpenAICompatibleVisionProvider,
)
from image_index.ui.directory_picker import QtDirectoryPicker
from image_index.ui.mock_image_provider import MockImageProvider
from image_index.ui.thumbnail_provider import CachedThumbnailProvider
from image_index.ui.viewmodel import AppViewModel
from image_index.worker.gateway import SpawnWorkerGateway


def project_root() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parents[2]


def resolve_project_path(root: Path, configured_path: str) -> Path:
    path = Path(configured_path)
    return path if path.is_absolute() else (root / path).resolve()


PIXEL_UI_FONT = "Fusion Pixel 12px Prop zh_hans"
PIXEL_MONO_FONT = "Fusion Pixel 12px Mono zh_hans"


def _providers(config: AppConfig) -> tuple[VisionProvider, MultimodalEmbeddingProvider]:
    vision_group = config.providers.vision
    vision_profile = vision_group.profiles[vision_group.active_profile]
    embedding_group = config.providers.embedding
    embedding_profile = embedding_group.profiles[embedding_group.active_profile]
    vision: VisionProvider = (
        FakeVisionProvider(vision_group.active_profile, vision_profile.model)
        if vision_profile.protocol == "fake"
        else OpenAICompatibleVisionProvider(vision_group.active_profile, vision_profile)
    )
    embedding: MultimodalEmbeddingProvider = (
        FakeEmbeddingProvider(
            embedding_group.active_profile,
            embedding_profile.model,
            embedding_profile.expected_dimension or 2048,
        )
        if embedding_profile.protocol == "fake"
        else OpenAICompatibleEmbeddingProvider(embedding_group.active_profile, embedding_profile)
    )
    return vision, embedding


def _load_fonts(root: Path) -> tuple[bool, str]:
    font_dir = root / "src/image_index/ui/assets/fonts"
    if not font_dir.exists():
        return False, f"pixel font directory missing: {font_dir}"
    loaded_families: set[str] = set()
    for font_path in font_dir.glob("*.ttf"):
        font_id = QFontDatabase.addApplicationFont(str(font_path))
        if font_id < 0:
            continue
        loaded_families.update(QFontDatabase.applicationFontFamilies(font_id))
    expected = {PIXEL_UI_FONT, PIXEL_MONO_FONT}
    missing: list[str] = sorted(expected - loaded_families)
    inexact: list[str] = sorted(
        family for family in expected if not QFontInfo(QFont(family)).exactMatch()
    )
    if missing or inexact:
        parts: list[str] = []
        if missing:
            parts.append("missing: " + ", ".join(missing))
        if inexact:
            parts.append("fallback: " + ", ".join(inexact))
        return False, "; ".join(parts)
    return True, ""


def main() -> int:
    multiprocessing.freeze_support()
    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Basic")
    root = project_root()
    config_repository = ConfigFileRepository(
        root / "config/default.yaml",
        root / "user-data/config.yaml",
    )
    try:
        config_repository.ensure_exists()
        config = config_repository.reload()
    except ConfigLoadError as error:
        for issue in error.issues:
            print(f"CONFIG ERROR {issue.field}: {issue.message}", file=sys.stderr)
        return 2

    configure_logging(
        resolve_project_path(root, config.paths.log_dir),
        level=config.logging.level,
        max_bytes=config.logging.max_bytes,
        backup_count=config.logging.backup_count,
    )
    logger = logging.getLogger(__name__)

    try:
        database = initialize_database(root, resolve_project_path(root, config.paths.database))
    except DatabaseStartupError as error:
        logger.exception("Database startup failed")
        print(str(error), file=sys.stderr)
        return 3

    job_repository = SqlAlchemyJobRepository(database.session_factory)
    recovered = job_repository.recover_incomplete()
    if recovered:
        logger.warning("Recovered interrupted jobs", extra={"stage": "startup"})

    worker = SpawnWorkerGateway(capacity=config.queue.capacity)
    worker.start()
    job_service = JobService(
        job_repository,
        worker,
        max_attempts=config.queue.max_attempts,
        retry_delays=tuple(config.queue.retry_delays_seconds),
    )
    metrics = LocalSystemMetrics()

    app = QApplication(sys.argv)
    QCoreApplication.setOrganizationName("IMAGE INDEX")
    QCoreApplication.setApplicationName("IMAGE//INDEX")
    font_ready, font_diagnostic = _load_fonts(root)
    if not font_ready:
        logger.error("Pixel font validation failed: %s", font_diagnostic)
    engine = QQmlApplicationEngine()
    engine.addImageProvider("mock", MockImageProvider())
    cache_dir = resolve_project_path(root, config.paths.cache_dir)
    engine.addImageProvider("thumb", CachedThumbnailProvider(cache_dir))
    catalog_repository = SqlAlchemyCatalogRepository(database.session_factory)
    feature_repository = SqlAlchemyFeatureRepository(database.session_factory)
    ingestion_service = IngestionService(
        config=config,
        watcher=RootWatcherService(capacity=config.queue.capacity),
        catalog_repository=catalog_repository,
        job_repository=job_repository,
        worker=worker,
        artifact_store=AtomicArtifactStore(cache_dir),
        cache_dir=cache_dir,
    )
    vision_provider, embedding_provider = _providers(config)
    content_analysis_service = ContentAnalysisService(
        config=config,
        catalog_repository=catalog_repository,
        feature_repository=feature_repository,
        job_repository=job_repository,
        image_source=LocalReadOnlyImageSource(),
        cache_dir=cache_dir,
        prompt=files("image_index.prompts")
        .joinpath("content-prompt-v1.txt")
        .read_text(encoding="utf-8"),
        vision_provider=vision_provider,
        embedding_provider=embedding_provider,
    )
    search_service = ExactImageSearchService(feature_repository)
    view_model = AppViewModel(
        config_repository=config_repository,
        job_repository=job_repository,
        job_service=job_service,
        worker=worker,
        metrics=metrics,
        config_path=root / "user-data/config.yaml",
        font_diagnostic=font_diagnostic,
        ingestion_service=ingestion_service,
        content_analysis_service=content_analysis_service,
        search_service=search_service,
        feature_repository=feature_repository,
        provider_factory=_providers,
        directory_picker=QtDirectoryPicker(),
    )
    engine.rootContext().setContextProperty("appViewModel", view_model)
    qml_path = root / "src/image_index/ui/qml/Main.qml"
    engine.load(QUrl.fromLocalFile(str(qml_path)))
    if not engine.rootObjects():
        view_model.shutdown()
        metrics.close()
        database.engine.dispose()
        return 4
    app.aboutToQuit.connect(view_model.shutdown)
    exit_code = app.exec()
    metrics.close()
    database.engine.dispose()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
