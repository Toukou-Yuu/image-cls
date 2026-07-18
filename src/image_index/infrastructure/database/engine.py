from __future__ import annotations

import shutil
import sqlite3
from dataclasses import dataclass
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker


class DatabaseStartupError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class DatabaseRuntime:
    engine: Engine
    session_factory: sessionmaker[Session]


def _enable_sqlite_pragmas(dbapi_connection: object, _connection_record: object) -> None:
    connection = dbapi_connection
    cursor = connection.cursor()  # type: ignore[attr-defined]
    cursor.execute("PRAGMA journal_mode=WAL")
    cursor.execute("PRAGMA foreign_keys=ON")
    cursor.execute("PRAGMA busy_timeout=5000")
    cursor.close()


def _alembic_config(project_root: Path, database_path: Path) -> Config:
    config = Config(str(project_root / "alembic.ini"))
    migrations = project_root / "src/image_index/infrastructure/database/migrations"
    config.set_main_option("script_location", str(migrations))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path.as_posix()}")
    return config


def _verify_integrity(database_path: Path) -> None:
    if not database_path.exists() or database_path.stat().st_size == 0:
        return
    try:
        with sqlite3.connect(database_path) as connection:
            result = connection.execute("PRAGMA integrity_check").fetchone()
    except sqlite3.DatabaseError as error:
        raise DatabaseStartupError("数据库无法读取；原文件未被覆盖。") from error
    if result is None or result[0] != "ok":
        raise DatabaseStartupError("数据库完整性检查失败；原文件未被覆盖。")


def _verify_revision(config: Config, database_path: Path) -> None:
    if not database_path.exists() or database_path.stat().st_size == 0:
        return
    try:
        with sqlite3.connect(database_path) as connection:
            row = connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='alembic_version'"
            ).fetchone()
            if row is None:
                return
            version_row = connection.execute("SELECT version_num FROM alembic_version").fetchone()
    except sqlite3.DatabaseError as error:
        raise DatabaseStartupError("无法读取数据库版本。") from error
    if version_row is None:
        return
    script = ScriptDirectory.from_config(config)
    known_revisions = {revision.revision for revision in script.walk_revisions()}
    if version_row[0] not in known_revisions:
        raise DatabaseStartupError(
            f"数据库版本 {version_row[0]} 高于或不属于当前应用，已拒绝启动。"
        )


def initialize_database(project_root: Path, database_path: Path) -> DatabaseRuntime:
    database_path.parent.mkdir(parents=True, exist_ok=True)
    _verify_integrity(database_path)
    config = _alembic_config(project_root, database_path)
    _verify_revision(config, database_path)
    backup_path = database_path.with_suffix(database_path.suffix + ".migration.bak")
    if database_path.exists() and database_path.stat().st_size > 0:
        shutil.copy2(database_path, backup_path)
    try:
        command.upgrade(config, "head")
    except Exception as error:
        if backup_path.exists():
            shutil.copy2(backup_path, database_path)
        raise DatabaseStartupError("数据库迁移失败，已保留迁移前备份。") from error

    engine = create_engine(
        f"sqlite:///{database_path.as_posix()}",
        future=True,
        pool_pre_ping=True,
    )
    event.listen(engine, "connect", _enable_sqlite_pragmas)
    with engine.connect() as connection:
        integrity = connection.execute(text("PRAGMA integrity_check")).scalar_one()
        if integrity != "ok":
            engine.dispose()
            raise DatabaseStartupError("迁移后数据库完整性检查失败。")
    return DatabaseRuntime(
        engine=engine,
        session_factory=sessionmaker(engine, expire_on_commit=False),
    )
