import { responseCache, sourceMonitor } from "./sourceReliability";

export class RateLimitedError extends Error {
  retryAfterSec?: number;
  constructor(msg: string, retryAfterSec?: number) {
    super(msg);
    this.name = "RateLimitedError";
    this.retryAfterSec = retryAfterSec;
  }
}

export class TimeoutError extends Error {
  phase: "connect" | "read";
  constructor(msg: string, phase: "connect" | "read") {
    super(msg);
    this.name = "TimeoutError";
    this.phase = phase;
  }
}

export class ServerHttpError extends Error {
  statusCode: number;
  constructor(statusCode: number, msg: string) {
    super(msg);
    this.name = "ServerHttpError";
    this.statusCode = statusCode;
  }
}

export class UnsupportedOrBlockedError extends Error {
  statusCode: number;
  constructor(statusCode: number, msg: string) {
    super(msg);
    this.name = "UnsupportedOrBlockedError";
    this.statusCode = statusCode;
  }
}

export class ConnectionError extends Error {
  constructor(msg: string) {
    super(msg);
    this.name = "ConnectionError";
  }
}

interface DomainRule {
  maxConcurrency: number;
  minIntervalMs: number;
}

const DOMAIN_RULES: Record<string, DomainRule> = {
  "news.google.com": { maxConcurrency: 2, minIntervalMs: 220 },
  "doaj.org": { maxConcurrency: 2, minIntervalMs: 220 },
  "garuda.kemdikbud.go.id": { maxConcurrency: 2, minIntervalMs: 300 },
  "sinta.kemdikbud.go.id": { maxConcurrency: 2, minIntervalMs: 300 },
  "www.neliti.com": { maxConcurrency: 2, minIntervalMs: 250 },
  "ejournal.brin.go.id": { maxConcurrency: 2, minIntervalMs: 200 },
  "ejournal.undip.ac.id": { maxConcurrency: 2, minIntervalMs: 200 },
  "journal.ipb.ac.id": { maxConcurrency: 2, minIntervalMs: 200 },
  "jurnal.uns.ac.id": { maxConcurrency: 2, minIntervalMs: 200 },
  "www.antaranews.com": { maxConcurrency: 2, minIntervalMs: 140 },
  "www.cnnindonesia.com": { maxConcurrency: 2, minIntervalMs: 140 },
  "www.cnbcindonesia.com": { maxConcurrency: 2, minIntervalMs: 140 },
};

const MAX_GLOBAL_CONCURRENCY = 8;
let globalActive = 0;
const globalQueue: Array<() => void> = [];

async function acquireGlobalSlot(): Promise<() => void> {
  if (globalActive >= MAX_GLOBAL_CONCURRENCY) {
    await new Promise<void>((resolve) => globalQueue.push(resolve));
  }
  globalActive++;
  let released = false;
  return () => {
    if (released) return;
    released = true;
    globalActive = Math.max(0, globalActive - 1);
    const next = globalQueue.shift();
    if (next) next();
  };
}

interface DomainState {
  active: number;
  lastStartMs: number;
  cooldownUntilMs: number;
  queue: Array<() => void>;
}

const domainStates = new Map<string, DomainState>();

function getDomainState(host: string): DomainState {
  let state = domainStates.get(host);
  if (!state) {
    state = { active: 0, lastStartMs: 0, cooldownUntilMs: 0, queue: [] };
    domainStates.set(host, state);
  }
  return state;
}

function getRule(host: string): DomainRule {
  return DOMAIN_RULES[host] ?? { maxConcurrency: 3, minIntervalMs: 80 };
}

