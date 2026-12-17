import { SourceExecutionStatus } from "./types";

export type HealthState =
  | "ACTIVE"
  | "DEGRADED"
  | "RATE LIMITED"
  | "TEMPORARILY UNAVAILABLE"
  | "UNSUPPORTED";

export type CircuitState = "CLOSED" | "OPEN" | "HALF_OPEN";

export interface SourceHealthRecord {
  sourceKey: string;
  host: string;
  healthState: HealthState;
  circuitState: CircuitState;
  consecutiveFailures: number;
  openUntilMs: number;
  cooldownUntilMs: number;
  lastHttpStatus: number;
  lastError: string;
  responseTimeMs: number;
  avgResponseMs: number;
  successCount: number;
  failureCount: number;
  newItemsCount: number;
  duplicateCount: number;
  lastUsedRound: number;
  nextRetryAtMs: number;
}

export class SourceHealthMonitor {
  private records = new Map<string, SourceHealthRecord>();
  private roundCounter = 0;

  constructor(
    private readonly failureThreshold = 3,
    private readonly circuitOpenMs = 45000,
    private readonly degradedLatencyMs = 3800
  ) {}

  private getOrCreate(sourceKey: string, host: string): SourceHealthRecord {
    let rec = this.records.get(sourceKey);
    if (!rec) {
      rec = {
        sourceKey,
        host,
        healthState: "ACTIVE",
        circuitState: "CLOSED",
        consecutiveFailures: 0,
        openUntilMs: 0,
        cooldownUntilMs: 0,
        lastHttpStatus: 0,
        lastError: "",
        responseTimeMs: 0,
        avgResponseMs: 0,
        successCount: 0,
        failureCount: 0,
        newItemsCount: 0,
        duplicateCount: 0,
        lastUsedRound: 0,
        nextRetryAtMs: 0,
      };
      this.records.set(sourceKey, rec);
    } else if (host && !rec.host) {
      rec.host = host;
    }
    return rec;
  }

  allowRequest(sourceKey: string, host: string): { allowed: boolean; reason: string } {
    const now = Date.now();
    const rec = this.getOrCreate(sourceKey, host);
    if (rec.healthState === "UNSUPPORTED") {
      return { allowed: false, reason: `Source tidak didukung/terblokir (${rec.lastError || host})` };
    }
    if (now < rec.cooldownUntilMs) {
      const rem = Math.ceil((rec.cooldownUntilMs - now) / 1000);
      return { allowed: false, reason: `Cooldown aktif untuk ${host} (${rem}s)` };
    }
    if (rec.circuitState === "OPEN") {
      if (now < rec.openUntilMs) {
        const rem = Math.ceil((rec.openUntilMs - now) / 1000);
        return { allowed: false, reason: `Circuit breaker OPEN untuk ${host} (recovery ${rem}s)` };
      }
      rec.circuitState = "HALF_OPEN";
      rec.openUntilMs = now + 8000;
    }
    return { allowed: true, reason: "" };
  }

  markCooldown(sourceKey: string, host: string, seconds: number, reason = ""): void {
    const now = Date.now();
    const jitterMs = 200 + Math.random() * 900;
    const durMs = Math.min(Math.max(seconds * 1000, 1000) + jitterMs, 25000);
    const rec = this.getOrCreate(sourceKey, host);
    rec.cooldownUntilMs = Math.max(rec.cooldownUntilMs, now + durMs);
    rec.nextRetryAtMs = rec.cooldownUntilMs;
    rec.healthState = "RATE LIMITED";
    rec.lastHttpStatus = 429;
    if (reason) rec.lastError = reason;
  }

  recordSuccess(
    sourceKey: string,
    host: string,
    latencyMs: number,
    httpStatus = 200,
    newItems = 0,
    duplicateItems = 0
  ): void {
    this.roundCounter++;
    const rec = this.getOrCreate(sourceKey, host);
    rec.consecutiveFailures = 0;
    rec.circuitState = "CLOSED";
    rec.openUntilMs = 0;
    rec.cooldownUntilMs = 0;
    rec.nextRetryAtMs = 0;
    rec.lastHttpStatus = httpStatus;
    rec.lastError = "";
    rec.responseTimeMs = Math.max(0, latencyMs);
    rec.avgResponseMs =
      rec.avgResponseMs <= 0 ? rec.responseTimeMs : 0.7 * rec.avgResponseMs + 0.3 * rec.responseTimeMs;
    rec.successCount++;
    rec.newItemsCount += Math.max(0, newItems);
    rec.duplicateCount += Math.max(0, duplicateItems);
    rec.lastUsedRound = this.roundCounter;
    rec.healthState = rec.avgResponseMs > this.degradedLatencyMs ? "DEGRADED" : "ACTIVE";
  }

