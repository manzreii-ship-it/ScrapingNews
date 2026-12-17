from __future__ import annotations

import random
import re
import threading
import time
from typing import Dict, Optional, Tuple
from urllib.parse import urlencode, urlparse

import httpx
from bs4 import BeautifulSoup

from modules.models import (
    STATUS_CONNECTION_ERROR,
    STATUS_RATE_LIMITED,
    STATUS_SERVER_ERROR,
    STATUS_TIMEOUT,
    SourceExecutionStatus,
)
from modules.source_reliability import RESPONSE_CACHE, SOURCE_MONITOR

DEFAULT_HEADERS = {
    "User-Agent": "IndoDataLiveSearch/1.0 (https://github.com/indodata-live-search; mailto:indodata.search@gmail.com)",
    "Accept": "application/json, application/xml, text/xml, text/html;q=0.9, */*;q=0.8",
}

DOMAIN_RULES: Dict[str, Tuple[int, float]] = {
    "news.google.com": (2, 0.22),
    "doaj.org": (2, 0.22),
    "garuda.kemdikbud.go.id": (2, 0.30),
    "sinta.kemdikbud.go.id": (2, 0.30),
    "www.neliti.com": (2, 0.25),
    "ejournal.brin.go.id": (2, 0.20),
    "ejournal.undip.ac.id": (2, 0.20),
    "journal.ipb.ac.id": (2, 0.20),
    "jurnal.uns.ac.id": (2, 0.20),
    "www.antaranews.com": (2, 0.15),
    "www.cnnindonesia.com": (2, 0.15),
    "www.cnbcindonesia.com": (2, 0.15),
}


class RateLimitedError(Exception):
    def __init__(self, msg: str, retry_after_sec: Optional[float] = None) -> None:
        super().__init__(msg)
        self.retry_after_sec = retry_after_sec


class SourceTimeoutError(Exception):
    pass


class ServerHttpError(Exception):
    def __init__(self, msg: str, status_code: int = 500) -> None:
        super().__init__(msg)
        self.status_code = status_code


class UnsupportedOrBlockedError(Exception):
    def __init__(self, msg: str, status_code: int = 403) -> None:
        super().__init__(msg)
        self.status_code = status_code


class ConnectionHttpError(Exception):
    pass


class _DomainLimiter:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._global_sem = threading.Semaphore(8)
        self._semaphores: Dict[str, threading.Semaphore] = {}
        self._last_call: Dict[str, float] = {}
        self._cooldown_until: Dict[str, float] = {}

    def acquire(self, host: str) -> Tuple[threading.Semaphore, threading.Semaphore]:
        max_conc, min_interval = DOMAIN_RULES.get(host, (3, 0.08))
        with self._lock:
            cd = self._cooldown_until.get(host, 0.0)
            now = time.monotonic()
            if now < cd:
                rem = int(cd - now) + 1
                raise RateLimitedError(f"Cooldown aktif untuk {host} ({rem}s)", retry_after_sec=float(rem))
            if host not in self._semaphores:
                self._semaphores[host] = threading.Semaphore(max_conc)
            sem = self._semaphores[host]

        sem.acquire()
        self._global_sem.acquire()
        with self._lock:
            cd = self._cooldown_until.get(host, 0.0)
            now = time.monotonic()
            if now < cd:
                self._global_sem.release()
                sem.release()
                rem = int(cd - now) + 1
                raise RateLimitedError(f"Cooldown aktif untuk {host} ({rem}s)", retry_after_sec=float(rem))
            elapsed = now - self._last_call.get(host, 0.0)
            if elapsed < min_interval:
                time.sleep((min_interval - elapsed) + random.uniform(0.01, 0.06))
            self._last_call[host] = time.monotonic()
        return sem, self._global_sem

    def mark_cooldown(self, host: str, seconds: float) -> None:
        jitter = random.uniform(0.2, 1.0)
        with self._lock:
            self._cooldown_until[host] = max(
                self._cooldown_until.get(host, 0.0),
                time.monotonic() + min(seconds + jitter, 25.0),
            )


_LIMITER = _DomainLimiter()


def clean_html(raw: str | None) -> str:
    if not raw:
        return ""
    if "<" not in raw and "&" not in raw:
        return re.sub(r"\s+", " ", raw).strip()
    soup = BeautifulSoup(raw, "html.parser")
    text = soup.get_text(" ", strip=True)
    return re.sub(r"\s+", " ", text).strip()


def _build_cache_key(url: str, params: Optional[Dict[str, object]]) -> str:
    if not params:
        return url
    sorted_items = sorted((str(k), str(v)) for k, v in params.items())
    return f"{url}?{urlencode(sorted_items)}"


