from __future__ import annotations

import re
from typing import ClassVar

from api.app.extraction.base import ExtractionStrategy, PlatformExtractor
from api.app.extraction.models import ExtractionContext, ExtractionResult
from api.app.extraction.platforms.tiktok.strategies.profile import (
    TikTokProfileStrategy,
)
from api.app.extraction.platforms.tiktok.strategies.stories import (
    TikTokStoriesStrategy,
)
from api.app.extraction.platforms.tiktok.strategies.web_json import (
    TikTokWebJsonStrategy,
)
from api.app.extraction.strategies.yt_dlp import YtDlpStrategy


class TikTokExtractor(PlatformExtractor):
    platform = "tiktok"

    _POST_RE: ClassVar[re.Pattern[str]] = re.compile(
        r"https?://(?:www\.)?tiktok\.com/@[\w.\-]+/(?:video|photo)/\d+"
    )
    _SHORT_RE: ClassVar[re.Pattern[str]] = re.compile(
        r"https?://(?:www\.)?tiktok\.com/t/[A-Za-z0-9]+"
    )
    _VM_RE: ClassVar[re.Pattern[str]] = re.compile(
        r"https?://(?:vm|vt)\.tiktok\.com/[A-Za-z0-9]+"
    )
    _PROFILE_RE: ClassVar[re.Pattern[str]] = re.compile(
        r"https?://(?:www\.)?tiktok\.com/@[\w.\-]+/?(?:\?.*)?$"
    )

    _URL_PATTERNS: ClassVar[list[re.Pattern[str]]] = [
        _POST_RE,
        _SHORT_RE,
        _VM_RE,
        _PROFILE_RE,
    ]

    def __init__(
        self,
        post_strategies: list[ExtractionStrategy] | None = None,
        profile_strategies: list[ExtractionStrategy] | None = None,
        story_strategies: list[ExtractionStrategy] | None = None,
    ):
        self._post_strategies = post_strategies or [
            TikTokWebJsonStrategy(),
            YtDlpStrategy(name="yt_dlp", platform_hint=self.platform),
        ]
        self._profile_strategies = profile_strategies or [
            TikTokProfileStrategy(),
        ]
        self._story_strategies = story_strategies or [
            TikTokStoriesStrategy(),
        ]
        self.strategies = self._post_strategies

    def matches(self, url: str) -> bool:
        return any(p.search(url) for p in self._URL_PATTERNS)

    async def extract(self, ctx: ExtractionContext) -> ExtractionResult:
        strategies = self._pick_strategies(ctx.url)
        return await self._run_strategies(strategies, ctx)

    def _pick_strategies(self, url: str) -> list[ExtractionStrategy]:
        if self._POST_RE.search(url) or self._SHORT_RE.search(url) or self._VM_RE.search(url):
            return self._post_strategies
        return self._profile_strategies

    @property
    def profile_strategies(self) -> list[ExtractionStrategy]:
        return self._profile_strategies

    @property
    def story_strategies(self) -> list[ExtractionStrategy]:
        return self._story_strategies
