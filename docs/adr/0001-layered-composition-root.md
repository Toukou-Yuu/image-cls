# ADR-0001：分层与唯一 Composition Root

- 状态：接受
- 日期：2026-07-18

## 决策

采用 `domain → application → adapters` 的依赖方向，所有具体对象只在 `bootstrap.py`
组装。Domain 不依赖 Qt、SQLAlchemy、HTTP 或 Worker；Application 只依赖具名类型与端口。

## 后果

- Provider、SQLite、YAML 和 Worker 可以被测试替身替换。
- QML 不会形成隐藏的数据库或网络调用。
- 使用 import-linter 自动阻止跨层依赖。
