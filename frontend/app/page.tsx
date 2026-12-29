"use client";

import { useState } from "react";

import { ErrorBanner } from "@/components/error-banner";
import { ProfileForm } from "@/components/profile-form";
import { ResultCard } from "@/components/result-card";
import { UrlForm } from "@/components/url-form";
import type { ApiError } from "@/lib/api";
import type { ResolveResponse } from "@/lib/types";

type Mode = "post" | "profile";

const TABS: { id: Mode; label: string; hint: string }[] = [
  {
    id: "post",
    label: "Post / Reel",
    hint: "Paste a link to a single post or reel.",
  },
  {
    id: "profile",
    label: "Profile & Stories",
    hint: "Fetch the profile picture — plus stories when public.",
  },
];

export default function HomePage() {
  const [mode, setMode] = useState<Mode>("post");
  const [result, setResult] = useState<ResolveResponse | null>(null);
  const [error, setError] = useState<ApiError | Error | null>(null);
  const [busy, setBusy] = useState(false);

  function handleTabSwitch(next: Mode) {
    if (next === mode) return;
    setMode(next);
    setResult(null);
    setError(null);
  }

  const activeTab = TABS.find((t) => t.id === mode)!;

  return (
    <main className="mx-auto flex min-h-screen w-full max-w-3xl flex-col gap-8 px-5 py-14 sm:py-24">
      <header className="flex flex-col gap-3">
        <h1 className="bg-gradient-to-br from-white via-slate-200 to-slate-500 bg-clip-text text-4xl font-bold tracking-tight text-transparent sm:text-5xl">
          Everything Downloader
        </h1>
        <p className="max-w-xl text-base text-slate-400">
          Paste a link from Instagram or TikTok. We extract the original media
          file — no login, no watermark, no browser tricks.
        </p>
      </header>

      <div className="flex flex-col gap-4">
        <div
          role="tablist"
          aria-label="Download mode"
          className="inline-flex w-fit rounded-xl border border-[color:var(--color-border)] bg-[color:var(--color-surface-2)]/80 p-1"
        >
          {TABS.map((tab) => {
            const active = tab.id === mode;
            return (
              <button
                key={tab.id}
                role="tab"
                aria-selected={active}
                type="button"
                onClick={() => handleTabSwitch(tab.id)}
                className={`rounded-lg px-4 py-2 text-sm font-medium transition ${
                  active
                    ? "bg-[color:var(--color-accent)]/80 text-white shadow"
                    : "text-slate-400 hover:text-white"
                }`}
              >
                {tab.label}
              </button>
            );
          })}
        </div>
        <p className="text-sm text-slate-500">{activeTab.hint}</p>

        {mode === "post" ? (
          <UrlForm
            onBusy={setBusy}
            onError={(err) => {
              setError(err);
              setResult(null);
            }}
            onResult={(r) => {
              setResult(r);
              setError(null);
            }}
          />
        ) : (
          <ProfileForm
            onBusy={setBusy}
            onError={(err) => {
              setError(err);
              setResult(null);
            }}
            onResult={(r) => {
              setResult(r);
              setError(null);
            }}
          />
        )}
      </div>

      {busy && <SkeletonCard />}

      {!busy && error && (
        <ErrorBanner error={error} onDismiss={() => setError(null)} />
      )}

      {!busy && !error && result && <ResultCard result={result} />}

      <footer className="mt-auto flex items-center justify-between pt-10 text-xs text-slate-500">
        <span>
          Backend at{" "}
          <code className="rounded bg-white/5 px-1 py-0.5 font-mono">
            {process.env.NEXT_PUBLIC_API_BASE ?? "http://127.0.0.1:8000/api/v1"}
          </code>
        </span>
        <span>Supports: Instagram · TikTok</span>
      </footer>
    </main>
  );
}

function SkeletonCard() {
  return (
    <div className="w-full animate-pulse rounded-2xl border border-[color:var(--color-border)] bg-[color:var(--color-surface-2)]/60 p-5">
      <div className="mb-4 flex gap-3">
        <div className="h-5 w-20 rounded-full bg-white/10" />
        <div className="h-5 w-32 rounded-full bg-white/5" />
      </div>
      <div className="flex gap-4">
        <div className="h-32 w-32 rounded-lg bg-white/5" />
        <div className="flex-1 space-y-3">
          <div className="h-4 w-3/4 rounded bg-white/10" />
          <div className="h-4 w-1/2 rounded bg-white/5" />
          <div className="h-9 w-40 rounded-lg bg-white/5" />
        </div>
      </div>
    </div>
  );
}
