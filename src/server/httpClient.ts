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
  "api.openalex.org": { maxConcurrency: 1, minIntervalMs: 350 },
  "api.semanticscholar.org": { maxConcurrency: 1, minIntervalMs: 500 },
  "api.crossref.org": { maxConcurrency: 2, minIntervalMs: 220 },
  "www.ebi.ac.uk": { maxConcurrency: 1, minIntervalMs: 250 },
  "export.arxiv.org": { maxConcurrency: 1, minIntervalMs: 350 },
  "news.google.com": { maxConcurrency: 2, minIntervalMs: 220 },
  "www.bing.com": { maxConcurrency: 2, minIntervalMs: 200 },
  "www.antaranews.com": { maxConcurrency: 2, minIntervalMs: 120 },
  "www.cnnindonesia.com": { maxConcurrency: 2, minIntervalMs: 120 },
  "www.cnbcindonesia.com": { maxConcurrency: 2, minIntervalMs: 120 },
};

// Global outbound socket semaphore prevents proxy/TLS starvation across 40+ parallel sources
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
  return DOMAIN_RULES[host] ?? { maxConcurrency: 3, minIntervalMs: 60 };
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
    await sleep(rule.minIntervalMs - sinceLast);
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
  state.cooldownUntilMs = Math.max(state.cooldownUntilMs, Date.now() + durationMs);
}

export interface FetchAdaptiveOptions {
  connectTimeoutMs?: number;
  readTimeoutMs?: number;
  maxRetries?: number;
  userAgent?: string;
}

export async function fetchAdaptiveText(url: string, opts: FetchAdaptiveOptions = {}): Promise<string> {
  const connectTimeoutMs = Math.max(opts.connectTimeoutMs ?? 4500, 4500);
  const readTimeoutMs = opts.readTimeoutMs ?? 7500;
  const maxRetries = opts.maxRetries ?? 1;
  const ua =
    opts.userAgent ??
    "IndoDataLiveSearch/1.0 (https://indodata.example; mailto:indodata.search@gmail.com)";

  const host = new URL(url).hostname.toLowerCase();

  let lastErr: Error | null = null;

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

      if (res.status === 429) {
        const raRaw = res.headers.get("retry-after");
        const raSec = raRaw && /^\d+$/.test(raRaw.trim()) ? Number(raRaw.trim()) : undefined;
        if (raSec !== undefined && raSec <= 3 && attempt < maxRetries) {
          release();
          await sleep(raSec * 1000);
          continue;
        }
        markDomainCooldown(host, Math.min((raSec ?? 12) * 1000, 20000));
        throw new RateLimitedError(`HTTP 429 Rate Limited (${host})`, raSec);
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
      return text;
    } catch (err) {
      clearTimeout(connectTimer);
      if (readTimer) clearTimeout(readTimer);
      release();

      if (err instanceof RateLimitedError) {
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
        throw err;
      } else {
        const msg = err instanceof Error ? err.message : String(err);
        lastErr = new ConnectionError(msg);
      }

      if (attempt < maxRetries) {
        const backoffMs = 400 * Math.pow(2, attempt);
        await sleep(backoffMs);
      }
    }
  }

  throw lastErr ?? new ConnectionError(`Gagal terhubung ke ${host}`);
}
