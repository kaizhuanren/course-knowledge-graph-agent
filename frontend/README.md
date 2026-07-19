# 课程知识图谱构建智能体 · 前端

Vue 3 + TypeScript + Element Plus + Pinia + Vue Router + ECharts 实现，对应《课程知识图谱构建智能体前端 UI 初步设计与调研指引》P0 页面集合。

## 启动

```bash
cd frontend
npm install
cp .env.development .env.local  # 可选，覆盖 VITE_API_BASE
npm run dev
```

默认开发地址：`http://localhost:5173`，前端通过 `/api` 访问后端，Vite 将 `/api` 代理到 `VITE_DEV_PROXY_TARGET`（默认 `http://127.0.0.1:8000`）。生产环境由根目录 Compose 的 Caddy 网关提供 HTTPS，并将 `/api` 转发到 FastAPI。

构建：

```bash
npm run build
```

## 目录结构

```
frontend/
├─ index.html
├─ vite.config.ts          # Vite + Element Plus 自动按需 + 别名 @
├─ src/
│  ├─ main.ts              # 应用入口；注册 Pinia / Router / Element Plus / 全局图标
│  ├─ App.vue
│  ├─ env.d.ts
│  ├─ api/                 # 与 FastAPI 接口一一对应的请求封装
│  │   ├─ request.ts       # Axios 实例 + 拦截器 + 401 跳登录
│  │   ├─ auth.ts / course.ts / document.ts / build.ts / graph.ts / llmConfig.ts / export.ts / log.ts
│  ├─ stores/              # Pinia 状态（auth/course/document/buildTask/graph/config）
│  ├─ router/              # Vue Router，含角色守卫
│  ├─ layout/              # DefaultLayout / Sidebar / TopBar
│  ├─ components/          # 业务组件
│  │   ├─ CourseHeader.vue        # 课程标题 / 版本 / 状态 / 快捷操作 / 二级导航
│  │   ├─ KnowledgePointTable.vue # 知识点审核表格
│  │   ├─ RelationTable.vue       # 关系审核表格
│  │   ├─ EvidenceDrawer.vue      # 证据抽屉（按文档聚合）
│  │   ├─ TaskTimeline.vue        # 构建任务 SSE 时间线
│  │   ├─ GraphCanvas.vue         # ECharts 关系网络
│  │   ├─ StatusTag.vue / ConfidenceBar.vue
│  ├─ views/               # 页面
│  │   ├─ Login.vue / Register.vue / Dashboard.vue / Courses.vue
│  │   ├─ LlmConfigs.vue / AgentConfigs.vue / Logs.vue / Users.vue / Error404.vue
│  │   └─ course/
│  │       ├─ CourseLayout.vue
│  │       └─ Overview.vue / Documents.vue / Build.vue / Chapters.vue
│  │          / KnowledgePoints.vue / Relations.vue / Graph.vue
│  │          / Quality.vue / Exports.vue / Settings.vue
│  ├─ utils/               # 通用工具：taskStream (SSE)、format、constants
│  ├─ styles/              # 全局 SCSS（设计 tokens + 通用 class）
│  └─ types/api.ts         # 与后端 Pydantic schema 对齐的 TS 类型
```

## P0 页面映射

| 文档章节 | 路由 | 视图 |
|---|---|---|
| 登录 / 注册 | `/login`, `/register` | `Login.vue`, `Register.vue` |
| Dashboard | `/dashboard` | `Dashboard.vue` |
| 智能对话 | `/chat` | `Chat.vue`，POST `/api/chat/stream` 流式输出 |
| 课程列表 | `/courses` | `Courses.vue` |
| 课程概览 | `/courses/:id` | `course/Overview.vue` |
| 文档管理 | `/courses/:id/documents` | `course/Documents.vue` |
| 图谱构建 | `/courses/:id/build` | `course/Build.vue` |
| 章节 | `/courses/:id/chapters` | `course/Chapters.vue` |
| 知识点审核 | `/courses/:id/knowledge-points` | `course/KnowledgePoints.vue` |
| 关系审核 | `/courses/:id/relations` | `course/Relations.vue` |
| 图谱可视化 | `/courses/:id/graph` | `course/Graph.vue` |
| 质量报告 | `/courses/:id/quality` | `course/Quality.vue` |
| 导出 | `/courses/:id/exports` | `course/Exports.vue` |
| 设置 | `/courses/:id/settings` | `course/Settings.vue` |
| 模型配置 | `/llm-configs` | `LlmConfigs.vue` |
| Agent 配置 | `/agent-configs` | `AgentConfigs.vue` |
| 日志 | `/logs` | `Logs.vue` |
| 用户 | `/users` | `Users.vue` |

## SSE 对话和任务流

`src/api/chat.ts` 使用带 `Authorization` Header 的 `fetch` 读取 `POST /api/chat/stream`，支持 `sources`、`token`、`done`、`error` 事件；生产环境由 Caddy 通过 HTTPS 转发。`src/utils/taskStream.ts` 继续封装知识图谱任务的 EventSource 流，任务流暂时使用 `?token=` 兼容浏览器原生 EventSource。

## 待补齐 / 后续

- 证据抽屉、质量报告、重复合并工作台、工作版本选择、发布和历史版本激活已接入真实接口。
- 文档页支持图片上传、原生元素解析与可选视觉增强；视觉增强需要配置 capability 为 `vision` 的模型。
- 学生端图谱视图（P2）暂未设计路由。
