from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from api.app.core.config import Settings, get_settings
from api.app.extraction import (
    ExtractionOrchestrator,
    ExtractorRegistry,
    HttpClient,
)
from api.app.extraction.platforms import InstagramExtractor, TikTokExtractor
from api.app.services.download_service import DownloadService
from api.app.services.stream_service import StreamService


def build_orchestrator() -> ExtractionOrchestrator:
    """Construct the extraction engine with all known platform extractors.

    Called once from the FastAPI lifespan and stashed on ``app.state``,
    so the same HTTP connection pool is shared by every request.
    """

    http = HttpClient()
    registry = ExtractorRegistry(
        [
            InstagramExtractor(),
            TikTokExtractor(),
        ],
    )
    return ExtractionOrchestrator(registry=registry, http=http)


def get_orchestrator(request: Request) -> ExtractionOrchestrator:
    orchestrator = getattr(request.app.state, "orchestrator", None)
    if orchestrator is None:  # pragma: no cover — lifespan should set this
        raise RuntimeError("Extraction orchestrator not initialized")
    return orchestrator


SettingsDep = Annotated[Settings, Depends(get_settings)]
OrchestratorDep = Annotated[ExtractionOrchestrator, Depends(get_orchestrator)]


def get_download_service(
    settings: SettingsDep,
    orchestrator: OrchestratorDep,
) -> DownloadService:
    return DownloadService(settings=settings, orchestrator=orchestrator)


DownloadServiceDep = Annotated[DownloadService, Depends(get_download_service)]


def get_stream_service(orchestrator: OrchestratorDep) -> StreamService:
    return StreamService(http=orchestrator.http)


StreamServiceDep = Annotated[StreamService, Depends(get_stream_service)]
