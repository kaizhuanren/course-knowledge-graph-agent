# 课程知识图谱构建智能体 · 前端展示 PPT

使用 `slides` skill 生成的单文件 HTML 演示文稿，共 21 张幻灯片。

## 内容大纲

| # | 标题 | 类型 |
|---|------|------|
| 1 | 课程知识图谱构建智能体 | Hero |
| 2 | 本次展示的五个部分 | 目录 |
| 3 | 安静、可信、结构清晰 | 设计哲学 |
| 4 | 三层设计 token 体系 | Color Swatches |
| 5 | 登录页 · 教师 / 管理员入口 | Screenshot + Text |
| 6 | 工作台 · 课程建设总览 | Screenshot + Text |
| 7 | 课程列表 · 后台高密度表格 | Screenshot + Text |
| 8 | 课程概览 · 二级导航入口 | Screenshot + Text |
| 9 | 文档管理 · 拖拽上传 + 解析预览 | Screenshot + Text (flip) |
| 10 | 图谱构建 · 4 步流程 + SSE 实时 | Screenshot + Text |
| 11 | 知识点审核 · 表格 + 证据抽屉 | Screenshot + Text (flip) |
| 12 | 关系审核 · 方向反转 + 关系类型 | Screenshot + Text |
| 13 | 图谱可视化 · ECharts 力导向 | Screenshot + Text (flip) |
| 14 | 质量报告 · 评分 + 跳转修复 | Screenshot + Text |
| 15 | 章节 · 导出 · 设置 | 3-Column Gallery |
| 16 | 模型 · Agent · 日志 · 用户 | 2x2 Gallery |
| 17 | 移动端响应式适配 | iPad Screenshot |
| 18 | 技术栈与亮点 | Tech Grid |
| 19 | 前端 → 后端调用链 | Architecture Flow |
| 20 | 前端代码规模与覆盖 | Metrics Dashboard |
| 21 | 让教师持续可用 | Closing |

## 查看方式

### 方式 1：本地 HTTP 服务

```bash
cd docs
python3 -m http.server 8001
# 访问 http://localhost:8001/frontend-showcase.html
```

### 方式 2：直接打开（部分浏览器对 file:// 有限制）

```bash
open docs/frontend-showcase.html
```

### 方式 3：Vite dev server（开发环境）

`docs/` 目录会被 Vite 静态服务托管：

```bash
cd docs
npx vite --port 5174
# 访问 http://localhost:5174/frontend-showcase.html
```

### 方式 4：离线 PPTX

如果需要可编辑 / 可分发的 PowerPoint 格式：

```bash
python3 scripts/html_to_pptx.py
# 输出 docs/frontend-showcase.pptx（≈ 6.8 MB，21 张 16:9 全屏图）
```

或直接打开：

```
docs/frontend-showcase.pptx
```

## 交互

- **方向键** ← →：切换上下张
- **空格键 / PageDown**：下一张
- **PageUp**：上一张
- **Home / End**：跳到首/末张
- **触屏滑动**：左右滑动切换
- **进度条**：顶部蓝色横条
- **页码**：底部居中显示「当前 / 总数」

## 文件清单

| 路径 | 大小 | 说明 |
|---|---|---|
| `docs/frontend-showcase.html` | 64 KB | 单文件 HTML 演示文稿（21 张幻灯片，零依赖） |
| `docs/frontend-showcase.pptx` | ≈ 6.8 MB | PowerPoint 版本，16:9 全屏图嵌入 |
| `docs/frontend-showcase.README.md` | — | 本说明 |
| `docs/shots/01-18*.png` | ≈ 4.7 MB | 18 张实际前端运行截图（1440×900 桌面 + 768×1024 iPad） |
| `docs/shots/slide-01..21.png` | ≈ 22 MB | 21 张幻灯片 2x 高清图（PPTX 源） |
| `scripts/html_to_pptx.py` | 3 KB | HTML → PPTX 转换脚本 |
