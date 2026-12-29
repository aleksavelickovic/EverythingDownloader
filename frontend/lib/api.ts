import type { ApiErrorEnvelope, Platform, ResolveResponse } from "./types";

const API_BASE =
  process.env.NEXT_PUBLIC_API_BASE ?? "http://127.0.0.1:8000/api/v1";

export class ApiError extends Error {
  readonly code: string;
  readonly status: number;

  constructor(code: string, message: string, status: number) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

/**
 * Call POST /downloads/resolve. Throws ApiError on any non-2xx response,
 * preserving the backend's error.code so the UI can special-case classes
 * like NOT_SUPPORTED / AUTH_REQUIRED / PARSE_CHANGED without regexing on
 * human-readable text.
 */
export async function resolveMedia(url: string): Promise<ResolveResponse> {
  return postJson<ResolveResponse>(`${API_BASE}/downloads/resolve`, { url });
}

export interface ProfileRequestInput {
  url?: string;
  username?: string;
  platform?: Platform;
  includeStories?: boolean;
}

/**
 * Call POST /downloads/profile — resolves profile picture (and stories
 * when public) for either a URL or a {username, platform} pair.
 */
export async function resolveProfile(
  input: ProfileRequestInput,
): Promise<ResolveResponse> {
  const body: Record<string, unknown> = {};
  if (input.url) body.url = input.url;
  if (input.username) body.username = input.username;
  if (input.platform) body.platform = input.platform;
  if (input.includeStories != null) body.include_stories = input.includeStories;
  return postJson<ResolveResponse>(`${API_BASE}/downloads/profile`, body);
}

async function postJson<T>(url: string, body: unknown): Promise<T> {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  if (!response.ok) {
    let envelope: ApiErrorEnvelope | null = null;
    try {
      envelope = (await response.json()) as ApiErrorEnvelope;
    } catch {
      // body wasn't JSON — fall through to a generic error below.
    }
    const code = envelope?.error?.code ?? "UNKNOWN";
    const message =
      envelope?.error?.message ?? `Request failed (HTTP ${response.status})`;
    throw new ApiError(code, message, response.status);
  }

  return (await response.json()) as T;
}

/**
 * Build the URL of GET /downloads/stream for a given CDN URL. Used as the
 * href of the download anchor — the browser does the actual transfer.
 */
export function buildStreamUrl(cdnUrl: string, filename?: string): string {
  const params = new URLSearchParams({ url: cdnUrl });
  if (filename) params.set("filename", filename);
  return `${API_BASE}/downloads/stream?${params.toString()}`;
}
