from __future__ import annotations

import html
import json
import re
from typing import Any

from api.app.extraction._json_search import first_url
from api.app.extraction.errors import ParseError
from api.app.extraction.models import (
    ExtractionContext,
    ExtractionResult,
    MediaFormat,
    MediaItem,
)

# TikTok inlines its SSR state in a single large JSON blob inside this
# script tag. The id has changed before (older pages used SIGI_STATE),
# so we try the current id first and fall back to the old one.
_SCRIPT_IDS = ("__UNIVERSAL_DATA_FOR_REHYDRATION__", "SIGI_STATE")
_SCRIPT_RE = re.compile(
    r'<script[^>]*id=["\'](?P<id>__UNIVERSAL_DATA_FOR_REHYDRATION__|SIGI_STATE)["\'][^>]*>(?P<body>.+?)</script>',
    re.IGNORECASE | re.DOTALL,
)

# TikTok's CDN enforces Referer; without it the signed URL returns 403.
# Stream proxies must replay these headers verbatim.
_PLAYBACK_HEADERS: dict[str, str] = {
    "Referer": "https://www.tiktok.com/",
}


class TikTokWebJsonStrategy:
    """Extracts video/photo URLs from TikTok's SSR hydration state."""

    name = "web_json"

    async def extract(self, ctx: ExtractionContext) -> ExtractionResult:
        text = await ctx.http.get_text(ctx.url)
        blob = _parse_script(text)
        if blob is None:
            raise ParseError("no hydration state script on TikTok page")

        item_struct = _find_item_struct(blob)
        if item_struct is None:
            raise ParseError(
                "no itemStruct in TikTok hydration state (shape may have changed)",
            )

        media_id = str(item_struct.get("id") or _id_from_url(ctx.url) or "")
        if not media_id:
            raise ParseError("TikTok item has no id")

        author_obj = item_struct.get("author")
        author = author_obj.get("uniqueId") if isinstance(author_obj, dict) else None
        caption = (
            item_struct.get("desc")
            if isinstance(item_struct.get("desc"), str)
            else None
        )

        items = _build_items(item_struct, media_id=media_id)
        if not items:
            raise ParseError("TikTok item had no playable video or image formats")

        return ExtractionResult(
            platform="tiktok",
            source_url=ctx.url,
            items=items,
            author=author,
            caption=caption,
        )


def _parse_script(html_text: str) -> Any | None:
    match = _SCRIPT_RE.search(html_text)
    if not match:
        return None
    body = html.unescape(match.group("body").strip())
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return None


def _find_item_struct(blob: Any) -> dict[str, Any] | None:
    """Locate the current video's ``itemStruct`` in the rehydration tree.

    Walks the tree instead of using a fixed path, so we survive shape
    changes that merely re-nest the object.
    """

    stack: list[Any] = [blob]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            if "itemStruct" in node and isinstance(node["itemStruct"], dict):
                return node["itemStruct"]
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
    return None


def _build_items(item: dict[str, Any], *, media_id: str) -> list[MediaItem]:
    results: list[MediaItem] = []

    video = item.get("video")
    if isinstance(video, dict):
        formats = _video_formats(video)
        if formats:
            results.append(
                MediaItem(
                    media_id=media_id,
                    kind="video",
                    formats=formats,
                    thumbnail=first_url(
                        video, ("cover", "dynamicCover", "originCover")
                    ),
                    duration=_as_float(video.get("duration")),
                )
            )

    image_post = item.get("imagePost") or item.get("image_post")
    if isinstance(image_post, dict):
        images = image_post.get("images") or []
        for idx, img in enumerate(images):
            if not isinstance(img, dict):
                continue
            url = first_url(img, ("imageURL", "urlList"))
            if not url:
                continue
            width = img.get("imageWidth")
            height = img.get("imageHeight")
            results.append(
                MediaItem(
                    media_id=f"{media_id}:{idx}",
                    kind="image",
                    formats=[
                        MediaFormat(
                            url=url,
                            kind="image",
                            ext=_ext(url, fallback="jpg"),
                            width=width,
                            height=height,
                            has_audio=False,
                            has_video=False,
                            headers=dict(_PLAYBACK_HEADERS),
                        ),
                    ],
                )
            )

    return results


def _video_formats(video: dict[str, Any]) -> list[MediaFormat]:
    # The no-watermark stream is ``playAddr``. ``downloadAddr`` carries the
    # watermarked version. We return the clean one first; strategies above
    # us are free to pick whatever the client asked for.
    formats: list[MediaFormat] = []
    for key, label in (("playAddr", "no_watermark"), ("downloadAddr", "watermarked")):
        url = video.get(key)
        if isinstance(url, str) and url.startswith("http"):
            formats.append(
                MediaFormat(
                    url=url,
                    kind="video",
                    ext="mp4",
                    width=_as_int(video.get("width")),
                    height=_as_int(video.get("height")),
                    bitrate=_as_int(video.get("bitrate")),
                    headers=dict(_PLAYBACK_HEADERS),
                    quality_label=label,
                ),
            )

    # Richer per-bitrate list when present.
    bitrate_info = video.get("bitrateInfo")
    if isinstance(bitrate_info, list):
        for entry in bitrate_info:
            if not isinstance(entry, dict):
                continue
            play_api = entry.get("PlayAddr") or entry.get("playAddr") or {}
            url_list = play_api.get("UrlList") if isinstance(play_api, dict) else None
            if not url_list:
                continue
            formats.append(
                MediaFormat(
                    url=url_list[0],
                    kind="video",
                    ext="mp4",
                    bitrate=_as_int(entry.get("Bitrate")),
                    quality_label=str(entry.get("GearName") or "adaptive"),
                    headers=dict(_PLAYBACK_HEADERS),
                ),
            )

    return formats


def _id_from_url(url: str) -> str | None:
    match = re.search(r"/(?:video|photo)/(\d+)", url)
    if match:
        return match.group(1)
    return None


def _as_int(value: Any) -> int | None:
    try:
        return int(value) if value is not None else None
    except TypeError, ValueError:
        return None


def _as_float(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except TypeError, ValueError:
        return None


def _ext(url: str, *, fallback: str) -> str:
    from urllib.parse import urlparse

    path = urlparse(url).path
    if "." in path:
        candidate = path.rsplit(".", 1)[-1].split("?")[0].lower()
        if candidate:
            return candidate
    return fallback
