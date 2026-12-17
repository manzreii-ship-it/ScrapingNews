from __future__ import annotations

import random
import threading
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple, TypeVar

from modules.models import (
    STATUS_CONNECTION_ERROR,
    STATUS_DISABLED,
    STATUS_NO_RELEVANT,
    STATUS_PARSE_ERROR,
    STATUS_RATE_LIMITED,
    STATUS_SERVER_ERROR,
    STATUS_SUCCESS,
    STATUS_TIMEOUT,
    SourceExecutionStatus,
)

T = TypeVar("T")

HEALTH_ACTIVE = "ACTIVE"
HEALTH_DEGRADED = "DEGRADED"
HEALTH_RATE_LIMITED = "RATE LIMITED"
HEALTH_TEMPORARILY_UNAVAILABLE = "TEMPORARILY UNAVAILABLE"
HEALTH_UNSUPPORTED = "UNSUPPORTED"

CIRCUIT_CLOSED = "CLOSED"
CIRCUIT_OPEN = "OPEN"
CIRCUIT_HALF_OPEN = "HALF_OPEN"


@dataclass
class SourceHealthRecord:
    source_key: str
    host: str
    health_state: str = HEALTH_ACTIVE
    circuit_state: str = CIRCUIT_CLOSED
    consecutive_failures: int = 0
    open_until_ts: float = 0.0
    cooldown_until_ts: float = 0.0
    last_http_status: int = 0
    last_error: str = ""
    response_time_ms: float = 0.0
    avg_response_ms: float = 0.0
    success_count: int = 0
    failure_count: int = 0
    new_items_count: int = 0
    duplicate_count: int = 0
    last_used_round: int = 0
    next_retry_at: float = 0.0


class SourceHealthMonitor:
    """Thread-safe health monitor, circuit breaker, and smart source rotation coordinator."""

    def __init__(
        self,
        failure_threshold: int = 3,
        circuit_open_seconds: float = 45.0,
        degraded_latency_ms: float = 3800.0,
    ) -> None:
        self._lock = threading.Lock()
        self._records: Dict[str, SourceHealthRecord] = {}
        self._failure_threshold = failure_threshold
        self._circuit_open_seconds = circuit_open_seconds
        self._degraded_latency_ms = degraded_latency_ms
        self._round_counter = 0

    def _get_or_create(self, source_key: str, host: str) -> SourceHealthRecord:
        rec = self._records.get(source_key)
        if rec is None:
            rec = SourceHealthRecord(source_key=source_key, host=host)
            self._records[source_key] = rec
        elif host and not rec.host:
            rec.host = host
        return rec

    def allow_request(self, source_key: str, host: str) -> Tuple[bool, str]:
        now = time.monotonic()
        with self._lock:
            rec = self._get_or_create(source_key, host)
            if rec.health_state == HEALTH_UNSUPPORTED:
                return False, f"Source tidak didukung/terblokir permanen ({rec.last_error or host})"
            if now < rec.cooldown_until_ts:
                rem = int(rec.cooldown_until_ts - now) + 1
                return False, f"Cooldown aktif untuk {host} ({rem}s)"
            if rec.circuit_state == CIRCUIT_OPEN:
                if now < rec.open_until_ts:
                    rem = int(rec.open_until_ts - now) + 1
                    return False, f"Circuit breaker OPEN untuk {host} (recovery dalam {rem}s)"
                # Transition OPEN -> HALF_OPEN to allow one recovery probe
                rec.circuit_state = CIRCUIT_HALF_OPEN
                rec.open_until_ts = now + 8.0
            return True, ""

    def mark_cooldown(self, source_key: str, host: str, seconds: float, reason: str = "") -> None:
        now = time.monotonic()
        jitter = random.uniform(0.2, 1.1)
        dur = min(max(seconds, 1.0) + jitter, 25.0)
        with self._lock:
            rec = self._get_or_create(source_key, host)
            rec.cooldown_until_ts = max(rec.cooldown_until_ts, now + dur)
            rec.next_retry_at = rec.cooldown_until_ts
            rec.health_state = HEALTH_RATE_LIMITED
            rec.last_http_status = 429
            if reason:
                rec.last_error = reason

    def record_success(
        self,
        source_key: str,
        host: str,
        latency_ms: int,
        http_status: int = 200,
        new_items: int = 0,
        duplicate_items: int = 0,
    ) -> None:
        with self._lock:
            self._round_counter += 1
            rec = self._get_or_create(source_key, host)
            rec.consecutive_failures = 0
            rec.circuit_state = CIRCUIT_CLOSED
            rec.open_until_ts = 0.0
            rec.cooldown_until_ts = 0.0
            rec.next_retry_at = 0.0
            rec.last_http_status = http_status
            rec.last_error = ""
            rec.response_time_ms = float(max(0, latency_ms))
            if rec.avg_response_ms <= 0.0:
                rec.avg_response_ms = rec.response_time_ms
            else:
                rec.avg_response_ms = 0.7 * rec.avg_response_ms + 0.3 * rec.response_time_ms
            rec.success_count += 1
            rec.new_items_count += max(0, new_items)
            rec.duplicate_count += max(0, duplicate_items)
            rec.last_used_round = self._round_counter
            rec.health_state = (
                HEALTH_DEGRADED if rec.avg_response_ms > self._degraded_latency_ms else HEALTH_ACTIVE
            )

    def record_failure(
        self,
        source_key: str,
        host: str,
        latency_ms: int,
        http_status: int = 0,
        reason: str = "",
        rate_limited: bool = False,
        retry_after_sec: Optional[float] = None,
        unsupported: bool = False,
    ) -> None:
        now = time.monotonic()
        with self._lock:
            self._round_counter += 1
            rec = self._get_or_create(source_key, host)
            rec.failure_count += 1
            rec.consecutive_failures += 1
            rec.response_time_ms = float(max(0, latency_ms))
            rec.last_http_status = http_status
            rec.last_error = reason[:240]
            rec.last_used_round = self._round_counter

            if unsupported:
                rec.health_state = HEALTH_UNSUPPORTED
                rec.circuit_state = CIRCUIT_OPEN
                rec.open_until_ts = now + self._circuit_open_seconds * 4.0
                rec.next_retry_at = rec.open_until_ts
                return

            if rate_limited:
                wait_s = retry_after_sec if (retry_after_sec is not None and retry_after_sec > 0) else 12.0
                wait_s = min(wait_s + random.uniform(0.25, 1.25), 25.0)
                rec.cooldown_until_ts = max(rec.cooldown_until_ts, now + wait_s)
                rec.next_retry_at = rec.cooldown_until_ts
                rec.health_state = HEALTH_RATE_LIMITED
                return

            if rec.consecutive_failures >= self._failure_threshold or rec.circuit_state == CIRCUIT_HALF_OPEN:
                rec.circuit_state = CIRCUIT_OPEN
                jitter = random.uniform(1.0, 5.0)
                rec.open_until_ts = now + self._circuit_open_seconds + jitter
                rec.next_retry_at = rec.open_until_ts
                rec.health_state = HEALTH_TEMPORARILY_UNAVAILABLE
            else:
                rec.health_state = HEALTH_DEGRADED

    def rank_sources(self, items: Sequence[T], key_fn) -> List[T]:
        """Smart Source Rotation: prioritize healthy, fast, not-recently-used sources, skipping OPEN circuits."""
        now = time.monotonic()
        with self._lock:
            scored: List[Tuple[Tuple[int, int, int, float], T]] = []
            for idx, item in enumerate(items):
                skey = str(key_fn(item))
                rec = self._records.get(skey)
                if rec is None:
                    # Fresh/untested healthy candidate
                    score = (0, 0, 0, float(idx) * 0.01)
                else:
                    is_blocked = (
                        rec.health_state == HEALTH_UNSUPPORTED
                        or now < rec.cooldown_until_ts
                        or (rec.circuit_state == CIRCUIT_OPEN and now < rec.open_until_ts)
                    )
                    health_rank = {
                        HEALTH_ACTIVE: 0,
                        HEALTH_DEGRADED: 1,
                        HEALTH_RATE_LIMITED: 2,
                        HEALTH_TEMPORARILY_UNAVAILABLE: 3,
                        HEALTH_UNSUPPORTED: 4,
                    }.get(rec.health_state, 1)
                    score = (
                        1 if is_blocked else 0,
                        health_rank,
                        rec.last_used_round,
                        rec.avg_response_ms,
                    )
                scored.append((score, item))
        scored.sort(key=lambda pair: pair[0])
        return [item for _, item in scored]

    def snapshot(self) -> Dict[str, SourceHealthRecord]:
        with self._lock:
            return {k: SourceHealthRecord(**vars(v)) for k, v in self._records.items()}

    def reset(self) -> None:
        with self._lock:
            self._records.clear()
            self._round_counter = 0


