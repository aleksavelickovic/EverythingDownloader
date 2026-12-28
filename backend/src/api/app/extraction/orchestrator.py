from __future__ import annotations

import logging

from api.app.extraction.base import PlatformExtractor
from api.app.extraction.errors import NetworkError, NotSupportedError
from api.app.extraction.http import HttpClient
from api.app.extraction.models import ExtractionContext, ExtractionResult

logger = logging.getLogger(__name__)


class ExtractorRegistry:
    """URL-to-extractor dispatch.

    Also handles short-link expansion for domains known to redirect to a
    canonical form (vm.tiktok.com, instagr.am, …). Keep it dumb on purpose:
    registration is explicit, pattern matching lives inside each extractor.
    """

    _SHORT_LINK_HOSTS: frozenset[str] = frozenset(
        {
            "vm.tiktok.com",
            "vt.tiktok.com",
            "instagr.am",
        }
    )

    def __init__(self, extractors: list[PlatformExtractor]):
        self._extractors = extractors

    def register(self, extractor: PlatformExtractor) -> None:
        self._extractors.append(extractor)

    def find(self, url: str) -> PlatformExtractor | None:
        for extractor in self._extractors:
            if extractor.matches(url):
                return extractor
        return None

    async def resolve(
        self, url: str, http: HttpClient
    ) -> tuple[str, PlatformExtractor]:
        extractor = self.find(url)
        if extractor is not None:
            return url, extractor

        # Second chance: expand known short links and try again.
        if self._looks_like_short_link(url):
            try:
                expanded = await http.resolve_redirects(url)
            except NetworkError:
                expanded = url
            if expanded != url:
                extractor = self.find(expanded)
                if extractor is not None:
                    return expanded, extractor

        raise NotSupportedError(f"No extractor matches URL: {url}")

    @classmethod
    def _looks_like_short_link(cls, url: str) -> bool:
        from urllib.parse import urlparse

        host = (urlparse(url).hostname or "").lower()
        return host in cls._SHORT_LINK_HOSTS


class ExtractionOrchestrator:
    """Entry point for the rest of the app.

    Owns the HTTP client lifecycle and the registry. Everything above it
    (service, routes) touches *only* this class and the result dataclasses.
    """

    def __init__(self, registry: ExtractorRegistry, http: HttpClient):
        self._registry = registry
        self._http = http

    @property
    def http(self) -> HttpClient:
        return self._http

    async def extract(self, url: str) -> ExtractionResult:
        canonical_url, extractor = await self._registry.resolve(url, self._http)
        ctx = ExtractionContext(url=canonical_url, http=self._http)
        logger.info("dispatch %s -> %s", url, extractor.platform)
        return await extractor.extract(ctx)

    async def close(self) -> None:
        await self._http.close()
