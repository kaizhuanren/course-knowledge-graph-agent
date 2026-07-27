# course-kg-report - Design Spec

> Human-readable design narrative — rationale, audience, style, color choices, content outline. Read once by downstream roles for context.
>
> Machine-readable execution contract: `spec_lock.md` (color / typography / icon / image short form). Executor re-reads `spec_lock.md` before every SVG page to resist context-compression drift. Keep both in sync; on divergence, `spec_lock.md` wins.

## I. Project Information

| Item | Value |
| ---- | ----- |
| **Project Name** | course-kg-report |
| **Canvas Format** | PPT 16:9 (1280×720) |
| **Page Count** | 14 |
| **Design Style** | B) General Consulting + 极简规范风 |
| **Target Audience** | 项目评审 / 教师团队 / 教育平台产品方 |
| **Use Case** | 课程知识图谱构建智能体 — 10 分钟汇报（v2） |
| **Created Date** | 2026-07-26 (v2 更新) |

---

## II. Canvas Specification

| Property | Value |
| -------- | ----- |
| **Format** | PPT 16:9 |
| **Dimensions** | 1280×720 |
| **viewBox** | `0 0 1280 720` |
| **Margins** | 左右 60px / 上下 50px |
| **Content Area** | 1160×620 |

---

## III. Visual Theme

### Theme Style
- **Style**: B) General Consulting + 极简规范风
- **Theme**: Light theme
- **Tone**: 严谨 / 规范 / 科技 / 教育

### Color Scheme

| Role | HEX | Purpose |
| ---- | --- | ------- |
| **Background** | `#FFFFFF` | 页面主背景 |
| **Secondary bg** | `#F8FAFC` | 卡片底色 |
| **Primary** | `#1565C0` | 标题 / 重要强调 / 主图标 |
| **Accent** | `#F59E0B` | 编号 / 关键数字 |
| **Secondary accent** | `#0EA5E9` | 副标题 / 链接 / 流程节点 |
| **Body text** | `#1F2937` | 正文主色 |
| **Secondary text** | `#4B5563` | 次要说明 |
| **Tertiary text** | `#9CA3AF` | 脚注 / 标注 |
| **Border/divider** | `#E5E7EB` | 卡片边框 |
| **Success** | `#10B981` | 完成状态 / 自动审核 |
| **Warning** | `#EF4444` | 警告 / 错误标记 |
| **Agent color** | `#8B5CF6` | Agent / 自然语言相关强调 |

### Gradient Scheme

```xml
<linearGradient id="headerGradient" x1="0%" y1="0%" x2="100%" y2="0%">
  <stop offset="0%" stop-color="#1565C0"/>
  <stop offset="100%" stop-color="#0EA5E9"/>
</linearGradient>
```

---

## IV. Typography System

### Font Plan

**Typography direction**: 现代 CJK 无衬线（Concord）

| Role | Chinese | English | Fallback tail |
| ---- | ------- | ------- | ------------- |
| **Title** | `"Microsoft YaHei"`, `"PingFang SC"` | `Arial` | `sans-serif` |
| **Body** | `"Microsoft YaHei"`, `"PingFang SC"` | `Arial` | `sans-serif` |
| **Emphasis** | `"Microsoft YaHei"`, `"PingFang SC"` | `Arial` | `sans-serif` |
| **Code** | — | `Consolas`, `"Courier New"` | `monospace` |

**Per-role font stacks**:
- Title: `"Microsoft YaHei", "PingFang SC", Arial, sans-serif`
- Body: `"Microsoft YaHei", "PingFang SC", Arial, sans-serif`
- Emphasis: same as Body
- Code: `Consolas, "Courier New", monospace`

### Font Size Hierarchy

**Baseline**: Body = 20px

| Purpose | Ratio | px | Weight |
| ------- | ----- | --- | ------ |
| Cover title (hero) | 2.8x | 56 | Bold |
| Page title | 1.8x | 36 | Bold |
| Subtitle | 1.2x | 24 | SemiBold |
| **Body** | **1x** | **20** | Regular |
| Card title | 1.1x | 22 | SemiBold |
| Annotation | 0.7x | 14 | Regular |
| Page number | 0.6x | 12 | Regular |

---

## V. Layout Principles

### Page Structure
- **Header area**: 顶部 0-90px（标题 + 强调色横条）
- **Content area**: 90-660px
- **Footer area**: 660-720px