  recordFailure(params: {
    sourceKey: string;
    host: string;
    latencyMs: number;
    httpStatus?: number;
    reason?: string;
    rateLimited?: boolean;
    retryAfterSec?: number;
    unsupported?: boolean;
  }): void {
    const now = Date.now();
    this.roundCounter++;
    const rec = this.getOrCreate(params.sourceKey, params.host);
    rec.failureCount++;
    rec.consecutiveFailures++;
    rec.responseTimeMs = Math.max(0, params.latencyMs);
    rec.lastHttpStatus = params.httpStatus ?? 0;
    rec.lastError = (params.reason ?? "").slice(0, 240);
    rec.lastUsedRound = this.roundCounter;

    if (params.unsupported) {
      rec.healthState = "UNSUPPORTED";
      rec.circuitState = "OPEN";
      rec.openUntilMs = now + this.circuitOpenMs * 4;
      rec.nextRetryAtMs = rec.openUntilMs;
      return;
    }

    if (params.rateLimited) {
      const waitMs = Math.min(
        ((params.retryAfterSec && params.retryAfterSec > 0 ? params.retryAfterSec : 12) * 1000) +
          (250 + Math.random() * 1000),
        25000
      );
      rec.cooldownUntilMs = Math.max(rec.cooldownUntilMs, now + waitMs);
      rec.nextRetryAtMs = rec.cooldownUntilMs;
      rec.healthState = "RATE LIMITED";
      return;
    }

    if (rec.consecutiveFailures >= this.failureThreshold || rec.circuitState === "HALF_OPEN") {
      rec.circuitState = "OPEN";
      const jitterMs = 1000 + Math.random() * 4000;
      rec.openUntilMs = now + this.circuitOpenMs + jitterMs;
      rec.nextRetryAtMs = rec.openUntilMs;
      rec.healthState = "TEMPORARILY UNAVAILABLE";
    } else {
      rec.healthState = "DEGRADED";
    }
  }

  rankSources<T>(items: T[], keyFn: (item: T) => string): T[] {
    const now = Date.now();
    const healthOrder: Record<HealthState, number> = {
      ACTIVE: 0,
      DEGRADED: 1,
      "RATE LIMITED": 2,
      "TEMPORARILY UNAVAILABLE": 3,
      UNSUPPORTED: 4,
    };

    return items
      .map((item, idx) => {
        const rec = this.records.get(keyFn(item));
        if (!rec) {
          return { item, blocked: 0, hRank: 0, round: 0, lat: idx * 0.01 };
        }
        const blocked =
          rec.healthState === "UNSUPPORTED" ||
          now < rec.cooldownUntilMs ||
          (rec.circuitState === "OPEN" && now < rec.openUntilMs)
            ? 1
            : 0;
        return {
          item,
          blocked,
          hRank: healthOrder[rec.healthState] ?? 1,
          round: rec.lastUsedRound,
          lat: rec.avgResponseMs,
        };
      })
      .sort(
        (a, b) =>
          a.blocked - b.blocked ||
          a.hRank - b.hRank ||
          a.round - b.round ||
          a.lat - b.lat
      )
      .map((x) => x.item);
  }

  snapshot(): Record<string, SourceHealthRecord> {
    const out: Record<string, SourceHealthRecord> = {};
    this.records.forEach((v, k) => {
      out[k] = { ...v };
    });
    return out;
  }

  reset(): void {
    this.records.clear();
    this.roundCounter = 0;
  }
}

export function classifyExecutionStatus(st: SourceExecutionStatus): HealthState {
  if (st.status === "DINONAKTIFKAN (NON-INDONESIA)") return "UNSUPPORTED";
  if (st.status === "RATE LIMITED") return "RATE LIMITED";
  if (st.status === "BERHASIL" || st.status === "TIDAK ADA HASIL RELEVAN") {
    return st.elapsedMs > 3800 ? "DEGRADED" : "ACTIVE";
  }
  if (st.status === "TIMEOUT" || st.status === "SERVER ERROR" || st.status === "CONNECTION ERROR") {
    const msg = (st.errorMessage || "").toLowerCase();
    if (
      msg.includes("http 403") ||
      msg.includes("http 404") ||
      msg.includes("http 410") ||
      msg.includes("cloudflare") ||
      msg.includes("tidak didukung")
    ) {
      return "UNSUPPORTED";
    }
    return "TEMPORARILY UNAVAILABLE";
  }
  return "DEGRADED";
}

export class TTLResponseCache {
  private store = new Map<string, { expiresAt: number; payload: string }>();
  constructor(private readonly maxEntries = 256) {}

  get(key: string): string | null {
    const entry = this.store.get(key);
    if (!entry) return null;
    if (Date.now() >= entry.expiresAt) {
      this.store.delete(key);
      return null;
    }
    return entry.payload;
  }

  set(key: string, payload: string, ttlSeconds: number): void {
    if (ttlSeconds <= 0) return;
    const now = Date.now();
    if (this.store.size >= this.maxEntries) {
      for (const [k, v] of this.store.entries()) {
        if (now >= v.expiresAt) this.store.delete(k);
      }
      if (this.store.size >= this.maxEntries) {
        const firstKey = this.store.keys().next().value;
        if (firstKey !== undefined) this.store.delete(firstKey);
      }
    }
    this.store.set(key, { expiresAt: now + ttlSeconds * 1000, payload });
  }

  clear(): void {
    this.store.clear();
  }
}

export const sourceMonitor = new SourceHealthMonitor();
export const responseCache = new TTLResponseCache();
