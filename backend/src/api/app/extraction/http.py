from __future__ import annotations

import httpx

from api.app.extraction.errors import BlockedError, NetworkError, NotFoundError

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

DEFAULT_HEADERS: dict[str, str] = {
    "User-Agent": DEFAULT_USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
    # Accept-Encoding is intentionally omitted — httpx sets it automatically
    # based on what it can actually decompress (brotli, gzip, deflate).
    # Hardcoding it previously caused binary responses when brotli wasn't installed.
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "Upgrade-Insecure-Requests": "1",
}


class HttpClient:
    """Thin wrapper around httpx.AsyncClient that:

    * owns a long-lived connection pool (constructed once per app),
    * applies a browser-shaped header baseline,
    * normalizes upstream failures into typed ExtractionError subclasses,

    so strategies don't each have to do the same ``try/except``.
    """

    def __init__(self, *, timeout: float = 20.0):
        self._client = httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=True,
            headers=DEFAULT_HEADERS,
            http2=False,
        )

    async def get(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
        params: dict[str, str] | None = None,
    ) -> httpx.Response:
        try:
            response = await self._client.get(url, headers=headers, params=params)
        except httpx.HTTPError as exc:
            raise NetworkError(f"GET {url} failed: {exc}", cause=exc) from exc

        self._raise_for_status(response)
        return response

    async def get_text(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
    ) -> str:
        response = await self.get(url, headers=headers)
        return response.text

    async def resolve_redirects(self, url: str) -> str:
        """Follow redirects and return the final URL.

        Useful for short links (vm.tiktok.com, instagr.am, etc.) that need
        to be expanded before platform detection.
        """

        try:
            response = await self._client.get(url)
        except httpx.HTTPError as exc:
            raise NetworkError(f"HEAD {url} failed: {exc}", cause=exc) from exc

        return str(response.url)

    async def open_stream(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
    ) -> httpx.Response:
        """Send a streaming GET; caller is responsible for closing the response.

        Unlike ``get()``, this does NOT read the body — the response object
        must be consumed via ``aiter_bytes()`` and then closed.
        """

        try:
            response = await self._client.send(
                self._client.build_request("GET", url, headers=headers),
                stream=True,
            )
        except httpx.HTTPError as exc:
            raise NetworkError(f"stream {url} failed: {exc}", cause=exc) from exc

        self._raise_for_status(response)
        return response

    async def close(self) -> None:
        await self._client.aclose()

    @staticmethod
    def _raise_for_status(response: httpx.Response) -> None:
        status = response.status_code
        if status < 400:
            return

        url = str(response.url)
        if status == 404:
            raise NotFoundError(f"{status} for {url}")
        if status in (401, 403):
            raise BlockedError(f"{status} for {url}")
        if status == 429:
            raise BlockedError(f"rate-limited ({status}) for {url}")
        raise NetworkError(f"HTTP {status} for {url}")
