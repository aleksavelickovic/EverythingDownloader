from __future__ import annotations

import logging
from dataclasses import asdict

from api.app.core.config import Settings
from api.app.core.exceptions import AppException
from api.app.extraction import (
    AuthRequiredError,
    ExtractionError,
    ExtractionOrchestrator,
    ExtractionResult,
    MediaItem,
)
from api.app.schemas.download import Platform, ResolveResponse

logger = logging.getLogger(__name__)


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

    async def resolve_profile(
        self,
        *,
        url: str | None,
        username: str | None,
        platform: Platform | None,
        include_stories: bool,
    ) -> ResolveResponse:
        """Resolve a profile picture — plus stories when available.

        * When ``url`` is given, a single extract runs against that URL.
          The caller chose the view (``/username/`` vs ``/stories/…/``),
          so we do not second-guess them.
        * When ``username`` + ``platform`` is given, we probe the profile
          page for the avatar and (optionally) the stories page. The two
          results are merged into one response so the client makes a
          single request and gets one UI card.
        """

        if url is not None:
            return await self.resolve(url)

        assert username and platform  # schema guarantees this

        profile_url = _profile_url(platform, username)
        stories_url = _stories_url(platform, username)

        profile_result = await self._safe_extract(profile_url)
        stories_result: ExtractionResult | None = None
        stories_error: ExtractionError | None = None

        if include_stories:
            try:
                stories_result = await self._orchestrator.extract(stories_url)
            except ExtractionError as exc:
                stories_error = exc
                logger.info(
                    "stories unavailable for %s @%s: %s (%s)",
                    platform,
                    username,
                    exc.kind,
                    exc.message,
                )

        if profile_result is None and stories_result is None:
            # Surface the profile-side error — it's the one the user is most
            # likely asking about ("does this account even exist?").
            if stories_error is not None:
                raise AppException(
                    status_code=stories_error.http_status,
                    message=stories_error.message,
                    error_code=stories_error.kind,
                ) from stories_error
            raise AppException(
                status_code=404,
                message=f"Could not resolve profile for @{username}",
                error_code="NOT_FOUND",
            )

        merged = _merge(
            platform=platform,
            username=username,
            source_url=profile_url,
            profile=profile_result,
            stories=stories_result,
        )
        return ResolveResponse.model_validate(asdict(merged))

    async def _safe_extract(self, url: str) -> ExtractionResult | None:
        try:
            return await self._orchestrator.extract(url)
        except AuthRequiredError:
            # Profile picture should never require auth; re-raise so the
            # caller can surface it.
            raise
        except ExtractionError as exc:
            logger.info("optional extract %s failed: %s (%s)", url, exc.kind, exc.message)
            return None


def _profile_url(platform: Platform, username: str) -> str:
    if platform == "instagram":
        return f"https://www.instagram.com/{username}/"
    if platform == "tiktok":
        return f"https://www.tiktok.com/@{username}"
    raise AppException(
        status_code=400,
        message=f"Unsupported platform: {platform}",
        error_code="NOT_SUPPORTED",
    )


def _stories_url(platform: Platform, username: str) -> str:
    if platform == "instagram":
        return f"https://www.instagram.com/stories/{username}/"
    if platform == "tiktok":
        # TikTok exposes stories on the main profile page — same URL.
        return f"https://www.tiktok.com/@{username}"
    raise AppException(
        status_code=400,
        message=f"Unsupported platform: {platform}",
        error_code="NOT_SUPPORTED",
    )


def _merge(
    *,
    platform: Platform,
    username: str,
    source_url: str,
    profile: ExtractionResult | None,
    stories: ExtractionResult | None,
) -> ExtractionResult:
    items: list[MediaItem] = []
    seen_ids: set[str] = set()

    for result in (profile, stories):
        if result is None:
            continue
        for item in result.items:
            if item.media_id in seen_ids:
                continue
            items.append(item)
            seen_ids.add(item.media_id)

    base = profile or stories
    assert base is not None  # guarded by caller

    return ExtractionResult(
        platform=platform,
        source_url=source_url,
        items=items,
        title=base.title,
        author=base.author or username,
        caption=base.caption,
        strategy=base.strategy,
    )
