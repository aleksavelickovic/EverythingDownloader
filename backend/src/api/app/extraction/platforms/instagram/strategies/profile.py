from __future__ import annotations

import html
import json
import logging
import re
from typing import Any

from api.app.extraction._json_search import iter_values
from api.app.extraction.errors import ExtractionError, NotFoundError, ParseError
from api.app.extraction.models import (
    ExtractionContext,
    ExtractionResult,
    MediaFormat,
    MediaItem,
)

logger = logging.getLogger(__name__)

# Instagram's public JSON endpoint for a user's profile info. Returns the
# ``profile_pic_url_hd`` field (1080×1080 when uploaded at that size) when
# the request is not rate-limited. We try this first; if it 429s or shape-
# shifts, we fall back to the SSR HTML which carries the 150×150 variant.
_WEB_PROFILE_INFO = "https://www.instagram.com/api/v1/users/web_profile_info/"

_WEB_PROFILE_HEADERS: dict[str, str] = {
    "X-IG-App-ID": "936619743392459",
    "X-ASBD-ID": "198387",
    "X-Requested-With": "XMLHttpRequest",
    "Accept": "*/*",
    "Sec-Fetch-Dest": "empty",
    "Sec-Fetch-Mode": "cors",
    "Sec-Fetch-Site": "same-origin",
}

# Instagram's public profile page inlines the user data inside several
# <script type="application/json" data-sjs> blocks (the same bootstrap
# pattern used for posts). We harvest every blob and then walk them for a
# user record whose ``username`` matches ``ctx.url`` — a key rename on
# Instagram's side still works as long as *one* of the candidate keys
# below still carries the pic URL.
_JSON_SCRIPT = re.compile(
    r'<script[^>]*type=["\']application/json["\'][^>]*>(?P<body>.+?)</script>',
    re.IGNORECASE | re.DOTALL,
)

# Order matters: hd first so we prefer the full-resolution variant.
_PROFILE_PIC_KEYS = (
    "profile_pic_url_hd",
    "hd_profile_pic_url_info",
    "hd_profile_pic_versions",
    "profile_pic_url",
    "profile_pic",
)

_OG_IMAGE_RE = re.compile(
    r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)["\']',
    re.IGNORECASE,
)

_HEADERS: dict[str, str] = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Sec-Fetch-Site": "same-origin",
}

# Matches a bare profile URL: /{username} or /{username}/ (optionally with
# a query string), *not* /p/, /reel/, /reels/, /tv/, /stories/, /share/, etc.
_PROFILE_URL_RE = re.compile(
    r"https?://(?:www\.)?instagram\.com/(?P<username>[A-Za-z0-9_.]+)/?(?:\?.*)?$"
)

_RESERVED_PATHS = frozenset(
    {
        "p",
        "reel",
        "reels",
        "tv",
        "stories",
        "share",
        "explore",
        "accounts",
        "direct",
        "about",
        "developer",
        "legal",
        "api",
    }
)


class InstagramProfileStrategy:
    """Pulls the high-resolution profile picture from a public profile page."""

    name = "profile"

    async def extract(self, ctx: ExtractionContext) -> ExtractionResult:
        username = _username_from_url(ctx.url)
        if not username:
            raise ParseError("not an Instagram profile URL")

        pic_url: str | None = None
        display_name: str | None = None

        # Try HD endpoint first; it returns ``profile_pic_url_hd`` (1080×1080
        # when the user uploaded at that size). It frequently 429s when hit
        # anonymously — the fallback path below picks up the 150×150 variant
        # from the server-rendered HTML.
        hd_pic, hd_name = await _try_web_profile_info(ctx, username=username)
        if hd_pic:
            pic_url = hd_pic
            display_name = hd_name

        if not pic_url:
            profile_url = f"https://www.instagram.com/{username}/"
            text = await ctx.http.get_text(profile_url, headers=_HEADERS)

            blobs = _iter_json_blobs(text)
            pic_url = _find_profile_pic(blobs, username=username)
            display_name = display_name or _find_display_name(blobs, username=username)

            if not pic_url:
                og_match = _OG_IMAGE_RE.search(text)
                if og_match:
                    pic_url = html.unescape(og_match.group(1))

        if not pic_url:
            raise NotFoundError(
                f"no profile picture found for @{username} (account may be private or does not exist)",
            )

        return ExtractionResult(
            platform="instagram",
            source_url=ctx.url,
            items=[
                MediaItem(
                    media_id=f"pfp:{username}",
                    kind="image",
                    formats=[
                        MediaFormat(
                            url=pic_url,
                            kind="image",
                            ext=_ext(pic_url, fallback="jpg"),
                            has_audio=False,
                            has_video=False,
                            quality_label="profile_picture",
                        ),
                    ],
                    thumbnail=pic_url,
                ),
            ],
            author=username,
            title=display_name,
        )


