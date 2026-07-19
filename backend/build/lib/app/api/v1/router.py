from fastapi import APIRouter

from app.api.v1.endpoints import auth, courses, documents, exports, graph, kg_build, llm_configs, logs


api_router = APIRouter()
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(llm_configs.router, prefix="/llm-configs", tags=["llm-configs"])
api_router.include_router(courses.router, prefix="/courses", tags=["courses"])
api_router.include_router(documents.router, tags=["documents"])
api_router.include_router(kg_build.router, prefix="/agent/kg-build", tags=["kg-build"])
api_router.include_router(graph.router, tags=["graph"])
api_router.include_router(exports.router, tags=["exports"])
api_router.include_router(logs.router, tags=["logs"])
