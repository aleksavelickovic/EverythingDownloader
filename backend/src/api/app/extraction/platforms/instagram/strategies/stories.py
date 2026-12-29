from __future__ import annotations

import json
import re
from typing import Any

from api.app.extraction._json_search import iter_values
from api.app.extraction.errors import AuthRequiredError, ParseError
from api.app.extraction.models import (
    ExtractionContext,
    ExtractionResult,
    MediaFormat,
    MediaItem,
    MediaKind,
)

# Instagram serves ``/stories/{username}/`` as the login wall for anonymous
# viewers, which means the bootstrap data only reliably contains stories
# for accounts the viewer is following. We still try — if we're lucky and
# the account has public story highlights in the page, we return them.
_JSON_SCRIPT = re.compile(
    r'<script[^>]*type=["\']application/json["\'][^>]*>(?P<body>.+?)</script>',
    re.IGNORECASE | re.DOTALL,
)

_REEL_KEYS = ("items",)
_STORY_LIST_KEYS = ("reel_items", "items", "reel", "story_items")
_VIDEO_VERSIONS_KEYS = ("video_versions",)
_IMAGE_VERSIONS_KEYS = ("image_versions2", "display_resources", "candidates")
_VIDEO_KEYS = ("video_url", "playback_url")
_IMAGE_KEYS = ("display_url", "image_url", "src")

_STORY_URL_RE = re.compile(
    r"https?://(?:www\.)?instagram\.com/stories/(?P<username>[^/?#]+)/?",
)

_LOGIN_MARKERS = (
    "loginForm",
    '"login_required"',
    "Login • Instagram",
    "accounts/login",
)

_HEADERS: dict[str, str] = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Sec-Fetch-Site": "same-origin",
}


class InstagramStoriesStrategy:
    """Best-effort anonymous story extractor.

    Instagram gates most stories behind login; when that happens, this
    raises ``AuthRequiredError`` so the caller can present a clear message
    instead of silently returning nothing.
    """

    name = "stories"

    async def extract(self, ctx: ExtractionContext) -> ExtractionResult:
        username = _username_from_url(ctx.url)
        if not username:
            raise ParseError("not an Instagram stories URL")

        text = await ctx.http.get_text(ctx.url, headers=_HEADERS)

        blobs = _iter_json_blobs(text)
        items = _find_story_items(blobs, username=username)

        if not items:
            if _looks_like_login_wall(text):
                raise AuthRequiredError(
                    f"Instagram stories for @{username} require a logged-in session.",
                )
            raise ParseError(
                f"no story items visible on Instagram stories page for @{username}",
            )

        return ExtractionResult(
            platform="instagram",
            source_url=ctx.url,
            items=items,
            author=username,
        )


def _username_from_url(url: str) -> str | None:
    match = _STORY_URL_RE.search(url)
    if not match:
        return None
    return match.group("username")


def _iter_json_blobs(text: str) -> list[Any]:
    out: list[Any] = []
    for match in _JSON_SCRIPT.finditer(text):
        body = match.group("body").strip()
        if not body:
            continue
        try:
            out.append(json.loads(body))
        except json.JSONDecodeError:
            continue
    return out


def _looks_like_login_wall(text: str) -> bool:
    return any(marker in text for marker in _LOGIN_MARKERS)


def _find_story_items(blobs: list[Any], *, username: str) -> list[MediaItem]:
    seen: set[str] = set()
    items: list[MediaItem] = []

    for blob in blobs:
        for container in iter_values(blob, _STORY_LIST_KEYS):
            for entry in _as_list(container):
                if not isinstance(entry, dict):
                    continue
                if _entry_mentions_other_user(entry, username=username):
                    continue
                item = _entry_to_item(entry)
                if item and item.media_id not in seen:
                    items.append(item)
                    seen.add(item.media_id)

    return items


def _entry_mentions_other_user(entry: dict[str, Any], *, username: str) -> bool:
    user = entry.get("user") or entry.get("owner")
    if isinstance(user, dict):
        handle = user.get("username")
        if isinstance(handle, str) and handle and handle.lower() != username.lower():
            return True
    return False


def _entry_to_item(entry: dict[str, Any]) -> MediaItem | None:
    media_id = str(entry.get("id") or entry.get("pk") or "")
    if not media_id:
        return None

    formats: list[MediaFormat] = []

    for versions in iter_values(entry, _VIDEO_VERSIONS_KEYS):
        for v in _as_list(versions):
            if isinstance(v, dict) and isinstance(v.get("url"), str):
                formats.append(
                    MediaFormat(
                        url=v["url"],
                        kind="video",
                        ext=_ext(v["url"], fallback="mp4"),
                        width=v.get("width"),
                        height=v.get("height"),
                    ),
                )

    if not formats:
        for key in _VIDEO_KEYS:
            url = entry.get(key)
            if isinstance(url, str):
                formats.append(
                    MediaFormat(
                        url=url,
                        kind="video",
                        ext=_ext(url, fallback="mp4"),
                    ),
                )
                break

    if not formats:
        best: MediaFormat | None = None
        for versions in iter_values(entry, _IMAGE_VERSIONS_KEYS):
            best = _best_image(versions)
            if best is not None:
                break
        if best is not None:
            formats.append(best)
        else:
            for key in _IMAGE_KEYS:
                url = entry.get(key)
                if isinstance(url, str):
                    formats.append(
                        MediaFormat(
                            url=url,
                            kind="image",
                            ext=_ext(url, fallback="jpg"),
                            has_audio=False,
                            has_video=False,
                        ),
                    )
                    break

    if not formats:
        return None

    kind: MediaKind = formats[0].kind
    return MediaItem(media_id=media_id, kind=kind, formats=formats, thumbnail=_thumbnail(entry))


def _thumbnail(entry: dict[str, Any]) -> str | None:
    for versions in iter_values(entry, _IMAGE_VERSIONS_KEYS):
        fmt = _best_image(versions)
        if fmt is not None:
            return fmt.url
    for key in _IMAGE_KEYS:
        url = entry.get(key)
        if isinstance(url, str):
            return url
    return None


def _best_image(versions: Any) -> MediaFormat | None:
    candidates: list[dict[str, Any]] = []
    if isinstance(versions, dict):
        for value in versions.values():
            if isinstance(value, list):
                candidates.extend(v for v in value if isinstance(v, dict))
    elif isinstance(versions, list):
        candidates.extend(v for v in versions if isinstance(v, dict))

    candidates = [c for c in candidates if isinstance(c.get("url"), str)]
    if not candidates:
        return None
    best = max(
        candidates,
        key=lambda c: (c.get("width") or 0) * (c.get("height") or 0),
    )
    return MediaFormat(
        url=best["url"],
        kind="image",
        ext=_ext(best["url"], fallback="jpg"),
        width=best.get("width"),
        height=best.get("height"),
        has_audio=False,
        has_video=False,
    )


def _as_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        return [value]
    return []


def _ext(url: str, *, fallback: str) -> str:
    from urllib.parse import urlparse

    path = urlparse(url).path
    if "." in path:
        candidate = path.rsplit(".", 1)[-1].split("?")[0].lower()
        if candidate:
            return candidate
    return fallback
