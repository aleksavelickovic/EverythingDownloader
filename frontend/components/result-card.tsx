"use client";

import { buildStreamUrl } from "@/lib/api";
import { suggestedFilename } from "@/lib/filename";
import type { FormatResponse, MediaItemResponse, ResolveResponse } from "@/lib/types";

interface Props {
  result: ResolveResponse;
}

interface ClassifiedItem {
  item: MediaItemResponse;
  kind: "profile_picture" | "story" | "carousel" | "single";
  storyIndex?: number;
  storyTotal?: number;
  carouselIndex?: number;
  carouselTotal?: number;
}

export function ResultCard({ result }: Props) {
  const classified = classifyItems(result.items);
  const useGrid = classified.length > 1;

  return (
    <section className="w-full rounded-2xl border border-[color:var(--color-border)] bg-[color:var(--color-surface-2)]/80 p-5 shadow-2xl backdrop-blur">
      <header className="mb-4 flex flex-wrap items-baseline gap-x-3 gap-y-1">
        <span className="rounded-full bg-[color:var(--color-accent)]/15 px-2 py-0.5 text-xs font-semibold uppercase tracking-wider text-[color:var(--color-accent-hover)]">
          {result.platform}
        </span>
        {result.author && (
          <span className="text-sm text-slate-300">@{result.author}</span>
        )}
        {classified.length > 1 && (
          <span className="text-xs text-slate-500">
            {classified.length} items
          </span>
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

      <div
        className={
          useGrid
            ? "grid gap-4 sm:grid-cols-2"
            : "space-y-4"
        }
      >
        {classified.map((entry, index) => (
          <ItemCard
            key={`${entry.item.media_id}-${index}`}
            entry={entry}
            index={index}
            result={result}
          />
        ))}
      </div>
    </section>
  );
}

function ItemCard({
  entry,
  index,
  result,
}: {
  entry: ClassifiedItem;
  index: number;
  result: ResolveResponse;
}) {
  const { item } = entry;
  const badge = describeBadge(entry);

  return (
    <div className="flex min-w-0 flex-col gap-3 rounded-xl border border-[color:var(--color-border)] bg-black/30 p-4">
      <div className="aspect-square w-full overflow-hidden rounded-lg border border-[color:var(--color-border)] bg-black">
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

      <div className="flex min-w-0 flex-col gap-2">
        <div className="flex flex-wrap items-center gap-2 text-xs text-slate-400">
          <span className="rounded bg-white/5 px-1.5 py-0.5 font-mono">
            {item.kind}
          </span>
          {badge && (
            <span className="rounded bg-[color:var(--color-accent)]/15 px-1.5 py-0.5 text-[color:var(--color-accent-hover)]">
              {badge}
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
              primary={i === 0}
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
  primary,
}: {
  format: FormatResponse;
  filename: string;
  primary: boolean;
}) {
  const label = formatLabel(format);
  const base =
    "inline-flex items-center gap-2 rounded-lg px-3 py-2 text-sm font-medium transition";
  const styles = primary
    ? "bg-[color:var(--color-accent)]/80 text-white hover:bg-[color:var(--color-accent)]"
    : "border border-[color:var(--color-border)] bg-white/5 text-white hover:border-[color:var(--color-accent)] hover:bg-[color:var(--color-accent)]/20";
  return (
    <a
      href={buildStreamUrl(format.url, filename)}
      download={filename}
      className={`${base} ${styles}`}
    >
      <DownloadIcon />
      <span>{label}</span>
    </a>
  );
}

function classifyItems(items: MediaItemResponse[]): ClassifiedItem[] {
  const stories = items.filter((i) => i.media_id.startsWith("story:"));
  const profiles = items.filter((i) => i.media_id.startsWith("pfp:"));
  const other = items.filter(
    (i) => !i.media_id.startsWith("story:") && !i.media_id.startsWith("pfp:"),
  );

  // Carousels manifest as multiple non-profile, non-story items.
  const isCarousel = other.length > 1 && profiles.length === 0 && stories.length === 0;

  const out: ClassifiedItem[] = [];
  for (const item of items) {
    if (item.media_id.startsWith("pfp:")) {
      out.push({ item, kind: "profile_picture" });
    } else if (item.media_id.startsWith("story:")) {
      const idx = stories.indexOf(item);
      out.push({
        item,
        kind: "story",
        storyIndex: idx,
        storyTotal: stories.length,
      });
    } else if (isCarousel) {
      const idx = other.indexOf(item);
      out.push({
        item,
        kind: "carousel",
        carouselIndex: idx,
        carouselTotal: other.length,
      });
    } else {
      out.push({ item, kind: "single" });
    }
  }
  return out;
}

function describeBadge(entry: ClassifiedItem): string | null {
  switch (entry.kind) {
    case "profile_picture":
      return "profile picture";
    case "story":
      return `story ${(entry.storyIndex ?? 0) + 1} of ${entry.storyTotal}`;
    case "carousel":
      return `item ${(entry.carouselIndex ?? 0) + 1} of ${entry.carouselTotal}`;
    default:
      return null;
  }
}

function formatLabel(fmt: FormatResponse): string {
  const bits: string[] = [];
  if (fmt.quality_label && !isNoisyQuality(fmt.quality_label)) {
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

function isNoisyQuality(q: string): boolean {
  return /^type-\d+$/.test(q) || q === "adaptive";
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
