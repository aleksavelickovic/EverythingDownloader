from fastapi import APIRouter, Request
from fastapi.responses import Response, StreamingResponse

from api.app.dependencies import DownloadServiceDep, StreamServiceDep
from api.app.schemas.download import (
    DownloadRequest,
    ProfileRequest,
    ResolveResponse,
)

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


@router.post("/profile", response_model=ResolveResponse)
async def resolve_profile(
    request: ProfileRequest,
    service: DownloadServiceDep,
) -> ResolveResponse:
    """Resolve a profile picture (and stories, when public).

    Accepts either a profile/stories URL or a ``username`` + ``platform``
    pair. The response has the same shape as ``/resolve``, so the client
    can render both in one UI.
    """

    return await service.resolve_profile(
        url=str(request.url) if request.url else None,
        username=request.username,
        platform=request.platform,
        include_stories=request.include_stories,
    )


@router.get(
    "/stream",
    response_class=Response,
    responses={
        200: {"description": "Media file (full)"},
        206: {"description": "Media file (partial — Range request)"},
    },
)
async def stream_media(
    url: str,
    request: Request,
    service: StreamServiceDep,
    filename: str | None = None,
) -> StreamingResponse:
    """Proxy a resolved CDN URL to the client.

    Pass the ``url`` from any ``FormatResponse.url`` returned by ``/resolve``.
    The backend injects the platform-specific headers (e.g. Referer) needed
    to fetch from the CDN, so the browser does not need to know about them.

    ``Range`` requests are forwarded verbatim, enabling seek in ``<video>``
    elements and partial downloads.
    """

    return await service.stream(
        url,
        range_header=request.headers.get("range"),
        filename=filename,
    )
