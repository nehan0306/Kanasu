from fastapi import APIRouter

from app.api.v1.routes import auth, directory, health, question_banks

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(directory.router)
api_router.include_router(question_banks.router)
