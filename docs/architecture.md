# IMAGE//INDEX 阶段 1B 架构

## 运行时数据流

```mermaid
flowchart LR
    QML["Qt Quick / QML"] --> VM["AppViewModel"]
    VM --> APP["Application Services"]
    APP --> DOMAIN["Domain rules"]
    APP --> PORTS["Typed ports"]
    PORTS --> DB["SQLite adapter"]
    PORTS --> CFG["YAML adapter"]
    PORTS --> WATCH["Watchdog + reconciliation scan"]
    PORTS --> WK["Spawn Worker gateway"]
    PORTS --> VP["Vision Provider"]
    PORTS --> EP["Embedding Provider"]
    APP --> SEARCH["NumPy exact cosine Top-K"]
    WK --> PREP["QImageReader preprocessor"]
    PREP -->|"typed result only"| WK
    DB -->|"signals through ViewModel"| QML
```

- QML 只调用 ViewModel，不访问数据库、文件或 Provider。
- Worker 不持有数据库连接，只返回类型化进度；主进程是唯一写者。
- `config/default.yaml` 是提交的默认模板，`user-data/config.yaml` 是运行时配置。
- 没有根目录时仍使用阶段 0 的确定性模拟数据；配置根目录后切换为真实 Catalog。
- 原图访问端口只有读取和 `stat`，不存在移动、删除、重命名或写入能力。
- Watcher 与 Worker 不访问数据库；扫描结果和预处理结果由主进程持久化。
- Provider 调用在线程池中执行，完成结果由主进程按阶段写入 `model_runs` 与 `features`；
  SQLite 仍保持单一写入责任边界。
- 内容任务按 `ANNOTATING → EMBEDDING → INDEXING` 推进；重试只补齐当前特征空间中缺失
  的阶段，不重复调用已成功的 Provider。
- 特征空间键由模型、提示词/Schema、输入策略、预处理版本、维数与归一化策略生成；旧空间
  在新空间构建完成前不会删除。
- 缩略图和预处理副本写入版本化缓存，QML 只通过异步 Image Provider 读取缓存。
- 有界 Worker 队列以显式 `ACCEPTED` / `BACKPRESSURE` 应答提交；只有接受后任务才进入
  `PREPROCESSING`，背压任务进入 `RETRY_PENDING` 并按 YAML 退避重试。
- Catalog 以位置 UUID 作为 UI 稳定键，按位置分页读取；位置数、唯一内容数和重复位置数
  分别统计，避免内容去重影响“扫描了多少文件”的展示。

## 启动顺序

1. 创建或校验运行时 YAML。
2. 配置本地结构化日志。
3. 校验数据库完整性并运行 Alembic migration。
4. 恢复非终态任务为 `RETRY_PENDING` 或 `FAILED`。
5. 启动有界 Worker、目录监听、校准扫描、系统指标线程和 QML 引擎。
6. 退出时把已投递但未完成的任务持久化为可恢复状态，再停止计时器、指标线程和 Worker，
   最后释放数据库连接。
