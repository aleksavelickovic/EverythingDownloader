"use client";

import { useMemo, useState, useTransition, type FormEvent } from "react";

import { ApiError, resolveProfile } from "@/lib/api";
import type { Platform, ResolveResponse } from "@/lib/types";

interface Props {
  onResult: (result: ResolveResponse) => void;
  onError: (error: ApiError | Error) => void;
  onBusy: (busy: boolean) => void;
}

const PLATFORMS: { value: Platform; label: string }[] = [
  { value: "instagram", label: "Instagram" },
  { value: "tiktok", label: "TikTok" },
];

export function ProfileForm({ onResult, onError, onBusy }: Props) {
  const [raw, setRaw] = useState("");
  const [platform, setPlatform] = useState<Platform>("instagram");
  const [includeStories, setIncludeStories] = useState(true);
  const [pending, startTransition] = useTransition();

  // Auto-detect platform when the user pastes a URL from a known host.
  const detectedPlatform = useMemo<Platform | null>(() => {
    const trimmed = raw.trim();
    if (!/^https?:\/\//i.test(trimmed)) return null;
    if (/instagram\.com/i.test(trimmed)) return "instagram";
    if (/tiktok\.com/i.test(trimmed)) return "tiktok";
    return null;
  }, [raw]);

  const effectivePlatform = detectedPlatform ?? platform;
  const isUrl = /^https?:\/\//i.test(raw.trim());

  function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const trimmed = raw.trim();
    if (!trimmed) return;

    startTransition(async () => {
      onBusy(true);
      try {
        const result = isUrl
          ? await resolveProfile({ url: trimmed, includeStories })
          : await resolveProfile({
              username: trimmed,
              platform: effectivePlatform,
              includeStories,
            });
        onResult(result);
      } catch (err) {
        onError(err instanceof Error ? err : new Error(String(err)));
      } finally {
        onBusy(false);
      }
    });
  }

  return (
    <form onSubmit={handleSubmit} className="flex w-full flex-col gap-3">
      <div className="flex w-full flex-col gap-3 sm:flex-row">
        <input
          type="text"
          required
          autoComplete="off"
          spellCheck={false}
          value={raw}
          onChange={(e) => setRaw(e.target.value)}
          placeholder="@username or https://www.instagram.com/username/"
          disabled={pending}
          className="w-full flex-1 rounded-xl border border-[color:var(--color-border)] bg-[color:var(--color-surface-2)] px-4 py-3 text-base text-white placeholder:text-slate-500 focus:border-[color:var(--color-accent)] focus:outline-none focus:ring-2 focus:ring-[color:var(--color-accent)]/40 disabled:opacity-60"
        />
        <button
          type="submit"
          disabled={pending || !raw.trim()}
          className="inline-flex items-center justify-center rounded-xl bg-[color:var(--color-accent)] px-6 py-3 text-base font-semibold text-white shadow-lg shadow-[color:var(--color-accent)]/20 transition hover:bg-[color:var(--color-accent-hover)] disabled:cursor-not-allowed disabled:opacity-60"
        >
          {pending ? "Resolving…" : "Resolve"}
        </button>
      </div>

      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm text-slate-400">
        <span className="text-xs uppercase tracking-wider text-slate-500">
          Platform
        </span>
        <div className="inline-flex rounded-lg border border-[color:var(--color-border)] bg-black/30 p-1">
          {PLATFORMS.map((p) => {
            const active = effectivePlatform === p.value;
            const locked = detectedPlatform !== null;
            return (
              <button
                key={p.value}
                type="button"
                disabled={locked || pending}
                onClick={() => setPlatform(p.value)}
                className={`rounded-md px-3 py-1.5 text-sm font-medium transition ${
                  active
                    ? "bg-[color:var(--color-accent)]/80 text-white"
                    : "text-slate-400 hover:text-white"
                } ${locked ? "cursor-not-allowed opacity-70" : ""}`}
                aria-pressed={active}
              >
                {p.label}
              </button>
            );
          })}
        </div>
        {detectedPlatform && (
          <span className="text-xs text-slate-500">
            detected from URL
          </span>
        )}

        <label className="ml-auto inline-flex cursor-pointer items-center gap-2 text-sm text-slate-300">
          <input
            type="checkbox"
            checked={includeStories}
            onChange={(e) => setIncludeStories(e.target.checked)}
            disabled={pending}
            className="h-4 w-4 cursor-pointer rounded border-[color:var(--color-border)] bg-[color:var(--color-surface-2)] text-[color:var(--color-accent)] focus:ring-[color:var(--color-accent)]/50"
          />
          Include stories
        </label>
      </div>
    </form>
  );
}