def fetch_with_retry(
    url: str,
    params: Optional[Dict[str, object]] = None,
    headers: Optional[Dict[str, str]] = None,
    connect_timeout: float = 4.0,
    read_timeout: float = 7.0,
    timeout: Optional[float] = None,
    max_retries: int = 1,
    source_key: Optional[str] = None,
    cache_ttl_sec: float = 0.0,
    bypass_cache: bool = False,
) -> Tuple[int, str]:
    if timeout is not None:
        read_timeout = timeout

    host = urlparse(url).netloc.lower()
    skey = source_key or host

    if cache_ttl_sec > 0.0 and not bypass_cache:
        ck = _build_cache_key(url, params)
        cached = RESPONSE_CACHE.get(ck)
        if cached is not None:
            return 200, cached

    allowed, block_reason = SOURCE_MONITOR.allow_request(skey, host)
    if not allowed:
        if "Cooldown" in block_reason:
            raise RateLimitedError(block_reason)
        raise ConnectionHttpError(block_reason)

    merged_headers = dict(DEFAULT_HEADERS)
    if headers:
        merged_headers.update(headers)

    hx_timeout = httpx.Timeout(connect=connect_timeout, read=read_timeout, write=5.0, pool=4.0)
    last_exc: Optional[Exception] = None
    t_start = time.monotonic()

    for attempt in range(max_retries + 1):
        sem, global_sem = _LIMITER.acquire(host)
        try:
            with httpx.Client(timeout=hx_timeout, follow_redirects=True, headers=merged_headers) as client:
                resp = client.get(url, params=params)
                elapsed_ms = int((time.monotonic() - t_start) * 1000)

                if resp.status_code == 429:
                    ra = resp.headers.get("retry-after", "").strip()
                    ra_sec = float(ra) if ra.isdigit() else None
                    if ra_sec is not None and ra_sec <= 3.0 and attempt < max_retries:
                        global_sem.release()
                        sem.release()
                        time.sleep(ra_sec + random.uniform(0.1, 0.45))
                        continue
                    _LIMITER.mark_cooldown(host, ra_sec or 12.0)
                    SOURCE_MONITOR.record_failure(
                        skey,
                        host,
                        elapsed_ms,
                        http_status=429,
                        reason=f"HTTP 429 Rate Limited ({host})",
                        rate_limited=True,
                        retry_after_sec=ra_sec,
                    )
                    raise RateLimitedError(f"HTTP 429 Rate Limited ({host})", retry_after_sec=ra_sec)

                if resp.status_code in (403, 404, 410, 406, 451):
                    msg = f"HTTP {resp.status_code} {resp.reason_phrase}"
                    SOURCE_MONITOR.record_failure(
                        skey,
                        host,
                        elapsed_ms,
                        http_status=resp.status_code,
                        reason=msg,
                        unsupported=True,
                    )
                    raise UnsupportedOrBlockedError(msg, status_code=resp.status_code)

                if resp.status_code >= 500:
                    raise ServerHttpError(f"HTTP {resp.status_code} {resp.reason_phrase}", status_code=resp.status_code)

                resp.raise_for_status()
                text = resp.text
                SOURCE_MONITOR.record_success(skey, host, elapsed_ms, http_status=resp.status_code)
                if cache_ttl_sec > 0.0:
                    RESPONSE_CACHE.set(_build_cache_key(url, params), text, cache_ttl_sec)
                return resp.status_code, text
        except RateLimitedError:
            raise
        except UnsupportedOrBlockedError:
            raise
        except httpx.TimeoutException as exc:
            last_exc = SourceTimeoutError(f"Timeout ({connect_timeout}s/{read_timeout}s) ke {host}: {exc}")
        except ServerHttpError as exc:
            last_exc = exc
        except httpx.HTTPStatusError as exc:
            last_exc = ConnectionHttpError(f"HTTP {exc.response.status_code} {exc.response.reason_phrase}")
            break
        except Exception as exc:
            last_exc = ConnectionHttpError(str(exc))
        finally:
            try:
                global_sem.release()
            except ValueError:
                pass
            try:
                sem.release()
            except ValueError:
                pass

        if attempt < max_retries:
            backoff_sec = 0.45 * (2 ** attempt) + random.uniform(0.15, 0.45)
            time.sleep(backoff_sec)

    assert last_exc is not None
    elapsed_ms = int((time.monotonic() - t_start) * 1000)
    http_code = getattr(last_exc, "status_code", 0)
    SOURCE_MONITOR.record_failure(
        skey,
        host,
        elapsed_ms,
        http_status=http_code,
        reason=str(last_exc),
    )
    raise last_exc


def classify_exception(exc: Exception) -> Tuple[str, str]:
    if isinstance(exc, RateLimitedError):
        return STATUS_RATE_LIMITED, str(exc)
    if isinstance(exc, SourceTimeoutError):
        return STATUS_TIMEOUT, str(exc)
    if isinstance(exc, ServerHttpError):
        return STATUS_SERVER_ERROR, str(exc)
    return STATUS_CONNECTION_ERROR, str(exc)


def make_error_status(
    source_name: str,
    category: str,
    exc: Exception,
    elapsed_ms: int,
    supports_pagination: bool = True,
) -> SourceExecutionStatus:
    st, msg = classify_exception(exc)
    return SourceExecutionStatus(
        source_name=source_name,
        category=category,
        status=st,
        rss_stage="RATE LIMITED" if st == STATUS_RATE_LIMITED else ("FETCH ERROR" if category == "BERITA" else "API"),
        count=0,
        error_message=msg,
        supports_pagination=supports_pagination,
        elapsed_ms=elapsed_ms,
        has_more=supports_pagination,
    )


def extract_year(date_str: str | None) -> Optional[int]:
    if not date_str:
        return None
    m = re.search(r"(19|20)\d{2}", str(date_str))
    if m:
        return int(m.group(0))
    return None

