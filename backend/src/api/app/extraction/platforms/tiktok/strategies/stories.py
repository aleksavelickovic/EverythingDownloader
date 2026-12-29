from __future__ import annotations

import html
import json
import re
from typing import Any

from api.app.extraction.errors import ParseError
from api.app.extraction.models import (
    ExtractionContext,
    ExtractionResult,
    MediaFormat,
    MediaItem,
    MediaKind,
)

_SCRIPT_RE = re.compile(
    r'<script[^>]*id=["\'](?P<id>__UNIVERSAL_DATA_FOR_REHYDRATION__|SIGI_STATE)["\'][^>]*>(?P<body>.+?)</script>',
    re.IGNORECASE | re.DOTALL,
)

# TikTok Stories ride on the profile page. ``storyList`` / ``stories`` /
# ``userStories`` have all been used by past deploys.
_STORY_LIST_KEYS = ("storyList", "stories", "userStories", "storyItems")

_PROFILE_URL_RE = re.compile(
    r"https?://(?:www\.)?tiktok\.com/@(?P<username>[\w.\-]+)/?(?:\?.*)?$",
)

_PLAYBACK_HEADERS: dict[str, str] = {"Referer": "https://www.tiktok.com/"}


class TikTokStoriesStrategy:
    """Pulls TikTok Stories entries off the public profile page."""

    name = "stories"

    async def extract(self, ctx: ExtractionContext) -> ExtractionResult:
        username = _username_from_url(ctx.url)
        if not username:
            raise ParseError("not a TikTok profile URL (stories)")

        profile_url = f"https://www.tiktok.com/@{username}"
        text = await ctx.http.get_text(profile_url)

        blob = _parse_script(text)
        if blob is None:
            raise ParseError("no hydration state script on TikTok profile page")

        story_entries = _collect_story_entries(blob)
        items = _entries_to_items(story_entries, username=username)

        if not items:
            raise ParseError(f"no story items on TikTok profile @{username}")

        return ExtractionResult(
            platform="tiktok",
            source_url=ctx.url,
            items=items,
            author=username,
        )


def _username_from_url(url: str) -> str | None:
    match = _PROFILE_URL_RE.search(url)
    if not match:
        return None
    return match.group("username")


def _parse_script(text: str) -> Any | None:
    match = _SCRIPT_RE.search(text)
    if not match:
        return None
    body = html.unescape(match.group("body").strip())
    try:
        return json.loads(body)
    except json.JSONDecodeError:
        return None


def _collect_story_entries(blob: Any) -> list[dict[str, Any]]:
    """Return every story-like dict reachable under one of ``_STORY_LIST_KEYS``."""

    hits: list[dict[str, Any]] = []
    stack: list[Any] = [blob]
    seen: set[int] = set()

    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            for key, value in node.items():
                if key in _STORY_LIST_KEYS and isinstance(value, list):
                    for entry in value:
                        if isinstance(entry, dict) and id(entry) not in seen:
                            hits.append(entry)
                            seen.add(id(entry))
                if isinstance(value, (dict, list)):
                    stack.append(value)
        elif isinstance(node, list):
            stack.extend(node)

    return hits


def _entries_to_items(
    entries: list[dict[str, Any]], *, username: str
) -> list[MediaItem]:
    items: list[MediaItem] = []
    seen_ids: set[str] = set()

    for entry in entries:
        media_id = str(entry.get("id") or entry.get("itemId") or "")
        if not media_id or media_id in seen_ids:
            continue

        formats: list[MediaFormat] = []
        kind: MediaKind = "video"

        video = entry.get("video")
        if isinstance(video, dict):
            fmt = _video_format(video)
            if fmt is not None:
                formats.append(fmt)

        if not formats:
            # Some story entries are single-image "photo" stories.
            image_url = _image_from_entry(entry)
            if image_url:
                kind = "image"
                formats.append(
                    MediaFormat(
                        url=image_url,
                        kind="image",
                        ext=_ext(image_url, fallback="jpg"),
                        has_audio=False,
                        has_video=False,
                        headers=dict(_PLAYBACK_HEADERS),
                    ),
                )

        if not formats:
            continue

        items.append(
            MediaItem(
                media_id=f"story:{username}:{media_id}",
                kind=kind,
                formats=formats,
                thumbnail=_thumbnail(entry, video),
                duration=_as_float(video.get("duration") if isinstance(video, dict) else None),
            ),
        )
        seen_ids.add(media_id)

    return items


def _video_format(video: dict[str, Any]) -> MediaFormat | None:
    for key, label in (("playAddr", "no_watermark"), ("downloadAddr", "watermarked")):
        url = video.get(key)
        if isinstance(url, str) and url.startswith("http"):
            return MediaFormat(
                url=url,
                kind="video",
                ext="mp4",
                width=_as_int(video.get("width")),
                height=_as_int(video.get("height")),
                bitrate=_as_int(video.get("bitrate")),
                headers=dict(_PLAYBACK_HEADERS),
                quality_label=label,
            )
    return None


def _image_from_entry(entry: dict[str, Any]) -> str | None:
    # Various TikTok shapes use different nesting; try the common ones.
    for key in ("imageURL", "image_url", "cover", "originCover"):
        value = entry.get(key)
        if isinstance(value, str) and value.startswith("http"):
            return value
        if isinstance(value, dict):
            inner = value.get("urlList")
            if isinstance(inner, list) and inner and isinstance(inner[0], str):
                return inner[0]
    return None


def _thumbnail(
    entry: dict[str, Any], video: dict[str, Any] | None
) -> str | None:
    if isinstance(video, dict):
        for key in ("cover", "dynamicCover", "originCover"):
            url = video.get(key)
            if isinstance(url, str) and url.startswith("http"):
                return url
    return _image_from_entry(entry)


def _as_int(value: Any) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _as_float(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _ext(url: str, *, fallback: str) -> str:
    from urllib.parse import urlparse

    path = urlparse(url).path
    if "." in path:
        candidate = path.rsplit(".", 1)[-1].split("?")[0].lower()
        if candidate:
            return candidate
    return fallback
