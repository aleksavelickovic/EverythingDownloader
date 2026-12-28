"use client";

import { buildStreamUrl } from "@/lib/api";
import { suggestedFilename } from "@/lib/filename";
import type { FormatResponse, MediaItemResponse, ResolveResponse } from "@/lib/types";

interface Props {
  result: ResolveResponse;
}

export function ResultCard({ result }: Props) {
  return (
    <section className="w-full rounded-2xl border border-[color:var(--color-border)] bg-[color:var(--color-surface-2)]/80 p-5 shadow-2xl backdrop-blur">
      <header className="mb-4 flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="rounded-full bg-[color:var(--color-accent)]/15 px-2 py-0.5 text-xs font-semibold uppercase tracking-wider text-[color:var(--color-accent-hover)]">
          {result.platform}
        </span>
        {result.author && (
          <span className="text-sm text-slate-300">@{result.author}</span>
        )}
        {result.strategy && (
          <span className="ml-auto text-xs text-slate-500">
            via <code className="font-mono">{result.strategy}</code>
          </span>
        )}
      </header>

      {result.title && (
        <h2 className="mb-2 line-clamp-2 text-base font-medium text-white">
          {result.title}
        </h2>
      )}
      {result.caption && result.caption !== result.title && (
        <p className="mb-4 line-clamp-3 text-sm text-slate-400">
          {result.caption}
        </p>
      )}

      <div className="space-y-4">
        {result.items.map((item, index) => (
          <ItemRow
            key={`${item.media_id}-${index}`}
            index={index}
            total={result.items.length}
            item={item}
            result={result}
          />
        ))}
      </div>
    </section>
  );
}

function ItemRow({
  item,
  result,
  index,
  total,
}: {
  item: MediaItemResponse;
  result: ResolveResponse;
  index: number;
  total: number;
}) {
  return (
    <div className="flex flex-col gap-4 rounded-xl border border-[color:var(--color-border)] bg-black/30 p-4 sm:flex-row">
      <div className="h-32 w-32 shrink-0 overflow-hidden rounded-lg border border-[color:var(--color-border)] bg-black">
        {item.thumbnail ? (
          /* eslint-disable-next-line @next/next/no-img-element */
          <img
            src={item.thumbnail}
            alt=""
            referrerPolicy="no-referrer"
            className="h-full w-full object-cover"
          />
        ) : (
          <div className="flex h-full w-full items-center justify-center text-xs text-slate-500">
            no preview
          </div>
        )}
      </div>

      <div className="min-w-0 flex-1">
        <div className="mb-2 flex items-center gap-2 text-xs text-slate-400">
          <span className="rounded bg-white/5 px-1.5 py-0.5 font-mono">
            {item.kind}
          </span>
          {total > 1 && (
            <span>
              item {index + 1} of {total}
            </span>
          )}
          {item.duration != null && (
            <span>{formatDuration(item.duration)}</span>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          {item.formats.map((fmt, i) => (
            <DownloadButton
              key={`${fmt.url}-${i}`}
              format={fmt}
              filename={suggestedFilename(result, item, fmt, index)}
            />
          ))}
        </div>
      </div>
    </div>
  );
}

function DownloadButton({
  format,
  filename,
}: {
  format: FormatResponse;
  filename: string;
}) {
  const label = formatLabel(format);
  return (
    <a
      href={buildStreamUrl(format.url, filename)}
      download={filename}
      className="inline-flex items-center gap-2 rounded-lg border border-[color:var(--color-border)] bg-white/5 px-3 py-2 text-sm font-medium text-white transition hover:border-[color:var(--color-accent)] hover:bg-[color:var(--color-accent)]/20"
    >
      <DownloadIcon />
      <span>{label}</span>
    </a>
  );
}

function formatLabel(fmt: FormatResponse): string {
  const bits: string[] = [];
  if (fmt.quality_label && fmt.quality_label !== "adaptive") {
    bits.push(fmt.quality_label.replace(/_/g, " "));
  } else if (fmt.width && fmt.height) {
    bits.push(`${fmt.width}×${fmt.height}`);
  } else {
    bits.push(fmt.kind);
  }
  bits.push(`.${fmt.ext}`);
  if (fmt.filesize) bits.push(formatBytes(fmt.filesize));
  return bits.join(" · ");
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function formatDuration(seconds: number): string {
  const total = Math.round(seconds);
  const mm = Math.floor(total / 60);
  const ss = String(total % 60).padStart(2, "0");
  return `${mm}:${ss}`;
}

function DownloadIcon() {
  return (
    <svg
      aria-hidden
      viewBox="0 0 24 24"
      width="16"
      height="16"
      fill="none"
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M12 3v12" />
      <path d="m7 10 5 5 5-5" />
      <path d="M5 21h14" />
    </svg>
  );
}
