from __future__ import annotations

from dataclasses import asdict

from api.app.core.config import Settings
from api.app.core.exceptions import AppException
from api.app.extraction import ExtractionError, ExtractionOrchestrator
from api.app.schemas.download import ResolveResponse


class DownloadService:
    """Thin facade the HTTP layer talks to.

    Translates extraction engine failures into HTTP-shaped ``AppException``
    so route handlers never need to know about ``ExtractionError`` kinds.
    """

    def __init__(self, settings: Settings, orchestrator: ExtractionOrchestrator):
        self.settings = settings
        self._orchestrator = orchestrator

    async def get_status(self) -> dict:
        return {
            "service": "download",
            "status": "operational",
            "environment": self.settings.ENVIRONMENT,
        }

    async def resolve(self, url: str) -> ResolveResponse:
        try:
            result = await self._orchestrator.extract(url)
        except ExtractionError as exc:
            raise AppException(
                status_code=exc.http_status,
                message=exc.message,
                error_code=exc.kind,
            ) from exc

        return ResolveResponse.model_validate(asdict(result))