function sleep(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

async function acquireDomainSlot(host: string): Promise<() => void> {
  const state = getDomainState(host);
  const rule = getRule(host);

  if (Date.now() < state.cooldownUntilMs) {
    const remaining = Math.ceil((state.cooldownUntilMs - Date.now()) / 1000);
    throw new RateLimitedError(`Cooldown aktif untuk ${host} (${remaining}s)`, remaining);
  }

  if (state.active >= rule.maxConcurrency) {
    await new Promise<void>((resolve) => state.queue.push(resolve));
  }

  if (Date.now() < state.cooldownUntilMs) {
    const next = state.queue.shift();
    if (next) next();
    const remaining = Math.ceil((state.cooldownUntilMs - Date.now()) / 1000);
    throw new RateLimitedError(`Cooldown aktif untuk ${host} (${remaining}s)`, remaining);
  }

  state.active++;
  const releaseGlobal = await acquireGlobalSlot();

  const sinceLast = Date.now() - state.lastStartMs;
  if (sinceLast < rule.minIntervalMs) {
    await sleep(rule.minIntervalMs - sinceLast + Math.floor(Math.random() * 50 + 10));
  }
  state.lastStartMs = Date.now();

  let released = false;
  return () => {
    if (released) return;
    released = true;
    releaseGlobal();
    state.active = Math.max(0, state.active - 1);
    const next = state.queue.shift();
    if (next) next();
  };
}

function markDomainCooldown(host: string, durationMs: number): void {
  const state = getDomainState(host);
  const jitter = 200 + Math.random() * 800;
  state.cooldownUntilMs = Math.max(state.cooldownUntilMs, Date.now() + Math.min(durationMs + jitter, 25000));
}

export interface FetchAdaptiveOptions {
  connectTimeoutMs?: number;
  readTimeoutMs?: number;
  maxRetries?: number;
  userAgent?: string;
  sourceKey?: string;
  cacheTtlSec?: number;
  bypassCache?: boolean;
}

export async function fetchAdaptiveText(url: string, opts: FetchAdaptiveOptions = {}): Promise<string> {
  const connectTimeoutMs = Math.max(opts.connectTimeoutMs ?? 4500, 3500);
  const readTimeoutMs = opts.readTimeoutMs ?? 7500;
  const maxRetries = opts.maxRetries ?? 1;
  const ua =
    opts.userAgent ??
    "IndoDataLiveSearch/1.0 (https://indodata.example; mailto:indodata.search@gmail.com)";

  const host = new URL(url).hostname.toLowerCase();
  const skey = opts.sourceKey ?? host;

  if ((opts.cacheTtlSec ?? 0) > 0 && !opts.bypassCache) {
    const cached = responseCache.get(url);
    if (cached !== null) return cached;
  }

  const gate = sourceMonitor.allowRequest(skey, host);
  if (!gate.allowed) {
    if (gate.reason.includes("Cooldown")) {
      throw new RateLimitedError(gate.reason);
    }
    throw new ConnectionError(gate.reason);
  }

  let lastErr: Error | null = null;
  const tStart = Date.now();

  for (let attempt = 0; attempt <= maxRetries; attempt++) {
    const release = await acquireDomainSlot(host);
    const controller = new AbortController();
    let timedOutPhase: "connect" | "read" | null = null;

    const connectTimer = setTimeout(() => {
      timedOutPhase = "connect";
      controller.abort();
    }, connectTimeoutMs);

    let readTimer: ReturnType<typeof setTimeout> | null = null;

    try {
      const res = await fetch(url, {
        headers: {
          "User-Agent": ua,
          Accept: "application/json, application/xml, text/xml, text/html;q=0.9, */*;q=0.8",
        },
        signal: controller.signal,
      });

      clearTimeout(connectTimer);
      const elapsedMs = Date.now() - tStart;

      if (res.status === 429) {
        const raRaw = res.headers.get("retry-after");
        const raSec = raRaw && /^\d+$/.test(raRaw.trim()) ? Number(raRaw.trim()) : undefined;
        if (raSec !== undefined && raSec <= 3 && attempt < maxRetries) {
          release();
          await sleep(raSec * 1000 + Math.floor(100 + Math.random() * 350));
          continue;
        }
        markDomainCooldown(host, Math.min((raSec ?? 12) * 1000, 20000));
        sourceMonitor.recordFailure({
          sourceKey: skey,
          host,
          latencyMs: elapsedMs,
          httpStatus: 429,
          reason: `HTTP 429 Rate Limited (${host})`,
          rateLimited: true,
          retryAfterSec: raSec,
        });
        throw new RateLimitedError(`HTTP 429 Rate Limited (${host})`, raSec);
      }

      if (res.status === 403 || res.status === 404 || res.status === 410 || res.status === 406 || res.status === 451) {
        const msg = `HTTP ${res.status} ${res.statusText}`;
        sourceMonitor.recordFailure({
          sourceKey: skey,
          host,
          latencyMs: elapsedMs,
          httpStatus: res.status,
          reason: msg,
          unsupported: true,
        });
        throw new UnsupportedOrBlockedError(res.status, msg);
      }

      if (res.status >= 500) {
        throw new ServerHttpError(res.status, `HTTP ${res.status} ${res.statusText}`);
      }

      if (!res.ok) {
        throw new ConnectionError(`HTTP ${res.status} ${res.statusText}`);
      }

      readTimer = setTimeout(() => {
        timedOutPhase = "read";
        controller.abort();
      }, readTimeoutMs);

      const text = await res.text();
      clearTimeout(readTimer);
      release();

      sourceMonitor.recordSuccess(skey, host, Date.now() - tStart, res.status);
      if ((opts.cacheTtlSec ?? 0) > 0) {
        responseCache.set(url, text, opts.cacheTtlSec!);
      }
      return text;
    } catch (err) {
      clearTimeout(connectTimer);
      if (readTimer) clearTimeout(readTimer);
      release();

      if (err instanceof RateLimitedError || err instanceof UnsupportedOrBlockedError) {
        throw err;
      }

      const isAbort =
        (err instanceof Error && (err.name === "AbortError" || err.name === "TimeoutError")) ||
        timedOutPhase !== null;

      if (isAbort) {
        const phase = timedOutPhase ?? "connect";
        lastErr = new TimeoutError(
          phase === "connect"
            ? `Connect timeout (${connectTimeoutMs}ms) ke ${host}`
            : `Read timeout (${readTimeoutMs}ms) dari ${host}`,
          phase
        );
      } else if (err instanceof ServerHttpError) {
        lastErr = err;
      } else if (err instanceof ConnectionError) {
        lastErr = err;
        break;
      } else {
        const msg = err instanceof Error ? err.message : String(err);
        lastErr = new ConnectionError(msg);
      }

      if (attempt < maxRetries) {
        const backoffMs = 450 * Math.pow(2, attempt) + Math.floor(150 + Math.random() * 300);
        await sleep(backoffMs);
      }
    }
  }

  const finalErr = lastErr ?? new ConnectionError(`Gagal terhubung ke ${host}`);
  const statusCode = finalErr instanceof ServerHttpError ? finalErr.statusCode : 0;
  sourceMonitor.recordFailure({
    sourceKey: skey,
    host,
    latencyMs: Date.now() - tStart,
    httpStatus: statusCode,
    reason: finalErr.message,
  });
  throw finalErr;
}

