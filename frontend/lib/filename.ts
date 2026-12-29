import type { FormatResponse, MediaItemResponse, ResolveResponse } from "./types";

/**
 * Pick a reasonable download filename based on resolve metadata.
 *
 * Priority: author handle → media_id → platform → "media".
 * The quality_label is appended when it's informative (e.g. "no_watermark",
 * "1080p") so users can tell different renditions apart.
 */
export function suggestedFilename(
  resolve: ResolveResponse,
  item: MediaItemResponse,
  format: FormatResponse,
  itemIndex: number,
): string {
  const parts: string[] = [];

  if (resolve.author) parts.push(resolve.author);
  else parts.push(resolve.platform);

  // media_id can be noisy (e.g. "POLARIS_4062113222308819476") but is still
  // better than nothing when there are multiple items.
  if (item.media_id.startsWith("pfp:")) {
    parts.push("profile_picture");
  } else if (item.media_id.startsWith("story:")) {
    parts.push(`story_${itemIndex + 1}`);
  } else if (resolve.items.length > 1) {
    parts.push(`item${itemIndex + 1}`);
  } else if (item.media_id) {
    parts.push(shortId(item.media_id));
  }

  if (format.quality_label && !isNoisyQuality(format.quality_label)) {
    parts.push(format.quality_label);
  }

  const stem = parts
    .join("_")
    .replace(/[^\w.\-]+/g, "_")
    .replace(/_+/g, "_")
    .replace(/^_|_$/g, "")
    .slice(0, 80) || "media";

  return `${stem}.${format.ext}`;
}

function shortId(id: string): string {
  // Keep trailing digits — they're usually the unique bit.
  const digits = id.match(/\d{4,}/);
  if (digits) return digits[0].slice(-10);
  return id.slice(-10);
}

function isNoisyQuality(q: string): boolean {
  return /^type-\d+$/.test(q) || q === "adaptive";
}
