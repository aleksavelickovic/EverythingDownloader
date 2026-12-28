from __future__ import annotations

import re
from typing import ClassVar

from api.app.extraction.base import ExtractionStrategy, PlatformExtractor
from api.app.extraction.platforms.instagram.strategies.open_graph import (
    InstagramOpenGraphStrategy,
)
from api.app.extraction.platforms.instagram.strategies.web_json import (
    InstagramWebJsonStrategy,
)
from api.app.extraction.strategies.yt_dlp import YtDlpStrategy


class InstagramExtractor(PlatformExtractor):
    platform = "instagram"

    _URL_PATTERNS: ClassVar[list[re.Pattern[str]]] = [
        re.compile(
            r"https?://(?:www\.)?instagram\.com/(?:p|reel|reels|tv)/[A-Za-z0-9_-]+"
        ),
        re.compile(r"https?://(?:www\.)?instagram\.com/share/[A-Za-z0-9_-]+"),
        re.compile(r"https?://(?:www\.)?instagram\.com/stories/[^/]+/\d+"),
        re.compile(r"https?://(?:www\.)?instagram\.com/[A-Za-z0-9_.]+/?(?:\?.*)?$"),
    ]

    def __init__(self, strategies: list[ExtractionStrategy] | None = None):
        self.strategies = strategies or [
            InstagramOpenGraphStrategy(),
            InstagramWebJsonStrategy(),
            YtDlpStrategy(name="yt_dlp", platform_hint=self.platform),
        ]

    def matches(self, url: str) -> bool:
        return any(p.search(url) for p in self._URL_PATTERNS)
