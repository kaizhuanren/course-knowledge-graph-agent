from fastapi import APIRouter

from app.api.v1.endpoints import agent_configs, agents, auth, chat, courses, dashboard, documents, exports, graph, kg_build, llm_configs, logs, teacher_agent, users


api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(chat.router, prefix="/chat", tags=["chat"])
api_router.include_router(dashboard.router, prefix="/dashboard", tags=["dashboard"])
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(agents.router, prefix="/agents", tags=["agents"])
api_router.include_router(agent_configs.router, prefix="/agent-configs", tags=["agent-configs"])
api_router.include_router(llm_configs.router, prefix="/llm-configs", tags=["llm-configs"])
api_router.include_router(courses.router, prefix="/courses", tags=["courses"])
api_router.include_router(documents.router, tags=["documents"])
api_router.include_router(kg_build.router, prefix="/agent/kg-build", tags=["kg-build"])
api_router.include_router(graph.router, tags=["graph"])
api_router.include_router(exports.router, tags=["exports"])
api_router.include_router(logs.router, tags=["logs"])
api_router.include_router(teacher_agent.router, prefix="/agent/teacher", tags=["teacher-agent"])
