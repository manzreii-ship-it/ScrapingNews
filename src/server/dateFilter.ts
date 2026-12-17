/**
 * Rolling 7-year publication date filter calculated dynamically from current date.
 * Never fabricates or estimates dates for records lacking valid publication dates.
 */

const MONTH_MAP: Record<string, number> = {
  jan: 1, january: 1, januari: 1,
  feb: 2, february: 2, februari: 2,
  mar: 3, march: 3, maret: 3,
  apr: 4, april: 4,
  may: 5, mei: 5,
  jun: 6, june: 6, juni: 6,
  jul: 7, july: 7, juli: 7,
  aug: 8, august: 8, agustus: 8, agu: 8,
  sep: 9, sept: 9, september: 9,
  oct: 10, october: 10, oktober: 10, okt: 10,
  nov: 11, november: 11, nop: 11,
  dec: 12, december: 12, desember: 12, des: 12,
};

export interface ParsedPublicationDate {
  year: number;
  month: number | null;
  day: number | null;
  timestampMs: number;
}

export function getRollingSevenYearCutoff(now: Date = new Date()): Date {
  const m = now.getUTCMonth();
  const d = m === 1 && now.getUTCDate() === 29 ? 28 : now.getUTCDate();
  return new Date(Date.UTC(now.getUTCFullYear() - 7, m, d, 0, 0, 0, 0));
}

export function getRollingSevenYearCutoffIso(now: Date = new Date()): string {
  return getRollingSevenYearCutoff(now).toISOString().slice(0, 10);
}

function makeValidatedUtcMs(year: number, month: number, day: number): number | null {
  const dt = new Date(Date.UTC(year, month - 1, day, 23, 59, 59, 999));
  if (dt.getUTCFullYear() !== year || dt.getUTCMonth() !== month - 1 || dt.getUTCDate() !== day) {
    return null;
  }
  return dt.getTime();
}

export function parseValidPublicationDate(
  rawDate: string | null | undefined,
  fallbackYear?: number | null
): ParsedPublicationDate | null {
  const maxYear = new Date().getUTCFullYear() + 1;
  const s = (rawDate ?? "").trim();
  if (s) {
    const isoMatch = s.match(/\b((?:19|20)\d{2})(?:[-/.](\d{1,2})(?:[-/.](\d{1,2}))?)?\b/);
    if (isoMatch) {
      const year = Number(isoMatch[1]);
      const month = isoMatch[2] ? Number(isoMatch[2]) : null;
      const day = isoMatch[3] ? Number(isoMatch[3]) : null;
      if (year >= 1900 && year <= maxYear) {
        if (month !== null && (month < 1 || month > 12)) return null;
        if (day !== null && (day < 1 || day > 31)) return null;
        const mEff = month ?? 12;
        const dEff = day ?? (month ? 28 : 31);
        const ts = makeValidatedUtcMs(year, mEff, dEff);
        if (ts === null) return null;
        return { year, month, day, timestampMs: ts };
      }
    }

    const rfcMatch = s.match(/\b(?:(\d{1,2})\s+)?([A-Za-z]{3,9})\s+((?:19|20)\d{2})\b/);
    if (rfcMatch) {
      const day = rfcMatch[1] ? Number(rfcMatch[1]) : null;
      const month = MONTH_MAP[rfcMatch[2].toLowerCase()] ?? null;
      const year = Number(rfcMatch[3]);
      if (month !== null && year >= 1900 && year <= maxYear) {
        const ts = makeValidatedUtcMs(year, month, day ?? 28);
        if (ts === null) return null;
        return { year, month, day, timestampMs: ts };
      }
    }

    const pmMatch = s.match(/\b((?:19|20)\d{2})\s+([A-Za-z]{3,9})(?:\s+(\d{1,2}))?\b/);
    if (pmMatch) {
      const year = Number(pmMatch[1]);
      const month = MONTH_MAP[pmMatch[2].toLowerCase()] ?? null;
      const day = pmMatch[3] ? Number(pmMatch[3]) : null;
      if (month !== null && year >= 1900 && year <= maxYear) {
        const ts = makeValidatedUtcMs(year, month, day ?? 28);
        if (ts === null) return null;
        return { year, month, day, timestampMs: ts };
      }
    }
  }

  if (fallbackYear && fallbackYear >= 1900 && fallbackYear <= maxYear) {
    return {
      year: fallbackYear,
      month: null,
      day: null,
      timestampMs: Date.UTC(fallbackYear, 11, 31, 23, 59, 59, 999),
    };
  }

  return null;
}

export function isWithinRollingSevenYears(
  rawDate: string | null | undefined,
  fallbackYear?: number | null,
  now: Date = new Date()
): boolean {
  const parsed = parseValidPublicationDate(rawDate, fallbackYear);
  if (!parsed) {
    return false;
  }
  const cutoff = getRollingSevenYearCutoff(now);
  const cutoffYear = cutoff.getUTCFullYear();
  if (parsed.year < cutoffYear) return false;
  if (parsed.year === cutoffYear && parsed.month === null) {
    return true;
  }
  if (parsed.day !== null && parsed.timestampMs > now.getTime() + 45 * 86400 * 1000) {
    return false;
  }
  return parsed.timestampMs >= cutoff.getTime();
}