### Layout Pattern Library

| Pattern | Usage |
| ------- | ----- |
| Single column centered | 封面、收尾、核心概念 |
| 3 / 4 column cards | 功能并列、技术栈模块 |
| Top-bottom split | 流程图、长截图 |
| Asymmetric split (4:6 / 6:4) | 截图 + 文字说明 |
| Matrix grid (2×2) | 功能项分类 |
| Bulleted list | 规范要求 |

### Spacing Specification

**Universal**:
- Safe margin from canvas edge: 60px
- Content block gap: 32px
- Icon-text gap: 12px

**Card-based**:
- Card gap: 24px
- Card padding: 24px
- Card border radius: 12px
- 3-column card width: 360px

---

## VI. Icon Usage Specification

### Source
- **Built-in icon library**: `templates/icons/chunk-filled/`

### Recommended Icon List

| Purpose | Icon Path | Page |
| ------- | --------- | ---- |
| 用户管理 | `chunk-filled/users` | P05 |
| 用户登录 | `chunk-filled/key` | P05 |
| JWT 认证 | `chunk-filled/shield-check` | P05 |
| 系统首页 | `chunk-filled/home` | P05 |
| 模型配置 | `chunk-filled/robot` | P05, P09 |
| 智能体 | `chunk-filled/lightbulb` | P05, P09 |
| 智能体管理 | `chunk-filled/toolbox` | P05 |
| 大模型对话 | `chunk-filled/comment-dots` | P05 |
| 调用历史 | `chunk-filled/list` | P05 |
| 接口协议 | `chunk-filled/code` | P06 |
| 部署 | `chunk-filled/cloud-arrow-up` | P06 |
| 数据库 | `chunk-filled/database` | P04 |
| 文档解析 | `chunk-filled/file` | P07, P08 |
| 知识点 | `chunk-filled/bookmark` | P08 |
| 知识关系 | `chunk-filled/share-nodes` | P08 |
| 编码 | `chunk-filled/tag` | P08 |
| 知识图谱 | `chunk-filled/chart-bar` | P11 |
| 输出 | `chunk-filled/files` | P13 |
| 多 Agent | `chunk-filled/cog` | P09 |
| 自动审核 | `chunk-filled/shield-check` | P09 |
| 自然语言 | `chunk-filled/comment-dots` | P10 |
| Tree 视图 | `chunk-filled/share-nodes` | P11 |
| 问题/挑战 | `chunk-filled/key-skeleton` | P03 |

---

## VII. Visualization Reference List

Catalog read: 71 templates

| Page | Template | Path | Summary-quote (verbatim) | Usage |
| ---- | -------- | ---- | ------------------------ | ----- |
| P03 | bullet_problem_grid | `templates/charts/bullet_problem_grid.svg` | "Pick for 4-6 parallel problem statements with one-line causes. Skip if problems are sequential (use process_flow)." | 6 大核心问题卡片 |
| P09 | pipeline_horizontal | `templates/charts/pipeline_horizontal.svg` | "Pick for 4-7 sequential pipeline phases with arrows. Skip if branches/feedback loops dominate (use process_flow)." | 多 Agent 工作流串联 |
| P10 | teacher_nlp_flow | `templates/charts/teacher_nlp_flow.svg` | "Pick for natural-language to structured edit flow. Skip if edits are pre-defined menu (use simple_action_menu)." | 教师自然语言改图谱 |

**Runners-up**:
- `matrix_grid_2x2` | rejected for P03: 6 个问题用 2x3 矩阵不平衡，bullet_problem_grid 更适配
- `process_flow` | rejected for P09: 流程图有反馈环，pipeline_horizontal 更直观
- `process_flow` | rejected for P10: 自然语言转换比通用流程复杂，teacher_nlp_flow 突出语义

---

## VIII. Image Resource List

| Filename | Dimensions | Ratio | Purpose | Type | Layout pattern | Acquire Via | Status |
| -------- | --------- | ----- | ------- | ---- | -------------- | ----------- | ------ |
| shot-dashboard.png | 1440×900 | 1.60 | 系统首页看板 | Photography | #3 right-third image + text 4:6 | user | Existing |
| shot-knowledge-points.png | 1440×900 | 1.60 | 知识点抽取结果 | Photography | #3 right-third image + text 4:6 | user | Existing |
| shot-graph.png | 1440×900 | 1.60 | 知识图谱可视化 | Photography | #4 left-third image + text 6:4 | user | Existing |
| shot-quality.png | 1440×900 | 1.60 | 知识点质量修复面板 | Photography | #4 left-third image + text 6:4 | user | Existing |

