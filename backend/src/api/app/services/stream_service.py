from __future__ import annotations

import re
from collections.abc import AsyncGenerator
from urllib.parse import unquote, urlparse

import httpx
from fastapi.responses import StreamingResponse

from api.app.core.exceptions import AppException
from api.app.extraction.errors import ExtractionError
from api.app.extraction.http import HttpClient

# Only these CDN hostname suffixes may be proxied.
# This is both the security boundary (SSRF prevention) and the documentation
# of which CDNs the service supports. Add a suffix here when adding a platform.
_ALLOWED_CDN_SUFFIXES: frozenset[str] = frozenset(
    {
        ".cdninstagram.com",
        ".fbcdn.net",
        ".tiktokcdn.com",
        ".tiktokcdn-eu.com",
        ".tiktokcdn-us.com",
        ".tiktokv.com",
        ".tiktokv-eu.com",
        ".tiktokv-us.com",
        ".bytedance.net",
    }
)

# Headers injected automatically based on the CDN hostname.
# CDN-side checks typically only test for Referer presence, not an exact value,
# but using the platform's own origin avoids any strict same-origin gate.
_CDN_AUTO_HEADERS: list[tuple[str, dict[str, str]]] = [
    ("tiktok", {"Referer": "https://www.tiktok.com/"}),
    ("cdninstagram.com", {"Referer": "https://www.instagram.com/"}),
    ("fbcdn.net", {"Referer": "https://www.instagram.com/"}),
]

_CHUNK_SIZE = 65_536  # 64 KiB

# Characters unsafe in a Content-Disposition filename token.
_UNSAFE_FILENAME_RE = re.compile(r"[^\w.\-]")


class StreamService:
    """Fetches a resolved CDN URL and streams it to the HTTP client.

    Acts as a reverse proxy for media files. Needed because:
    * CDN URLs carry signed parameters / IP-binding that break from a browser.
    * ``<a download>`` does not work cross-origin.
    * Platform CDNs require specific request headers (e.g. Referer).

    Only URLs from a known allowlist of CDN hostname suffixes are accepted,
    so this cannot be abused as an open proxy.
    """

    def __init__(self, http: HttpClient):
        self._http = http

    async def stream(
        self,
        url: str,
        *,
        range_header: str | None = None,
        filename: str | None = None,
    ) -> StreamingResponse:
        hostname = _hostname(url)
        if not _is_allowed(hostname):
            raise AppException(
                status_code=400,
                message=f"URL is not from an allowed CDN: {hostname!r}",
                error_code="FORBIDDEN_URL",
            )

        request_headers = _auto_headers(hostname)
        if range_header:
            request_headers["Range"] = range_header

        try:
            upstream = await self._http.open_stream(url, headers=request_headers)
        except ExtractionError as exc:
            raise AppException(
                status_code=exc.http_status,
                message=exc.message,
                error_code=exc.kind,
            ) from exc

        response_headers = _forward_headers(upstream)
        effective_filename = _safe_filename(
            filename or _filename_from_url(url, upstream.headers.get("content-type")),
        )
        response_headers["content-disposition"] = (
            f'attachment; filename="{effective_filename}"'
        )

        return StreamingResponse(
            _body_generator(upstream),
            status_code=upstream.status_code,
            headers=response_headers,
            media_type=upstream.headers.get("content-type", "application/octet-stream"),
        )


async def _body_generator(response: httpx.Response) -> AsyncGenerator[bytes]:
    try:
        async for chunk in response.aiter_bytes(chunk_size=_CHUNK_SIZE):
            yield chunk
    finally:
        await response.aclose()


def _hostname(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def _is_allowed(hostname: str) -> bool:
    return any(hostname.endswith(suffix) for suffix in _ALLOWED_CDN_SUFFIXES)


def _auto_headers(hostname: str) -> dict[str, str]:
    for fragment, headers in _CDN_AUTO_HEADERS:
        if fragment in hostname:
            return dict(headers)
    return {}


def _forward_headers(response: httpx.Response) -> dict[str, str]:
    forwarded: dict[str, str] = {}
    for header in ("content-length", "content-range", "accept-ranges"):
        if value := response.headers.get(header):
            forwarded[header] = value
    return forwarded


def _filename_from_url(url: str, content_type: str | None) -> str:
    path = unquote(urlparse(url).path)
    name = path.rsplit("/", 1)[-1].split("?")[0]
    if name and "." in name:
        return name
    ext = "mp4"
    if content_type:
        ct = content_type.split(";")[0].strip().lower()
        if ct.startswith("image/"):
            ext = ct.split("/")[-1] or "jpg"
        elif ct.startswith("audio/"):
            ext = "mp3"
    return f"media.{ext}"


def _safe_filename(name: str) -> str:
    safe = _UNSAFE_FILENAME_RE.sub("_", name)
    # Prevent header injection via newlines (belt-and-suspenders; regex above already removes them).
    return safe.replace("\r", "").replace("\n", "").strip(".")[:200] or "media"
