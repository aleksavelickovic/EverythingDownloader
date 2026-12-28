from __future__ import annotations

import asyncio
import logging
from typing import Any, cast

from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError, ExtractorError, GeoRestrictedError

from api.app.extraction.errors import (
    AuthRequiredError,
    BlockedError,
    NetworkError,
    NotFoundError,
    ParseError,
)
from api.app.extraction.models import (
    ExtractionContext,
    ExtractionResult,
    MediaFormat,
    MediaItem,
    MediaKind,
)

logger = logging.getLogger(__name__)

_YDL_OPTS: dict[str, Any] = {
    "quiet": True,
    "no_warnings": True,
    "skip_download": True,
    "noplaylist": True,
    "extract_flat": False,
    "socket_timeout": 20,
}


class YtDlpStrategy:
    """Platform-agnostic fallback powered by yt-dlp.

    Delegates all platform knowledge to yt-dlp, which has hundreds of
    maintained extractors. Deliberately placed last in each platform's
    strategy chain: slower and heavier, but the most likely to still work
    after an upstream change because the community patches it quickly.
    """

    def __init__(self, *, name: str = "yt_dlp", platform_hint: str | None = None):
        self.name = name
        self._platform_hint = platform_hint

    async def extract(self, ctx: ExtractionContext) -> ExtractionResult:
        info = await asyncio.to_thread(self._run, ctx.url)
        return self._to_result(info, source_url=ctx.url)

    def _run(self, url: str) -> dict[str, Any]:
        try:
            with YoutubeDL(_YDL_OPTS) as ydl:
                raw = ydl.extract_info(url, download=False)
                if raw is None:
                    raise ParseError(f"yt-dlp returned no info for {url}")
                return cast(dict[str, Any], ydl.sanitize_info(raw))
        except GeoRestrictedError as exc:
            raise BlockedError(str(exc), cause=exc) from exc
        except ExtractorError as exc:
            msg = str(exc).lower()
            if "login" in msg or "private" in msg or "requires authentication" in msg:
                raise AuthRequiredError(str(exc), cause=exc) from exc
            if "not found" in msg or "does not exist" in msg or "removed" in msg:
                raise NotFoundError(str(exc), cause=exc) from exc
            if "unable to extract" in msg or "failed to parse" in msg:
                raise ParseError(str(exc), cause=exc) from exc
            raise NetworkError(str(exc), cause=exc) from exc
        except DownloadError as exc:
            raise NetworkError(str(exc), cause=exc) from exc

    def _to_result(self, info: dict[str, Any], *, source_url: str) -> ExtractionResult:
        entries = info.get("entries")
        if isinstance(entries, list) and entries:
            items = [self._entry_to_item(e, idx) for idx, e in enumerate(entries)]
        else:
            items = [self._entry_to_item(info, 0)]

        return ExtractionResult(
            platform=self._platform_hint or info.get("extractor_key", "unknown"),
            source_url=source_url,
            items=items,
            title=info.get("title"),
            author=info.get("uploader") or info.get("channel"),
            caption=info.get("description"),
        )

    def _entry_to_item(self, entry: dict[str, Any], index: int) -> MediaItem:
        media_id = str(entry.get("id") or entry.get("display_id") or f"item-{index}")
        formats_raw = entry.get("formats") or []
        formats = [self._fmt(f) for f in formats_raw if self._fmt(f) is not None]
        # Some extractors only populate the top-level ``url``.
        if not formats and entry.get("url"):
            formats = [self._fmt(entry) or _placeholder(entry)]

        if not formats:
            raise ParseError("yt-dlp entry contained no usable formats")

        kind: MediaKind = "video"
        if entry.get("vcodec") in (None, "none") and entry.get("acodec") not in (
            None,
            "none",
        ):
            kind = "audio"
        elif entry.get("ext") in {"jpg", "jpeg", "png", "webp"}:
            kind = "image"

        return MediaItem(
            media_id=media_id,
            kind=kind,
            formats=[f for f in formats if f is not None],
            thumbnail=entry.get("thumbnail"),
            duration=entry.get("duration"),
        )

    @staticmethod
    def _fmt(raw: dict[str, Any]) -> MediaFormat | None:
        url = raw.get("url")
        if not url:
            return None
        ext = raw.get("ext") or _ext_from_url(url)
        vcodec = raw.get("vcodec")
        acodec = raw.get("acodec")
        has_video = vcodec not in (None, "none")
        has_audio = acodec not in (None, "none")
        kind: MediaKind = "video" if has_video else ("audio" if has_audio else "image")
        headers = raw.get("http_headers") or {}
        return MediaFormat(
            url=url,
            kind=kind,
            ext=ext or "bin",
            width=raw.get("width"),
            height=raw.get("height"),
            bitrate=raw.get("tbr") and int(raw["tbr"] * 1000) or raw.get("abr"),
            filesize=raw.get("filesize") or raw.get("filesize_approx"),
            has_audio=has_audio,
            has_video=has_video,
            headers=dict(headers),
            quality_label=raw.get("format_note") or raw.get("format_id"),
        )


def _placeholder(entry: dict[str, Any]) -> MediaFormat:
    url = cast(str, entry["url"])
    return MediaFormat(
        url=url,
        kind="video",
        ext=entry.get("ext") or _ext_from_url(url) or "bin",
        headers=dict(entry.get("http_headers") or {}),
    )


def _ext_from_url(url: str) -> str | None:
    from urllib.parse import urlparse

    path = urlparse(url).path
    if "." in path:
        return path.rsplit(".", 1)[-1].split("?")[0].lower() or None
    return None
