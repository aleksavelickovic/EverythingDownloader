from __future__ import annotations

import re
from typing import ClassVar

from api.app.extraction.base import ExtractionStrategy, PlatformExtractor
from api.app.extraction.platforms.tiktok.strategies.web_json import (
    TikTokWebJsonStrategy,
)
from api.app.extraction.strategies.yt_dlp import YtDlpStrategy


class TikTokExtractor(PlatformExtractor):
    platform = "tiktok"

    _URL_PATTERNS: ClassVar[list[re.Pattern[str]]] = [
        re.compile(r"https?://(?:www\.)?tiktok\.com/@[\w.\-]+/video/\d+"),
        re.compile(r"https?://(?:www\.)?tiktok\.com/@[\w.\-]+/photo/\d+"),
        re.compile(r"https?://(?:www\.)?tiktok\.com/t/[A-Za-z0-9]+"),
        re.compile(r"https?://(?:vm|vt)\.tiktok\.com/[A-Za-z0-9]+"),
    ]

    def __init__(self, strategies: list[ExtractionStrategy] | None = None):
        self.strategies = strategies or [
            TikTokWebJsonStrategy(),
            YtDlpStrategy(name="yt_dlp", platform_hint=self.platform),
        ]

    def matches(self, url: str) -> bool:
        return any(p.search(url) for p in self._URL_PATTERNS)
