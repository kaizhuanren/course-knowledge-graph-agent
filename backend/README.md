# 课程知识图谱构建智能体后端

按 `docs/课程知识图谱构建智能体_后端架构设计_开发交接版.md` 初始化的 FastAPI 后端。

## Qwen 与 RAG 配置

复制 `.env.example` 后设置 `QWEN_API_KEY`。默认使用 `qwen3.7-plus` 作为文本模型、`qwen3.7-text-embedding` 作为向量模型，`QWEN_BASE_URL` 使用阿里云 OpenAI 兼容接口。文档解析后会将 chunk 写入 `CHROMA_DIR`，`POST /api/chat/stream` 支持基于课程文档的 LangChain + Chroma RAG 流式回答。

## Docker HTTPS 部署

在项目根目录复制 `.env.example` 为 `.env`，填写随机的 `JWT_SECRET_KEY`、`API_KEY_ENCRYPTION_KEY`、`QWEN_API_KEY`，并创建管理员密码文件 `./.secrets/bootstrap_admin_password`。设置 `DOMAIN` 解析到服务器后执行：

```bash
docker compose -p course-kg-agent up -d --build
```

网关会将 HTTP 重定向到 HTTPS，`/api` 转发到后端，其他路径转发到前端。开发环境仍可分别启动：

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install ".[dev]"
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## 已覆盖主路径

- JWT 注册、登录、当前用户
- 课程 CRUD 与 owner/admin 权限校验
- 文档上传、解析、chunk 查询
- 图谱构建任务、历史事件、SSE
- 规则型章节、知识点、关系候选生成
- 知识点/关系审核、反转、软删除
- 图谱版本、质量检测、发布
- JSON/CSV/Cypher 导出
- LLM 配置脱敏存储、连通性测试和调用日志
- Qwen 流式对话、Qwen embedding、LangChain + Chroma RAG
- 文档元素/图片资产、扫描页 OCR 回退、可选视觉模型描述
- 证据 API、重复知识点合并、质量报告、版本发布/激活/比较

当前未配置 `QWEN_API_KEY` 时，文档解析仍会完成，但 chunk 的 embedding 状态会保留为 pending 或 failed，RAG 对话接口会返回未配置提示。

文档状态严格区分 `uploaded -> parsing -> parsed -> indexed`：只有 embedding 成功后才进入 `indexed`。旧 `.doc/.ppt` 仍需先转换为 `.docx/.pptx`。
