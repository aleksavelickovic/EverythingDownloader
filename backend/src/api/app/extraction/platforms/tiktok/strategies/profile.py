from __future__ import annotations

import html
import json
import re
from typing import Any

from api.app.extraction.errors import NotFoundError, ParseError
from api.app.extraction.models import (
    ExtractionContext,
    ExtractionResult,
    MediaFormat,
    MediaItem,
)

_SCRIPT_RE = re.compile(
    r'<script[^>]*id=["\'](?P<id>__UNIVERSAL_DATA_FOR_REHYDRATION__|SIGI_STATE)["\'][^>]*>(?P<body>.+?)</script>',
    re.IGNORECASE | re.DOTALL,
)

# Matches the public profile URL: /@username or /@username/
# (optionally followed by a trailing slash / query string). Does NOT match
# /@username/video/… or /@username/photo/… — those are post URLs.
_PROFILE_URL_RE = re.compile(
    r"https?://(?:www\.)?tiktok\.com/@(?P<username>[\w.\-]+)/?(?:\?.*)?$",
)

# Order matters: ``avatarLarger`` is the biggest variant TikTok exposes.
_AVATAR_KEYS = ("avatarLarger", "avatarMedium", "avatarThumb")

_OG_IMAGE_RE = re.compile(
    r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
    re.IGNORECASE,
)

_REFERER_HEADERS: dict[str, str] = {"Referer": "https://www.tiktok.com/"}


class TikTokProfileStrategy:
    """Pulls the highest-resolution avatar from a TikTok profile page."""

    name = "profile"

    async def extract(self, ctx: ExtractionContext) -> ExtractionResult:
        username = _username_from_url(ctx.url)
        if not username:
            raise ParseError("not a TikTok profile URL")

        profile_url = f"https://www.tiktok.com/@{username}"
        text = await ctx.http.get_text(profile_url)

        blob = _parse_script(text)
        user_info = _find_user_info(blob, username=username) if blob else None

        avatar_url = _best_avatar(user_info) if user_info else None

        if not avatar_url:
            # Fallback: og:image. TikTok always renders a crawler meta tag
            # even when the hydration shape changes.
            match = _OG_IMAGE_RE.search(text)
            if match:
                avatar_url = html.unescape(match.group(1))

        if not avatar_url:
            raise NotFoundError(
                f"no avatar found for @{username} (account may not exist)",
            )

        display_name = _display_name(user_info) if user_info else None

        return ExtractionResult(
            platform="tiktok",
            source_url=ctx.url,
            items=[
                MediaItem(
                    media_id=f"pfp:{username}",
                    kind="image",
                    formats=[
                        MediaFormat(
                            url=avatar_url,
                            kind="image",
                            ext=_ext(avatar_url, fallback="jpeg"),
                            has_audio=False,
                            has_video=False,
                            headers=dict(_REFERER_HEADERS),
                            quality_label="profile_picture",
                        ),
                    ],
                    thumbnail=avatar_url,
                ),
            ],
            author=username,
            title=display_name,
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


def _find_user_info(blob: Any, *, username: str) -> dict[str, Any] | None:
    """Walk the hydration tree for a ``userInfo``/``user`` whose handle matches.

    Avoids the assumption that it lives at a fixed path; the tree reshapes
    between TikTok deploys and always re-nesting the user info one level
    deeper would otherwise silently break profile extraction.
    """

    stack: list[Any] = [blob]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            user = _extract_user(node, username=username)
            if user is not None:
                return user
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
    return None


def _extract_user(node: dict[str, Any], *, username: str) -> dict[str, Any] | None:
    # ``userInfo`` wraps a ``user`` dict on the SSR shape.
    if "user" in node and isinstance(node["user"], dict):
        user = node["user"]
        if _handle_matches(user, username):
            return user

    if _handle_matches(node, username) and _has_avatar(node):
        return node
    return None


def _handle_matches(user: dict[str, Any], username: str) -> bool:
    handle = user.get("uniqueId") or user.get("username")
    return isinstance(handle, str) and handle.lower() == username.lower()


def _has_avatar(user: dict[str, Any]) -> bool:
    return any(isinstance(user.get(k), str) for k in _AVATAR_KEYS)


def _best_avatar(user: dict[str, Any] | None) -> str | None:
    if not user:
        return None
    for key in _AVATAR_KEYS:
        url = user.get(key)
        if isinstance(url, str) and url.startswith("http"):
            return url
    return None


def _display_name(user: dict[str, Any] | None) -> str | None:
    if not user:
        return None
    name = user.get("nickname") or user.get("nickName")
    return name if isinstance(name, str) and name else None


def _ext(url: str, *, fallback: str) -> str:
    from urllib.parse import urlparse

    path = urlparse(url).path
    if "." in path:
        candidate = path.rsplit(".", 1)[-1].split("?")[0].lower()
        if candidate:
            return candidate
    return fallback
