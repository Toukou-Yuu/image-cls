# IMAGE//INDEX

Windows 11 本地图片投影与虚拟分类工具。阶段 1A 已完成多根目录采集、文件稳定性检测、
只读预处理、SQLite 生命周期与全彩缩略图缓存；CNT-006～CNT-012 已接入独立的视觉与
多模态 Embedding Provider，支持版本化内容特征和精确以图搜图。自动分类从 CNT-013 开始。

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
文件双向同步。自动化测试只生成临时图片，不读取用户图库。需要开始真实图库验证时，可在
设置页添加 `dev-data/library/` 或任意其他目录；建议第一批使用 200～500 张图片。

## 阶段 1A～1B 行为

- 未配置监听目录且 `demo_mode: true` 时，内容页继续显示确定性模拟图库。
- 配置目录后，内容页切换到“等待内容分析”，只从缓存异步加载正常全彩缩略图。
- 真实 Catalog 使用响应式纵向网格填满可用区域；缩略图分页加载并保持 delegate 虚拟化。
- 支持 JPG、JPEG、PNG、WebP、GIF；默认跳过链接、目录联接和下载临时扩展名。
- 顶部“文件”统计表示扫描发现的位置数；“唯一”按 SHA-256 内容身份去重，重复图片不会
  被误报为扫描遗漏。
- Worker 队列满、应用正常退出或进程崩溃时，未完成任务进入可恢复队列；重启后从稳定性
  检查继续，不会永久滞留在“处理中”。
- 删除、暂停或移除目录只会把位置标为离线，不会修改或删除原图、缓存与历史数据。
- 真实视觉与 Embedding Profile 默认选中，但 Provider 请求仍默认暂停；设置页确认隐私提示
  并恢复后，图片才会进入内容分析队列。
- 普通静态图片向 Embedding Provider 发送只读原图；GIF 和超长图发送缓存中的抽帧或切片。
- 内容页可以对图库图片或临时拖入的外部图片执行当前特征空间内的精确余弦 Top-K；外部
  查询不会加入图库或写入特征表。
