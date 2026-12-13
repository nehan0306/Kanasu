from fastapi import APIRouter

from app.api.v1.routes import (
    assessments,
    auth,
    directory,
    health,
    question_banks,
    reports,
    responses,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(directory.router)
api_router.include_router(question_banks.router)
api_router.include_router(assessments.router)
api_router.include_router(responses.router)
api_router.include_router(reports.router)
