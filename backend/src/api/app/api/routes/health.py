from fastapi import APIRouter

from api.app.dependencies import SettingsDep

router = APIRouter()


@router.get("/health")
async def health_check(settings: SettingsDep):
    return {
        "status": "healthy",
        "application": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "environment": settings.ENVIRONMENT,
    }
