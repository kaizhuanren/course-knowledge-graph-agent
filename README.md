# 课程知识图谱构建智能体

独立 Web 系统，前端使用 Vue 3 + Element Plus，后端使用 Python + FastAPI，SQLite 保存业务数据，Qwen/OpenAI/DeepSeek 通过 OpenAI-compatible 协议调用，Qwen Embedding + LangChain + Chroma 提供 RAG。

## 功能

- 用户注册、登录、JWT、个人资料和管理员用户管理
- 工作台真实统计、课程与文档管理
- PDF、PPTX、DOCX、TXT、Markdown 与常见图片解析，保留页面元素、坐标和图片资产
- 大模型配置、连通性测试和加密存储
- 智能体配置、智能体介绍和知识图谱构建调用
- Qwen 流式对话、Chroma 检索和 RAG 来源展示
- 审计日志、模型调用日志和 SSE 任务进度
- 证据定位、质量问题修复、知识点合并、图谱版本发布/回滚
- Caddy HTTPS 网关和 Docker Compose 全栈部署

## 一键部署

确保 Docker daemon 已运行。需要使用阿里云模型时，先在当前终端设置新生成的 Key 和业务空间 OpenAI-compatible 地址：

```bash
export QWEN_API_KEY="your-new-key"
export QWEN_BASE_URL="your-openai-compatible-base-url"
export DOMAIN="your-domain.example.com"
./scripts/deploy.sh
```

脚本会自动：

1. 创建 `.env` 并生成 JWT、API Key 加密密钥；
2. 创建 `.secrets/bootstrap_admin_password`；
3. 构建并启动 backend、frontend、Caddy gateway；
4. 初始化 SQLite 表、默认管理员和默认智能体配置。

本地首次部署可不设置 `DOMAIN`，默认使用 `localhost`。管理员用户名默认为 `admin`，密码保存在：

```bash
cat .secrets/bootstrap_admin_password
```

部署后访问：

```text
https://DOMAIN/
```

## 手动部署

```bash
python3 scripts/init_env.py
docker compose -p course-kg-agent up -d --build
```

停止服务：

```bash
docker compose -p course-kg-agent down
```

## 本地开发

后端：

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install ".[dev]"
uvicorn app.main:app --reload --port 8000
```

前端：

```bash
cd frontend
npm install
npm run dev
```

## 主要接口

- `POST /api/auth/register`、`POST /api/auth/login`、`GET/PUT /api/auth/me`
- `GET/POST/PUT /api/users`、用户启停与密码重置
- `GET /api/dashboard`
- `GET/POST/PUT/DELETE /api/llm-configs`
- `GET/POST/PUT/DELETE /api/agent-configs`
- `GET /api/agents/introduction`
- `POST /api/chat/stream`：SSE 大模型/RAG 对话
- `POST /api/agent/kg-build`、`GET /api/agent/kg-build/{task_id}/stream`
- `GET /api/audit-logs`、`GET /api/call-logs`

更多前后端说明见 `backend/README.md` 和 `frontend/README.md`。

## 图片与复杂文档解析

默认 `DOCUMENT_PARSER_BACKEND=native`，使用 PyMuPDF、python-docx 和 python-pptx 的原生文本快路径，同时抽取 PDF/DOCX/PPTX 内图片、表格、页面/幻灯片位置和 bbox。扫描页会尝试系统 Tesseract OCR；未安装时仍保存整页图片资产，供后续视觉模型处理。

设置 `DOCUMENT_PARSER_BACKEND=mineru` 或 `ppstructure` 以及 `DOCUMENT_PARSER_URL`，可以连接自托管解析网关。网关接收 multipart `file`，返回 `{"elements": [...]}`；元素支持 `text`、`element_type`、`page_number`、`slide_number`、`bbox`、`ocr_text`、`description` 与 `asset_base64`。

在模型配置中新增 capability 为 `vision` 的 Qwen/OpenAI-compatible 模型，并在文档页开启“视觉增强”，系统只会发送抽取出的图片区域。OCR 原文与视觉描述分别保存，图片不会以 base64 写入 SQLite。
