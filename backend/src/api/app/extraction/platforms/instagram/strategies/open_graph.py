from __future__ import annotations

import html
import re

from api.app.extraction.errors import ParseError
from api.app.extraction.models import (
    ExtractionContext,
    ExtractionResult,
    MediaFormat,
    MediaItem,
    MediaKind,
)

_OG_TAG = re.compile(
    r'<meta[^>]+property=["\']og:(?P<prop>[a-z:_]+)["\'][^>]+content=["\'](?P<content>[^"\']+)["\']',
    re.IGNORECASE,
)
_OG_TAG_REV = re.compile(
    r'<meta[^>]+content=["\'](?P<content>[^"\']+)["\'][^>]+property=["\']og:(?P<prop>[a-z:_]+)["\']',
    re.IGNORECASE,
)

# Server-rendered bot UA — Instagram serves a pared-down HTML with og: tags
# to known crawlers without the usual login wall for public content.
_CRAWLER_HEADERS: dict[str, str] = {
    "User-Agent": "facebookexternalhit/1.1 (+http://www.facebook.com/externalhit_uatext.php)",
}


class InstagramOpenGraphStrategy:
    """Pulls og:video / og:image tags from the public HTML.

    This is the cheapest strategy: a single GET with a crawler UA, then a
    regex. It only covers simple public posts/reels and the top image of a
    carousel, but when it works it works instantly and without touching
    Instagram's internal APIs.
    """

    name = "open_graph"

    async def extract(self, ctx: ExtractionContext) -> ExtractionResult:
        text = await ctx.http.get_text(ctx.url, headers=_CRAWLER_HEADERS)
        tags = _parse_og(text)

        video_url = tags.get("video:secure_url") or tags.get("video")
        image_url = tags.get("image:secure_url") or tags.get("image")

        if not video_url and not image_url:
            raise ParseError("no og:video or og:image on Instagram page")

        kind: MediaKind = "video" if video_url else "image"
        primary = video_url or image_url
        assert primary is not None
        fmt = MediaFormat(
            url=primary,
            kind=kind,
            ext=_ext(primary, fallback="mp4" if video_url else "jpg"),
            has_video=bool(video_url),
            has_audio=bool(video_url),
        )

        return ExtractionResult(
            platform="instagram",
            source_url=ctx.url,
            items=[
                MediaItem(
                    media_id=_media_id_from_url(ctx.url),
                    kind=kind,
                    formats=[fmt],
                    thumbnail=image_url,
                ),
            ],
            title=tags.get("title"),
            caption=tags.get("description"),
        )


def _parse_og(html_text: str) -> dict[str, str]:
    tags: dict[str, str] = {}
    for match in _OG_TAG.finditer(html_text):
        tags.setdefault(match.group("prop"), html.unescape(match.group("content")))
    for match in _OG_TAG_REV.finditer(html_text):
        tags.setdefault(match.group("prop"), html.unescape(match.group("content")))
    return tags


def _ext(url: str, *, fallback: str) -> str:
    from urllib.parse import urlparse

    path = urlparse(url).path
    if "." in path:
        return path.rsplit(".", 1)[-1].split("?")[0].lower() or fallback
    return fallback


def _media_id_from_url(url: str) -> str:
    match = re.search(r"/(?:p|reel|reels|tv)/([A-Za-z0-9_-]+)", url)
    if match:
        return match.group(1)
    return url