async def _try_web_profile_info(
    ctx: ExtractionContext, *, username: str
) -> tuple[str | None, str | None]:
    """Best-effort call to Instagram's HD profile JSON endpoint.

    Returns ``(pic_url, full_name)`` on success, ``(None, None)`` on any
    failure. Never raises — a rate-limit here should fall back to SSR,
    not fail the whole extraction.
    """

    try:
        response = await ctx.http.get(
            _WEB_PROFILE_INFO,
            headers={
                **_WEB_PROFILE_HEADERS,
                "Referer": f"https://www.instagram.com/{username}/",
            },
            params={"username": username},
        )
    except ExtractionError as exc:
        logger.info("web_profile_info failed for @%s: %s", username, exc.message)
        return None, None

    try:
        payload = response.json()
    except ValueError:
        return None, None

    user = _dig(payload, ("data", "user"))
    if not isinstance(user, dict):
        return None, None

    pic = user.get("profile_pic_url_hd") or user.get("profile_pic_url")
    name = user.get("full_name") if isinstance(user.get("full_name"), str) else None
    if isinstance(pic, str) and pic.startswith("http"):
        return pic, name
    return None, name


def _dig(obj: Any, path: tuple[str, ...]) -> Any:
    for key in path:
        if not isinstance(obj, dict):
            return None
        obj = obj.get(key)
    return obj


def _username_from_url(url: str) -> str | None:
    match = _PROFILE_URL_RE.search(url)
    if not match:
        return None
    username = match.group("username")
    if username.lower() in _RESERVED_PATHS:
        return None
    return username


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


def _find_profile_pic(blobs: list[Any], *, username: str) -> str | None:
    """Prefer a picture attached to a user record whose handle matches.

    Falls back to the first pic URL we find anywhere — safe because the
    profile page is a single-user page, so unrelated users' pics don't
    appear in its hydration state.
    """

    # Pass 1: scoped match.
    for blob in blobs:
        for user in _iter_user_records(blob):
            if _user_matches(user, username):
                url = _best_pic_url(user)
                if url:
                    return url

    # Pass 2: any pic URL anywhere.
    for blob in blobs:
        url = _best_pic_url(blob)
        if url:
            return url
    return None


def _iter_user_records(blob: Any) -> list[dict[str, Any]]:
    hits: list[dict[str, Any]] = []
    stack: list[Any] = [blob]
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            if _looks_like_user(node):
                hits.append(node)
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
    return hits


def _looks_like_user(node: dict[str, Any]) -> bool:
    has_handle = "username" in node
    has_pic = any(key in node for key in _PROFILE_PIC_KEYS)
    return has_handle and has_pic


def _user_matches(node: dict[str, Any], username: str) -> bool:
    handle = node.get("username")
    return isinstance(handle, str) and handle.lower() == username.lower()


def _best_pic_url(node: Any) -> str | None:
    for value in iter_values(node, _PROFILE_PIC_KEYS):
        url = _extract_url(value)
        if url:
            return url
    return None


def _extract_url(value: Any) -> str | None:
    if isinstance(value, str) and value.startswith(("http://", "https://")):
        return value
    if isinstance(value, dict):
        inner = value.get("url")
        if isinstance(inner, str) and inner.startswith(("http://", "https://")):
            return inner
    if isinstance(value, list):
        # Pick the version with the largest pixel area.
        best: dict[str, Any] | None = None
        best_area = -1
        for entry in value:
            if not isinstance(entry, dict):
                continue
            url = entry.get("url")
            if not isinstance(url, str):
                continue
            area = (entry.get("width") or 0) * (entry.get("height") or 0)
            if area >= best_area:
                best_area = area
                best = entry
        if best is not None:
            return best.get("url")
    return None


def _find_display_name(blobs: list[Any], *, username: str) -> str | None:
    for blob in blobs:
        for user in _iter_user_records(blob):
            if not _user_matches(user, username):
                continue
            full = user.get("full_name")
            if isinstance(full, str) and full:
                return full
    return None


def _ext(url: str, *, fallback: str) -> str:
    from urllib.parse import urlparse

    path = urlparse(url).path
    if "." in path:
        candidate = path.rsplit(".", 1)[-1].split("?")[0].lower()
        if candidate:
            return candidate
    return fallback