def classify_execution_status(st: SourceExecutionStatus) -> str:
    if st.status == STATUS_DISABLED:
        return HEALTH_UNSUPPORTED
    if st.status == STATUS_RATE_LIMITED:
        return HEALTH_RATE_LIMITED
    if st.status == STATUS_SUCCESS:
        return HEALTH_DEGRADED if st.elapsed_ms > 3800 else HEALTH_ACTIVE
    if st.status == STATUS_NO_RELEVANT:
        return HEALTH_DEGRADED if st.elapsed_ms > 3800 else HEALTH_ACTIVE
    if st.status in (STATUS_TIMEOUT, STATUS_SERVER_ERROR, STATUS_CONNECTION_ERROR):
        msg = (st.error_message or "").lower()
        if any(tok in msg for tok in ("http 403", "http 404", "http 410", "cloudflare", "tidak didukung")):
            return HEALTH_UNSUPPORTED
        return HEALTH_TEMPORARILY_UNAVAILABLE
    if st.status == STATUS_PARSE_ERROR:
        return HEALTH_DEGRADED
    return HEALTH_DEGRADED


class TTLResponseCache:
    """Short-lived in-memory TTL cache for feed/metadata responses (never replaces paginated Next fetches)."""

    def __init__(self, max_entries: int = 256) -> None:
        self._lock = threading.Lock()
        self._max_entries = max_entries
        self._store: Dict[str, Tuple[float, str]] = {}

    def get(self, key: str) -> Optional[str]:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            expires_at, payload = entry
            if now >= expires_at:
                self._store.pop(key, None)
                return None
            return payload

    def set(self, key: str, payload: str, ttl_seconds: float) -> None:
        if ttl_seconds <= 0.0:
            return
        now = time.monotonic()
        with self._lock:
            if len(self._store) >= self._max_entries:
                # Evict expired first, otherwise oldest
                expired = [k for k, (exp, _) in self._store.items() if now >= exp]
                for k in expired:
                    self._store.pop(k, None)
                if len(self._store) >= self._max_entries:
                    oldest_key = next(iter(self._store))
                    self._store.pop(oldest_key, None)
            self._store[key] = (now + ttl_seconds, payload)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()


SOURCE_MONITOR = SourceHealthMonitor()
RESPONSE_CACHE = TTLResponseCache()
