# IMAGE//INDEX

Windows 11 本地图片投影与虚拟分类工具。阶段 0 提供可交互的模拟图库、YAML 配置、
SQLite 任务状态与黑白像素风 Qt Quick 界面，不读取真实图库，也不调用远程模型。

UI 外壳遵守严格 1-bit 视觉契约：只使用纯黑和纯白，状态通过反色、边框和抖动纹理
表达。图片内容使用正常的原色缩略图，不套用 UI 风格。应用启动时会验证捆绑像素字体，
避免静默回退到系统字体。

## 开发启动

```powershell
uv sync --group dev
uv run image-index
```

质量检查：

```powershell
uv run ruff format --check .
uv run ruff check .
uv run pyright
uv run lint-imports
uv run pytest
```

运行配置首次启动时从 `config/default.yaml` 复制到 `user-data/config.yaml`。设置页与该
文件双向同步。测试图片可手动放入 `dev-data/library/`，阶段 0 不会读取它们。
