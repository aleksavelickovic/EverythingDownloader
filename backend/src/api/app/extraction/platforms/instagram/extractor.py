from __future__ import annotations

import re
from typing import ClassVar

from api.app.extraction.base import ExtractionStrategy, PlatformExtractor
from api.app.extraction.models import ExtractionContext, ExtractionResult
from api.app.extraction.platforms.instagram.strategies.open_graph import (
    InstagramOpenGraphStrategy,
)
from api.app.extraction.platforms.instagram.strategies.profile import (
    InstagramProfileStrategy,
)
from api.app.extraction.platforms.instagram.strategies.stories import (
    InstagramStoriesStrategy,
)
from api.app.extraction.platforms.instagram.strategies.web_json import (
    InstagramWebJsonStrategy,
)
from api.app.extraction.strategies.yt_dlp import YtDlpStrategy


class InstagramExtractor(PlatformExtractor):
    platform = "instagram"

    # Order matters only for ``matches`` — the first pattern that hits wins.
    # Keep more specific kinds before the catch-all profile pattern.
    _POST_RE: ClassVar[re.Pattern[str]] = re.compile(
        r"https?://(?:www\.)?instagram\.com/(?:p|reel|reels|tv)/[A-Za-z0-9_-]+"
    )
    _SHARE_RE: ClassVar[re.Pattern[str]] = re.compile(
        r"https?://(?:www\.)?instagram\.com/share/[A-Za-z0-9_-]+"
    )
    _STORY_RE: ClassVar[re.Pattern[str]] = re.compile(
        r"https?://(?:www\.)?instagram\.com/stories/[^/?#]+"
    )
    _PROFILE_RE: ClassVar[re.Pattern[str]] = re.compile(
        r"https?://(?:www\.)?instagram\.com/[A-Za-z0-9_.]+/?(?:\?.*)?$"
    )

    _URL_PATTERNS: ClassVar[list[re.Pattern[str]]] = [
        _POST_RE,
        _SHARE_RE,
        _STORY_RE,
        _PROFILE_RE,
    ]

    def __init__(
        self,
        post_strategies: list[ExtractionStrategy] | None = None,
        profile_strategies: list[ExtractionStrategy] | None = None,
        story_strategies: list[ExtractionStrategy] | None = None,
    ):
        # WebJson first: parses Instagram's embedded JSON and returns the
        # original full-resolution URL (display_url / video_versions).
        # OpenGraph as second choice: stable but only gives the social-preview
        # thumbnail which Instagram crops and scales down to ~640px.
        self._post_strategies = post_strategies or [
            InstagramWebJsonStrategy(),
            InstagramOpenGraphStrategy(),
            YtDlpStrategy(name="yt_dlp", platform_hint=self.platform),
        ]
        self._profile_strategies = profile_strategies or [
            InstagramProfileStrategy(),
        ]
        self._story_strategies = story_strategies or [
            InstagramStoriesStrategy(),
        ]
        # ``strategies`` is still set so anything reading it as the "default"
        # chain gets a sensible answer. The real dispatch happens in ``extract``.
        self.strategies = self._post_strategies

    def matches(self, url: str) -> bool:
        return any(p.search(url) for p in self._URL_PATTERNS)

    async def extract(self, ctx: ExtractionContext) -> ExtractionResult:
        strategies = self._pick_strategies(ctx.url)
        return await self._run_strategies(strategies, ctx)

    def _pick_strategies(self, url: str) -> list[ExtractionStrategy]:
        if self._STORY_RE.search(url):
            return self._story_strategies
        if self._POST_RE.search(url) or self._SHARE_RE.search(url):
            return self._post_strategies
        return self._profile_strategies
