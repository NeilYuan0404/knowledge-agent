from fastapi import APIRouter

from app.api.routes import chat, login, usage, users, utils

api_router = APIRouter()
api_router.include_router(chat.router)
api_router.include_router(login.router)
api_router.include_router(usage.router)
api_router.include_router(users.router)
api_router.include_router(utils.router)
