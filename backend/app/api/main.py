from fastapi import APIRouter

from app.api.routes import chat, login, users, utils
from app.core.config import settings
from app.research import (
    auth,
    literature,
    material_grants,
    material_receipts,
    materials,
    memory,
    objectives,
    outputs,
    projects,
)

api_router = APIRouter()
if not settings.RESEARCH_WORKSPACE_ONLY:
    api_router.include_router(chat.router)
    api_router.include_router(login.router)
    api_router.include_router(users.router)
api_router.include_router(utils.router)

research_router = APIRouter(prefix="/research")
research_router.include_router(auth.router)
research_router.include_router(projects.router)
research_router.include_router(materials.router)
research_router.include_router(material_grants.router)
research_router.include_router(material_receipts.router)
research_router.include_router(objectives.router)
research_router.include_router(literature.router)
research_router.include_router(memory.router)
research_router.include_router(outputs.router)
api_router.include_router(research_router)
