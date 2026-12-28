from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from api.app.extraction.http import HttpClient

MediaKind = Literal["video", "image", "audio"]


@dataclass(frozen=True, slots=True)
class MediaFormat:
    """A single downloadable rendition of a media item.

    ``headers`` lists request headers required to actually fetch ``url``
    (typical for TikTok/Instagram CDNs that enforce Referer). A stream
    proxy must replay them verbatim.
    """

    url: str
    kind: MediaKind
    ext: str
    width: int | None = None
    height: int | None = None
    bitrate: int | None = None
    filesize: int | None = None
    has_audio: bool = True
    has_video: bool = True
    headers: dict[str, str] = field(default_factory=dict)
    quality_label: str | None = None


@dataclass(frozen=True, slots=True)
class MediaItem:
    """One piece of media in a result. A carousel post yields several."""

    media_id: str
    kind: MediaKind
    formats: list[MediaFormat]
    thumbnail: str | None = None
    duration: float | None = None


@dataclass(frozen=True, slots=True)
class ExtractionResult:
    platform: str
    source_url: str
    items: list[MediaItem]
    title: str | None = None
    author: str | None = None
    caption: str | None = None
    strategy: str | None = None  # name of the strategy that produced this


@dataclass
class ExtractionContext:
    """Per-request state passed to strategies.

    Kept intentionally small so strategies have no coupling to FastAPI,
    settings, or anything beyond the URL and a shared HTTP client.
    """

    url: str
    http: HttpClient
