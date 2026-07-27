> "相对原始文档的一大增强是多 Agent 协作。流水线被拆为 Document Parser、Chapter Builder、KP Extractor、Graph Validator、Export 等可独立替换的 Agent，每个 Agent 都可单独调试、调优。
>
> Graph Validator 这一步是 **LLM 自动审核**——模型自动判断重复、孤立、环路，给出质量报告，与人工审核衔接。注意：自动审核 ≠ 替代人工，模型不可用时要降级。多 Agent 配置入口也已经具备，但协同调度还需要继续完善。"