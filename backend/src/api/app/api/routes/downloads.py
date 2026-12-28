from fastapi import APIRouter

from api.app.dependencies import DownloadServiceDep
from api.app.schemas.download import DownloadRequest, ResolveResponse

router = APIRouter()


@router.get("/status")
async def download_status(service: DownloadServiceDep):
    return await service.get_status()


@router.post("/resolve", response_model=ResolveResponse)
async def resolve_media(
    request: DownloadRequest,
    service: DownloadServiceDep,
) -> ResolveResponse:
    return await service.resolve(str(request.url))
