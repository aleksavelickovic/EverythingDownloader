from __future__ import annotations

import json
import re
from typing import Any
from xml.etree import ElementTree as ET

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

_VIDEO_KEYS = ("video_url", "playback_url")
_VIDEO_VERSIONS_KEYS = ("video_versions",)
_VIDEO_DASH_KEYS = ("video_dash_manifest",)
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
    """Return the media items for the primary post on the page.

    Carousel-first: if any blob contains a ``carousel_media`` /
    ``edge_sidecar_to_children`` array, we take *those* exclusively. That
    stops us from accidentally pulling in the "more from this account"
    thumbnails that Instagram inlines on a post page.

    Falls back to scanning the tree for any media-looking node (single
    post, reel, TV) when no carousel is present.
    """

    # Pass 1 — carousel children.
    carousel_items: list[MediaItem] = []
    carousel_seen: set[str] = set()
    for blob in blobs:
        for carousel in iter_values(blob, _CAROUSEL_KEYS):
            for entry in _as_list(carousel):
                item = _node_to_item(entry)
                if item and item.media_id not in carousel_seen:
                    carousel_items.append(item)
                    carousel_seen.add(item.media_id)
        if carousel_items:
            # Prefer the first blob that has a carousel — later blobs may
            # describe sibling posts and would distort the order.
            return carousel_items

    # Pass 2 — single-item fallback: pick the *best* media node available,
    # i.e. the one with the highest-resolution formats. This avoids
    # accidentally returning a thumbnail of a related post as the primary.
    best_item: MediaItem | None = None
    best_score = -1
    seen: set[str] = set()
    for blob in blobs:
        for candidate in _iter_media_nodes(blob):
            item = _node_to_item(candidate)
            if item is None or item.media_id in seen:
                continue
            seen.add(item.media_id)
            score = _format_score(item.formats[0])
            if score > best_score:
                best_score = score
                best_item = item

    return [best_item] if best_item is not None else []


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
                width = _as_int(v.get("width"))
                height = _as_int(v.get("height"))
                formats.append(
                    MediaFormat(
                        url=v["url"],
                        kind="video",
                        ext=_ext(v["url"], fallback="mp4"),
                        width=width,
                        height=height,
                        bitrate=_as_int(v.get("bandwidth")),
                        quality_label=_quality_label(width, height, fallback=_version_label(v)),
                    ),
                )

    # DASH manifest exposes higher-resolution renditions (up to 1080p) that
    # don't appear in ``video_versions``. We parse the XML and surface each
    # ``<Representation>`` as a MediaFormat.
    for manifest in iter_values(node, _VIDEO_DASH_KEYS):
        if isinstance(manifest, str) and manifest.lstrip().startswith("<"):
            formats.extend(_parse_dash_manifest(manifest))

    if not formats:
        video_url = first_url(node, _VIDEO_KEYS)
        if video_url:
            formats.append(
                MediaFormat(
                    url=video_url,
                    kind="video",
                    ext=_ext(video_url, fallback="mp4"),
                ),
            )

    if not formats:
        # Fall back to best image.
        best_image = _best_image_format(node)
        if best_image is not None:
            formats.append(best_image)
        else:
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

    # Highest resolution first — the UI picks the first by default and the
    # suggested filename reflects the quality label on it.
    formats.sort(key=_format_score, reverse=True)
    formats = _dedupe_formats(formats)

    kind: MediaKind = formats[0].kind
    thumbnail = first_url(node, _IMAGE_KEYS)
    return MediaItem(media_id=media_id, kind=kind, formats=formats, thumbnail=thumbnail)


def _best_image_format(node: dict[str, Any]) -> MediaFormat | None:
    best: MediaFormat | None = None
    for versions in iter_values(node, _IMAGE_VERSIONS_KEYS):
        candidate = _best_image(versions)
        if candidate is None:
            continue
        if best is None or _format_score(candidate) > _format_score(best):
            best = candidate
    return best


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
    width = _as_int(best.get("width"))
    height = _as_int(best.get("height"))
    return MediaFormat(
        url=best["url"],
        kind="image",
        ext=_ext(best["url"], fallback="jpg"),
        width=width,
        height=height,
        has_audio=False,
        has_video=False,
        quality_label=_quality_label(width, height, fallback=None),
    )


_DASH_NS = {"mpd": "urn:mpeg:dash:schema:mpd:2011"}


def _parse_dash_manifest(manifest: str) -> list[MediaFormat]:
    """Return every ``<Representation>`` in a DASH manifest as a MediaFormat.

    Instagram's manifest embeds direct MP4/BaseURL links for video and
    audio. We surface each video track separately (one MediaFormat per
    rendition) so the UI can offer the full ladder — 480p, 720p, 1080p —
    rather than only the one baked into ``video_versions``.
    """

    formats: list[MediaFormat] = []
    try:
        root = ET.fromstring(manifest)
    except ET.ParseError:
        return formats

    for adaptation in root.iter("{urn:mpeg:dash:schema:mpd:2011}AdaptationSet"):
        mime = (adaptation.get("mimeType") or "").lower()
        if "video" not in mime:
            continue
        for repr_el in adaptation.iter("{urn:mpeg:dash:schema:mpd:2011}Representation"):
            base = repr_el.find("{urn:mpeg:dash:schema:mpd:2011}BaseURL")
            if base is None or not (base.text and base.text.startswith(("http://", "https://"))):
                continue
            width = _as_int(repr_el.get("width"))
            height = _as_int(repr_el.get("height"))
            bitrate = _as_int(repr_el.get("bandwidth"))
            formats.append(
                MediaFormat(
                    url=base.text.strip(),
                    kind="video",
                    ext=_ext(base.text.strip(), fallback="mp4"),
                    width=width,
                    height=height,
                    bitrate=bitrate,
                    # DASH tracks are video-only (audio is a separate track),
                    # but they still download cleanly for most users and we
                    # don't have a sensible way to mux without ffmpeg here.
                    has_audio=False,
                    has_video=True,
                    quality_label=_quality_label(width, height, fallback="dash"),
                ),
            )
    return formats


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


def _as_int(value: Any) -> int | None:
    try:
        return int(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _format_score(fmt: MediaFormat) -> int:
    area = (fmt.width or 0) * (fmt.height or 0)
    if area:
        return area
    # Fall back to bitrate when dimensions are missing; keeps DASH tracks
    # ordered sensibly even if the manifest didn't declare width/height.
    return fmt.bitrate or 0


def _dedupe_formats(formats: list[MediaFormat]) -> list[MediaFormat]:
    seen: set[str] = set()
    out: list[MediaFormat] = []
    for fmt in formats:
        if fmt.url in seen:
            continue
        seen.add(fmt.url)
        out.append(fmt)
    return out


def _quality_label(
    width: int | None, height: int | None, *, fallback: str | None
) -> str | None:
    if height:
        return f"{height}p"
    if width:
        return f"w{width}"
    return fallback


def _version_label(v: dict[str, Any]) -> str | None:
    t = v.get("type")
    return f"type-{t}" if t is not None else None
