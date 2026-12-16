from __future__ import annotations

import re
from typing import Dict, List, Set, Tuple
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from modules.models import SearchResult

TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "fbclid", "gclid", "mc_cid", "mc_eid", "ref", "source", "ocid",
}


def normalize_doi(doi: str | None) -> str:
    if not doi:
        return ""
    d = doi.strip().lower()
    d = re.sub(r"^https?://(dx\.)?doi\.org/", "", d)
    return d.strip().rstrip(".")


def canonicalize_url(url: str | None) -> str:
    if not url:
        return ""
    try:
        parsed = urlparse(url.strip())
        scheme = "https" if parsed.scheme in ("http", "https", "") else parsed.scheme.lower()
        netloc = parsed.netloc.lower().lstrip("www.")
        path = parsed.path.rstrip("/") or "/"
        kept_params = [
            (k, v)
            for k, v in parse_qsl(parsed.query, keep_blank_values=False)
            if k.lower() not in TRACKING_PARAMS
        ]
        kept_params.sort()
        query = urlencode(kept_params)
        return urlunparse((scheme, netloc, path, "", query, ""))
    except Exception:
        return url.strip().lower()


def normalize_title(title: str | None) -> str:
    if not title:
        return ""
    t = title.lower().strip()
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"[^\w\s]", " ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t


def deduplicate_results(
    results: List[SearchResult],
    existing_keys: Set[str] | None = None,
) -> Tuple[List[SearchResult], int, Set[str], Dict[str, int]]:
    seen_keys: Set[str] = set(existing_keys) if existing_keys else set()
    unique: List[SearchResult] = []
    duplicate_count = 0
    duplicates_by_source: Dict[str, int] = {}

    for item in results:
        keys_for_item: List[str] = []

        ndoi = normalize_doi(item.doi)
        if ndoi:
            keys_for_item.append(f"doi:{ndoi}")

        curl = canonicalize_url(item.url)
        if curl:
            keys_for_item.append(f"curl:{curl}")

        raw_url = (item.url or "").strip().lower()
        if raw_url:
            keys_for_item.append(f"url:{raw_url}")

        ntitle = normalize_title(item.title)
        if ntitle and len(ntitle) >= 16:
            keys_for_item.append(f"title:{ntitle}")

        pdate = (item.published_date or "").strip()[:10]
        if ntitle and pdate:
            keys_for_item.append(f"title_date:{ntitle}|{pdate}")

        if any(k in seen_keys for k in keys_for_item):
            duplicate_count += 1
            s_key = f"{item.category}:{item.source_name}"
            duplicates_by_source[s_key] = duplicates_by_source.get(s_key, 0) + 1
            continue

        for k in keys_for_item:
            seen_keys.add(k)
        unique.append(item)

    return unique, duplicate_count, seen_keys, duplicates_by_source
