"use client";

import { useState, useTransition, type FormEvent } from "react";

import { ApiError, resolveMedia } from "@/lib/api";
import type { ResolveResponse } from "@/lib/types";

interface Props {
  onResult: (result: ResolveResponse) => void;
  onError: (error: ApiError | Error) => void;
  onBusy: (busy: boolean) => void;
}

export function UrlForm({ onResult, onError, onBusy }: Props) {
  const [url, setUrl] = useState("");
  const [pending, startTransition] = useTransition();

  function handleSubmit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const trimmed = url.trim();
    if (!trimmed) return;

    startTransition(async () => {
      onBusy(true);
      try {
        const result = await resolveMedia(trimmed);
        onResult(result);
      } catch (err) {
        onError(err instanceof Error ? err : new Error(String(err)));
      } finally {
        onBusy(false);
      }
    });
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="flex w-full flex-col gap-3 sm:flex-row"
    >
      <input
        type="url"
        required
        inputMode="url"
        autoComplete="off"
        spellCheck={false}
        value={url}
        onChange={(e) => setUrl(e.target.value)}
        placeholder="https://www.instagram.com/p/... or https://www.tiktok.com/@…/video/…"
        disabled={pending}
        className="w-full flex-1 rounded-xl border border-[color:var(--color-border)] bg-[color:var(--color-surface-2)] px-4 py-3 text-base text-white placeholder:text-slate-500 focus:border-[color:var(--color-accent)] focus:outline-none focus:ring-2 focus:ring-[color:var(--color-accent)]/40 disabled:opacity-60"
      />
      <button
        type="submit"
        disabled={pending || !url.trim()}
        className="inline-flex items-center justify-center rounded-xl bg-[color:var(--color-accent)] px-6 py-3 text-base font-semibold text-white shadow-lg shadow-[color:var(--color-accent)]/20 transition hover:bg-[color:var(--color-accent-hover)] disabled:cursor-not-allowed disabled:opacity-60"
      >
        {pending ? "Resolving…" : "Resolve"}
      </button>
    </form>
  );
}
