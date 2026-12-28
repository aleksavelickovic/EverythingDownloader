from __future__ import annotations

import json
import re
from typing import Any

from api.app.extraction._json_search import first_url, first_value, iter_values
from api.app.extraction.errors import ParseError
from api.app.extraction.models import (
    ExtractionContext,
    ExtractionResult,
    MediaFormat,
    MediaItem,
    MediaKind,
)

# Instagram currently inlines its SPA bootstrap data in a swarm of
# <script type="application/json" data-sjs> blocks. The structure is deep
# and reshuffled every few deploys, so this strategy intentionally does
# no fixed-path lookups — it walks every JSON blob and takes the first
# value under a known set of candidate keys. A field rename on Instagram's
# side only breaks us if *every* historical name disappears at once.
_JSON_SCRIPT = re.compile(
    r'<script[^>]*type=["\']application/json["\'][^>]*>(?P<body>.+?)</script>',
    re.IGNORECASE | re.DOTALL,
)

_VIDEO_KEYS = ("video_url", "playback_url", "video_dash_manifest")
_VIDEO_VERSIONS_KEYS = ("video_versions",)
_IMAGE_KEYS = ("display_url", "image_url", "src")
_IMAGE_VERSIONS_KEYS = ("image_versions2", "display_resources", "candidates")
_CAROUSEL_KEYS = ("carousel_media", "edge_sidecar_to_children")
_CAPTION_KEYS = ("caption", "accessibility_caption")

_HEADERS: dict[str, str] = {
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Sec-Fetch-Site": "same-origin",
}


class InstagramWebJsonStrategy:
    """Parses Instagram's inlined JSON out of the HTML."""

    name = "web_json"

    async def extract(self, ctx: ExtractionContext) -> ExtractionResult:
        text = await ctx.http.get_text(ctx.url, headers=_HEADERS)
        blobs = list(_iter_json_blobs(text))
        if not blobs:
            raise ParseError("no application/json scripts on Instagram page")

        items = _find_items(blobs)
        if not items:
            raise ParseError(
                "no recognizable media payload in Instagram JSON (shape may have changed)",
            )

        caption = _find_caption(blobs)
        author = _find_author(blobs)

        return ExtractionResult(
            platform="instagram",
            source_url=ctx.url,
            items=items,
            author=author,
            caption=caption,
        )


def _iter_json_blobs(html_text: str) -> list[Any]:
    out: list[Any] = []
    for match in _JSON_SCRIPT.finditer(html_text):
        body = match.group("body").strip()
        if not body:
            continue
        try:
            out.append(json.loads(body))
        except json.JSONDecodeError:
            continue
    return out


def _find_items(blobs: list[Any]) -> list[MediaItem]:
    seen_media_ids: set[str] = set()
    items: list[MediaItem] = []

    for blob in blobs:
        # 1) carousel entries first (so order is preserved)
        for carousel in iter_values(blob, _CAROUSEL_KEYS):
            for entry in _as_list(carousel):
                item = _node_to_item(entry)
                if item and item.media_id not in seen_media_ids:
                    items.append(item)
                    seen_media_ids.add(item.media_id)

        # 2) any node that itself looks like a media object
        for candidate in _iter_media_nodes(blob):
            item = _node_to_item(candidate)
            if item and item.media_id not in seen_media_ids:
                items.append(item)
                seen_media_ids.add(item.media_id)

    return items


def _iter_media_nodes(blob: Any) -> list[dict[str, Any]]:
    """Return dicts that plausibly describe one piece of media.

    Heuristic: has at least one of the known video/image keys *and* some
    kind of id. Avoids returning top-level page containers.
    """

    hits: list[dict[str, Any]] = []
    stack: list[Any] = [blob]
    media_keys = set(
        _VIDEO_KEYS + _VIDEO_VERSIONS_KEYS + _IMAGE_KEYS + _IMAGE_VERSIONS_KEYS
    )
    while stack:
        node = stack.pop()
        if isinstance(node, dict):
            keys = node.keys()
            if media_keys & keys and (
                "id" in keys or "pk" in keys or "shortcode" in keys
            ):
                hits.append(node)
            stack.extend(node.values())
        elif isinstance(node, list):
            stack.extend(node)
    return hits


def _node_to_item(node: Any) -> MediaItem | None:
    if not isinstance(node, dict):
        return None

    media_id = str(
        node.get("id")
        or node.get("pk")
        or node.get("shortcode")
        or first_value(node, ("id", "pk", "shortcode"))
        or "",
    )
    if not media_id:
        return None

    formats: list[MediaFormat] = []

    # Prefer video_versions (list of qualities) when present.
    for versions in iter_values(node, _VIDEO_VERSIONS_KEYS):
        for v in _as_list(versions):
            if isinstance(v, dict) and v.get("url"):
                formats.append(
                    MediaFormat(
                        url=v["url"],
                        kind="video",
                        ext=_ext(v["url"], fallback="mp4"),
                        width=v.get("width"),
                        height=v.get("height"),
                        quality_label=v.get("type") and f"type-{v['type']}",
                    ),
                )

    if not formats:
        video_url = first_url(node, _VIDEO_KEYS)
        if video_url:
            formats.append(
                MediaFormat(
                    url=video_url, kind="video", ext=_ext(video_url, fallback="mp4")
                ),
            )

    if not formats:
        # Fall back to best image.
        for versions in iter_values(node, _IMAGE_VERSIONS_KEYS):
            best = _best_image(versions)
            if best is not None:
                formats.append(best)
                break
        if not formats:
            image_url = first_url(node, _IMAGE_KEYS)
            if image_url:
                formats.append(
                    MediaFormat(
                        url=image_url,
                        kind="image",
                        ext=_ext(image_url, fallback="jpg"),
                        has_audio=False,
                        has_video=False,
                    ),
                )

    if not formats:
        return None

    kind: MediaKind = formats[0].kind
    thumbnail = first_url(node, _IMAGE_KEYS)
    return MediaItem(media_id=media_id, kind=kind, formats=formats, thumbnail=thumbnail)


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


def _find_caption(blobs: list[Any]) -> str | None:
    for value in _iter_any(blobs, _CAPTION_KEYS):
        if isinstance(value, str) and value:
            return value
        if isinstance(value, dict):
            text = value.get("text")
            if isinstance(text, str) and text:
                return text
    return None


def _find_author(blobs: list[Any]) -> str | None:
    for value in _iter_any(blobs, ("username", "owner", "user")):
        if isinstance(value, str) and value:
            return value
        if isinstance(value, dict):
            name = value.get("username")
            if isinstance(name, str) and name:
                return name
    return None


def _iter_any(blobs: list[Any], keys: tuple[str, ...]):
    for blob in blobs:
        yield from iter_values(blob, keys)


def _as_list(value: Any) -> list[Any]:
    if isinstance(value, list):
        return value
    if isinstance(value, dict):
        # sidecar graphql wrap: {"edges": [{"node": {...}}, ...]}
        edges = value.get("edges")
        if isinstance(edges, list):
            return [e.get("node", e) for e in edges if isinstance(e, dict)]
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
