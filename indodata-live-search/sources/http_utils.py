from __future__ import annotations

import re
import threading
import time
from typing import Dict, Optional, Tuple
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from modules.models import (
    STATUS_CONNECTION_ERROR,
    STATUS_RATE_LIMITED,
    STATUS_SERVER_ERROR,
    STATUS_TIMEOUT,
    SourceExecutionStatus,
)

DEFAULT_HEADERS = {
    "User-Agent": "IndoDataLiveSearch/1.0 (https://github.com/indodata-live-search; mailto:indodata.search@gmail.com)",
    "Accept": "application/json, application/xml, text/xml, text/html;q=0.9, */*;q=0.8",
}

DOMAIN_RULES: Dict[str, Tuple[int, float]] = {
    "api.openalex.org": (1, 0.35),
    "api.semanticscholar.org": (1, 0.50),
    "api.crossref.org": (2, 0.22),
    "www.ebi.ac.uk": (1, 0.25),
    "export.arxiv.org": (1, 0.35),
    "news.google.com": (2, 0.22),
    "www.bing.com": (2, 0.20),
}


class RateLimitedError(Exception):
    pass


class SourceTimeoutError(Exception):
    pass


class ServerHttpError(Exception):
    pass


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
        max_conc, min_interval = DOMAIN_RULES.get(host, (3, 0.06))
        with self._lock:
            cd = self._cooldown_until.get(host, 0.0)
            now = time.monotonic()
            if now < cd:
                rem = int(cd - now) + 1
                raise RateLimitedError(f"Cooldown aktif untuk {host} ({rem}s)")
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
                raise RateLimitedError(f"Cooldown aktif untuk {host} ({rem}s)")
            elapsed = now - self._last_call.get(host, 0.0)
            if elapsed < min_interval:
                time.sleep(min_interval - elapsed)
            self._last_call[host] = time.monotonic()
        return sem, self._global_sem

    def mark_cooldown(self, host: str, seconds: float) -> None:
        with self._lock:
            self._cooldown_until[host] = max(
                self._cooldown_until.get(host, 0.0),
                time.monotonic() + min(seconds, 20.0),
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


def fetch_with_retry(
    url: str,
    params: Optional[Dict[str, object]] = None,
    headers: Optional[Dict[str, str]] = None,
    connect_timeout: float = 4.0,
    read_timeout: float = 7.0,
    timeout: Optional[float] = None,
    max_retries: int = 1,
) -> Tuple[int, str]:
    if timeout is not None:
        read_timeout = timeout
    merged_headers = dict(DEFAULT_HEADERS)
    if headers:
        merged_headers.update(headers)

    host = urlparse(url).netloc.lower()
    hx_timeout = httpx.Timeout(connect=connect_timeout, read=read_timeout, write=5.0, pool=4.0)
    last_exc: Optional[Exception] = None

    for attempt in range(max_retries + 1):
        sem, global_sem = _LIMITER.acquire(host)
        try:
            with httpx.Client(timeout=hx_timeout, follow_redirects=True, headers=merged_headers) as client:
                resp = client.get(url, params=params)
                if resp.status_code == 429:
                    ra = resp.headers.get("retry-after", "")
                    if ra.isdigit() and int(ra) <= 3 and attempt < max_retries:
                        global_sem.release()
                        sem.release()
                        time.sleep(int(ra))
                        continue
                    _LIMITER.mark_cooldown(host, float(ra) if ra.isdigit() else 12.0)
                    raise RateLimitedError(f"HTTP 429 Rate Limited ({host})")
                if resp.status_code >= 500:
                    raise ServerHttpError(f"HTTP {resp.status_code} {resp.reason_phrase}")
                resp.raise_for_status()
                return resp.status_code, resp.text
        except RateLimitedError:
            raise
        except httpx.TimeoutException as exc:
            last_exc = SourceTimeoutError(f"Timeout ({connect_timeout}s/{read_timeout}s) ke {host}: {exc}")
        except ServerHttpError as exc:
            last_exc = exc
        except httpx.HTTPStatusError as exc:
            raise ConnectionHttpError(f"HTTP {exc.response.status_code} {exc.response.reason_phrase}") from exc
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
            time.sleep(0.4 * (2 ** attempt))

    assert last_exc is not None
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
