# IMAGE//INDEX 阶段 0 架构

## 运行时数据流

```mermaid
flowchart LR
    QML["Qt Quick / QML"] --> VM["AppViewModel"]
    VM --> APP["Application Services"]
    APP --> DOMAIN["Domain rules"]
    APP --> PORTS["Typed ports"]
    PORTS --> DB["SQLite adapter"]
    PORTS --> CFG["YAML adapter"]
    PORTS --> WK["Spawn Worker gateway"]
    WK --> FAKE["Fake Worker process"]
    FAKE -->|"typed progress only"| WK
    DB -->|"signals through ViewModel"| QML
```

- QML 只调用 ViewModel，不访问数据库、文件或 Provider。
- Worker 不持有数据库连接，只返回类型化进度；主进程是唯一写者。
- `config/default.yaml` 是提交的默认模板，`user-data/config.yaml` 是运行时配置。
- 阶段 0 的 1,000 条图库记录和 24 种缩略图均为确定性模拟数据。
- 原图访问端口只有读取和 `stat`，不存在移动、删除、重命名或写入能力。

## 启动顺序

1. 创建或校验运行时 YAML。
2. 配置本地结构化日志。
3. 校验数据库完整性并运行 Alembic migration。
4. 恢复非终态任务为 `RETRY_PENDING` 或 `FAILED`。
5. 启动有界 Fake Worker、系统指标线程和 QML 引擎。
6. 退出时停止计时器、指标线程和 Worker，再释放数据库连接。
