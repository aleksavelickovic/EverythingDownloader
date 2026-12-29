// Mirror of backend/src/api/app/schemas/download.py.
// Kept hand-written (small, stable) rather than generated — the backend's
// OpenAPI is the source of truth if these drift.

export type MediaKind = "video" | "image" | "audio";
export type Platform = "instagram" | "tiktok";

export interface FormatResponse {
  url: string;
  kind: MediaKind;
  ext: string;
  width: number | null;
  height: number | null;
  bitrate: number | null;
  filesize: number | null;
  has_audio: boolean;
  has_video: boolean;
  quality_label: string | null;
  headers: Record<string, string>;
}

export interface MediaItemResponse {
  media_id: string;
  kind: MediaKind;
  thumbnail: string | null;
  duration: number | null;
  formats: FormatResponse[];
}

export interface ResolveResponse {
  platform: string;
  source_url: string;
  strategy: string | null;
  title: string | null;
  author: string | null;
  caption: string | null;
  items: MediaItemResponse[];
}

// Shape of the error envelope the backend emits via its global handlers.
export interface ApiErrorEnvelope {
  error: {
    code: string;
    message: string;
    details?: unknown;
  };
}
