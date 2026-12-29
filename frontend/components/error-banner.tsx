"use client";

import { ApiError } from "@/lib/api";

interface Props {
  error: ApiError | Error;
  onDismiss: () => void;
}

export function ErrorBanner({ error, onDismiss }: Props) {
  const isApi = error instanceof ApiError;
  const code = isApi ? error.code : "CLIENT_ERROR";
  const hint = isApi ? HINTS[error.code] : undefined;

  return (
    <div
      role="alert"
      className="flex items-start gap-3 rounded-xl border border-red-900/60 bg-red-950/40 p-4 text-sm text-red-100"
    >
      <div className="min-w-0 flex-1">
        <div className="mb-1 font-mono text-xs uppercase tracking-wider text-red-300">
          {code}
        </div>
        <div className="break-words">{error.message}</div>
        {hint && <div className="mt-2 text-xs text-red-200/80">{hint}</div>}
      </div>
      <button
        type="button"
        onClick={onDismiss}
        aria-label="Dismiss"
        className="shrink-0 rounded px-2 py-1 text-red-300 transition hover:bg-red-900/40 hover:text-red-100"
      >
        ×
      </button>
    </div>
  );
}

const HINTS: Record<string, string> = {
  NOT_SUPPORTED:
    "This URL does not match any registered platform. Only Instagram and TikTok are supported right now.",
  AUTH_REQUIRED:
    "The content is private or hidden behind a login. Instagram stories in particular only work for public accounts whose stories render in the anonymous page markup.",
  NOT_FOUND: "The post may have been deleted or made private.",
  BLOCKED:
    "The platform refused the request (rate-limit or anti-bot). Try again shortly.",
  PARSE_CHANGED:
    "The platform changed its page structure and the extractor couldn't parse it. This is a bug to fix.",
  VALIDATION_ERROR: "The URL you entered doesn't look like a valid URL.",
};
