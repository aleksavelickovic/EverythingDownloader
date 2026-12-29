from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, HttpUrl, model_validator

MediaKind = Literal["video", "image", "audio"]
Platform = Literal["instagram", "tiktok"]


class DownloadRequest(BaseModel):
    url: HttpUrl


class ProfileRequest(BaseModel):
    """Resolve a profile — profile picture (and stories, when public).

    Accepts either ``url`` (any profile or stories URL from a supported
    platform) or ``username`` + ``platform``. Exactly one of the two must
    be provided; mixing them, or giving neither, is a validation error.
    """

    url: HttpUrl | None = None
    username: str | None = Field(default=None, min_length=1, max_length=64)
    platform: Platform | None = None
    include_stories: bool = True

    @model_validator(mode="after")
    def _one_of(self) -> ProfileRequest:
        has_url = self.url is not None
        has_handle = bool(self.username)
        if has_url == has_handle:
            raise ValueError(
                "provide exactly one of 'url' or 'username' (not both)",
            )
        if has_handle and self.platform is None:
            raise ValueError(
                "'platform' is required when identifying the account by username",
            )
        if self.username is not None:
            # Accept @handle / @handle/ style input for convenience.
            self.username = self.username.strip().lstrip("@").rstrip("/")
            if not self.username:
                raise ValueError("'username' must not be empty")
        return self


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
