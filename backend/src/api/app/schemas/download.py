from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, HttpUrl

MediaKind = Literal["video", "image", "audio"]


class DownloadRequest(BaseModel):
    url: HttpUrl


class FormatResponse(BaseModel):
    url: str
    kind: MediaKind
    ext: str
    width: int | None = None
    height: int | None = None
    bitrate: int | None = None
    filesize: int | None = None
    has_audio: bool = True
    has_video: bool = True
    quality_label: str | None = None
    headers: dict[str, str] = Field(default_factory=dict)


class MediaItemResponse(BaseModel):
    media_id: str
    kind: MediaKind
    thumbnail: str | None = None
    duration: float | None = None
    formats: list[FormatResponse]


class ResolveResponse(BaseModel):
    platform: str
    source_url: str
    strategy: str | None = None
    title: str | None = None
    author: str | None = None
    caption: str | None = None
    items: list[MediaItemResponse]