---

## IX. Content Outline (v2)

### Slide 01 - Cover
- **Layout**: Single column centered + 强调色横条
- **Title**: 课程知识图谱构建智能体
- **Subtitle**: 面向智慧课程建设的知识资产自动构建与治理系统
- **Info**: 汇报人：沈思桐 · v1.0 · 2026.07

### Slide 02 - Agenda
- **Layout**: 编号清单（4 块区域）
- **Title**: 汇报大纲
- **Content**: 1. 项目背景与目标  2. 技术栈与开发规范  3. 智能体核心能力  4. 演示与总结

### Slide 03 - 项目背景 + 核心问题
- **Layout**: 上半部分背景叙述 + 下半 6 个问题卡
- **Title**: 课程资源丰富，但系统不知道背后的知识结构
- **Content**: 6 大核心问题卡：资料碎片化 / 结构隐性化 / 前驱不清晰 / AI 缺少依据 / 人工成本高 / 结果不可追溯

### Slide 04 - 总体技术路线
- **Layout**: 7 行技术栈表
- **Title**: 统一技术栈

### Slide 05 - 基础功能（统一开发要求）
- **Layout**: 三列卡片
- **Title**: 统一开发要求·基础功能
- **Content**: 用户管理 / 系统管理 / 智能体相关

### Slide 06 - 接口协议 + 统一部署
- **Layout**: 上下两段
- **Title**: 接口协议 + 统一部署

### Slide 07 - 智能体·建设目标 + 输入
- **Layout**: 左目标 + 右输入 + 底部核心流程
- **Title**: 课程知识图谱构建智能体

### Slide 08 - 四大核心功能
- **Layout**: 2x2 卡片
- **Title**: 课程解析 / 知识点抽取 / 关系构建 / 知识点编码

### Slide 09 - 多 Agent 协作 + LLM 自动审核
- **Layout**: 横向流水线（6 个 Agent）
- **Title**: 多 Agent 协作 + LLM 自动审核
- **Content**: Document Parser / Chapter Builder / KP Extractor / Relation Builder / Graph Validator（LLM 自动审核）/ Export

### Slide 10 - 教师自然语言修改图谱
- **Layout**: 自然语言输入 → 意图理解 → 变更预览 → 人工确认
- **Title**: Agentic：教师自然语言修改图谱
- **Content**: 示例对话、预览机制、安全边界

### Slide 11 - 图谱多视图展示
- **Layout**: 三视图并列：Tree / Graph / Relations
- **Title**: 图谱多视图：Tree / Network / Relations
- **Content**: 三种视图的适用场景

### Slide 12 - 截图：系统首页
- **Layout**: 左 4 + 右 6
- **Title**: 系统首页 Dashboard

### Slide 13 - 截图：知识图谱 + 质量修复
- **Layout**: 左右各一张图
- **Title**: 知识图谱 + 质量修复

### Slide 14 - 输出 + 总结
- **Layout**: 上输出三列 + 下总结
- **Title**: 输出与下一步

---

## X. Speaker Notes Requirements

- **Naming**: `notes/P01.md` ~ `notes/P14.md`
- **Style**: 正式汇报，每页 1-2 句开场 + 关键讲解点
- **Total duration**: ~10 分钟
- **Mode**: inform + report

---

## XI. Technical Constraints Reminder

### SVG Generation Must Follow:
1. viewBox: `0 0 1280 720`
2. Background uses `<rect>` elements
3. Text wrapping uses `<tspan>` (`<foreignObject>` FORBIDDEN)
4. Transparency uses `fill-opacity` / `stroke-opacity`; `rgba()` FORBIDDEN
5. FORBIDDEN: `mask`, `<style>`, `class`, `foreignObject`
6. FORBIDDEN: `textPath`, `animate*`, `script`
7. Text characters: write typography & symbols as raw Unicode
8. XML reserved chars: `&amp;` `&lt;` `&gt;` `&quot;` `&apos;`

### PPT Compatibility Rules:
- `<g opacity="...">` FORBIDDEN; set on each child element individually
- Image transparency uses overlay mask layer
- Inline styles only; external CSS and `@font-face` FORBIDDEN