import { SearchResultItem } from "./types";

const TRACKING_PARAMS = new Set([
  "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
  "fbclid", "gclid", "mc_cid", "mc_eid", "ref", "source", "ocid",
]);

export function normalizeDoi(doi: string | null): string {
  if (!doi) return "";
  return doi
    .trim()
    .toLowerCase()
    .replace(/^https?:\/\/(dx\.)?doi\.org\//, "")
    .replace(/\.$/, "");
}

export function canonicalizeUrl(rawUrl: string | null): string {
  if (!rawUrl) return "";
  try {
    const parsed = new URL(rawUrl.trim());
    const scheme = parsed.protocol === "http:" || parsed.protocol === "https:" ? "https:" : parsed.protocol;
    const host = parsed.hostname.toLowerCase().replace(/^www\./, "");
    const path = parsed.pathname.replace(/\/+$/, "") || "/";
    const kept: Array<[string, string]> = [];
    parsed.searchParams.forEach((v, k) => {
      if (!TRACKING_PARAMS.has(k.toLowerCase()) && v !== "") {
        kept.push([k, v]);
      }
    });
    kept.sort((a, b) => a[0].localeCompare(b[0]));
    const qs = new URLSearchParams(kept).toString();
    return `${scheme}//${host}${path}${qs ? `?${qs}` : ""}`;
  } catch {
    return rawUrl.trim().toLowerCase();
  }
}

export function normalizeTitle(title: string | null): string {
  if (!title) return "";
  return title
    .toLowerCase()
    .replace(/<[^>]+>/g, " ")
    .replace(/[^\p{L}\p{N}\s]/gu, " ")
    .replace(/\s+/g, " ")
    .trim();
}

export function deduplicateResults(
  items: SearchResultItem[],
  existingKeys: string[] = [],
  maxItems?: number
): {
  results: SearchResultItem[];
  duplicateCount: number;
  seenKeys: string[];
  duplicatesBySource: Record<string, number>;
} {
  const seen = new Set<string>(existingKeys);
  const unique: SearchResultItem[] = [];
  let duplicateCount = 0;
  const duplicatesBySource: Record<string, number> = {};

  for (const item of items) {
    if (maxItems !== undefined && unique.length >= maxItems) {
      break;
    }

    const keys: string[] = [];

    const ndoi = normalizeDoi(item.doi);
    if (ndoi) keys.push(`doi:${ndoi}`);

    const curl = canonicalizeUrl(item.url);
    if (curl) keys.push(`curl:${curl}`);

    const rawUrl = (item.url || "").trim().toLowerCase();
    if (rawUrl) keys.push(`url:${rawUrl}`);

    const ntitle = normalizeTitle(item.title);
    if (ntitle.length >= 16) keys.push(`title:${ntitle}`);

    const pdate = (item.publishedDate || "").trim().slice(0, 10);
    if (ntitle && pdate) keys.push(`title_date:${ntitle}|${pdate}`);

    if (keys.some((k) => seen.has(k))) {
      duplicateCount++;
      const sKey = `${item.category}:${item.sourceName}`;
      duplicatesBySource[sKey] = (duplicatesBySource[sKey] ?? 0) + 1;
      continue;
    }

    for (const k of keys) {
      seen.add(k);
    }
    unique.push(item);
  }

  return {
    results: unique,
    duplicateCount,
    seenKeys: Array.from(seen),
    duplicatesBySource,
  };
}
