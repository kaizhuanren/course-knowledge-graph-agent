> "智能体到底怎么实现的？我从三个支柱讲：**Tool、Prompt、CLI**。
>
> **Tool**：Teacher Agent 注册了 20 个 OpenAI function-calling 工具，分查询 / 修改 / 治理三大族。代码在 `services/teacher_agent_service.py` 的 `AGENT_TOOLS` 列表中声明，由 LLM 自由选择调用，实际派发在 `_execute_tool()` 函数里。
>
> **Prompt**：三层——`system_prompt` 定义角色和 5 步工作流；`prompt_template` 用 `{{course}}` `{{content}}` 占位符；`run_adjust_agent` 在运行时组装 messages 数组：system + 课程上下文 + 历史 + 用户消息。
>
> **CLI**：`python -m app.cli.init_data` 启动时会依次执行——建表、`bootstrap_admin` 创建默认管理员、`ensure_default_agent` 注册默认 Agent 配置、`seed_default_llm_configs` 注册默认大模型配置。这是智能体第一次跑起来前的'启动器'。"